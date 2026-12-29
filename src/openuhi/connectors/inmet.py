"""Instituto Nacional de Meteorologia (INMET, Brazil) — automatic weather stations.

Source: INMET historical annual archives, serving São Paulo, Rio de Janeiro and
Belo Horizonte.

Access & endpoints (verified 2026-12-29 against real 2000 and 2024 archives):

* Historical data page: https://portal.inmet.gov.br/dadoshistoricos
* One ZIP per year (2000–2026 observed), no registration, API key or credentials::

    GET https://portal.inmet.gov.br/uploads/dadoshistoricos/{year}.zip

  The current-year archive is republished as months close, so a station can
  appear twice with different end dates; the member with the latest end date is
  used. A year that does not exist yet answers HTTP 404; that year is skipped
  with a warning.
* Each ZIP holds one CSV per automatic station, either at the archive root
  (2000.zip, 2024.zip) or inside a ``<year>/`` folder (2025.zip). Files are
  ISO-8859-1, ``;`` separated and use a decimal comma. Eight metadata lines
  precede the table::

    REGIAO:;SE
    UF:;SP
    ESTACAO:;SAO PAULO - MIRANTE
    CODIGO (WMO):;A701
    LATITUDE:;-23,49638888
    LONGITUDE:;-46,61999999
    ALTITUDE:;785,64
    DATA DE FUNDACAO:;25/07/06

  The data header starts with ``Data;Hora UTC;...`` and includes the hourly
  dry-bulb air temperature column
  ``TEMPERATURA DO AR - BULBO SECO, HORARIA (°C)``. Timestamps are already UTC.
  Newer rows look like ``2024/01/01;0000 UTC;...;19,5;...``; older files such as
  2000 use ``DATA (YYYY-MM-DD);HORA (UTC);...`` with ``2000-05-07;00:00``.
  Missing temperatures are blank, ``-9999``, ``9999`` or ``Null``; rows without
  a valid temperature are dropped.
* Licence/access: no registration or credentials are needed. INMET states that
  its data are public and free to access; the historical page itself shows no
  formal open-data licence (e.g. Creative Commons). INMET data-sharing
  agreements require source attribution ("Fonte: INMET"); automatic-station
  data are raw and not quality-controlled, and use is the user's responsibility.

YAML configuration examples::

    stations:
      - connector: inmet
        options:
          station_ids: ["A701"]   # optional WMO/INMET codes (alias: codes)

    # Local annual archive (or a single station CSV), no network
    stations:
      - connector: inmet
        options: {path: data/2024.zip}
"""

from __future__ import annotations

import datetime as dt
import io
import logging
import math
import os
import re
import unicodedata
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

from openuhi.connectors.base import COLUMNS, StationConnector, register

BASE_URL = "https://portal.inmet.gov.br/uploads/dadoshistoricos"
TIMEOUT = 120
HEADERS = {"User-Agent": "openuhi (+https://github.com/Joaquincuevas/openuhi)"}
log = logging.getLogger("openuhi")
_RECORD_COLUMNS = ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
_MEMBER_END = re.compile(
    r"_(\d{2})-(\d{2})-(\d{4})_A_(\d{2})-(\d{2})-(\d{4})\.CSV$", re.IGNORECASE
)
_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def zip_url(year: int) -> str:
    """Return the official INMET annual archive URL for ``year``."""
    return f"{BASE_URL}/{year}.zip"


def _decode(raw: bytes | bytearray | str, encoding: str = "latin-1") -> str:
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw).decode(encoding)
    return str(raw)


def _norm(text: object) -> str:
    value = unicodedata.normalize("NFKD", str(text))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return " ".join(value.replace("\ufeff", "").upper().split())


def _coord(value: str) -> float:
    try:
        number = float(value.strip().replace(",", "."))
    except ValueError:
        return float("nan")
    if not math.isfinite(number) or abs(number) > 180:
        return float("nan")
    return number


