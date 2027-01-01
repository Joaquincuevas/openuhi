import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
import xarray as xr

from openuhi.config import NightConfig, ReferenceConfig, StationSource
from openuhi.data import satellite
from openuhi.pipeline import CityResult, analyze, run, station_data


@pytest.fixture
def scene(monkeypatch, rasters):
    lst, ndvi = rasters
    monkeypatch.setattr(satellite, "load_lst", lambda city: lst)
    monkeypatch.setattr(satellite, "load_ndvi", lambda city: ndvi)
    return lst


@pytest.fixture
def synthetic_analysis(city):
    city = replace(
        city, name="Synthetic city", slug="synthetic", bbox=(0.0, 0.0, 1.0, 1.0),
        crs="EPSG:32631", analysis=replace(city.analysis, grid_size=60),
    )
    lst = xr.DataArray(
        [[20.0, 21.0, 22.0, 23.0]] * 4,
        coords={"y": [90, 60, 30, 0], "x": [0, 30, 60, 90]},
        dims=("y", "x"),
    )
    ndvi = xr.full_like(lst, 0.6)
    return city, lst, ndvi


@pytest.mark.parametrize("missing", ["all_water", "all_cloud"])
def test_analyze_no_valid_temperature(synthetic_analysis, missing):
    city, lst, ndvi = synthetic_analysis
    cover = xr.full_like(lst, 80 if missing == "all_water" else 50, dtype="uint8")
    if missing == "all_cloud":
        lst = xr.full_like(lst, float("nan"))

    with pytest.raises(RuntimeError) as error:
        analyze(city, lst, ndvi, cover)

    message = str(error.value)
    for expected in (city.name, "period", "max_cloud", "bbox"):
        assert expected in message


def test_analyze_partial_water_still_returns_results(synthetic_analysis):
    city, lst, ndvi = synthetic_analysis
    cover = xr.full_like(lst, 50, dtype="uint8")
    cover[:, :2] = 80

    result = analyze(city, lst, ndvi, cover)

    assert int(result.lst.notnull().sum()) == 8
    assert result.stats["n_cells"] == 2
    assert result.stats["uhi_max_c"] > 0


@pytest.fixture
def csv_city(city, tmp_path):
    path = tmp_path / "stations.csv"
    path.write_text(
        "station_id,lat,lon,time,air_temp_c\n"
        "a,-33.45,-70.65,2025-01-10,20\n"
        "b,-33.46,-70.66,2025-01-10,30\n"
        "a,-33.45,-70.65,2025-01-11,25\n"
        "b,-33.46,-70.66,2025-01-11,32\n"
        "a,-33.45,-70.65,2024-12-10,10\n"
    )
    source = StationSource(connector="csv", options={"path": str(path)})
    return replace(city, stations=(source,))


def test_run_and_save(csv_city, scene, monkeypatch, tmp_path):
    cover = xr.full_like(scene, 50, dtype="uint8")  # construido
    cover[:, :15] = 60  # suelo desnudo, no urbano
    monkeypatch.setattr(satellite, "load_landcover", lambda city, like: cover)

    res = run(csv_city, with_osm=False, with_population=False)
    assert res.stats["city"] == csv_city.name
    assert res.stats["n_landsat_scenes"] == scene.attrs["n_scenes"]
    assert 0 < res.stats["n_urban_cells"] < res.stats["n_cells"]
    assert res.stats["uhi_max_c"] > 8
    assert res.stations is not None and len(res.stations) == 2

    out = res.save(tmp_path)
    assert out == tmp_path / csv_city.slug
    for name in ("map.html", "map.png", "cells.geojson", "uhi.tif"):
        assert (out / name).stat().st_size > 0
    assert json.loads((out / "summary.json").read_text()) == res.stats


def test_save_summary_uses_utf8(city, scene, monkeypatch, tmp_path):
    result = CityResult(city, scene, None, Mock(), Mock(), stats={"city": "Łódź"})
    write_text = Path.write_text

    # Simulate a Windows default even when the test runs on a UTF-8 system.
    def windows_write_text(path, data, encoding=None, **kwargs):
        if path.name == "summary.json" and encoding is None:
            encoding = "cp1252"
        return write_text(path, data, encoding=encoding, **kwargs)

    monkeypatch.setattr(Path, "write_text", windows_write_text)
    out = result.save(tmp_path, html=False, png=False)
    assert json.loads((out / "summary.json").read_text(encoding="utf-8")) == result.stats


