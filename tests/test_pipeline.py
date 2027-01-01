import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
import xarray as xr

from openuhi.config import StationSource
from openuhi.data import satellite
from openuhi.pipeline import CityResult, run, station_data


@pytest.fixture
def scene(monkeypatch, rasters):
    lst, ndvi = rasters
    monkeypatch.setattr(satellite, "load_lst", lambda city: lst)
    monkeypatch.setattr(satellite, "load_ndvi", lambda city: ndvi)
    return lst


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
