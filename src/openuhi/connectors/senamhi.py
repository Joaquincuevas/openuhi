"""Hourly air temperatures from Peru's SENAMHI automatic stations (GBON/RBON).

The national open data portal publishes a CSV under the Open Data Commons
Attribution License. No registration is required. Set ``path`` to read a saved
copy. The dictionary defines HORA as hhmmss but gives no time zone, so callers
must specify ``source_tz``.
"""

from __future__ import annotations

import datetime as dt
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import geopandas as gpd
import pandas as pd
import requests

from openuhi.connectors.base import StationConnector, register

DATA_URL = (
    "https://catalogo.datosabiertos.gob.pe/dataset/f6762524-c183-4651-a022-6cea3415d5fe/"
    "resource/3e3d2bc3-b2ef-4fb6-88da-8173f1d123c1/download/"
    "variables-meteorologicas-de-las-estaciones-automaticas-de-intercambio-internacional-"
    "servicio-nac.csv"
)


def parse_senamhi_csv(data: bytes, *, source_tz: dt.tzinfo) -> pd.DataFrame:
    """Read the hourly TEMP field in °C and convert the observation time to UTC."""
    columns = ["ESTACION", "RED", "FECHA", "HORA", "LONGITUD", "LATITUD", "TEMP"]
    df = pd.read_csv(BytesIO(data), usecols=columns, dtype=str, keep_default_na=False)
    name = df["ESTACION"].str.strip()
    network = df["RED"].str.strip()
    # ID identifies one observation. The same station has a new ID each hour.
    df["station_id"] = network + ":" + name
    df["name"] = name
    df["lat"] = pd.to_numeric(df["LATITUD"], errors="coerce")
    df["lon"] = pd.to_numeric(df["LONGITUD"], errors="coerce")
    df["air_temp_c"] = pd.to_numeric(df["TEMP"], errors="coerce")

    # The export mixes five- and six-digit times, e.g. 10000 and 010000.
    day = df["FECHA"].str.strip()
    clock = df["HORA"].str.strip()
    stamp = day + clock.str.zfill(6)
    valid = day.str.fullmatch(r"\d{8}") & clock.str.fullmatch(r"\d{5,6}")
    times = pd.to_datetime(stamp.where(valid), format="%Y%m%d%H%M%S", errors="coerce")
    df["time"] = times.dt.tz_localize(source_tz).dt.tz_convert("UTC")
    keep = (
        name.ne("")
        & network.ne("")
        & df["time"].notna()
        & df["lat"].between(-90, 90)
        & df["lon"].between(-180, 180)
        & df["air_temp_c"].abs().lt(999)
    )
    return df.loc[keep, ["station_id", "name", "lat", "lon", "time", "air_temp_c"]]


@register("senamhi")
class SENAMHIConnector(StationConnector):
    """Load SENAMHI's international exchange stations from the portal or a local file."""

    description = "SENAMHI (Peru), hourly air temperatures from GBON and RBON stations"

    def fetch(self, bbox, start: dt.date, end: dt.date) -> gpd.GeoDataFrame:
        zone = self.options.get("source_tz")
        if not isinstance(zone, str) or not zone:
            raise ValueError("Set source_tz to the time zone of the SENAMHI observations")
        try:
            source_tz = ZoneInfo(zone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown SENAMHI source_tz: {zone}") from exc

        path = self.options.get("path")
        if path:
            data = Path(path).read_bytes()
        else:
            response = requests.get(DATA_URL, timeout=60)
            response.raise_for_status()
            data = response.content

        df = parse_senamhi_csv(data, source_tz=source_tz)
        west, south, east, north = bbox
        keep = (
            df["lon"].between(west, east)
            & df["lat"].between(south, north)
            & df["time"].dt.date.between(start, end)
        )
        return self.to_standard(df.loc[keep].reset_index(drop=True))
