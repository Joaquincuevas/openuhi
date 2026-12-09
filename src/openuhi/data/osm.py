"""Datos urbanos desde OpenStreetMap vía osmnx (Overpass API)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import geopandas as gpd

if TYPE_CHECKING:
    from openuhi.config import CityConfig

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

    try:
        gdf = ox.features.features_from_bbox(bbox=bbox, tags=tags)
    except ox._errors.InsufficientResponseError:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    gdf = gdf[gdf.geom_type.isin(geom_types)]
    return gdf[["geometry"]].reset_index(drop=True)


def load_urban_layers(city: CityConfig) -> UrbanLayers:
    poly = {"Polygon", "MultiPolygon"}
    lines = {"LineString", "MultiLineString"}
    return UrbanLayers(
        buildings=_features(city.bbox, BUILDING_TAGS, poly),
        green=_features(city.bbox, GREEN_TAGS, poly),
        roads=_features(city.bbox, ROAD_TAGS, lines),
    ).to_crs(city.crs)
