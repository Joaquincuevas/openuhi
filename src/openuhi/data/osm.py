"""Datos urbanos desde OpenStreetMap vía osmnx (Overpass API)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import geopandas as gpd
import requests

if TYPE_CHECKING:
    from openuhi.config import CityConfig

log = logging.getLogger("openuhi")

# Servidor de respaldo si el principal no responde: gratuito, global y sin límite de consultas.
# https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances
FALLBACK_OVERPASS_URL = "https://overpass.private.coffee/api"

GREEN_TAGS = {
    "leisure": ["park", "garden", "nature_reserve", "pitch", "golf_course"],
    "landuse": ["grass", "forest", "meadow", "recreation_ground", "village_green", "orchard"],
    "natural": ["wood", "scrub", "grassland"],
}
BUILDING_TAGS = {"building": True}
ROAD_TAGS = {
    "highway": [
        "motorway", "trunk", "primary", "secondary", "tertiary",
        "residential", "unclassified", "living_street", "service",
    ]
}


@dataclass
class UrbanLayers:
    buildings: gpd.GeoDataFrame
    green: gpd.GeoDataFrame
    roads: gpd.GeoDataFrame

    def to_crs(self, crs: str) -> UrbanLayers:
        return UrbanLayers(*(g.to_crs(crs) for g in (self.buildings, self.green, self.roads)))


def _features(bbox: tuple[float, float, float, float], tags: dict, geom_types: set[str]):
    import osmnx as ox

    class ServerUnavailable(ox._errors.ResponseStatusCodeError):
        pass

    # Intercept overloaded servers before OSMnx sleeps and recursively retries.
    def check_server(response, **kwargs):
        if (
            response.request.method == "POST"
            and response.url.endswith("/interpreter")
            and response.status_code in {429, 500, 502, 503, 504}
        ):
            raise ServerUnavailable(f"HTTP {response.status_code} from {response.url}")

    options = ox.settings.requests_kwargs
    hooks = options.get("hooks") or {}
    existing = hooks.get("response") or []
    callbacks = [existing] if callable(existing) else list(existing)
    ox.settings.requests_kwargs = {
        **options,
        "hooks": {**hooks, "response": [*callbacks, check_server]},
    }
    try:
        try:
            gdf = ox.features.features_from_bbox(bbox=bbox, tags=tags)
        except (requests.ConnectionError, requests.Timeout, ServerUnavailable):
            if ox.settings.overpass_url == FALLBACK_OVERPASS_URL:
                raise
            log.warning("%s is unavailable; trying %s", ox.settings.overpass_url, FALLBACK_OVERPASS_URL)
            # Queda puesto para las capas siguientes, que tampoco llegarían al principal.
            ox.settings.overpass_url = FALLBACK_OVERPASS_URL
            # Sin turnos que esperar: osmnx lee "Currently running queries" en su estado y espera para siempre.
            ox.settings.overpass_rate_limit = False
            gdf = ox.features.features_from_bbox(bbox=bbox, tags=tags)
    except ox._errors.InsufficientResponseError:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    finally:
        ox.settings.requests_kwargs = options
    gdf = gdf[gdf.geom_type.isin(geom_types)]
    return gdf[["geometry"]].reset_index(drop=True)


def load_urban_layers(city: CityConfig, bbox: tuple[float, float, float, float] | None = None) -> UrbanLayers:
    """Edificios, áreas verdes y calles en ``bbox`` (lon/lat); por defecto, el de la ciudad."""
    bbox = bbox or city.bbox
    poly = {"Polygon", "MultiPolygon"}
    lines = {"LineString", "MultiLineString"}
    return UrbanLayers(
        buildings=_features(bbox, BUILDING_TAGS, poly),
        green=_features(bbox, GREEN_TAGS, poly),
        roads=_features(bbox, ROAD_TAGS, lines),
    ).to_crs(city.crs)
