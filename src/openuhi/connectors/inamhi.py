"""Instituto Nacional de Meteorología e Hidrología (INAMHI, Ecuador).

Source: INAMHI (Ecuador, https://www.inamhi.gob.ec), serving Quito (#52) and
Guayaquil (#53).

Access & endpoints (verified 2026-12-28):

* Station catalogue (open, no registration)::

    GET https://inamhi.gob.ec/api_visor/station_information/estaciones/visores/?id_aplicacion=vs_1h_inh

  Returns a JSON list of ~1,900 stations with ``id_estacion``, ``codigo``,
  ``punto_obs``, ``latitud``, ``longitud``, ``captor`` and ``canton``.
* Automatic stations (restricted)::

    POST https://inamhi.gob.ec/api_visor/station_data_automaticas/get_data_hour/

  Not a stable open source: direct requests return HTTP 403
  ``origin_not_allowed``, and HTTP 401 ``authentication_required`` beyond
  15 days.
* Conventional (manual) stations (open, no registration)::

    POST https://inamhi.gob.ec/api_visor/station_data_convencionales/get_data_hour/

  Returns dry-bulb air temperature (``"Termómetro seco"``, °C, UTC timestamps),
  around 3 readings/day. Covers Quito well (e.g. M0024, id 63771) and is sparse
  for Guayaquil.

Licence/access: there is no named open licence. INAMHI Bulletin 017
(2025-04-01, https://www.inamhi.gob.ec/info-liberada/) states that
hydrometeorological information is free; longer historical CSV exports can be
requested at datos@inamhi.gob.ec.

YAML configuration examples::

    # CSV mode (manually downloaded file, optional station metadata file)
    stations:
      - connector: inamhi
        options:
          path: data/inamhi_M0024.csv
          stations_path: data/inamhi_estaciones.json  # CSV or stations JSON
          sep: ","
          decimal: "."
          encoding: utf-8
          tz: America/Guayaquil  # only for naive timestamps

    # Open conventional-station JSON mode (no credentials)
    stations:
      - connector: inamhi
        options:
          codes: ["M0024"]           # or station_ids: [63771]
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import geopandas as gpd
import numpy as np
import pandas as pd

from openuhi.connectors.base import (
    COLUMNS,
    StationConnector,
    clip_bbox,
    register,
)

STATIONS_URL = (
    "https://inamhi.gob.ec/api_visor/station_information/estaciones/visores/"
    "?id_aplicacion=vs_1h_inh"
)
CONVENTIONAL_URL = (
    "https://inamhi.gob.ec/api_visor/station_data_convencionales/get_data_hour/"
)
# Nemonico of hourly instantaneous air temperature used by the conventional endpoint.
DRY_BULB_TABLE = "029031601h"

_STATION_ALIASES = {
    "station_id": (
        "station_id",
        "codigo",
        "codigo_estacion",
        "id_estacion",
        "estacion",
    ),
    "name": ("name", "nombre", "nombre_estacion", "punto_obs"),
    "lat": ("lat", "latitud", "latitude"),
    "lon": ("lon", "longitud", "longitude"),
    "time": (
        "time",
        "fecha_hora",
        "fecha",
        "momento",
        "date",
        "datetime",
        "fecha_hora_utc",
    ),
    "air_temp_c": (
        "air_temp_c",
        "temperatura",
        "temp_aire",
        "termometro_seco",
        "temperatura_aire",
        "valor",
        "value",
        "temp",
        "temp_c",
        "temperatura_c",
        "temperatura_aire_c",
        "temp_aire_c",
        "termometro_seco_c",
    ),
    "hora": ("hora",),
}
_METADATA_ALIASES = {
    "station_id": _STATION_ALIASES["station_id"],
    "id_estacion": ("id_estacion",),
    "name": _STATION_ALIASES["name"],
    "lat": _STATION_ALIASES["lat"],
    "lon": _STATION_ALIASES["lon"],
}
_OUTPUT_COLUMNS = ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
_NUMBER = re.compile(
    r"[-+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][-+]?\d+)?"
)
_DAY_FIRST_DATE = re.compile(r"^\d{1,2}[/-]\d{1,2}[/-]\d{4}(?:$|[ T])")


def _norm_key(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.strip().lower()
    text = re.sub(r"[\s\-./]+", "_", text)
    text = re.sub(r"[^a-z0-9_]+", "", text)
    return re.sub(r"_+", "_", text).strip("_")


def _id_str(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value).strip()


def _to_float(value: Any) -> float:
    if value is None:
        return float("nan")
    if isinstance(value, (bool, np.bool_)):
        return float("nan")
    if isinstance(value, (int, float, np.integer, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else float("nan")
    text = str(value).strip()
    if not text:
        return float("nan")
    text = text.replace("\u00a0", " ").replace("\u2212", "-").replace("\u2013", "-")
    match = _NUMBER.search(text)
    if not match:
        return float("nan")
    token = match.group(0)
    if "," in token and "." in token:
        if token.rfind(",") > token.rfind("."):
            token = token.replace(".", "").replace(",", ".")
        else:
            token = token.replace(",", "")
    elif "," in token:
        if token.count(",") == 1:
            token = token.replace(",", ".")
        else:
            head, tail = token.rsplit(",", 1)
            token = head.replace(",", "") + "." + tail
    try:
        number = float(token)
    except ValueError:
        return float("nan")
    return number if math.isfinite(number) else float("nan")


def _parse_timestamp(value: Any, tz: str | None) -> pd.Timestamp:
    if value is None:
        return pd.NaT
    try:
        if pd.isna(value):
            return pd.NaT
    except (TypeError, ValueError):
        pass
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return pd.NaT
        stamp = pd.to_datetime(
            text,
            dayfirst=bool(_DAY_FIRST_DATE.match(text)),
            errors="coerce",
        )
    else:
        stamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(stamp):
        return pd.NaT
    stamp = pd.Timestamp(stamp)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize(tz or "UTC")
    return stamp.tz_convert("UTC")


def _parse_times(series: pd.Series, tz: str | None = None) -> pd.Series:
    if series.empty:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns, UTC]")
    parsed = series.map(lambda value: _parse_timestamp(value, tz))
    return pd.to_datetime(parsed, utc=True, errors="coerce")


def _join_date_time(dates: pd.Series, times: pd.Series) -> pd.Series:
    """Join a date column and a separate time column for each row."""
    values: list[str | None] = []
    for date_value, time_value in zip(dates, times):
        if date_value is None or pd.isna(date_value):
            values.append(None)
            continue
        if isinstance(date_value, (pd.Timestamp, dt.datetime)):
            date_text = date_value.date().isoformat()
        elif isinstance(date_value, dt.date):
            date_text = date_value.isoformat()
        else:
            date_text = str(date_value).strip().split("T", 1)[0].split(" ", 1)[0]
        if not date_text:
            values.append(None)
            continue
        if time_value is None or pd.isna(time_value):
            values.append(None)
            continue
        if isinstance(time_value, (pd.Timestamp, dt.datetime)):
            time_text = time_value.strftime("%H:%M:%S")
        elif isinstance(time_value, dt.time):
            time_text = time_value.isoformat()
        else:
            time_text = str(time_value).strip()
        if not time_text:
            values.append(None)
            continue
        values.append(f"{date_text} {time_text}")
    return pd.Series(values, index=dates.index, dtype="object")


def _resolve_columns(
    df: pd.DataFrame, aliases: dict[str, tuple[str, ...]]
) -> tuple[pd.DataFrame, dict[str, Any]]:
    by_norm: dict[str, Any] = {}
    for column in df.columns:
        norm = _norm_key(column)
        if norm and norm not in by_norm:
            by_norm[norm] = column
    out = pd.DataFrame(index=df.index)
    resolved: dict[str, Any] = {}
    for canonical, candidates in aliases.items():
        for candidate in candidates:
            raw = by_norm.get(_norm_key(candidate))
            if raw is not None:
                out[canonical] = df[raw]
                resolved[canonical] = raw
                break
    return out, resolved


def _looks_like_json(source: Any) -> bool:
    if isinstance(source, (str, os.PathLike)):
        text = os.fspath(source)
        if re.match(r"^https?://", text):
            return urlparse(text).path.lower().endswith(".json")
        try:
            with open(text, encoding="utf-8") as handle:
                head = handle.read(256).lstrip()
        except OSError:
            return text.lower().endswith(".json")
        return head.startswith(("[", "{"))
    return False


def _read_json_source(source: Any, encoding: str) -> Any:
    if isinstance(source, (str, os.PathLike)):
        text = os.fspath(source)
        if re.match(r"^https?://", text):
            import requests

            response = requests.get(text, timeout=60)
            response.raise_for_status()
            return response.json()
        return json.loads(Path(text).read_text(encoding=encoding))
    content = source.read()
    if isinstance(content, bytes):
        content = content.decode(encoding)
    return json.loads(content)


def _read_csv_source(
    source: Any,
    *,
    sep: str,
    decimal: str,
    encoding: str,
) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return source.copy()
    if isinstance(source, (str, os.PathLike)):
        return pd.read_csv(
            os.fspath(source),
            sep=sep,
            decimal=decimal,
            encoding=encoding,
        )
    return pd.read_csv(source, sep=sep, decimal=decimal, encoding=encoding)


def parse_stations_json(payload: Any) -> pd.DataFrame:
    """Parse the INAMHI station catalogue JSON into a tidy DataFrame.

    Expected input is the list returned by the ``estaciones/visores`` endpoint
    (or a wrapper dict containing that list). Output columns are
    ``id_estacion, station_id (codigo), name (punto_obs), lat, lon, captor``.
    """
    rows = payload
    if isinstance(rows, dict):
        for key in ("stations", "estaciones", "data", "results"):
            if isinstance(rows.get(key), list):
                rows = rows[key]
                break
        else:
            rows = next((v for v in rows.values() if isinstance(v, list)), [])
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        rows = []

    records = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        records.append(
            {
                "id_estacion": _first_present(
                    item, ("id_estacion", "id", "station_id")
                ),
                "station_id": _id_str(
                    _first_present(
                        item,
                        ("codigo", "codigo_estacion", "station_id", "id_estacion"),
                    )
                ),
                "name": _id_str(
                    _first_present(
                        item, ("punto_obs", "nombre", "nombre_estacion", "name")
                    )
                ),
                "lat": _to_float(
                    _first_present(item, ("latitud", "lat", "latitude"))
                ),
                "lon": _to_float(
                    _first_present(item, ("longitud", "lon", "longitude"))
                ),
                "captor": _id_str(_first_present(item, ("captor", "tipo_captor"))),
            }
        )
    return pd.DataFrame(
        records,
        columns=[
            "id_estacion",
            "station_id",
            "name",
            "lat",
            "lon",
            "captor",
        ],
    )


def _first_present(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    by_norm = {_norm_key(key): value for key, value in item.items()}
    for key in keys:
        if key in item:
            return item[key]
        norm = _norm_key(key)
        if norm in by_norm:
            return by_norm[norm]
    return None


def _station_field(station: Any, aliases: tuple[str, ...]) -> Any:
    if isinstance(station, pd.Series):
        data = station.to_dict()
    elif isinstance(station, dict):
        data = station
    elif hasattr(station, "to_dict"):
        data = station.to_dict()
    else:
        data = {}
    return _first_present(data, aliases)


def parse_conventional_json(payload: Any, station: Any) -> pd.DataFrame:
    """Extract dry-bulb air temperature from a conventional-station payload.

    Only the ``"Termómetro seco"`` series is kept; other series returned by the
    endpoint (``Temperatura barómetro``, ``Termómetro húmedo``, ``Termógrafo``)
    are ignored.
    """
    station_id = _id_str(
        _station_field(
            station, ("station_id", "codigo", "codigo_estacion", "id_estacion")
        )
    )
    if not station_id:
        station_id = _id_str(_station_field(station, ("id_estacion",)))
    name = _id_str(
        _station_field(station, ("name", "nombre", "nombre_estacion", "punto_obs"))
    )
    lat = _to_float(_station_field(station, ("lat", "latitud", "latitude")))
    lon = _to_float(_station_field(station, ("lon", "longitud", "longitude")))

    series_list = payload.get("series", []) if isinstance(payload, dict) else []
    dry_bulb = None
    for item in series_list or []:
        if not isinstance(item, dict):
            continue
        if _norm_key(item.get("name", "")) == "termometro_seco":
            dry_bulb = item
            break

    rows = []
    if dry_bulb is not None:
        for reading in dry_bulb.get("data", []) or []:
            if not isinstance(reading, dict):
                continue
            raw_time = _first_present(
                reading, ("date", "datetime", "time", "fecha", "fecha_hora")
            )
            raw_value = _first_present(reading, ("value", "valor", "temperatura"))
            stamp = _parse_timestamp(raw_time, None)
            value = _to_float(raw_value)
            if pd.isna(stamp) or math.isnan(value):
                continue
            rows.append(
                {
                    "station_id": station_id,
                    "name": name,
                    "lat": lat,
                    "lon": lon,
                    "time": stamp,
                    "air_temp_c": value,
                }
            )
    df = pd.DataFrame(rows, columns=_OUTPUT_COLUMNS)
    if not df.empty:
        df["time"] = pd.to_datetime(df["time"], utc=True)
    return df


def _normalise_metadata(df: pd.DataFrame) -> pd.DataFrame:
    resolved, _ = _resolve_columns(df, _METADATA_ALIASES)
    out = pd.DataFrame(index=df.index)
    if "station_id" in resolved:
        out["station_id"] = resolved["station_id"].map(_id_str)
    else:
        out["station_id"] = ""
    if "id_estacion" in resolved:
        out["id_estacion"] = resolved["id_estacion"].map(_id_str)
    else:
        out["id_estacion"] = out["station_id"]
    out["name"] = (
        resolved["name"].map(_id_str)
        if "name" in resolved
        else pd.Series("", index=df.index)
    )
    out["lat"] = (
        resolved["lat"].map(_to_float)
        if "lat" in resolved
        else pd.Series(float("nan"), index=df.index)
    )
    out["lon"] = (
        resolved["lon"].map(_to_float)
        if "lon" in resolved
        else pd.Series(float("nan"), index=df.index)
    )
    return out


def _load_metadata(stations: Any, *, sep: str, decimal: str, encoding: str) -> pd.DataFrame:
    if stations is None:
        return pd.DataFrame(columns=["station_id", "id_estacion", "name", "lat", "lon"])
    if isinstance(stations, pd.DataFrame):
        return _normalise_metadata(stations)
    if isinstance(stations, (list, dict)):
        return _normalise_metadata(parse_stations_json(stations))
    if _looks_like_json(stations):
        return _normalise_metadata(parse_stations_json(_read_json_source(stations, encoding)))
    if isinstance(stations, (str, os.PathLike)):
        try:
            frame = pd.read_csv(
                os.fspath(stations),
                sep=None,
                engine="python",
                decimal=decimal,
                encoding=encoding,
            )
        except (ValueError, pd.errors.ParserError):
            frame = _read_csv_source(stations, sep=sep, decimal=decimal, encoding=encoding)
    else:
        frame = _read_csv_source(stations, sep=sep, decimal=decimal, encoding=encoding)
    return _normalise_metadata(frame)


def parse_inamhi_csv(
    df_or_source: Any,
    stations: Any = None,
    *,
    sep: str = ",",
    decimal: str = ".",
    encoding: str = "utf-8",
    tz: str | None = None,
) -> pd.DataFrame:
    """Parse a manually downloaded INAMHI CSV into the standard long format.

    ``df_or_source`` may be a local path, URL, file-like object or DataFrame.
    ``stations`` optionally supplies station metadata (DataFrame, CSV/JSON path,
    or INAMHI station JSON payload) used to join ``lat``, ``lon`` and ``name`` by
    ``station_id``/``codigo`` when the observation CSV lacks coordinates.
    Naive timestamps are interpreted as UTC unless ``tz`` is given (for example
    ``"America/Guayaquil"``). Output columns are
    ``station_id, name, lat, lon, time, air_temp_c``.

    The CSV column names are inferred from INAMHI's public API fields and common
    Spanish export headers; they have not been checked against a real INAMHI CSV
    export. Separate ``fecha`` and ``hora`` columns are joined, and day-first
    dates such as ``dd/mm/yyyy`` are read day-first while ISO dates are kept as
    ISO.
    """
    raw = _read_csv_source(
        df_or_source, sep=sep, decimal=decimal, encoding=encoding
    )
    resolved, resolved_columns = _resolve_columns(raw, _STATION_ALIASES)

    missing = [c for c in ("station_id", "time", "air_temp_c") if c not in resolved]
    if missing:
        found = ", ".join(str(c) for c in raw.columns)
        raise ValueError(
            "INAMHI CSV is missing required column(s): "
            f"{', '.join(missing)} (found: {found})"
        )
    if stations is None and ("lat" not in resolved or "lon" not in resolved):
        missing_coords = [c for c in ("lat", "lon") if c not in resolved]
        raise ValueError(
            "INAMHI CSV is missing coordinate column(s): "
            f"{', '.join(missing_coords)}; provide them or a stations metadata source"
        )

    metadata = _load_metadata(
        stations, sep=sep, decimal=decimal, encoding=encoding
    )
    lookup_exact: dict[str, dict[str, Any]] = {}
    lookup_fold: dict[str, dict[str, Any]] = {}
    for _, row in metadata.iterrows():
        record = {
            "name": row["name"],
            "lat": row["lat"],
            "lon": row["lon"],
        }
        for key in (row["station_id"], row["id_estacion"]):
            if not key:
                continue
            lookup_exact.setdefault(key, record)
            lookup_fold.setdefault(key.casefold(), record)

    station_ids = resolved["station_id"].map(_id_str)
    records = [
        lookup_exact.get(sid) or lookup_fold.get(sid.casefold())
        for sid in station_ids
    ]
    meta_names = [rec["name"] if rec else "" for rec in records]
    meta_lats = [rec["lat"] if rec else float("nan") for rec in records]
    meta_lons = [rec["lon"] if rec else float("nan") for rec in records]

    lat = (
        resolved["lat"].map(_to_float)
        if "lat" in resolved
        else pd.Series(float("nan"), index=raw.index, dtype="float64")
    )
    lon = (
        resolved["lon"].map(_to_float)
        if "lon" in resolved
        else pd.Series(float("nan"), index=raw.index, dtype="float64")
    )
    meta_lat_series = pd.Series(meta_lats, index=raw.index)
    meta_lon_series = pd.Series(meta_lons, index=raw.index)
    lat = lat.combine(meta_lat_series, lambda a, b: a if not pd.isna(a) else b)
    lon = lon.combine(meta_lon_series, lambda a, b: a if not pd.isna(a) else b)

    obs_names = (
        resolved["name"].map(_id_str)
        if "name" in resolved
        else pd.Series("", index=raw.index)
    )
    meta_name_series = pd.Series(meta_names, index=raw.index)
    names = obs_names.where(obs_names != "", meta_name_series)
    names = names.where(names != "", station_ids)

    time_values = resolved["time"]
    if "hora" in resolved and _norm_key(resolved_columns["time"]) in {"fecha", "date"}:
        time_values = _join_date_time(resolved["time"], resolved["hora"])

    df = pd.DataFrame(
        {
            "station_id": station_ids,
            "name": names,
            "lat": lat,
            "lon": lon,
            "time": _parse_times(time_values, tz),
            "air_temp_c": resolved["air_temp_c"].map(_to_float),
        },
        columns=_OUTPUT_COLUMNS,
    )
    valid = (
        (df["station_id"] != "")
        & df["lat"].notna()
        & df["lon"].notna()
        & df["time"].notna()
        & df["air_temp_c"].notna()
    )
    return df.loc[valid].reset_index(drop=True)


def _empty() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(columns=COLUMNS, geometry="geometry", crs="EPSG:4326")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (str, int, float)):
        return [value]
    return list(value)


def _api_id(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)) and float(value).is_integer():
        return int(value)
    if isinstance(value, (float,)) and value.is_integer():
        return int(value)
    return value


@register("inamhi")
class INAMHIConnector(StationConnector):
    """INAMHI (Ecuador): CSV exports or open conventional stations.

    No credentials are required; YAML ``options`` are either ``path`` (plus an
    optional ``stations_path`` metadata file) or ``codes``/``station_ids``.
    """

    description = "Instituto Nacional de Meteorología e Hidrología (Ecuador)"

    def _finalise(
        self,
        df: pd.DataFrame,
        bbox: tuple[float, float, float, float],
        start: dt.date,
        end: dt.date,
    ) -> gpd.GeoDataFrame:
        if df is None or df.empty:
            return _empty()
        gdf = self.to_standard(df)
        dates = gdf["time"].dt.date
        gdf = gdf[(dates >= start) & (dates <= end)]
        if gdf.empty:
            return _empty()
        clipped = clip_bbox(gdf, bbox)
        if clipped.empty:
            return _empty()
        return clipped.reset_index(drop=True)

    def fetch(
        self,
        bbox: tuple[float, float, float, float],
        start: dt.date,
        end: dt.date,
    ) -> gpd.GeoDataFrame:
        path = self.options.get("path")
        if path:
            stations_path = self.options.get("stations_path") or self.options.get("stations")
            df = parse_inamhi_csv(
                path,
                stations=stations_path,
                sep=self.options.get("sep", ","),
                decimal=self.options.get("decimal", "."),
                encoding=self.options.get("encoding", "utf-8"),
                tz=self.options.get("tz"),
            )
            return self._finalise(df, bbox, start, end)

        codes = self.options.get("codes")
        station_ids = self.options.get("station_ids")
        if codes is None and station_ids is None:
            raise ValueError("inamhi requiere 'path' o 'codes'")
        requested = [
            str(value).strip()
            for value in (*_as_list(codes), *_as_list(station_ids))
            if str(value).strip()
        ]
        if not requested:
            return _empty()

        import requests

        response = requests.get(STATIONS_URL, timeout=60)
        response.raise_for_status()
        catalogue = parse_stations_json(response.json())
        if catalogue.empty:
            return _empty()

        wanted = {value.casefold() for value in requested}
        ids = catalogue["id_estacion"].map(_id_str).str.casefold()
        codes_norm = catalogue["station_id"].str.casefold()
        selected = catalogue[ids.isin(wanted) | codes_norm.isin(wanted)].copy()
        if selected.empty:
            return _empty()

        # A code can label both a manual and an automatic station; prefer manual.
        if selected["station_id"].duplicated().any():
            manual = selected["captor"].str.casefold().str.contains("manual")
            selected = (
                selected.assign(_manual=manual)
                .sort_values("_manual", ascending=False)
                .drop_duplicates("station_id", keep="first")
                .drop(columns="_manual")
            )

        frames = []
        for _, station in selected.iterrows():
            payload = {
                "id_estacion": _api_id(station["id_estacion"]),
                "table_names": [DRY_BULB_TABLE],
                "fecha_desde": start.isoformat(),
                "fecha_hasta": end.isoformat(),
            }
            response = requests.post(CONVENTIONAL_URL, json=payload, timeout=60)
            response.raise_for_status()
            frames.append(parse_conventional_json(response.json(), station))
        if not frames:
            return _empty()
        return self._finalise(pd.concat(frames, ignore_index=True), bbox, start, end)
