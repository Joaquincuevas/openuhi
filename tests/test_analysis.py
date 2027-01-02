import json

import geopandas as gpd
import numpy as np
import pytest
import xarray as xr
from shapely.geometry import LineString, box

from openuhi.analysis.uhi import (
    add_urban_metrics,
    getis_ord_gi_star,
    night_summary,
    reference_temperature,
    split_hotspots,
)
from openuhi.config import AnalysisConfig, ReferenceConfig
from openuhi.data.osm import UrbanLayers
from openuhi.pipeline import analyze


def test_reference_green(rasters):
    lst, ndvi = rasters
    t = reference_temperature(lst, ndvi, ReferenceConfig("green", 0.5))
    assert 29 < t < 32


def test_reference_fallback_percentile(rasters):
    lst, ndvi = rasters
    t = reference_temperature(lst, ndvi * 0, ReferenceConfig("green", 0.5, 10))
    assert abs(t - np.nanpercentile(lst, 10)) < 1e-9


def test_summary_says_which_reference_was_used(city, rasters, caplog):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    assert res.stats["reference_method"] == res.uhi.attrs["reference_method"] == "green"
    assert not caplog.records

    res = analyze(city, lst, ndvi * 0)  # sin vegetación: cae al percentil
    assert res.stats["reference_method"] == res.uhi.attrs["reference_method"] == "percentile"
    assert "10th percentile" in caplog.text


def test_gi_star_detects_cluster():
    a = np.zeros((10, 10)); a[4:6, 4:6] = 10
    gi = getis_ord_gi_star(a)
    assert gi[4, 4] > 3 and abs(gi[0, 0]) < 1


def test_gi_star_nan():
    a = np.ones((5, 5)); a[0, 0] = np.nan; a[2, 2] = 5
    gi = getis_ord_gi_star(a)
    assert np.isnan(gi[0, 0]) and np.isfinite(gi[2, 2])


@pytest.mark.filterwarnings("error::RuntimeWarning")
@pytest.mark.parametrize("temperature", [20.0, 20.3, 20.4])
def test_gi_star_uniform_grid(temperature):
    values = np.full((10, 10), temperature)
    gi = getis_ord_gi_star(values)
    assert gi.shape == values.shape
    np.testing.assert_array_equal(gi, np.zeros_like(values))


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_gi_star_insufficient_valid_cells():
    values = np.full((10, 10), np.nan)
    values[0, 0], values[1, 1] = 20.0, 20.3
    gi = getis_ord_gi_star(values)
    assert gi.shape == values.shape
    assert np.isnan(gi).all()


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_gi_star_uniform_grid_with_missing_cell():
    values = np.full((10, 10), 20.3)
    values[0, 0] = np.nan
    gi = getis_ord_gi_star(values)
    assert gi.shape == values.shape
    assert np.isnan(gi[0, 0])
    np.testing.assert_array_equal(gi[np.isfinite(values)], 0.0)


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_gi_star_preserves_small_temperature_variation():
    values = np.zeros((10, 10))
    values[4:6, 4:6] = 1e-6
    reference = getis_ord_gi_star(values)
    shifted = getis_ord_gi_star(values + 20.3)
    np.testing.assert_allclose(shifted, reference, rtol=1e-7, atol=1e-7)
    assert shifted[4, 4] > 3


def test_analyze_end_to_end(city, rasters, tmp_path):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    s = res.stats
    assert s["uhi_max_c"] > 8 and s["n_hotspots"] > 0 and s["n_urban_cells"] == s["n_cells"]
    hot = res.cells[res.cells.hotspot]
    assert hot["ndvi"].mean() < res.cells[~res.cells.hotspot]["ndvi"].mean()
    out = res.save(tmp_path)
    for f in ("cells.geojson", "uhi.tif", "summary.json", "map.html", "map.png"):
        assert (out / f).stat().st_size > 0


def test_urban_metrics():
    cells = gpd.GeoDataFrame(geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)], crs="EPSG:32719")
    layers = UrbanLayers(
        buildings=gpd.GeoDataFrame(geometry=[box(0, 0, 50, 100)], crs="EPSG:32719"),
        green=gpd.GeoDataFrame(geometry=[box(100, 0, 200, 100)], crs="EPSG:32719"),
        roads=gpd.GeoDataFrame(geometry=[LineString([(0, 50), (200, 50)])], crs="EPSG:32719"),
    )
    m = add_urban_metrics(cells, layers)
    assert m.building_frac.round(3).tolist() == [0.5, 0.0]
    assert m.green_frac.round(3).tolist() == [0.0, 1.0]
    assert m.road_density_km_km2.round(3).tolist() == [10.0, 10.0]


def test_water_masked_and_urban_only(city, rasters):
    lst, ndvi = rasters
    lc = xr.full_like(lst, 50, dtype="uint8")  # todo construido
    lc[:, :15] = 80  # franja de agua fría
    lc[:, -15:] = 60  # suelo desnudo (no urbano)
    lst = lst.copy()
    lst[:, :15] = 15.0
    lst[:, -15:] = 60.0  # cerro seco muy caliente
    from dataclasses import replace

    city = replace(city, analysis=replace(city.analysis, hotspot_z=1.96))  # grilla sintética pequeña
    res = analyze(city, lst, ndvi, lc)
    assert res.cells.lst.min() > 20  # agua excluida
    hot = res.cells[res.cells.hotspot]
    assert not hot.empty and hot.urban.all()  # cerro caliente no es micro-isla


