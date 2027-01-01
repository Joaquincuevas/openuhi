"""Servicio Meteorológico Nacional / CONAGUA (Mexico) — SIVEA automatic stations.

Source: SMN/CONAGUA public SIVEA endpoints (https://smn.conagua.gob.mx), serving
Mexico City (#3), Guadalajara (#10) and Monterrey (#59). Verified 2026-12-30 UTC;
no registration, API key or credentials.

Access & endpoints:

* Station catalogue (JSON list of ~236 stations)::

    GET https://smn.conagua.gob.mx/tools/GUI/sivea_v3/php/getTodasEstaciones.php

  Each object includes ``estacion_m`` (catalogue id), ``nombre_estacion``
  (display name), ``latitud``, ``longitud``, ``tipoestacion`` and
  ``fecha_local``. Catalogue timestamps can lag even when per-station reports
  are current, so stations are selected by coordinates, never by
  ``fecha_local``.

* 90-day, ~10-minute station CSV::

    GET https://smn.conagua.gob.mx/tools/GUI/sivea_v3/php/getReporteEstacion.php?tipo=3&nombre_estacion=<NAME>

  The report is keyed by the station **name** (``TACUBAYA``, ``ACAPONETA``,
  ``ISLA ROQUETA``), not by ``estacion_m``. The file is UTF-8 with a BOM. A
  short metadata block (``Estación``, ``Latitud``, ``Longitud``, …) precedes a
  header row that always includes ``Fecha Local``, ``Fecha UTC`` and
  ``Temperatura del Aire (°C)``; column order varies by station type (ESMA,
  EMA, oceanographic). Missing temperatures are blank. A missing station
  answers HTTP 200 with the plain-text body
  ``Error al generar el reporte: No se encontró la estación.``

Coverage: each report is a rolling window of about 90 days. If the requested
``end`` date is older than that window, the connector logs a warning and
returns an empty GeoDataFrame without downloading station reports.

Licence/access: SMN terms (https://smn.conagua.gob.mx/es/terminos-y-condiciones)
describe the data as public domain under open use, with explicit attribution
required ("Servicio Meteorológico Nacional / CONAGUA"). Exact reproduction for
direct profit is prohibited. Automated clients must avoid saturating the
servers: this connector sends an honest User-Agent, requests only stations
inside the bounding box, caches responses, and skips failed station reports
with a warning.

YAML configuration examples::

    stations:
      - connector: smn_mx
        options:
          station_ids: ["TACUBAYA"]   # optional catalogue ids or names
          cache_dir: data/smn_mx_cache

    # Local 90-day CSV, a directory of CSVs, or a cached report; no network
    stations:
      - connector: smn_mx
        options: {path: data/TACUBAYA_90_dias.csv}
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import logging
import math
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import geopandas as gpd
import pandas as pd

from openuhi.connectors.base import COLUMNS, StationConnector, clip_bbox, register

CATALOG_URL = "https://smn.conagua.gob.mx/tools/GUI/sivea_v3/php/getTodasEstaciones.php"
REPORT_URL = "https://smn.conagua.gob.mx/tools/GUI/sivea_v3/php/getReporteEstacion.php"
TIMEOUT = 60
HEADERS = {"User-Agent": "openuhi (+https://github.com/Joaquincuevas/openuhi)"}
CATALOG_TTL_S = 12 * 60 * 60
REPORT_TTL_S = 15 * 60
REPORT_TIPO = "3"
ROLLING_WINDOW_DAYS = 90
log = logging.getLogger("openuhi")
_OUTPUT_COLUMNS = ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
_CATALOG_COLUMNS = ["station_id", "name", "report_name", "lat", "lon"]
_NOT_FOUND = "no se encontro la estacion"
_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
_MEMORY_CACHE: dict[str, tuple[float, bytes]] = {}


def report_params(report_name: str) -> dict[str, str]:
    """Query parameters for one SIVEA 90-day station report."""
    return {"tipo": REPORT_TIPO, "nombre_estacion": report_name}


def report_url(report_name: str) -> str:
    """Return the SIVEA report URL for ``report_name`` (for logs and cache keys)."""
    return f"{REPORT_URL}?{urlencode(report_params(report_name))}"


def _empty() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(columns=COLUMNS, geometry="geometry", crs="EPSG:4326")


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


def _empty_catalog() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "station_id": pd.Series(dtype="object"),
            "name": pd.Series(dtype="object"),
            "report_name": pd.Series(dtype="object"),
            "lat": pd.Series(dtype="float64"),
            "lon": pd.Series(dtype="float64"),
        }
    )


def _decode(raw: bytes | bytearray | str) -> str:
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw).decode("utf-8-sig")
    return str(raw).lstrip("\ufeff")


def _norm(text: object) -> str:
    value = unicodedata.normalize("NFKD", str(text))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return " ".join(value.replace("\ufeff", "").upper().split())


def _to_float(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return float("nan")
    try:
        number = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return float("nan")
    return number if math.isfinite(number) else float("nan")


def parse_temperature(value: object) -> float:
    """Parse one SMN air-temperature cell; blank or non-numeric values become NaN."""
    if value is None:
        return float("nan")
    text = str(value).strip().replace("\u00a0", " ")
    if not text or text in {r"\N", "-", "—"} or text.lower() in {"null", "nan", "na", "n/a"}:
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


def _as_catalog_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, (bytes, bytearray, str)):
        payload = json.loads(_decode(payload))
    if isinstance(payload, dict):
        for key in ("estaciones", "stations", "data", "features"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
        else:
            return []
    if not isinstance(payload, list):
        return []
    return [row for row in payload if isinstance(row, dict)]


def parse_catalog(payload: Any) -> pd.DataFrame:
    """Parse the SIVEA station catalogue into ids, report names and coordinates.

    ``payload`` is the JSON list from ``getTodasEstaciones.php`` (or the decoded
    text/bytes). ``fecha_local`` is ignored: those timestamps can be stale while
    station reports are current. ``report_name`` is the stripped
    ``nombre_estacion`` used by ``getReporteEstacion.php``. Duplicate catalogue
    rows (same id, report name and coordinates) are dropped. Output columns are
    ``station_id, name, report_name, lat, lon``.
    """
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, float, float]] = set()
    for item in _as_catalog_rows(payload):
        station_id = str(item.get("estacion_m") or item.get("station_id") or "").strip()
        report_name = str(
            item.get("nombre_estacion") or item.get("name") or item.get("estacion") or ""
        ).strip()
        name = report_name or station_id
        lat = _to_float(item.get("latitud", item.get("lat")))
        lon = _to_float(item.get("longitud", item.get("lon")))
        if not station_id:
            station_id = report_name
        if not station_id or not report_name:
            continue
        if not (math.isfinite(lat) and math.isfinite(lon)):
            continue
        if abs(lat) > 90 or abs(lon) > 180:
            continue
        key = (station_id, report_name, lat, lon)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "station_id": station_id,
                "name": name,
                "report_name": report_name,
                "lat": lat,
                "lon": lon,
            }
        )
    if not rows:
        return _empty_catalog()
    return pd.DataFrame(rows, columns=_CATALOG_COLUMNS)


def filter_catalog_bbox(
    catalog: pd.DataFrame,
    bbox: tuple[float, float, float, float] | None = None,
    station_ids: object = None,
) -> pd.DataFrame:
    """Keep catalogue stations inside ``bbox`` (inclusive) and optional ids/names.

    Filtering uses coordinates only. Catalogue ``fecha_local`` values are not
    consulted, because they can be stale while the 90-day reports are current.
    """
    if catalog is None or catalog.empty:
        return _empty_catalog()
    mask = pd.Series(True, index=catalog.index)
    if bbox is not None:
        x0, y0, x1, y1 = bbox
        mask &= catalog["lon"].between(x0, x1) & catalog["lat"].between(y0, y1)
    codes = _as_codes(station_ids)
    if codes:
        ids = catalog["station_id"].astype(str).str.strip().str.upper()
        names = catalog["report_name"].astype(str).str.strip().str.upper()
        mask &= ids.isin(codes) | names.isin(codes)
    return catalog.loc[mask].reset_index(drop=True)


def parse_station_metadata(raw: bytes | bytearray | str) -> dict[str, object] | None:
    """Parse the metadata block at the top of a SIVEA station CSV.

    Returns ``station_id`` (the ``Estación`` name), ``name``, ``lat`` and
    ``lon``, or ``None`` when the text has no station metadata.
    """
    text = _decode(raw)
    if _is_not_found(text):
        return None
    meta: dict[str, object] = {
        "station_id": "",
        "name": "",
        "lat": float("nan"),
        "lon": float("nan"),
    }
    for line in text.splitlines()[:20]:
        if "Fecha UTC" in line or "Fecha Local" in line:
            break
        parts = next(csv_rows(line), None)
        if not parts or len(parts) < 2:
            continue
        key = _norm(parts[0]).rstrip(":").strip()
        value = parts[1].strip()
        if key.startswith("ESTACION"):
            meta["station_id"] = value
            meta["name"] = value
        elif key.startswith("LATITUD"):
            meta["lat"] = _to_float(value)
        elif key.startswith("LONGITUD"):
            meta["lon"] = _to_float(value)
    if not meta["station_id"] and not (
        math.isfinite(float(meta["lat"])) or math.isfinite(float(meta["lon"]))
    ):
        return None
    return meta


def csv_rows(text: str):
    """Yield CSV rows from a SIVEA metadata or data line."""
    if not str(text).strip():
        return iter(())
    return csv.reader(io.StringIO(text))


def _is_not_found(text: str) -> bool:
    folded = _norm(text).casefold()
    return _NOT_FOUND in folded or "error al generar el reporte" in folded


def _find_header(lines: list[str]) -> tuple[int, int, int]:
    """Locate the data header and the UTC time / air-temperature columns."""
    for index, line in enumerate(lines[:40]):
        cells = next(csv_rows(line), None)
        if not cells or len(cells) < 3:
            continue
        names = [_norm(cell) for cell in cells]
        if not any(name.startswith("FECHA UTC") for name in names):
            continue
        time_index = next(i for i, name in enumerate(names) if name.startswith("FECHA UTC"))
        temp_index = next(
            (
                i
                for i, name in enumerate(names)
                if "TEMPERATURA" in name and "AIRE" in name
            ),
            None,
        )
        if temp_index is None:
            raise ValueError(
                "SMN station CSV is missing the 'Temperatura del Aire (°C)' column"
            )
        return index, time_index, temp_index
    raise ValueError("SMN station CSV is missing the 'Fecha UTC' header row")


def parse_station_csv(
    raw: bytes | bytearray | str,
    metadata: dict[str, object] | None = None,
) -> pd.DataFrame:
    """Parse one SIVEA 90-day station CSV into air-temperature rows.

    ``raw`` is the CSV content (UTF-8 bytes, optionally with a BOM, or text).
    Header metadata supplies the station name and coordinates when ``metadata``
    is omitted. ``Fecha UTC`` is parsed as timezone-aware UTC. Rows with an
    unparseable timestamp or a missing/non-numeric temperature are dropped.
    Output columns are ``station_id, name, lat, lon, time (UTC), air_temp_c``.
    """
    text = _decode(raw)
    if not text.strip():
        raise ValueError("SMN station CSV is empty")
    if _is_not_found(text):
        raise ValueError("SMN station report was not found")
    parsed_meta = parse_station_metadata(text)
    meta = dict(parsed_meta or {})
    if metadata:
        for key in ("station_id", "name", "lat", "lon"):
            if key in metadata and metadata[key] not in (None, ""):
                meta[key] = metadata[key]
    station_id = str(meta.get("station_id") or "").strip()
    name = str(meta.get("name") or station_id).strip()
    lat, lon = _to_float(meta.get("lat")), _to_float(meta.get("lon"))
    if not station_id:
        raise ValueError("SMN station CSV is missing station metadata (Estación)")
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(f"SMN station {station_id} has no valid Latitud/Longitud")
    lines = text.splitlines()
    header_index, time_index, temp_index = _find_header(lines)
    table = "\n".join(lines[header_index:])
    frame = pd.read_csv(
        io.StringIO(table),
        dtype=str,
        keep_default_na=False,
    )
    if frame.empty:
        return _empty_records()
    stamps = pd.to_datetime(
        frame.iloc[:, time_index].astype(str).str.strip(), utc=True, errors="coerce"
    )
    temps = frame.iloc[:, temp_index].map(parse_temperature)
    valid = stamps.notna() & temps.notna()
    count = int(valid.sum())
    if count == 0:
        return _empty_records()
    return pd.DataFrame(
        {
            "station_id": [station_id] * count,
            "name": [name] * count,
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
    """Filter tidy SMN rows by UTC date (inclusive) and lon/lat bounding box."""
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


def _cache_filename(url: str) -> str:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    tail = url.rstrip("/").rsplit("/", 1)[-1]
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", tail)[:80] or "payload"
    return f"{safe}_{digest}"


def _read_disk_cache(cache_dir: Path, url: str, ttl_s: float) -> bytes | None:
    path = cache_dir / _cache_filename(url)
    if not path.is_file():
        return None
    age = time.time() - path.stat().st_mtime
    if ttl_s >= 0 and age > ttl_s:
        return None
    return path.read_bytes()


def _write_disk_cache(cache_dir: Path, url: str, content: bytes) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / _cache_filename(url)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def _memory_get(url: str, ttl_s: float) -> bytes | None:
    hit = _MEMORY_CACHE.get(url)
    if hit is None:
        return None
    stored_at, content = hit
    if ttl_s >= 0 and (time.time() - stored_at) > ttl_s:
        return None
    return content


def _memory_put(url: str, content: bytes) -> None:
    _MEMORY_CACHE[url] = (time.time(), content)


def clear_cache() -> None:
    """Drop the in-process SMN response cache (used by tests)."""
    _MEMORY_CACHE.clear()


def utc_today() -> dt.date:
    """Return today's date in UTC."""
    return dt.datetime.now(dt.UTC).date()


