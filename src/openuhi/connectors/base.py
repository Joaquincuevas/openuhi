"""Arquitectura de conectores para estaciones meteorológicas locales.

Un conector convierte cualquier fuente (API, CSV, scraper) en un GeoDataFrame estándar:

    station_id | name | time (UTC) | air_temp_c | geometry (Point, EPSG:4326)

Para agregar una red nueva basta con subclasificar ``StationConnector`` y registrarla con
``@register("nombre")`` o con un entry point ``openuhi.connectors`` en otro paquete.
"""

from __future__ import annotations

import datetime as dt
import logging
from abc import ABC, abstractmethod
from importlib.metadata import entry_points
from typing import Any, ClassVar

import geopandas as gpd
import pandas as pd

COLUMNS = ["station_id", "name", "time", "air_temp_c", "geometry"]
ENTRY_POINT_GROUP = "openuhi.connectors"

_REGISTRY: dict[str, type[StationConnector]] = {}


class StationConnector(ABC):
    """Clase base. Las opciones vienen de ``stations[].options`` en el YAML de la ciudad."""

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""

    def __init__(self, **options: Any) -> None:
        self.options = options

    @abstractmethod
    def fetch(
        self, bbox: tuple[float, float, float, float], start: dt.date, end: dt.date
    ) -> gpd.GeoDataFrame:
        """Devuelve observaciones dentro de ``bbox`` entre ``start`` y ``end`` (inclusive)."""

    @staticmethod
    def to_standard(df: pd.DataFrame, lon: str = "lon", lat: str = "lat") -> gpd.GeoDataFrame:
        gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lon], df[lat]), crs="EPSG:4326")
        gdf["time"] = pd.to_datetime(gdf["time"], utc=True)
        gdf["air_temp_c"] = pd.to_numeric(gdf["air_temp_c"], errors="coerce")
        if "name" not in gdf:
            gdf["name"] = gdf["station_id"]
        else:
            names = gdf["name"].astype(object)
            gdf["name"] = names.where(names.notna() & names.astype(str).str.strip().ne(""), gdf["station_id"])
        return gdf[COLUMNS]


def register(name: str):
    """Decorador para registrar un conector en tiempo de ejecución."""

    def deco(cls: type[StationConnector]) -> type[StationConnector]:
        cls.name = name
        _REGISTRY[name] = cls
        return cls

    return deco


def available() -> dict[str, type[StationConnector]]:
    """Conectores registrados por decorador + entry points instalados."""
    found = dict(_REGISTRY)
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        if ep.name not in found:
            try:
                found[ep.name] = ep.load()
            except Exception as e:  # noqa: BLE001 - un plugin roto no debe tumbar el resto
                logging.getLogger("openuhi").warning("Plugin '%s' no cargó: %s", ep.name, e)
    return found


def get(name: str, **options: Any) -> StationConnector:
    conns = available()
    if name not in conns:
        raise KeyError(f"Conector '{name}' no existe. Disponibles: {', '.join(sorted(conns))}")
    return conns[name](**options)


def clip_bbox(gdf: gpd.GeoDataFrame, bbox: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    x0, y0, x1, y1 = bbox
    return gdf.cx[x0:x1, y0:y1]
