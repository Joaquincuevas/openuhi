"""Intensidad de isla de calor superficial (SUHI) y detección de micro-islas."""

from __future__ import annotations

import logging
import warnings
from typing import TYPE_CHECKING

import geopandas as gpd
import numpy as np
import xarray as xr
from shapely.geometry import box

if TYPE_CHECKING:
    import pandas as pd

    from openuhi.config import AnalysisConfig, CityConfig, ReferenceConfig
    from openuhi.data.osm import UrbanLayers

log = logging.getLogger("openuhi")

MIN_REFERENCE_PIXELS = 50
WC_BUILT, WC_WATER = 50, 80


def mask_water(lst: xr.DataArray, ndvi: xr.DataArray | None, landcover: xr.DataArray | None) -> xr.DataArray:
    """Excluye agua: WorldCover clase 80, o NDVI < 0 solo donde no hay cobertura.

    El NDVI no decide donde WorldCover sí tiene dato: techos y pavimento también dan valores algo negativos, y son
    de las superficies más calientes de la ciudad.
    """
    water = xr.zeros_like(lst, dtype=bool) if landcover is None else landcover == WC_WATER
    if ndvi is not None:
        unknown = True if landcover is None else ~(landcover > 0)  # 0 o NaN: WorldCover sin dato
        water = water | ((ndvi < 0) & unknown)  # NDVI sin dato (nubes S2) no borra la LST
    return lst.where(~water)


def reference_temperature(lst: xr.DataArray, ndvi: xr.DataArray | None, ref: ReferenceConfig) -> float:
    """Temperatura de referencia 'fría' contra la que se mide la isla de calor."""
    return _reference(lst, ndvi, ref)[0]


def _reference(lst: xr.DataArray, ndvi: xr.DataArray | None, ref: ReferenceConfig) -> tuple[float, str]:
    """Temperatura de referencia y el método que de verdad se usó (``green`` puede caer a ``percentile``)."""
    if ref.method == "green":
        if ndvi is None:
            raise ValueError("reference.method='green' requiere NDVI")
        cool = lst.where(ndvi >= ref.ndvi_min)
        n = int(cool.count())
        if n >= MIN_REFERENCE_PIXELS:
            return float(cool.median(skipna=True)), "green"
        # Ciudad árida sin suficiente vegetación densa: cae a percentil
        log.warning(
            "Only %d pixels with NDVI >= %s (%d needed): the reference is the %gth percentile of the scene instead",
            n, ref.ndvi_min, MIN_REFERENCE_PIXELS, ref.percentile,
        )
    return float(np.nanpercentile(lst.values, ref.percentile)), "percentile"


def uhi_intensity(lst: xr.DataArray, ndvi: xr.DataArray | None, ref: ReferenceConfig) -> xr.DataArray:
    """SUHI por píxel = LST - T_ref (°C)."""
    t_ref, method = _reference(lst, ndvi, ref)
    out = lst - t_ref
    out.name = "uhi"
    out.attrs.update(units="degC", reference_temperature=t_ref, reference_method=method)
    return out


def night_reference_temperature(
    lst_night: xr.DataArray,
    ndvi: xr.DataArray | None,
    ref: ReferenceConfig,
    city: CityConfig,
) -> tuple[float, str]:
    """Temperatura de referencia fría para la LST nocturna MODIS.

    Con ``green``, el NDVI y la LST nocturna se promedian en los píxeles nativos
    de la rejilla sinusoidal MODIS (~926.6 m) y se eligen celdas MODIS cuyo NDVI
    promedio es >= ``ndvi_min``. Así un píxel verde de 30 m dentro de una celda
    MODIS mayormente construida no entra como referencia. Con ``percentile`` se
    usa el percentil de la LST nocturna de la escena.
    """
    if ref.method == "green":
        if ndvi is None:
            raise ValueError("reference.method='green' requiere NDVI")
        from openuhi.data import satellite as S

        lst_cells = S.modis_pixel_average(lst_night, city)
        ndvi_cells = S.modis_pixel_average(ndvi, city)
        cool = lst_cells.where(ndvi_cells >= ref.ndvi_min)
        n = int(cool.count())
        if n >= MIN_REFERENCE_PIXELS:
            return float(cool.median(skipna=True)), "green"
        log.warning(
            "Only %d MODIS 1 km pixels with NDVI >= %s (%d needed): "
            "the reference is the %gth percentile of the scene instead",
            n, ref.ndvi_min, MIN_REFERENCE_PIXELS, ref.percentile,
        )
    return float(np.nanpercentile(lst_night.values, ref.percentile)), "percentile"