def rolling_window_start(today: dt.date | None = None) -> dt.date:
    """First UTC date still expected to fall inside the ~90-day SIVEA window."""
    current = today or utc_today()
    return current - dt.timedelta(days=ROLLING_WINDOW_DAYS)


def period_outside_rolling_window(end: dt.date, today: dt.date | None = None) -> bool:
    """True when the whole requested period ends before the ~90-day window."""
    return end < rolling_window_start(today)


def _full_url(url: str, params: dict[str, str] | None = None) -> str:
    return url if not params else f"{url}?{urlencode(params)}"


def _drop_cache(url: str, cache_dir: Path | None = None) -> None:
    _MEMORY_CACHE.pop(url, None)
    if cache_dir is None:
        return
    path = cache_dir / _cache_filename(url)
    path.unlink(missing_ok=True)


def _store_cache(
    url: str,
    content: bytes,
    *,
    cache_dir: Path | None = None,
    use_cache: bool = True,
) -> None:
    if not use_cache:
        return
    _memory_put(url, content)
    if cache_dir is not None:
        _write_disk_cache(cache_dir, url, content)


def _http_get(
    url: str,
    *,
    params: dict[str, str] | None = None,
    cache_dir: Path | None = None,
    ttl_s: float = REPORT_TTL_S,
    use_cache: bool = True,
) -> tuple[int, bytes, bool]:
    """Fetch ``url``. Cache is read here and written only after a successful parse.

    Returns ``(status, content, from_cache)``.
    """
    import requests

    full_url = _full_url(url, params)
    if use_cache:
        cached = _memory_get(full_url, ttl_s)
        if cached is not None:
            return 200, cached, True
        if cache_dir is not None:
            disk = _read_disk_cache(cache_dir, full_url, ttl_s)
            if disk is not None:
                return 200, disk, True
    response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    return response.status_code, response.content or b"", False


