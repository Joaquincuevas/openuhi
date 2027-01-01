"""Dirección Meteorológica de Chile (DMC) — Estaciones Meteorológicas Automáticas (EMA).

Docs: https://climatologia.meteochile.gob.cl/application/documentacion/getDocumento/2
Registro gratuito para obtener token. Variables de entorno: ``OPENUHI_DMC_USER``, ``OPENUHI_DMC_TOKEN``.
"""

from __future__ import annotations

import datetime as dt
import os

import geopandas as gpd
import pandas as pd

from openuhi.connectors.base import COLUMNS, TEMPERATURE_RE, StationConnector, clip_bbox, register

BASE = "https://climatologia.meteochile.gob.cl/application/servicios/getDatosRecientesEma"


def _months(start: dt.date, end: dt.date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def parse_temp(v) -> float:
    if v is None:
        return float("nan")
    m = TEMPERATURE_RE.search(str(v))
    return float(m.group().replace(",", ".")) if m else float("nan")


def parse_payload(payload: dict) -> pd.DataFrame:
    de = payload.get("datosEstaciones", payload)
    est = de["estacion"]
    rows = [
        {
            "station_id": str(est["codigoNacional"]),
            "name": est.get("nombreEstacion", ""),
            "lat": float(est["latitud"]),
            "lon": float(est["longitud"]),
            "time": d.get("momento"),
            "air_temp_c": parse_temp(d.get("temperatura")),
        }
        for d in de.get("datos", []) or []
    ]
    return pd.DataFrame(rows, columns=["station_id", "name", "lat", "lon", "time", "air_temp_c"])


@register("dmc")
class DMCConnector(StationConnector):
    """YAML::

        stations:
          - connector: dmc
            options: {codes: ["330020"]}
    """

    description = "Dirección Meteorológica de Chile (EMA)"

    def fetch(self, bbox, start: dt.date, end: dt.date) -> gpd.GeoDataFrame:
        import requests

        user = self.options.get("user") or os.environ.get("OPENUHI_DMC_USER")
        token = self.options.get("token") or os.environ.get("OPENUHI_DMC_TOKEN")
        if not (user and token):
            raise RuntimeError("DMC requiere OPENUHI_DMC_USER y OPENUHI_DMC_TOKEN")
        frames = []
        for code in self.options.get("codes", []):
            for y, m in _months(start, end):
                r = requests.get(
                    f"{BASE}/{code}/{y}/{m:02d}",
                    params={"usuario": user, "token": token},
                    timeout=60,
                )
                r.raise_for_status()
                frames.append(parse_payload(r.json()))
        if not frames:
            return gpd.GeoDataFrame(columns=COLUMNS, geometry="geometry", crs="EPSG:4326")
        gdf = self.to_standard(pd.concat(frames, ignore_index=True))
        t = gdf["time"].dt.date
        return clip_bbox(gdf[(t >= start) & (t <= end)], bbox).reset_index(drop=True)