def uhi_intensity_night(
    lst_night: xr.DataArray,
    ndvi: xr.DataArray | None,
    ref: ReferenceConfig,
    city: CityConfig,
) -> xr.DataArray:
    """SUHI nocturno por píxel = LST nocturna - T_ref nocturna (°C)."""
    t_ref, method = night_reference_temperature(lst_night, ndvi, ref, city)
    out = lst_night - t_ref
    out.name = "uhi_night"
    out.attrs = {
        **lst_night.attrs,
        "units": "degC",
        "reference_temperature": t_ref,
        "reference_method": method,
    }
    return out


def night_summary(uhi_night: xr.DataArray, lst_night: xr.DataArray) -> dict:
    """Bloque ``summary.json`` de la capa nocturna opcional."""
    values = uhi_night.values[np.isfinite(uhi_night.values)]
    platform = lst_night.attrs.get("platform") or uhi_night.attrs.get("platform")
    n_scenes = lst_night.attrs.get("n_scenes")
    reference = float(uhi_night.attrs["reference_temperature"])
    out = {
        "platform": platform,
        "platforms": [platform] if platform else [],
        "n_scenes": n_scenes,
        "source": lst_night.attrs.get("source") or uhi_night.attrs.get("source"),
        "native_resolution": lst_night.attrs.get(
            "native_resolution", uhi_night.attrs.get("native_resolution")
        ),
        "native_resolution_m": lst_night.attrs.get(
            "native_resolution_m", uhi_night.attrs.get("native_resolution_m")
        ),
        "reference_temperature_c": round(reference, 2) if np.isfinite(reference) else None,
        "reference_method": uhi_night.attrs["reference_method"],
        "uhi_mean_c": round(float(values.mean()), 2) if values.size else None,
        "uhi_p95_c": round(float(np.percentile(values, 95)), 2) if values.size else None,
        "uhi_max_c": round(float(values.max()), 2) if values.size else None,
    }
    return out


def getis_ord_gi_star(values: np.ndarray) -> np.ndarray:
    """Gi* local con vecindad reina 3x3 (pesos binarios, incluye la celda). Ignora NaN."""
    x = np.asarray(values, dtype="float64")
    valid = np.isfinite(x)
    n = int(valid.sum())
    if n < 3:
        return np.full_like(x, np.nan)
    # Shift by a valid cell before taking moments to avoid cancellation on nearly flat grids.
    centered = x[valid]
    origin = centered[0]
    centered = centered - origin
    mean = centered.mean()
    s = centered.std()
    if s == 0:
        return np.where(valid, 0.0, np.nan)
    xz = np.where(valid, x - origin, 0.0)
    w = valid.astype("float64")
    sum_x = _window_sum(xz)
    sum_w = _window_sum(w)
    num = sum_x - mean * sum_w
    den = s * np.sqrt((n * sum_w - sum_w**2) / (n - 1))
    with np.errstate(invalid="ignore", divide="ignore"):
        gi = num / den
    return np.where(valid, gi, np.nan)


def _window_sum(a: np.ndarray) -> np.ndarray:
    p = np.pad(a, 1)
    h, w = a.shape
    return sum(p[i : i + h, j : j + w] for i in range(3) for j in range(3))


def grid_cells(
    lst: xr.DataArray,
    ndvi: xr.DataArray | None,
    uhi: xr.DataArray,
    cfg: AnalysisConfig,
    crs: str,
    landcover: xr.DataArray | None = None,
    estimated: xr.DataArray | None = None,
) -> gpd.GeoDataFrame:
    """Agrega los rásters a celdas de ``grid_size`` m y detecta micro-islas (Gi*).

    Con ``landcover`` el Gi* se calcula solo entre celdas urbanas (fracción construida >= ``urban_min``):
    las micro-islas son zonas de la ciudad más calientes que el resto de la ciudad, no cerros secos.
    ``estimated`` marca los píxeles con LST estimada (``satellite.fill_lst_gaps``) y llega como fracción por celda.
    """
    k = max(1, round(cfg.grid_size / cfg.resolution))
    agg = {"lst": lst, "uhi": uhi}
    if ndvi is not None:
        agg["ndvi"] = ndvi
    if landcover is not None:
        agg["built_frac"] = (landcover == WC_BUILT).astype("float32")
    if estimated is not None:
        agg["estimated_frac"] = estimated.where(lst.notnull()).astype("float32")
    ds = xr.Dataset({name: da.drop_vars("spatial_ref", errors="ignore") for name, da in agg.items()})
    coarse = ds.coarsen(x=k, y=k, boundary="trim").mean()

    xs, ys = coarse.x.values, coarse.y.values
    dx = abs(float(xs[1] - xs[0])) if xs.size > 1 else cfg.grid_size
    dy = abs(float(ys[1] - ys[0])) if ys.size > 1 else cfg.grid_size
    if "built_frac" in coarse:
        urban = (coarse["built_frac"] >= cfg.urban_min).values
    else:
        urban = np.ones(coarse["uhi"].shape, dtype=bool)
    gi = getis_ord_gi_star(np.where(urban, coarse["uhi"].values, np.nan))

    yy, xx = np.meshgrid(ys, xs, indexing="ij")
    geoms = [box(x - dx / 2, y - dy / 2, x + dx / 2, y + dy / 2) for x, y in zip(xx.ravel(), yy.ravel())]
    data = {name: coarse[name].values.ravel() for name in coarse.data_vars}
    data["gi_star"] = gi.ravel()
    data["urban"] = urban.ravel()
    gdf = gpd.GeoDataFrame(data, geometry=geoms, crs=crs)
    gdf = gdf[np.isfinite(gdf["uhi"])].reset_index(drop=True)
    gdf["hotspot"] = gdf["gi_star"] >= cfg.hotspot_z
    gdf["coldspot"] = gdf["gi_star"] <= -cfg.hotspot_z
    return gdf