def test_run_without_landcover(city, scene, monkeypatch):
    load = Mock(side_effect=RuntimeError("WorldCover unavailable"))
    monkeypatch.setattr(satellite, "load_landcover", load)

    res = run(city, with_osm=False, with_population=False)
    load.assert_called_once()
    assert res.stats["n_urban_cells"] == res.stats["n_cells"] > 0
    assert res.stats["n_hotspots"] > 0


def test_station_data_averages_by_station(csv_city):
    stations = station_data(csv_city)
    assert stations is not None and len(stations) == 2
    assert stations.set_index("station_id")["air_temp_c"].to_dict() == {"a": 22.5, "b": 31.0}


def test_station_data_keeps_unnamed_station(city, tmp_path):
    path = tmp_path / "stations.csv"
    path.write_text(
        "station_id,name,lat,lon,time,air_temp_c\n"
        "a,First,-33.45,-70.65,2025-01-10,20\n"
        "b,,-33.46,-70.66,2025-01-10,30\n"
        "c,Third,-33.47,-70.67,2025-01-10,25\n"
    )
    source = StationSource(connector="csv", options={"path": str(path)})
    stations = station_data(replace(city, stations=(source,)))
    assert stations is not None
    assert stations.set_index("station_id")["name"].to_dict() == {
        "a": "First", "b": "b", "c": "Third"
    }


def test_run_without_night_keeps_outputs_and_makes_no_modis_calls(
    city, scene, monkeypatch, tmp_path
):
    cover = xr.full_like(scene, 50, dtype="uint8")
    monkeypatch.setattr(satellite, "load_landcover", lambda city, like: cover)
    monkeypatch.setattr(
        satellite,
        "load_lst_night",
        lambda *a, **kw: pytest.fail("no debe cargar MODIS si la capa nocturna está desactivada"),
    )
    monkeypatch.setattr(
        satellite,
        "search_lst_night",
        lambda *a, **kw: pytest.fail("no debe consultar STAC de MODIS si está desactivada"),
    )

    res = run(city, with_osm=False, with_population=False)

    assert "night" not in res.stats
    assert res.uhi_night is None and res.lst_night is None
    out = res.save(tmp_path)
    assert not (out / "uhi_night.tif").exists()
    for name in ("map.html", "map.png", "cells.geojson", "uhi.tif", "summary.json"):
        assert (out / name).stat().st_size > 0


def test_run_with_night_writes_raster_and_summary_block(city, scene, monkeypatch, tmp_path):
    night_city = replace(
        city,
        analysis=replace(
            city.analysis,
            reference=ReferenceConfig(method="percentile", percentile=10),
            night=NightConfig(enabled=True, platforms=("aqua",)),
        ),
    )
    cover = xr.full_like(scene, 50, dtype="uint8")
    monkeypatch.setattr(satellite, "load_landcover", lambda city, like: cover)
    night = (scene - 5).copy()
    night.attrs.update(
        n_scenes=4,
        platform="aqua",
        source="MODIS MOD11A1/MYD11A1 v6.1 LST_Night_1km",
        native_resolution="1 km (MODIS sinusoidal, ~926.6 m)",
        native_resolution_m=926.6254331383334,
    )
    load_night = Mock(return_value=night)
    monkeypatch.setattr(satellite, "load_lst_night", load_night)

    res = run(night_city, with_osm=False, with_population=False)

    load_night.assert_called_once_with(night_city)
    assert res.uhi_night is not None and res.uhi_night.name == "uhi_night"
    block = res.stats["night"]
    assert block["platform"] == "aqua"
    assert block["platforms"] == ["aqua"]
    assert block["n_scenes"] == 4
    assert block["reference_method"] == "percentile"
    assert block["native_resolution"] == "1 km (MODIS sinusoidal, ~926.6 m)"
    assert block["native_resolution_m"] == pytest.approx(926.6254331383334)
    assert block["source"] == "MODIS MOD11A1/MYD11A1 v6.1 LST_Night_1km"
    values = res.uhi_night.values
    values = values[np.isfinite(values)]
    assert block["uhi_mean_c"] == pytest.approx(round(float(values.mean()), 2))
    assert block["uhi_p95_c"] == pytest.approx(round(float(np.percentile(values, 95)), 2))

    out = res.save(tmp_path, html=False, png=False)
    raster = out / "uhi_night.tif"
    assert raster.stat().st_size > 0
    import rasterio

    with rasterio.open(raster) as src:
        assert src.crs is not None and src.crs.to_string() == night_city.crs
        tags = src.tags()
        assert tags["platform"] == "aqua"
        assert tags["native_resolution"] == "1 km (MODIS sinusoidal, ~926.6 m)"
        assert tags["reference_method"] == "percentile"
        assert tags["source"] == "MODIS MOD11A1/MYD11A1 v6.1 LST_Night_1km"
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["night"] == block