def test_hot_roof_with_negative_ndvi_is_not_water(city, rasters):
    """Un techo o una losa con NDVI algo negativo no es agua si WorldCover dice que está construido."""
    lst, ndvi = (r.copy() for r in rasters)
    lst[8:16, 8:16], ndvi[8:16, 8:16] = 55.0, -0.03
    lc = xr.full_like(lst, 50, dtype="uint8")
    assert float(analyze(city, lst, ndvi, lc).cells.lst.max()) == 55.0

    lc[8:16, 8:16] = 80
    assert float(analyze(city, lst, ndvi, lc).lst.max()) < 55  # WorldCover dice agua
    lc[8:16, 8:16] = 0
    assert float(analyze(city, lst, ndvi, lc).lst.max()) < 55  # WorldCover sin dato: decide el NDVI
    assert float(analyze(city, lst, ndvi).lst.max()) < 55  # sin WorldCover: decide el NDVI


def test_ndvi_gap_keeps_lst(city, rasters):
    import numpy as np

    lst, ndvi = rasters
    ndvi = ndvi.copy()
    ndvi[:30, :30] = np.nan
    res = analyze(city, lst, ndvi)
    assert np.isfinite(res.uhi.values[:30, :30]).all()


def test_osm_covers_every_cell(city, rasters, monkeypatch):
    from openuhi.data import osm

    empty = gpd.GeoDataFrame(geometry=[], crs=city.crs)
    seen = []
    monkeypatch.setattr(osm, "load_urban_layers", lambda c, bbox: seen.append(bbox) or UrbanLayers(empty, empty, empty))
    res = analyze(city, *rasters, with_osm=True)
    assert np.allclose(seen[0], res.cells.to_crs("EPSG:4326").total_bounds)


def test_split_hotspots_open_land_needs_few_buildings_and_few_streets():
    import pandas as pd

    cells = pd.DataFrame(
        {
            "hotspot": [True, True, True, False],
            "building_frac": [0.4, 0.0, 0.0, 0.0],
            "road_density_km_km2": [2.0, 1.0, 22.0, 0.0],  # industria, pista, barrio sin casas mapeadas, no caliente
        }
    )
    urban, open_land = split_hotspots(cells, AnalysisConfig())
    assert urban.tolist() == [True, False, True, False]
    assert open_land.tolist() == [False, True, False, False]


def test_split_hotspots_unknown_without_osm():
    import pandas as pd

    empty = pd.DataFrame({"hotspot": [True], "building_frac": [0.0], "road_density_km_km2": [0.0]})
    assert split_hotspots(empty, AnalysisConfig()) is None
    assert split_hotspots(empty[["hotspot"]], AnalysisConfig()) is None


def test_summary_counts_hotspots_on_open_land(city, rasters):
    from openuhi.analysis.uhi import summary

    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    assert "n_hotspots_open_land" not in res.stats  # sin OSM no se inventa el dato
    frac, roads = np.full(len(res.cells), 0.3), np.full(len(res.cells), 15.0)
    first = np.flatnonzero(res.cells["hotspot"])[0]
    frac[first] = roads[first] = 0.0
    s = summary(res.uhi, res.cells.assign(building_frac=frac, road_density_km_km2=roads), city.analysis)
    assert s["n_hotspots_open_land"] == 1 and s["n_hotspots"] == res.stats["n_hotspots"]


def test_summary_green_frac_is_null_when_no_cells_to_average():
    import json

    import xarray as xr
    from shapely.geometry import box

    from openuhi.analysis.uhi import summary

    cells = gpd.GeoDataFrame(
        {
            "uhi": [30.0, 31.0],
            "urban": [True, False],
            "hotspot": [True, False],
            "green_frac": [0.2, 0.4],
        },
        geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)],
        crs="EPSG:32719",
    )
    uhi = xr.DataArray(
        [30.0, 31.0],
        attrs={"reference_temperature": 28.0, "reference_method": "green"},
    )
    s = summary(uhi, cells)
    assert s["green_frac_hotspots"] == 0.2
    assert s["green_frac_rest_urban"] is None
    assert json.loads(json.dumps(s, allow_nan=False))["green_frac_rest_urban"] is None


@pytest.mark.parametrize("reference", [np.nan, np.inf, -np.inf])
def test_night_summary_without_finite_reference_is_valid_json(reference):
    lst = xr.DataArray([[np.nan, np.nan]])
    uhi = lst.assign_attrs(reference_temperature=reference, reference_method="percentile")

    night = night_summary(uhi, lst)

    assert json.loads(json.dumps(night, allow_nan=False))["reference_temperature_c"] is None


def test_night_summary_rounds_finite_reference():
    lst = xr.DataArray([[20.0, 22.0]])
    uhi = (lst - 19.876).assign_attrs(reference_temperature=19.876, reference_method="percentile")

    assert night_summary(uhi, lst)["reference_temperature_c"] == 19.88