def add_urban_metrics(cells: gpd.GeoDataFrame, layers: UrbanLayers) -> gpd.GeoDataFrame:
    """Fracción construida, fracción verde y densidad vial (km/km²) por celda."""
    cells = cells.copy()
    area = cells.geometry.area
    cells["building_frac"] = _area_fraction(cells, layers.buildings) / area
    cells["green_frac"] = _area_fraction(cells, layers.green) / area
    cells["road_density_km_km2"] = _line_length(cells, layers.roads) / 1000 / (area / 1e6)
    return cells


def add_population(cells: gpd.GeoDataFrame, pop: xr.DataArray) -> gpd.GeoDataFrame:
    """Suma la población de un ráster de conteos por celda conservando el total por área.

    Cada píxel válido se reparte entre las celdas que intersecta según la fracción de área
    compartida (nunca interpola conteos como superficie continua). Las celdas sin ningún píxel
    válido quedan en ``NaN``, no en cero.
    """
    import shapely

    cells = cells.copy()
    if cells.empty:
        cells["pop"] = np.array([], dtype="float64")
        return cells

    vals = np.asarray(pop.values, dtype="float64")
    xs = np.asarray(pop.coords["x"].values, dtype="float64")
    ys = np.asarray(pop.coords["y"].values, dtype="float64")
    rows, cols = np.nonzero(np.isfinite(vals))
    if rows.size == 0:
        cells["pop"] = np.nan
        return cells

    dx = abs(float(xs[1] - xs[0])) if xs.size > 1 else abs(float(pop.rio.transform().a))
    dy = abs(float(ys[1] - ys[0])) if ys.size > 1 else abs(float(pop.rio.transform().e))
    pix_boxes = shapely.box(
        xs[cols] - dx / 2, ys[rows] - dy / 2, xs[cols] + dx / 2, ys[rows] + dy / 2
    )
    src_crs = pop.rio.crs if hasattr(pop, "rio") else None
    if src_crs is not None and cells.crs is not None and src_crs != cells.crs:
        pix_polys = gpd.GeoSeries(pix_boxes, crs=src_crs).to_crs(cells.crs).to_numpy()
    else:
        pix_polys = pix_boxes

    cell_geoms = cells.geometry.to_numpy()
    pix_areas = shapely.area(pix_polys)
    pix_vals = vals[rows, cols]

    tree = shapely.STRtree(cell_geoms)
    p_idx, c_idx = tree.query(pix_polys, predicate="intersects")
    out = np.full(len(cells), np.nan, dtype="float64")
    if p_idx.size == 0:
        cells["pop"] = out
        return cells

    inter_area = shapely.area(shapely.intersection(pix_polys[p_idx], cell_geoms[c_idx]))
    pos = inter_area > 0
    if not np.any(pos):
        cells["pop"] = out
        return cells

    p_pos, c_pos = p_idx[pos], c_idx[pos]
    contrib = pix_vals[p_pos] * (inter_area[pos] / pix_areas[p_pos])
    totals = np.zeros(len(cells), dtype="float64")
    has_data = np.zeros(len(cells), dtype=bool)
    np.add.at(totals, c_pos, contrib)
    has_data[c_pos] = True
    out[has_data] = totals[has_data]
    cells["pop"] = out
    return cells


