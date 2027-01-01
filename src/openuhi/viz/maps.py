"""Mapas interactivos (folium) y estáticos (matplotlib) para README y reportes."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import xarray as xr

if TYPE_CHECKING:
    import folium
    import geopandas as gpd
    import pandas as pd

    from openuhi.config import AnalysisConfig, CityConfig

CMAP = "RdYlBu_r"
LABELS = {
    "uhi": "Surface heat island (°C)",
    "lst": "Surface temp. (°C)",
    "ndvi": "Vegetation (NDVI)",
    "gi_star": "Gi* (z)",
    "green_frac": "Green fraction",
    "building_frac": "Built fraction",
    "pop": "Residents (est.)",
}
# Buscador de direcciones del mapa. Política de uso: https://operations.osmfoundation.org/policies/nominatim/
# (sin autocompletar, 1 consulta por segundo, con atribución). ``None`` lo quita del mapa.
SEARCH_URL: str | None = "https://nominatim.openstreetmap.org/search"
# Enlaces al proyecto en la atribución de Leaflet (siempre visibles al compartir un mapa).
PROJECT_URL = "https://github.com/Joaquincuevas/openuhi"
ADD_CITY_URL = "https://joaquincuevas.github.io/openuhi/add-city/"


def _to_wgs84(da: xr.DataArray, crs: str) -> xr.DataArray:
    import rioxarray  # noqa: F401

    if da.rio.crs is None:
        da = da.rio.write_crs(crs)
    return da.rio.reproject("EPSG:4326", nodata=np.nan)


def _rgba(values: np.ndarray, vmin: float, vmax: float, cmap: str = CMAP) -> np.ndarray:
    import matplotlib

    norm = np.clip((values - vmin) / (vmax - vmin), 0, 1)
    rgba = matplotlib.colormaps[cmap](norm)
    rgba[..., 3] = np.where(np.isfinite(values), 0.75, 0.0)
    return (rgba * 255).astype("uint8")


def _hotspot_layers(cells: gpd.GeoDataFrame, cfg: AnalysisConfig) -> list[tuple[str, pd.Series, dict]]:
    """Capas de micro-islas: una sola, o dos si OpenStreetMap permite separar el terreno abierto."""
    from openuhi.analysis.uhi import split_hotspots

    red = {"color": "#7f0000", "weight": 1.5}
    split = split_hotspots(cells, cfg)
    if split is None:
        return [("Heat micro-islands (Gi*)", cells["hotspot"], red)]
    urban, open_land = split
    return [
        ("Heat micro-islands (Gi*)", urban, red),
        ("Hot areas on open land", open_land, {"color": "#555555", "weight": 1, "dashArray": "3 3"}),
    ]


def _station_tooltip(name: object, temperature: object) -> str:
    """Nombre de la estación como texto y temperatura legible (#216).

    El nombre llega de un CSV o de una API y se dibuja en el tooltip, así que se escapa:
    un nombre con HTML se mostraría como código. Una estación sin temperatura dice
    ``no data`` en vez de ``nan °C``.
    """
    label = html.escape("" if name is None else str(name))
    try:
        missing = temperature is None or bool(np.isnan(float(temperature)))
    except (TypeError, ValueError):
        missing = True
    return f"{label}: no data" if missing else f"{label}: {float(temperature):.1f} °C"


def interactive_map(
    city: CityConfig,
    uhi: xr.DataArray,
    cells: gpd.GeoDataFrame,
    stations: gpd.GeoDataFrame | None = None,
) -> folium.Map:
    import folium

    m = folium.Map(location=city.center, zoom_start=12, tiles="OpenStreetMap", control_scale=True)
    folium.TileLayer(
        "OpenStreetMap",
        name="Fondo claro · Light",
        class_name="light-basemap",
        show=False,
    ).add_to(m)
    m.get_root().header.add_child(
        folium.Element("<style>.light-basemap { filter: grayscale(1) brightness(1.15); }</style>")
    )
    w = _to_wgs84(uhi, city.crs)
    vmax = float(np.nanpercentile(w.values, 98))
    vmin = min(0.0, float(np.nanpercentile(w.values, 2)))
    # Bordes de la imagen, no centros de píxel: con los centros el color queda corrido medio píxel.
    west, south, east, north = w.rio.bounds()
    bounds = [[south, west], [north, east]]
    img = w.values if w.y[0] > w.y[-1] else w.values[::-1]
    folium.raster_layers.ImageOverlay(
        image=_rgba(img, vmin, vmax), bounds=bounds, name="Surface heat island (°C)", mercator_project=True
    ).add_to(m)

    for name, selected, style in _hotspot_layers(cells, city.analysis):
        hot = cells.loc[selected].to_crs("EPSG:4326")
        if hot.empty:
            continue
        fields = [field for field in LABELS if field in hot]
        folium.GeoJson(
            hot[fields + ["geometry"]].round(2),
            name=name,
            style_function=lambda _, style=style: {"fillOpacity": 0, **style},
            tooltip=folium.GeoJsonTooltip(fields=fields, aliases=[LABELS[field] for field in fields]),
        ).add_to(m)

    if stations is not None and not stations.empty:
        fg = folium.FeatureGroup(name="Stations (air temperature)")
        for _, r in stations.to_crs("EPSG:4326").iterrows():
            folium.CircleMarker(
                [r.geometry.y, r.geometry.x], radius=6, color="#111", fill=True,
                tooltip=_station_tooltip(r.get("name", r.get("station_id")), r.get("air_temp_c")),
            ).add_to(fg)
        fg.add_to(m)

    layers = folium.LayerControl(collapsed=False).add_to(m)
    _add_map_tools(m, layers, city, cells, vmin, vmax)
    return m


def _cell_grid(cells: gpd.GeoDataFrame) -> dict:
    """Temperatura superficial por celda, compacta: ``[lat, lon, lst, estimada, …]`` en enteros (1e-5° y 0,1 °C)."""
    centers = cells.geometry.centroid.to_crs("EPSG:4326")
    lat, lon = centers.y.to_numpy(), centers.x.to_numpy()
    estimated = (cells["estimated_frac"] > 0) if "estimated_frac" in cells else np.zeros(len(cells))
    lat0, lon0 = round(float(lat.min()), 5), round(float(lon.min()), 5)
    flat = np.column_stack([(lat - lat0) * 1e5, (lon - lon0) * 1e5, cells["lst"].to_numpy() * 10, estimated])
    size = float(np.sqrt(cells.geometry.iloc[0].area))
    return {"lat0": lat0, "lon0": lon0, "size_m": round(size, 1), "cells": np.rint(flat).astype(int).ravel().tolist()}


def _add_map_tools(
    m: folium.Map, layers: folium.LayerControl, city: CityConfig, cells: gpd.GeoDataFrame, vmin: float, vmax: float
) -> None:
    """Leyenda, buscador de direcciones y enlace para compartir (``map_tools.js``)."""
    import matplotlib
    from branca.element import MacroElement
    from jinja2 import Template

    config = {
        "city": city.name,
        "bbox": city.bbox,
        "period": f"{city.period.start} to {city.period.end}",
        "search_url": SEARCH_URL,
        "project_url": PROJECT_URL,
        "add_city_url": ADD_CITY_URL,
        "reference_c": round(float((cells["lst"] - cells["uhi"]).median()), 1),
        "scale": {
            "vmin": round(vmin, 2),
            "vmax": round(vmax, 2),
            "colors": [matplotlib.colors.to_hex(matplotlib.colormaps[CMAP](i / 10)) for i in range(11)],
        },
        "grid": _cell_grid(cells),
    }
    here = Path(__file__).parent
    tools = MacroElement()
    tools.css = (here / "map_tools.css").read_text(encoding="utf-8")
    tools.js = (here / "map_tools.js").read_text(encoding="utf-8")
    # "<" escapado: ningún nombre de ciudad puede cerrar el <script>.
    data = json.dumps(config, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    tools.call = f"addMapTools({m.get_name()}, {layers.get_name()}, {data});"
    tools._template = Template(
        "{% macro header(this, kwargs) %}<style>{{ this.css }}</style>{% endmacro %}"
        "{% macro script(this, kwargs) %}{{ this.js }}\n{{ this.call }}{% endmacro %}"
    )
    m.add_child(tools)
    m.get_root().title = f"{city.name} surface heat map · OpenUHI"


def static_map(city: CityConfig, uhi: xr.DataArray, cells: gpd.GeoDataFrame, path: str | Path) -> Path:
    """PNG listo para el README."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 8), dpi=120)
    vmax = float(np.nanpercentile(uhi.values, 98))
    uhi.plot.imshow(ax=ax, cmap=CMAP, vmin=min(0, float(np.nanpercentile(uhi.values, 2))), vmax=vmax,
                    cbar_kwargs={"label": "Surface heat island (°C)", "shrink": 0.7})
    for _, selected, style in _hotspot_layers(cells, city.analysis):
        hot = cells.loc[selected]
        if not hot.empty:
            dashed = "dashArray" in style
            hot.boundary.plot(
                ax=ax, color="0.45" if dashed else "black", linewidth=0.4, linestyle=":" if dashed else "-"
            )
    ax.set_title(f"{city.name} · surface heat island\n{city.period.start} → {city.period.end}")
    ax.set_axis_off()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path
