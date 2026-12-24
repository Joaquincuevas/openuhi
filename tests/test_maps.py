"""Tests unitarios para openuhi.viz.maps con datos sintéticos."""

from __future__ import annotations

import folium
import geopandas as gpd
import numpy as np
from shapely.geometry import Point

from openuhi.pipeline import analyze
from openuhi.viz.maps import _rgba, _to_wgs84, interactive_map, static_map


def test_rgba_maps_finite_and_nan_alpha():
    values = np.array([[0.0, 5.0], [np.nan, 10.0]])
    rgba = _rgba(values, vmin=0.0, vmax=10.0)
    assert rgba.shape == (2, 2, 4)
    assert rgba.dtype == np.uint8
    assert rgba[1, 0, 3] == 0
    assert rgba[0, 1, 3] > 0


def test_to_wgs84_reprojects_crs(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    wgs = _to_wgs84(res.uhi, city.crs)
    assert str(wgs.rio.crs) == "EPSG:4326"
    assert float(wgs.x.min()) < -70.0
    assert float(wgs.y.min()) < -33.0


def test_interactive_map_renders_layers_and_stations(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    stations = gpd.GeoDataFrame(
        {"station_id": ["S1"], "name": ["Centro"], "air_temp_c": [28.4]},
        geometry=[Point(-70.65, -33.45)],
        crs="EPSG:4326",
    )
    m = interactive_map(city, res.uhi, res.cells, stations=stations)
    assert isinstance(m, folium.Map)
    html = m.get_root().render()
    assert "Intensidad UHI" in html
    assert "Estaciones" in html
    assert "Centro: 28.4" in html


def test_interactive_map_uses_hotspot_tooltip_aliases(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells = res.cells.iloc[:1].assign(hotspot=True, green_frac=0.35, building_frac=0.45)
    expected_labels = {
        "uhi": "Isla de calor (°C)",
        "lst": "Temp. superficie (°C)",
        "ndvi": "Vegetación (NDVI)",
        "gi_star": "Gi* (z)",
        "green_frac": "Fracción verde",
        "building_frac": "Fracción edificada",
    }

    m = interactive_map(city, res.uhi, cells)
    hotspots = next(layer for layer in m._children.values() if isinstance(layer, folium.GeoJson))
    tooltip = next(
        child for child in hotspots._children.values() if isinstance(child, folium.GeoJsonTooltip)
    )

    assert tooltip.fields == list(expected_labels)
    assert tooltip.aliases == list(expected_labels.values())


def test_interactive_map_separates_hotspots_on_open_land(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells = res.cells.iloc[:2].assign(hotspot=True, building_frac=[0.4, 0.0], road_density_km_km2=[15.0, 0.0])
    layers = [x for x in interactive_map(city, res.uhi, cells)._children.values() if isinstance(x, folium.GeoJson)]
    assert [(x.layer_name, len(x.data["features"])) for x in layers] == [
        ("Micro-islas de calor (Gi*)", 1),
        ("Zonas calientes en terreno abierto", 1),
    ]


def test_interactive_map_handles_no_hotspots_and_no_stations(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells_no_hot = res.cells.copy()
    cells_no_hot["hotspot"] = False
    m = interactive_map(city, res.uhi, cells_no_hot, stations=None)
    assert isinstance(m, folium.Map)


def test_static_map_writes_valid_png(city, rasters, tmp_path):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    out = static_map(city, res.uhi, res.cells, tmp_path / "nested" / "map.png")
    assert out.is_file()
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_static_map_without_hotspots(city, rasters, tmp_path):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells_no_hot = res.cells.copy()
    cells_no_hot["hotspot"] = False
    out = static_map(city, res.uhi, cells_no_hot, tmp_path / "no_hot.png")
    assert out.is_file()
    assert out.stat().st_size > 0