def split_hotspots(cells: pd.DataFrame, cfg: AnalysisConfig) -> tuple[pd.Series, pd.Series] | None:
    """Separa las micro-islas de las zonas calientes en terreno abierto (pistas, patios de carga, sitios eriazos).

    WorldCover cuenta el pavimento como construido, así que la máscara urbana no las distingue. Pocos edificios en
    OpenStreetMap no bastan para decidirlo: en muchos barrios nadie ha dibujado las casas, pero sí las calles. Por
    eso una zona es terreno abierto solo si tiene pocos edificios **y** pocas calles (y, cuando hay población,
    menos de ``pop_min`` residentes estimados por celda); ante la duda, queda como micro-isla. Devuelve ``None``
    si no hay datos de OpenStreetMap con que decidir.
    """
    needed = ("building_frac", "road_density_km_km2")
    if any(name not in cells or not (cells[name] > 0).any() for name in needed):
        return None
    open_land = (cells["building_frac"] < cfg.building_min) & (cells["road_density_km_km2"] < cfg.road_min)
    if "pop" in cells:
        open_land = open_land & ~(cells["pop"] >= cfg.pop_min)
    return cells["hotspot"] & ~open_land, cells["hotspot"] & open_land


def _area_fraction(cells: gpd.GeoDataFrame, polys: gpd.GeoDataFrame):
    if polys.empty:
        return 0.0 * cells.geometry.area
    dissolved = gpd.GeoDataFrame(geometry=[polys.union_all()], crs=polys.crs)
    with warnings.catch_warnings():  # bordes compartidos generan líneas/puntos que se descartan
        warnings.simplefilter("ignore", UserWarning)
        inter = gpd.overlay(cells[["geometry"]].reset_index(), dissolved, how="intersection")
    return inter.assign(a=inter.area).groupby("index")["a"].sum().reindex(cells.index, fill_value=0.0)


def _line_length(cells: gpd.GeoDataFrame, lines: gpd.GeoDataFrame):
    if lines.empty:
        return 0.0 * cells.geometry.area
    with warnings.catch_warnings():  # puntos de contacto en bordes de celda se descartan
        warnings.simplefilter("ignore", UserWarning)
        inter = gpd.overlay(
            lines[["geometry"]], cells[["geometry"]].reset_index(), how="intersection", keep_geom_type=True
        )
    return inter.assign(l=inter.length).groupby("index")["l"].sum().reindex(cells.index, fill_value=0.0)


def summary(uhi: xr.DataArray, cells: gpd.GeoDataFrame, cfg: AnalysisConfig | None = None) -> dict:
    v = uhi.values[np.isfinite(uhi.values)]
    out = {
        "reference_temperature_c": round(float(uhi.attrs["reference_temperature"]), 2),
        "reference_method": uhi.attrs["reference_method"],
        "uhi_mean_c": round(float(v.mean()), 2),
        "uhi_p95_c": round(float(np.percentile(v, 95)), 2),
        "uhi_max_c": round(float(v.max()), 2),
        "n_cells": len(cells),
        "n_urban_cells": int(cells["urban"].sum()),
        "uhi_urban_mean_c": round(float(cells.loc[cells.urban, "uhi"].mean()), 2) if cells["urban"].any() else None,
        "n_hotspots": int(cells["hotspot"].sum()),
        "hotspot_area_km2": round(float(cells.loc[cells["hotspot"]].area.sum() / 1e6), 2),
    }
    split = split_hotspots(cells, cfg) if cfg is not None else None
    if split is not None:
        _, open_land = split
        out["n_hotspots_open_land"] = int(open_land.sum())
        out["hotspot_area_open_land_km2"] = round(float(cells.loc[open_land].area.sum() / 1e6), 2)
    if "green_frac" in cells and cells["hotspot"].any():
        hotspots = cells.loc[cells.hotspot, "green_frac"]
        out["green_frac_hotspots"] = round(float(hotspots.mean()), 3) if hotspots.notna().any() else None
        rest = cells.loc[cells.urban & ~cells.hotspot, "green_frac"]
        out["green_frac_rest_urban"] = round(float(rest.mean()), 3) if rest.notna().any() else None
    if "pop" in cells and cells["pop"].notna().any():
        exposed = split[0] if split is not None else cells["hotspot"]
        out["pop_total"] = round(float(cells["pop"].sum()))
        if not exposed.any():
            out["pop_exposed"] = 0
        elif cells.loc[exposed, "pop"].notna().any():
            out["pop_exposed"] = round(float(cells.loc[exposed, "pop"].sum()))
        else:
            out["pop_exposed"] = None
    return out