def _load_local_reports(path: Path) -> list[tuple[str, bytes]]:
    if path.is_dir():
        files = sorted(
            p for p in path.iterdir() if p.is_file() and p.suffix.lower() in {".csv", ".txt"}
        )
        return [(str(file), file.read_bytes()) for file in files]
    if not path.is_file():
        raise FileNotFoundError(f"SMN local path does not exist: {path}")
    return [(str(path), path.read_bytes())]


def _parse_report_or_skip(
    raw: bytes | bytearray | str,
    *,
    label: str,
    metadata: dict[str, object] | None = None,
) -> pd.DataFrame | None:
    try:
        return parse_station_csv(raw, metadata=metadata)
    except (ValueError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        log.warning("SMN station report %s could not be parsed (%s); skipping", label, exc)
        return None


@register("smn_mx")
class SMNMXConnector(StationConnector):
    """SMN/CONAGUA (Mexico): SIVEA 90-day automatic-station reports.

    No registration or credentials are required. YAML ``options`` may set
    ``path`` (local CSV or directory), ``station_ids`` / ``codes``, and
    ``cache_dir``.
    """

    description = "Servicio Meteorológico Nacional / CONAGUA (Mexico)"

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

    def _load_catalog(
        self,
        *,
        cache_dir: Path | None,
        use_cache: bool,
    ) -> pd.DataFrame:
        raw, from_cache = self._read_catalog_bytes(cache_dir=cache_dir, use_cache=use_cache)
        try:
            catalog = parse_catalog(raw)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as exc:
            if from_cache:
                log.warning(
                    "SMN catalogue cache was invalid (%s); dropping it and retrying",
                    exc,
                )
                _drop_cache(CATALOG_URL, cache_dir)
                raw, from_cache = self._read_catalog_bytes(
                    cache_dir=cache_dir, use_cache=False
                )
                try:
                    catalog = parse_catalog(raw)
                except (
                    json.JSONDecodeError,
                    UnicodeDecodeError,
                    TypeError,
                    ValueError,
                ) as retry_exc:
                    raise ValueError(
                        f"SMN catalogue response is not valid JSON: {retry_exc}"
                    ) from retry_exc
            else:
                raise ValueError(f"SMN catalogue response is not valid JSON: {exc}") from exc
        if not from_cache:
            _store_cache(CATALOG_URL, raw, cache_dir=cache_dir, use_cache=use_cache)
        elif use_cache:
            _memory_put(CATALOG_URL, raw)
        return catalog

    def _read_catalog_bytes(
        self,
        *,
        cache_dir: Path | None,
        use_cache: bool,
    ) -> tuple[bytes, bool]:
        status, raw, from_cache = _http_get(
            CATALOG_URL,
            cache_dir=cache_dir,
            ttl_s=CATALOG_TTL_S,
            use_cache=use_cache,
        )
        if status != 200:
            raise RuntimeError(f"SMN catalogue request failed with HTTP {status}: {CATALOG_URL}")
        return raw, from_cache

    def _load_report(
        self,
        station: Any,
        *,
        cache_dir: Path | None,
        use_cache: bool,
    ) -> pd.DataFrame | None:
        report_name = str(station.report_name)
        params = report_params(report_name)
        label = report_url(report_name)
        full_url = _full_url(REPORT_URL, params)
        metadata = {
            "station_id": str(station.station_id),
            "name": str(station.name),
            "lat": float(station.lat),
            "lon": float(station.lon),
        }
        parsed, raw, from_cache, cacheable = self._read_report(
            params,
            label=label,
            metadata=metadata,
            cache_dir=cache_dir,
            use_cache=use_cache,
        )
        if from_cache and not cacheable:
            log.warning("SMN station report cache %s was invalid; dropping it and retrying", label)
            _drop_cache(full_url, cache_dir)
            parsed, raw, from_cache, cacheable = self._read_report(
                params,
                label=label,
                metadata=metadata,
                cache_dir=cache_dir,
                use_cache=False,
            )
        if cacheable and raw is not None and not from_cache:
            _store_cache(full_url, raw, cache_dir=cache_dir, use_cache=use_cache)
        elif cacheable and raw is not None and use_cache:
            _memory_put(full_url, raw)
        return parsed

    def _read_report(
        self,
        params: dict[str, str],
        *,
        label: str,
        metadata: dict[str, object],
        cache_dir: Path | None,
        use_cache: bool,
    ) -> tuple[pd.DataFrame | None, bytes | None, bool, bool]:
        try:
            status, raw, from_cache = _http_get(
                REPORT_URL,
                params=params,
                cache_dir=cache_dir,
                ttl_s=REPORT_TTL_S,
                use_cache=use_cache,
            )
        except Exception as exc:  # noqa: BLE001 - one station must not abort the rest
            log.warning("SMN station report %s failed (%s); skipping", label, exc)
            return None, None, False, False
        if status == 404 or status >= 400:
            log.warning(
                "SMN station report %s is not available (HTTP %s); skipping",
                label,
                status,
            )
            return None, raw, from_cache, False
        if status != 200:
            log.warning(
                "SMN station report %s returned HTTP %s; skipping",
                label,
                status,
            )
            return None, raw, from_cache, False
        try:
            text = _decode(raw) if raw else ""
        except UnicodeDecodeError as exc:
            log.warning("SMN station report %s could not be parsed (%s); skipping", label, exc)
            return None, raw, from_cache, False
        if not text.strip():
            log.warning("SMN station report %s was empty; skipping", label)
            return None, raw, from_cache, False
        if _is_not_found(text):
            log.warning("SMN station report %s was not found; skipping", label)
            return None, raw, from_cache, False
        parsed = _parse_report_or_skip(raw, label=label, metadata=metadata)
        if parsed is None:
            return None, raw, from_cache, False
        return parsed, raw, from_cache, True

    def fetch(
        self,
        bbox: tuple[float, float, float, float],
        start: dt.date,
        end: dt.date,
    ) -> gpd.GeoDataFrame:
        if start > end:
            raise ValueError("SMN Mexico fetch requires start <= end")
        codes = _as_codes(self.options.get("station_ids") or self.options.get("codes"))
        cache_dir_opt = self.options.get("cache_dir")
        cache_dir = Path(os.fspath(cache_dir_opt)) if cache_dir_opt else None
        use_cache = bool(self.options.get("cache", True))
        path = self.options.get("path")
        frames: list[pd.DataFrame] = []
        if path:
            for label, raw in _load_local_reports(Path(os.fspath(path))):
                parsed = _parse_report_or_skip(raw, label=label)
                if parsed is not None and not parsed.empty:
                    frames.append(parsed)
        else:
            if period_outside_rolling_window(end):
                log.warning(
                    "SMN Mexico period %s to %s is older than the ~%s-day SIVEA "
                    "rolling window (from %s); skipping station report downloads",
                    start.isoformat(),
                    end.isoformat(),
                    ROLLING_WINDOW_DAYS,
                    rolling_window_start().isoformat(),
                )
                return _empty()
            catalog = self._load_catalog(cache_dir=cache_dir, use_cache=use_cache)
            selected = filter_catalog_bbox(catalog, bbox=bbox, station_ids=codes)
            fetched_reports: set[str] = set()
            for station in selected.itertuples(index=False):
                report_name = str(station.report_name)
                if report_name in fetched_reports:
                    continue
                fetched_reports.add(report_name)
                parsed = self._load_report(
                    station,
                    cache_dir=cache_dir,
                    use_cache=use_cache,
                )
                if parsed is not None and not parsed.empty:
                    frames.append(parsed)
        frames = [frame for frame in frames if not frame.empty]
        if not frames:
            return _empty()
        tidy = pd.concat(frames, ignore_index=True)
        tidy = filter_observations(tidy, bbox=bbox, start=start, end=end)
        return self._finalise(tidy, bbox, start, end)
