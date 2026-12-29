"""Orquesta el flujo completo para una ciudad."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import geopandas as gpd
import xarray as xr

from openuhi import connectors
from openuhi.analysis import uhi as A
from openuhi.config import CityConfig

log = logging.getLogger("openuhi")


@dataclass
class CityResult:
    city: CityConfig
    lst: xr.DataArray
    ndvi: xr.DataArray | None
    uhi: xr.DataArray
    cells: gpd.GeoDataFrame
    stations: gpd.GeoDataFrame | None = None
    stats: dict = field(default_factory=dict)

    def save(self, out_dir: str | Path, html: bool = True, png: bool = True, csv: bool = False) -> Path:
        import rioxarray  # noqa: F401

        from openuhi.viz import maps

        out = Path(out_dir) / self.city.slug
        out.mkdir(parents=True, exist_ok=True)
        self.cells.to_crs("EPSG:4326").to_file(out / "cells.geojson", driver="GeoJSON")
        self.uhi.rio.write_crs(self.city.crs).rio.to_raster(out / "uhi.tif")
        (out / "summary.json").write_text(json.dumps(self.stats, indent=2, ensure_ascii=False), encoding="utf-8")
        if csv:
            centroids = self.cells.to_crs(self.city.crs).copy()
            centroids["geometry"] = centroids["geometry"].centroid
            centroids = centroids.to_crs("EPSG:4326")
            cols = ["lon", "lat", "lst", "uhi", "gi_star"]
            centroids["lon"] = centroids.geometry.x
            centroids["lat"] = centroids.geometry.y
            if "pop" in centroids.columns:
                cols.append("pop")
            if "estimated_frac" in centroids.columns:
                cols.append("estimated_frac")
            available_cols = [c for c in cols if c in centroids.columns]
            csv_df = centroids[available_cols].sort_values(by="gi_star", ascending=False)
            csv_df.to_csv(out / "hotspots.csv", index=False, encoding="utf-8")
        if html:
            maps.interactive_map(self.city, self.uhi, self.cells, self.stations).save(out / "map.html")
        if png:
            maps.static_map(self.city, self.uhi, self.cells, out / "map.png")
        return out


def station_data(city: CityConfig) -> gpd.GeoDataFrame | None:
    frames = []
    for src in city.stations:
        try:
            frames.append(connectors.get(src.connector, **src.options).fetch(city.bbox, city.period.start, city.period.end))
        except Exception as e:  # noqa: BLE001 - las estaciones son opcionales
            log.warning("Conector %s omitido: %s", src.connector, e)
    frames = [f for f in frames if not f.empty]
    if not frames:
        return None
    import pandas as pd

    obs = pd.concat(frames, ignore_index=True)
    # Promedio del período por estación (comparación con LST)
    agg = obs.groupby(["station_id", "name"], as_index=False).agg(air_temp_c=("air_temp_c", "mean"), geometry=("geometry", "first"))
    return gpd.GeoDataFrame(agg, geometry="geometry", crs="EPSG:4326")


def run(
    city: CityConfig,
    with_osm: bool = True,
    with_stations: bool = True,
    with_population: bool | Literal["auto"] = "auto",
) -> CityResult:
    from openuhi.data import satellite as S

    log.info("[%s] LST Landsat…", city.slug)
    lst = S.load_lst(city)
    log.info("[%s] NDVI Sentinel-2…", city.slug)
    ndvi = S.align(lst, S.load_ndvi(city))
    try:
        lst, estimated = S.fill_lst_gaps(city, lst, ndvi)
    except Exception as e:  # noqa: BLE001 - sin las bandas intermedias el mapa sale con el hueco
        log.warning("[%s] No se pudo estimar la LST que falta (%s)", city.slug, e)
        estimated = None
    log.info("[%s] ESA WorldCover…", city.slug)
    try:
        landcover = S.align(lst, S.load_landcover(city, like=lst))
    except Exception as e:  # noqa: BLE001 - sin cobertura se analiza toda la escena
        log.warning("[%s] WorldCover no disponible (%s); sin máscara urbana", city.slug, e)
        landcover = None
    return analyze(
        city,
        lst,
        ndvi,
        landcover,
        with_osm=with_osm,
        with_stations=with_stations,
        estimated=estimated,
        with_population=with_population,
    )


def analyze(
    city: CityConfig,
    lst: xr.DataArray,
    ndvi: xr.DataArray | None,
    landcover: xr.DataArray | None = None,
    with_osm: bool = False,
    with_stations: bool = False,
    estimated: xr.DataArray | None = None,
    with_population: bool | Literal["auto"] = False,
) -> CityResult:
    """Análisis puro a partir de rásters ya cargados (útil para tests y datos propios)."""
    gap_rmse = lst.attrs.get("gap_rmse_c")
    lst = A.mask_water(lst, ndvi, landcover)
    uhi = A.uhi_intensity(lst, ndvi, city.analysis.reference)
    cells = A.grid_cells(lst, ndvi, uhi, city.analysis, city.crs, landcover, estimated)
    if with_osm:
        from openuhi.data.osm import load_urban_layers

        log.info("[%s] OpenStreetMap…", city.slug)
        # La grilla en UTM sobresale un poco del bbox: sin esto, las celdas del borde parecen vacías.
        extent = tuple(float(v) for v in cells.to_crs("EPSG:4326").total_bounds)
        cells = A.add_urban_metrics(cells, load_urban_layers(city, extent))
    if with_population:
        from openuhi.data.population import AUTO_DOWNLOAD_MAX_BYTES, load_population

        log.info("[%s] Población WorldPop…", city.slug)
        try:
            extent = tuple(float(v) for v in cells.to_crs("EPSG:4326").total_bounds)
            max_bytes = AUTO_DOWNLOAD_MAX_BYTES if with_population == "auto" else None
            pop = load_population(city, extent, max_bytes=max_bytes)
            if pop is not None:
                cells = A.add_population(cells, pop)
        except Exception as e:  # noqa: BLE001 - la población es opcional
            log.warning("[%s] Población no disponible (%s); se omite", city.slug, e)
    stations = station_data(city) if with_stations and city.stations else None
    stats = {"city": city.name, "period": city.period.stac, **A.summary(uhi, cells, city.analysis)}
    stats["n_landsat_scenes"] = lst.attrs.get("n_scenes")
    if estimated is not None:
        stats["estimated_frac"] = round(float(estimated.where(lst.notnull()).mean()), 3)
        stats["estimated_rmse_c"] = gap_rmse
    return CityResult(city, lst, ndvi, uhi, cells, stations, stats)