def parse_temperature(value: object) -> float:
    """Parse one INMET temperature cell; blank or sentinel values become NaN.

    INMET uses a decimal comma (``19,5``); missing observations appear as an
    empty cell, ``-9999``, ``9999`` or ``Null``.
    """
    if value is None:
        return float("nan")
    text = str(value).strip().replace("\u00a0", " ")
    if not text or text.lower() in {"null", "nan", "na", "n/a"}:
        return float("nan")
    match = _NUMBER.search(text)
    if not match:
        return float("nan")
    try:
        number = float(match.group(0).replace(",", "."))
    except ValueError:
        return float("nan")
    if not math.isfinite(number) or abs(number) >= 9999:
        return float("nan")
    return number


def parse_station_metadata(
    raw: bytes | bytearray | str, encoding: str = "latin-1"
) -> dict[str, object] | None:
    """Parse the eight metadata lines at the top of an INMET station CSV.

    Handles both the accented older labels (``REGIÃO:``, ``ESTAÇÃO:``,
    ``DATA DE FUNDAÇÃO (YYYY-MM-DD):``) and the newer ones. Returns a dict with
    ``station_id`` (CODIGO (WMO)), ``name``, ``region``, ``state``, ``lat`` and
    ``lon``, or ``None`` when the text has no metadata at all.
    """
    text = _decode(raw, encoding)
    meta: dict[str, object] = {
        "station_id": "",
        "name": "",
        "region": "",
        "state": "",
        "lat": float("nan"),
        "lon": float("nan"),
    }
    for line in text.splitlines()[:16]:
        parts = line.split(";")
        if len(parts) < 2:
            continue
        key = _norm(parts[0]).rstrip(":").strip()
        value = parts[1].strip()
        if key.startswith("REGIAO"):
            meta["region"] = value
        elif key == "UF":
            meta["state"] = value
        elif key.startswith("ESTACAO"):
            meta["name"] = value
        elif key.startswith("CODIGO"):
            meta["station_id"] = value
        elif key.startswith("LATITUDE"):
            meta["lat"] = _coord(value)
        elif key.startswith("LONGITUDE"):
            meta["lon"] = _coord(value)
    if not meta["station_id"] and not (
        math.isfinite(float(meta["lat"])) or math.isfinite(float(meta["lon"]))
    ):
        return None
    return meta


def _find_header(lines: list[str]) -> tuple[int, int]:
    """Locate the data header row and the dry-bulb air temperature column."""
    for index, line in enumerate(lines[:40]):
        cells = line.split(";")
        if len(cells) < 3 or not _norm(cells[0]).startswith("DATA"):
            continue
        for column, cell in enumerate(cells):
            name = _norm(cell)
            if "BULBO SECO" in name and "HORARIA" in name:
                return index, column
    raise ValueError(
        "INMET station CSV is missing the 'TEMPERATURA DO AR - BULBO SECO, HORARIA' "
        "header row"
    )


def _empty_records() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "station_id": pd.Series(dtype="object"),
            "name": pd.Series(dtype="object"),
            "lat": pd.Series(dtype="float64"),
            "lon": pd.Series(dtype="float64"),
            "time": pd.Series(dtype="datetime64[ns, UTC]"),
            "air_temp_c": pd.Series(dtype="float64"),
        }
    )


