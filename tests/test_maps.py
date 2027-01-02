"""Tests unitarios para openuhi.viz.maps con datos sintéticos."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pytest
from shapely.geometry import Point

from openuhi.pipeline import analyze
from openuhi.viz import maps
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
    assert "Surface heat island" in html
    assert "Stations (air temperature)" in html
    assert "Centro: 28.4" in html


def test_interactive_map_escapes_station_names_and_hides_missing_temperatures(city, rasters):
    """El nombre va como texto y una estación sin dato dice `no data` en vez de `nan` (#216)."""
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    stations = gpd.GeoDataFrame(
        {"station_id": ["S1", "S2"], "name": ["<b>Centro</b>", "Costanera"], "air_temp_c": [28.4, np.nan]},
        geometry=[Point(-70.65, -33.45), Point(-70.66, -33.46)],
        crs="EPSG:4326",
    )
    html = interactive_map(city, res.uhi, res.cells, stations=stations).get_root().render()
    assert "&lt;b&gt;Centro&lt;/b&gt;: 28.4" in html
    assert "<b>Centro</b>" not in html
    assert "Costanera: no data" in html
    assert "nan °C" not in html


def test_overlay_covers_the_whole_raster(city, rasters):
    """La imagen va de borde a borde de los píxeles, no de centro a centro: si no, el color queda corrido."""
    res = analyze(city, *rasters)
    overlay = next(
        x for x in interactive_map(city, res.uhi, res.cells)._children.values()
        if isinstance(x, folium.raster_layers.ImageOverlay)
    )
    west, south, east, north = _to_wgs84(res.uhi, city.crs).rio.bounds()
    assert np.allclose(overlay.bounds, [[south, west], [north, east]], rtol=0, atol=1e-9)


def test_interactive_map_offers_light_basemap(city, rasters):
    res = analyze(city, *rasters)
    m = interactive_map(city, res.uhi, res.cells)
    tiles = [layer for layer in m._children.values() if isinstance(layer, folium.TileLayer)]
    light = next(layer for layer in tiles if layer.layer_name == "Fondo claro · Light")
    assert "tile.openstreetmap.org" in light.tiles
    assert light.options["class_name"] == "light-basemap"
    assert light.show is False
    html = m.get_root().render()
    assert '"className": "light-basemap"' in html
    assert ".light-basemap { filter: grayscale(1) brightness(1.15); }" in html
    assert "cartocdn.com" not in html


def test_interactive_map_uses_hotspot_tooltip_aliases(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells = res.cells.iloc[:1].assign(hotspot=True, green_frac=0.35, building_frac=0.45)
    expected_labels = {
        "uhi": "Surface heat island (°C)",
        "lst": "Surface temp. (°C)",
        "ndvi": "Vegetation (NDVI)",
        "gi_star": "Gi* (z)",
        "green_frac": "Green fraction",
        "building_frac": "Built fraction",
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
        ("Heat micro-islands (Gi*)", 1),
        ("Hot areas on open land", 1),
    ]


def test_interactive_map_handles_no_hotspots_and_no_stations(city, rasters):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells_no_hot = res.cells.copy()
    cells_no_hot["hotspot"] = False
    m = interactive_map(city, res.uhi, cells_no_hot, stations=None)
    assert isinstance(m, folium.Map)


def _tools_config(html: str) -> dict:
    """Los datos que recibe ``addMapTools`` en el HTML publicado."""
    start = re.search(r"addMapTools\(map_\w+, layer_control_\w+, ", html).end()
    return json.JSONDecoder().raw_decode(html[start:])[0]


def test_map_tools_carry_surface_temperature_of_every_cell(city, rasters):
    res = analyze(city, *rasters)
    html = interactive_map(city, res.uhi, res.cells).get_root().render()
    cfg = _tools_config(html)
    lst = cfg["grid"]["cells"][2::4]
    assert np.allclose(np.array(lst) / 10, res.cells["lst"], atol=0.051)
    assert not any(cfg["grid"]["cells"][3::4])  # nada estimado
    assert cfg["reference_c"] == pytest.approx(res.stats["reference_temperature_c"], abs=0.06)
    assert cfg["grid"]["size_m"] == 240  # 8 píxeles de 30 m
    assert cfg["bbox"] == list(city.bbox)
    # Se usan después de crear el mapa y el control de capas.
    assert html.index("L.control.layers(") < html.index("addMapTools(map_")


def test_map_says_surface_and_not_air_temperature(city, rasters):
    res = analyze(city, *rasters)
    html = interactive_map(city, res.uhi, res.cells).get_root().render()
    assert "<title>Test surface heat map" in html
    assert "Roofs and ground, not air" in html
    assert "Isla de calor" not in html


def test_map_search_can_be_switched_off(city, rasters, monkeypatch):
    res = analyze(city, *rasters)
    assert "nominatim.openstreetmap.org/search" in interactive_map(city, res.uhi, res.cells).get_root().render()
    monkeypatch.setattr(maps, "SEARCH_URL", None)
    assert _tools_config(interactive_map(city, res.uhi, res.cells).get_root().render())["search_url"] is None


def test_interactive_map_adds_project_attribution_links(city, rasters):
    res = analyze(city, *rasters)
    html = interactive_map(city, res.uhi, res.cells).get_root().render()
    cfg = _tools_config(html)
    assert cfg["project_url"] == "https://github.com/Joaquincuevas/openuhi"
    assert cfg["add_city_url"] == "https://joaquincuevas.github.io/openuhi/add-city/"
    assert "openstreetmap.org/copyright" in html
    assert "addAttribution(attributionHtml(cfg))" in html
    assert 'target="_blank" rel="noopener"' in html


@pytest.mark.skipif(shutil.which("node") is None, reason="necesita Node.js")
def test_map_tools_javascript():
    """Lectura del enlace, celda bajo un punto, texto y consulta al buscador."""
    script = """
    const assert = require("node:assert/strict");
    const t = require(process.argv[1]);
    assert.deepEqual(t.parseLatLon(" -33.45, -70.66 "), [-33.45, -70.66]);
    for (const bad of ["Alameda 1000", "91, 0", "0, 181", "12", ""]) assert.equal(t.parseLatLon(bad), null);

    const link = t.formatHash(16, [-33.437249, -70.650641]);
    assert.equal(link, "#16/-33.4372/-70.6506");
    assert.deepEqual(t.parseHash(link), { zoom: 16, at: [-33.4372, -70.6506] });
    for (const bad of ["", "#santiago", "#16/x/y", "#16/-91/0", "#16/1.2.3/4"]) assert.equal(t.parseHash(bad), null);

    // Dos celdas de 240 m: una en el origen (38,7 °C) y otra 0,00258° al este (31,2 °C).
    const grid = { lat0: -33.45, lon0: -70.66, size_m: 240, cells: [0, 0, 387, 0, 0, 258, 312, 1] };
    assert.deepEqual(t.surfaceAt(grid, [-33.4501, -70.6601]), { value: 38.7, estimated: false });
    assert.deepEqual(t.surfaceAt(grid, [-33.4501, -70.6575]), { value: 31.2, estimated: true });
    assert.equal(t.surfaceAt(grid, [-33.46, -70.66]), null);

    const square = { lat0: 0, lon0: 0, size_m: 250, cells: [0, 0, 387, 0] };
    const point = (north, east) => [north / 111320, east / 111320];
    assert.equal(t.surfaceAt(square, point(0, 0)).value, 38.7);
    assert.equal(t.surfaceAt(square, point(124, -124)).value, 38.7);
    assert.equal(t.surfaceAt(square, point(150, 0)), null);
    assert.equal(t.surfaceAt(square, point(0, -150)), null);
    // La segunda celda está a unos 250 m al este y ligeramente al norte.
    const pair = { ...square, cells: [...square.cells, 5, 225, 312, 1] };
    for (let x = 0; x <= 250; x++) {
      assert.notEqual(t.surfaceAt(pair, point(5 * x / 250, x)), null);
    }

    const cfg = { reference_c: 33.6, bbox: [-70.8, -33.6, -70.5, -33.3], search_url: "https://example.org/search" };
    assert.match(t.describe(cfg, 38.7).title, /^Surface: 38.7 °C$/);
    assert.match(t.describe(cfg, 38.7).detail, /^5.1 °C hotter than the cool reference/);
    assert.match(t.describe(cfg, 31.2).detail, /^2.4 °C cooler than/);
    assert.match(t.describe(cfg, 33.6).detail, /^Same as the cool reference/);
    assert.equal(t.describe(cfg, null).title, "No data here");

    const url = new URL(t.searchUrl(cfg, "Ñuñoa & 5"));
    assert.deepEqual(Object.fromEntries(url.searchParams),
      { q: "Ñuñoa & 5", format: "jsonv2", limit: "5", viewbox: "-70.8,-33.6,-70.5,-33.3", bounded: "1" });

    const credit = t.attributionHtml({
      project_url: "https://github.com/Joaquincuevas/openuhi",
      add_city_url: "https://joaquincuevas.github.io/openuhi/add-city/",
    });
    assert.ok(credit.includes('<a href="https://github.com/Joaquincuevas/openuhi" target="_blank" rel="noopener">OpenUHI</a>'));
    assert.ok(credit.includes('<a href="https://joaquincuevas.github.io/openuhi/add-city/" target="_blank" rel="noopener">Map your city</a>'));
    """
    tools = Path(maps.__file__).with_name("map_tools.js")
    done = subprocess.run(["node", "-e", script, str(tools)], check=False, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr


def test_static_map_writes_valid_png(city, rasters, tmp_path):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    out = static_map(city, res.uhi, res.cells, tmp_path / "nested" / "map.png")
    assert out.is_file()
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_static_map_uses_english_title_and_colourbar(city, rasters, tmp_path, monkeypatch):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    figures = []
    monkeypatch.setattr(plt, "close", lambda fig: figures.append(fig))

    out = static_map(city, res.uhi, res.cells, tmp_path / "labelled.png")

    assert out.is_file()
    assert len(figures) == 1
    title = figures[0].axes[0].get_title()
    assert title.startswith(f"{city.name} · surface heat island\n")
    assert f"{city.period.start} → {city.period.end}" in title
    assert "islas" not in title
    assert "Surface heat island (°C)" in [ax.get_ylabel() for ax in figures[0].axes]
    assert "UHI (°C)" not in [ax.get_ylabel() for ax in figures[0].axes]


def test_static_map_without_hotspots(city, rasters, tmp_path):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells_no_hot = res.cells.copy()
    cells_no_hot["hotspot"] = False
    out = static_map(city, res.uhi, cells_no_hot, tmp_path / "no_hot.png")
    assert out.is_file()
    assert out.stat().st_size > 0
