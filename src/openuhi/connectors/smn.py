"""Servicio Meteorológico Nacional (SMN, Argentina) — hourly SYNOP stations.

Source: SMN open data through its WMO WIS2 node, https://w2b.smn.gov.ar/oapi
(verified 2026-12-28 UTC; no registration or credentials).

Access & endpoints:

* Hourly synoptic observations, fixed-land stations (SYNOP)::

    GET https://w2b.smn.gov.ar/oapi/collections/urn:wmo:md:ar-smn:slt0ci/items

* Hourly automatic synoptic observations from fixed-land stations (SYNOP)::

    GET https://w2b.smn.gov.ar/oapi/collections/urn:wmo:md:ar-smn:autosmn/items

* Station catalogue::

    GET https://w2b.smn.gov.ar/oapi/collections/stations/items

Format: OGC API Features (WIS2 in a box) returning GeoJSON JSON. Observations
are stored in long format: one Feature per phenomenon, with
``properties.name`` (``air_temperature`` for air temperature),
``properties.value``, ``properties.units`` (Celsius),
``properties.phenomenonTime`` / ``reportTime`` (RFC 3339 UTC) and
``properties.wigos_station_identifier``; coordinates come in
``geometry.coordinates`` as ``[lon, lat, elevation]``. The connector requests
``name=air_temperature`` and keeps only that phenomenon. ``datetime`` (inclusive
RFC 3339 interval), ``bbox`` (lon_min, lat_min, lon_max, lat_max) and ``name``
work server-side; pages are followed through ``links[rel=next]``.

Coverage observed on 2026-12-28: the oldest ``air_temperature`` feature was
2026-07-09T19:00Z for ``slt0ci`` and 2026-09-10T14:00Z for ``autosmn`` (latest
noted: 2026-12-28), so the archive is recent-only and does not cover older study
periods such as summer 2025.

Licence: both collections declare ``wmo:dataPolicy: core`` under the WMO
Unified Data Policy (core data are exchanged free and unrestricted, with no
conditions on use). SMN content is generally published under CC BY 2.5
Argentina (SMN repository policy and the SMN dataset on the Registry of Open
Data on AWS), attribution required. SMN's manual download page
https://www.smn.gob.ar/descarga-de-datos offers current, previous-day and
historical compressed files after accepting its "Términos y Condiciones"; it
was blocked by Cloudflare (HTTP 403) from our network, so its file layout was
not verified and this connector does not read those files.

YAML configuration example::

    stations:
      - connector: smn
        options:
          collections: ["urn:wmo:md:ar-smn:slt0ci", "urn:wmo:md:ar-smn:autosmn"]
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

import geopandas as gpd
import pandas as pd

from openuhi.connectors.base import COLUMNS, StationConnector, clip_bbox, register

BASE = "https://w2b.smn.gov.ar/oapi"
COLLECTIONS = ("urn:wmo:md:ar-smn:slt0ci", "urn:wmo:md:ar-smn:autosmn")
STATIONS_URL = f"{BASE}/collections/stations/items"
PAGE_SIZE = 1000
TEMPERATURE = "air_temperature"
_OUTPUT_COLUMNS = ["station_id", "name", "lat", "lon", "time", "air_temp_c"]


def _empty() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(columns=COLUMNS, geometry="geometry", crs="EPSG:4326")


def _to_float(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return float("nan")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return number if math.isfinite(number) else float("nan")


def _to_celsius(value: float, units: Any) -> float:
    unit = str(units or "").strip().casefold()
    if unit in {"celsius", "°c", "degc", "c"}:
        return value
    if unit in {"kelvin", "k"}:
        return value - 273.15
    return float("nan")


def _as_features(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        features = payload.get("features") or []
    elif isinstance(payload, list):
        features = payload
    else:
        return []
    return [f for f in features if isinstance(f, dict)]


def parse_stations(payload: Any) -> dict[str, str]:
    """Map WIGOS station identifiers to station names from the stations collection."""
    names: dict[str, str] = {}
    for feature in _as_features(payload):
        props = feature.get("properties") or {}
        if not isinstance(props, dict):
            continue
        station_id = str(
            props.get("wigos_station_identifier") or feature.get("id") or ""
        ).strip()
        name = str(props.get("name") or "").strip()
        if station_id and name:
            names[station_id] = name
    return names


def parse_observations(payload: Any, stations: Any = None) -> pd.DataFrame:
    """Convert WIS2 SMN observations into the standard long table.

    ``payload`` is a GeoJSON FeatureCollection (or a list of Features) from the
    ``slt0ci`` or ``autosmn`` collection. Only ``air_temperature`` features with a
    supported unit (Celsius, or Kelvin converted to Celsius), a valid timestamp,
    coordinates and a finite value are kept; other phenomena and invalid rows are
    dropped. ``stations`` is optional: a WIGOS id -> name mapping, or the stations
    FeatureCollection. Stations missing from the catalogue fall back to their
    WIGOS identifier as ``name``. Output columns are
    ``station_id, name, lat, lon, time, air_temp_c`` with ``time`` in UTC.
    """
    if isinstance(stations, dict) and "features" not in stations:
        names = {str(key): str(value) for key, value in stations.items()}
    else:
        names = parse_stations(stations)

    rows: list[dict[str, Any]] = []
    for feature in _as_features(payload):
        props = feature.get("properties") or {}
        if not isinstance(props, dict):
            continue
        if str(props.get("name") or "").strip() != TEMPERATURE:
            continue
        station_id = str(props.get("wigos_station_identifier") or "").strip()
        if not station_id:
            continue
        raw_time = props.get("phenomenonTime") or props.get("reportTime")
        stamp = pd.to_datetime(raw_time, utc=True, errors="coerce") if raw_time else pd.NaT
        if pd.isna(stamp):
            continue
        temperature = _to_celsius(_to_float(props.get("value")), props.get("units"))
        if math.isnan(temperature):
            continue
        geometry = feature.get("geometry")
        coords = geometry.get("coordinates") if isinstance(geometry, dict) else None
        if not isinstance(coords, (list, tuple)) or len(coords) < 2:
            continue
        lon = _to_float(coords[0])
        lat = _to_float(coords[1])
        if math.isnan(lon) or math.isnan(lat):
            continue
        rows.append(
            {
                "station_id": station_id,
                "name": names.get(station_id, station_id),
                "lat": lat,
                "lon": lon,
                "time": stamp,
                "air_temp_c": temperature,
            }
        )
    if not rows:
        return pd.DataFrame(columns=_OUTPUT_COLUMNS)
    df = pd.DataFrame(rows, columns=_OUTPUT_COLUMNS)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df


def _secure(url: str) -> str:
    if url.startswith("http://"):
        return "https://" + url[len("http://"):]
    return url


def _features_from_pages(
    url: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    import requests

    features: list[dict[str, Any]] = []
    query = params
    seen: set[str] = set()
    while url and url not in seen:
        seen.add(url)
        response = requests.get(url, params=query, timeout=60)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            break
        features.extend(_as_features(payload))
        next_url = None
        for link in payload.get("links") or []:
            if isinstance(link, dict) and link.get("rel") == "next" and link.get("href"):
                next_url = _secure(str(link["href"]))
                break
        url = next_url or ""
        query = None
    return features


def _fetch_station_names() -> dict[str, str]:
    features = _features_from_pages(STATIONS_URL, {"f": "json", "limit": PAGE_SIZE})
    return parse_stations({"features": features})


@register("smn")
class SMNConnector(StationConnector):
    """Servicio Meteorológico Nacional (Argentina): hourly SYNOP stations.

    No registration or credentials are required. YAML ``options`` may restrict the
    collections queried (default: ``slt0ci`` and ``autosmn``).
    """

    description = "Servicio Meteorológico Nacional (Argentina)"

    def fetch(
        self,
        bbox: tuple[float, float, float, float],
        start: dt.date,
        end: dt.date,
    ) -> gpd.GeoDataFrame:
        collections = self.options.get("collections") or COLLECTIONS
        if isinstance(collections, str):
            collections = [collections]
        bbox_param = ",".join(f"{float(value):g}" for value in bbox)
        end_exclusive = end + dt.timedelta(days=1)
        datetime_param = (
            f"{start.isoformat()}T00:00:00Z/{end_exclusive.isoformat()}T00:00:00Z"
        )
        params = {
            "f": "json",
            "name": TEMPERATURE,
            "datetime": datetime_param,
            "bbox": bbox_param,
            "limit": PAGE_SIZE,
        }
        features: list[dict[str, Any]] = []
        for collection in collections:
            features.extend(
                _features_from_pages(
                    f"{BASE}/collections/{collection}/items", dict(params)
                )
            )
        if not features:
            return _empty()

        station_names = _fetch_station_names()
        df = parse_observations({"features": features}, station_names)
        if df.empty:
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