def parse_station_csv(
    raw: bytes | bytearray | str,
    metadata: dict[str, object] | None = None,
    encoding: str = "latin-1",
) -> pd.DataFrame:
    """Parse one INMET automatic-station CSV into hourly air-temperature rows.

    ``raw`` is the CSV content (bytes in ISO-8859-1, or already-decoded text).
    Both layouts observed in the archives are accepted: 2024-style
    (``2024/01/01;0000 UTC``) and 2000-style (``2000-05-07;00:00`` with
    ``-9999`` for missing values). Rows with an unparseable timestamp or a
    missing/sentinel temperature are dropped. Output columns are
    ``station_id, name, lat, lon, time (UTC), air_temp_c``.
    """
    text = _decode(raw, encoding)
    meta = metadata or parse_station_metadata(text, encoding=encoding)
    if meta is None or not meta["station_id"]:
        raise ValueError("INMET station CSV is missing station metadata (CODIGO (WMO))")
    lat, lon = float(meta["lat"]), float(meta["lon"])
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(
            f"INMET station {meta['station_id']} has no valid LATITUDE/LONGITUDE"
        )
    lines = text.splitlines()
    header_index, temp_index = _find_header(lines)
    table = "\n".join(lines[header_index:])
    frame = pd.read_csv(
        io.StringIO(table),
        sep=";",
        usecols=[0, 1, temp_index],
        dtype=str,
        keep_default_na=False,
    )
    if frame.empty:
        return _empty_records()
    dates = frame.iloc[:, 0].astype(str).str.strip()
    hours = frame.iloc[:, 1].astype(str).str.strip()
    day = dates.str.extract(r"^(\d{4})[/-](\d{2})[/-](\d{2})$")
    clock = hours.str.extract(
        r"^(\d{1,2}):?(\d{2})(?::\d{2})?\s*(?:UTC)?$", flags=re.IGNORECASE
    )
    parts = pd.DataFrame(
        {
            "year": pd.to_numeric(day[0], errors="coerce"),
            "month": pd.to_numeric(day[1], errors="coerce"),
            "day": pd.to_numeric(day[2], errors="coerce"),
            "hour": pd.to_numeric(clock[0], errors="coerce"),
            "minute": pd.to_numeric(clock[1], errors="coerce"),
        }
    )
    stamps = pd.to_datetime(parts, utc=True, errors="coerce")
    numbers = frame.iloc[:, 2].astype(str).str.strip()
    numbers = numbers.str.extract(r"([-+]?\d+(?:[.,]\d+)?)")[0].str.replace(
        ",", ".", regex=False
    )
    temps = pd.to_numeric(numbers, errors="coerce")
    temps = temps.mask(temps.abs() >= 9999)
    valid = stamps.notna() & temps.notna()
    count = int(valid.sum())
    if count == 0:
        return _empty_records()
    return pd.DataFrame(
        {
            "station_id": [str(meta["station_id"])] * count,
            "name": [str(meta["name"])] * count,
            "lat": [lat] * count,
            "lon": [lon] * count,
            "time": stamps[valid].reset_index(drop=True),
            "air_temp_c": temps[valid].reset_index(drop=True).astype(float),
        }
    )


def filter_observations(
    df: pd.DataFrame,
    bbox: tuple[float, float, float, float] | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
) -> pd.DataFrame:
    """Filter tidy INMET rows by UTC date (inclusive) and lon/lat bounding box."""
    if df.empty:
        return df
    mask = pd.Series(True, index=df.index)
    if start is not None or end is not None:
        dates = pd.to_datetime(df["time"], utc=True).dt.date
        if start is not None:
            mask &= dates >= start
        if end is not None:
            mask &= dates <= end
    if bbox is not None:
        x0, y0, x1, y1 = bbox
        mask &= df["lon"].between(x0, x1) & df["lat"].between(y0, y1)
    return df.loc[mask].reset_index(drop=True)


def select_latest_members(names: list[str]) -> list[str]:
    """Choose the CSV with the latest end date per station from ZIP member names."""
    chosen: dict[str, tuple[tuple[int, int, int], str]] = {}
    for name in names:
        base = name.replace("\\", "/").rsplit("/", 1)[-1]
        if not base.upper().endswith(".CSV"):
            continue
        match = _MEMBER_END.search(base)
        if match:
            key = base[: match.start()]
            end = (int(match.group(6)), int(match.group(5)), int(match.group(4)))
        else:
            key = name
            end = (0, 0, 0)
        previous = chosen.get(key)
        if previous is None or (end, name) > (previous[0], previous[1]):
            chosen[key] = (end, name)
    return sorted(value[1] for value in chosen.values())


def _as_codes(station_ids: object) -> set[str]:
    if not station_ids:
        return set()
    if isinstance(station_ids, str):
        items = station_ids.replace(";", ",").split(",")
    elif isinstance(station_ids, (list, tuple, set, frozenset)):
        items = list(station_ids)
    else:
        items = [station_ids]
    return {str(item).strip().upper() for item in items if str(item).strip()}


