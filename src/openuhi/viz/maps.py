"""Mapas interactivos (folium) y estáticos (matplotlib) para README y reportes."""

from __future__ import annotations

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
    "uhi": "Isla de calor (°C)",
    "lst": "Temp. superficie (°C)",
    "ndvi": "Vegetación (NDVI)",
    "gi_star": "Gi* (z)",
    "green_frac": "Fracción verde",
    "building_frac": "Fracción edificada",
}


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
        return [("Micro-islas de calor (Gi*)", cells["hotspot"], red)]
    urban, open_land = split
    return [
        ("Micro-islas de calor (Gi*)", urban, red),
        ("Zonas calientes en terreno abierto", open_land, {"color": "#555555", "weight": 1, "dashArray": "3 3"}),
    ]


def interactive_map(
    city: CityConfig,
    uhi: xr.DataArray,
    cells: gpd.GeoDataFrame,
    stations: gpd.GeoDataFrame | None = None,
) -> folium.Map:
    import branca.colormap as bcm
    import folium

    m = folium.Map(location=city.center, zoom_start=12, tiles="OpenStreetMap", control_scale=True)
    w = _to_wgs84(uhi, city.crs)
    vmax = float(np.nanpercentile(w.values, 98))
    vmin = min(0.0, float(np.nanpercentile(w.values, 2)))
    bounds = [[float(w.y.min()), float(w.x.min())], [float(w.y.max()), float(w.x.max())]]
    img = w.values if w.y[0] > w.y[-1] else w.values[::-1]
    folium.raster_layers.ImageOverlay(
        image=_rgba(img, vmin, vmax), bounds=bounds, name="Intensidad UHI (°C)", mercator_project=True
    ).add_to(m)
    bcm.LinearColormap(
        ["#313695", "#74add1", "#ffffbf", "#f46d43", "#a50026"], vmin=vmin, vmax=vmax,
        caption="Intensidad de isla de calor superficial (°C sobre referencia)",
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
        fg = folium.FeatureGroup(name="Estaciones")
        for _, r in stations.to_crs("EPSG:4326").iterrows():
            folium.CircleMarker(
                [r.geometry.y, r.geometry.x], radius=6, color="#111", fill=True,
                tooltip=f"{r.get('name', r.get('station_id'))}: {r.get('air_temp_c', float('nan')):.1f} °C",
            ).add_to(fg)
        fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    return m


def static_map(city: CityConfig, uhi: xr.DataArray, cells: gpd.GeoDataFrame, path: str | Path) -> Path:
    """PNG listo para el README."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 8), dpi=120)
    vmax = float(np.nanpercentile(uhi.values, 98))
    uhi.plot.imshow(ax=ax, cmap=CMAP, vmin=min(0, float(np.nanpercentile(uhi.values, 2))), vmax=vmax,
                    cbar_kwargs={"label": "UHI (°C)", "shrink": 0.7})
    for _, selected, style in _hotspot_layers(cells, city.analysis):
        hot = cells.loc[selected]
        if not hot.empty:
            dashed = "dashArray" in style
            hot.boundary.plot(
                ax=ax, color="0.45" if dashed else "black", linewidth=0.4, linestyle=":" if dashed else "-"
            )
    ax.set_title(f"{city.name} · islas de calor superficial\n{city.period.start} → {city.period.end}")
    ax.set_axis_off()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path
