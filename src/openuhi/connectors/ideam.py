"""IDEAM hourly air temperature at 2 m in Colombia.

The public Socrata endpoint https://www.datos.gov.co/resource/sbwg-7ju4.json
returns JSON arrays. Light use needs no account or token and can be throttled.
Use the nominally hourly series (0068) to avoid counting overlapping GPRS
observations (0071) at the same station. From 10 August 2026 we interpret
floating timestamps as Bogotá time. Earlier timestamps have no reliable
common time zone across stations and are excluded. Keep the reported times,
including occasional sub-hourly observations. Count exact repeats once
and omit conflicting observations for the same station and instant.

IDEAM publishes Temperatura Ambiente del Aire at https://www.datos.gov.co/d/sbwg-7ju4.
The data are CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/).
Credit IDEAM and share adaptations of the data under the same terms. Readings
are provisional, may be delayed or erroneous and cannot serve as legal evidence.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
from collections.abc import Iterable, Iterator
from zoneinfo import ZoneInfo

import geopandas as gpd
import pandas as pd
import requests

from openuhi.connectors.base import StationConnector, clip_bbox, register

log = logging.getLogger("openuhi")
URL = "https://www.datos.gov.co/resource/sbwg-7ju4.json"
PAGE_SIZE = 5000
_FIRST_LOCAL = dt.datetime(2026, 8, 10)
_OUTPUT_COLUMNS = ["station_id", "name", "lat", "lon", "time", "air_temp_c"]


def parse_observations(payload: Iterable[dict]) -> pd.DataFrame:
    """Convert IDEAM observations to air temperatures with UTC timestamps."""
    bogota = ZoneInfo("America/Bogota")
    first = _FIRST_LOCAL.replace(tzinfo=bogota)
    rows = []
    for obs in payload:
        if not isinstance(obs, dict):
            continue
        if obs.get("codigosensor") != "0068" or obs.get("unidadmedida") != "°C":
            continue
        code = str(obs.get("codigoestacion") or "").strip()
        try:
            lat, lon = float(obs["latitud"]), float(obs["longitud"])
            temp = float(obs["valorobservado"])
            stamp = dt.datetime.fromisoformat(obs["fechaobservacion"])
        except (KeyError, TypeError, ValueError):
            continue
        if not code or not math.isfinite(temp) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=bogota)
        if stamp < first:
            continue
        name = obs.get("nombreestacion") or code
        rows.append((code, name, lat, lon, stamp.astimezone(dt.UTC), temp))
    return pd.DataFrame(rows, columns=_OUTPUT_COLUMNS)


def _utc_day_boundary(day: dt.date) -> dt.datetime:
    """Express a UTC day boundary as a floating timestamp for IDEAM."""
    midnight = dt.datetime.combine(day, dt.time(), tzinfo=dt.UTC)
    return midnight.astimezone(ZoneInfo("America/Bogota")).replace(tzinfo=None)


def _observations(where: str) -> Iterator[dict]:
    offset = 0
    while True:
        params = {
            "$select": (
                "codigoestacion,nombreestacion,latitud,longitud,fechaobservacion,"
                "valorobservado,codigosensor,unidadmedida"
            ),
            "$where": where,
            # Use the Socrata row ID to break ties across page boundaries.
            "$order": "fechaobservacion,codigoestacion,:id",
            "$limit": PAGE_SIZE,
            "$offset": offset,
        }
        response = requests.get(URL, params=params, timeout=60)
        response.raise_for_status()
        page = response.json()
        if not isinstance(page, list):
            raise TypeError("Expected an array of IDEAM observations")
        yield from page
        if len(page) < PAGE_SIZE:
            return
        offset += PAGE_SIZE


@register("ideam")
class IDEAMConnector(StationConnector):
    """Hourly IDEAM observations within the requested box and inclusive UTC dates."""

    description = "Instituto de Hidrología, Meteorología y Estudios Ambientales (Colombia)"

    def fetch(
        self, bbox: tuple[float, float, float, float], start: dt.date, end: dt.date
    ) -> gpd.GeoDataFrame:
        start_local = _utc_day_boundary(start)
        stop_local = _utc_day_boundary(end + dt.timedelta(days=1))
        if start_local < _FIRST_LOCAL:
            log.warning(
                "IDEAM skips observations before %s 00:00 Bogotá time (05:00 UTC) "
                "because earlier timestamps may use local time or UTC.",
                _FIRST_LOCAL.date(),
            )
            if stop_local <= _FIRST_LOCAL:
                return self.to_standard(parse_observations(()))
            start_local = _FIRST_LOCAL

        west, south, east, north = map(float, bbox)
        where = (
            "codigosensor = '0068' "
            f"AND fechaobservacion >= '{start_local.isoformat()}' "
            f"AND fechaobservacion < '{stop_local.isoformat()}' "
            f"AND latitud BETWEEN {south} AND {north} "
            f"AND longitud BETWEEN {west} AND {east}"
        )
        gdf = self.to_standard(parse_observations(_observations(where)))
        dates = gdf.time.dt.date
        selected = clip_bbox(gdf[(dates >= start) & (dates <= end)], bbox)
        # Repeated records can span pages. Don't choose between conflicting readings.
        unique = selected.drop_duplicates()
        return unique.drop_duplicates(["station_id", "time"], keep=False, ignore_index=True)