def _meta_in_scope(
    meta: dict[str, object],
    bbox: tuple[float, float, float, float] | None,
    station_ids: set[str],
) -> bool:
    if station_ids and str(meta["station_id"]).strip().upper() not in station_ids:
        return False
    lat, lon = float(meta["lat"]), float(meta["lon"])
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return False
    if bbox is not None:
        x0, y0, x1, y1 = bbox
        if not (x0 <= lon <= x1 and y0 <= lat <= y1):
            return False
    return True


def parse_annual_zip(
    raw: bytes | bytearray | os.PathLike[str],
    *,
    bbox: tuple[float, float, float, float] | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
    station_ids: object = None,
) -> pd.DataFrame:
    """Parse an INMET annual ZIP (or a single station CSV) into tidy rows.

    ``raw`` is the ZIP file content (bytes or a filesystem path). When a station
    appears in several versions, only the member with the latest end date is
    read. Stations outside ``bbox`` or not listed in ``station_ids`` are skipped
    from their metadata before parsing their rows. If ``raw`` is not a ZIP it is
    treated as a single station CSV. Output columns are
    ``station_id, name, lat, lon, time (UTC), air_temp_c``.
    """
    if isinstance(raw, (str, os.PathLike)):
        raw = Path(raw).read_bytes()
    data = bytes(raw)
    codes = _as_codes(station_ids)
    frames: list[pd.DataFrame] = []
    if data[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member in select_latest_members(archive.namelist()):
                with archive.open(member) as handle:
                    head = handle.read(4096)
                    meta = parse_station_metadata(head)
                    if meta is None or not _meta_in_scope(meta, bbox, codes):
                        continue
                    content = head + handle.read()
                frames.append(parse_station_csv(content, metadata=meta))
    else:
        meta = parse_station_metadata(data)
        if meta is not None and _meta_in_scope(meta, bbox, codes):
            frames.append(parse_station_csv(data, metadata=meta))
    frames = [frame for frame in frames if not frame.empty]
    if not frames:
        return _empty_records()
    result = pd.concat(frames, ignore_index=True)
    return filter_observations(result, bbox=bbox, start=start, end=end)


@register("inmet")
class INMETConnector(StationConnector):
    """Brazil INMET automatic weather stations (annual historical archives).

    YAML::

        stations:
          - connector: inmet
            options: {station_ids: ["A701"]}   # optional codes; omit for all in bbox

    A local ``path`` (annual ZIP or single station CSV) replaces the download.
    """

    description = "Instituto Nacional de Meteorologia (Brazil, automatic stations)"

    def fetch(self, bbox, start: dt.date, end: dt.date) -> gpd.GeoDataFrame:
        import requests

        if start > end:
            raise ValueError("INMET fetch requires start <= end")
        codes = _as_codes(self.options.get("station_ids") or self.options.get("codes"))
        path = self.options.get("path")
        frames: list[pd.DataFrame] = []
        if path:
            raw = Path(os.fspath(path)).read_bytes()
            frames.append(
                parse_annual_zip(raw, bbox=bbox, start=start, end=end, station_ids=codes)
            )
        else:
            for year in range(start.year, end.year + 1):
                response = requests.get(zip_url(year), headers=HEADERS, timeout=TIMEOUT)
                try:
                    response.raise_for_status()
                except requests.HTTPError as exc:
                    if exc.response is None or exc.response.status_code != 404:
                        raise
                    log.warning(
                        "INMET archive for %s is not available (HTTP 404): %s; skipping this year",
                        year,
                        zip_url(year),
                    )
                    continue
                frames.append(
                    parse_annual_zip(
                        response.content,
                        bbox=bbox,
                        start=start,
                        end=end,
                        station_ids=codes,
                    )
                )
        frames = [frame for frame in frames if not frame.empty]
        if not frames:
            return gpd.GeoDataFrame(columns=COLUMNS, geometry="geometry", crs="EPSG:4326")
        return self.to_standard(pd.concat(frames, ignore_index=True))
