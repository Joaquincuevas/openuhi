import json
from dataclasses import replace

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rioxarray  # noqa: F401
import xarray as xr
from shapely.geometry import Point

from openuhi.analysis.uhi import grid_cells
from openuhi.analysis.validation import (
    agreement,
    nearest_reading,
    sample_cell,
    sample_pixel,
    sample_radius,
    validate_stations,
)
from openuhi.config import AnalysisConfig, StationSource
from openuhi.pipeline import analyze


def test_perfect_relation_gives_one():
    air = [18.0, 20.0, 25.0, 30.0]
    m = agreement([t + 10 for t in air], air)
    assert m["n"] == 4
    assert m["mean_diff"] == pytest.approx(10)
    assert m["rmse"] == pytest.approx(10)
    assert m["pearson"] == pytest.approx(1)
    assert m["spearman"] == pytest.approx(1)


def test_metrics_on_known_values():
    m = agreement([1, 2, 3, 100], [2, 1, 3, 4])
    assert m["mean_diff"] == pytest.approx(24)
    assert m["rmse"] == pytest.approx(np.sqrt((1 + 1 + 0 + 96**2) / 4))
    assert m["spearman"] == pytest.approx(0.8)
    assert m["pearson"] == pytest.approx(np.corrcoef([1, 2, 3, 100], [2, 1, 3, 4])[0, 1])


def test_fewer_than_three_complete_pairs_gives_none():
    m = agreement([30, 31, None, 33], [20, 21, 22, np.nan])
    assert m == {"n": 2, "mean_diff": None, "rmse": None, "pearson": None, "spearman": None}
    assert agreement([], [])["n"] == 0


def test_constant_series_has_no_correlation():
    m = agreement([30, 31, 32], [20, 20, 20])
    assert m["mean_diff"] == pytest.approx(11)
    assert m["pearson"] is None and m["spearman"] is None


def test_points_outside_the_raster_are_ignored(rasters):
    lst, _ = rasters
    x, y = float(lst.x[0]) - 50, float(lst.y[10])  # a menos de 100 m del borde, pero fuera
    assert sample_radius(lst, x, y) is None
    assert sample_cell(lst, x, y) is None


def test_radius_uses_the_median_of_valid_pixels():
    c = np.arange(11) * 30.0
    values = np.full((11, 11), 40.0)
    values[5, 5] = 90.0  # un píxel extremo no mueve la mediana
    values[5, 6] = np.nan
    values[0, 0] = -99.0  # fuera del radio
    r = xr.DataArray(values, {"y": c[::-1], "x": c}, ("y", "x"))
    assert sample_radius(r, 150, 150) == 40.0
    assert sample_radius(r.where(False), 150, 150) is None


def test_cell_matches_the_map_grid(rasters):
    lst, ndvi = rasters
    cells = grid_cells(lst, ndvi, lst - 30, AnalysisConfig(), "EPSG:32719")
    cell = cells.iloc[17]
    p = cell.geometry.centroid
    assert sample_cell(lst, p.x + 100, p.y - 100) == pytest.approx(cell["lst"])
    # 90 píxeles / 8 deja un borde que el mapa recorta
    assert sample_cell(lst, float(lst.x[-1]), float(lst.y[0])) is None


def test_nearest_reading_within_thirty_minutes():
    air = pd.Series(
        [20.0, 21.0, np.nan],
        index=pd.to_datetime(["2025-01-15 14:00", "2025-01-15 15:00", "2025-01-15 16:00"], utc=True),
    )
    when, value = nearest_reading(air, pd.Timestamp("2025-01-15 14:33", tz="UTC"))
    assert (when.hour, value) == (15, 21.0)
    assert nearest_reading(air, pd.Timestamp("2025-01-15 15:45", tz="UTC")) is None
    assert nearest_reading(air.iloc[:0], pd.Timestamp("2025-01-15 15:00", tz="UTC")) is None


def _points(rows, crs):
    return gpd.GeoDataFrame(
        rows,
        geometry=[Point(row["x"], row["y"]) for row in rows],
        crs=crs,
    )


def _lonlat(x, y, crs="EPSG:32719"):
    point = gpd.GeoSeries([Point(x, y)], crs=crs).to_crs("EPSG:4326").iloc[0]
    return float(point.x), float(point.y)


def test_validate_stations_exact_metrics(rasters):
    lst, _ = rasters
    pixels = [(10, 10, 20.0), (20, 30, 22.0), (40, 40, 24.0), (60, 50, 28.0)]
    rows = []
    surface = []
    air = []
    for i, (col, row, temp) in enumerate(pixels):
        x, y = float(lst.x[col]), float(lst.y[row])
        rows.append({"station_id": f"s{i}", "air_temp_c": temp, "x": x, "y": y})
        surface.append(float(lst.isel(x=col, y=row)))
        air.append(temp)
    result = validate_stations(lst, _points(rows, "EPSG:32719"), crs="EPSG:32719")
    expected = agreement(surface, air)
    assert result is not None
    assert result["n"] == 4
    assert result["mean_bias_c"] == pytest.approx(expected["mean_diff"])
    assert result["rmse_c"] == pytest.approx(expected["rmse"])
    assert result["correlation"] == pytest.approx(expected["pearson"])
    assert result["spearman"] == pytest.approx(expected["spearman"])
    assert result["estimated_stations"] == []
    encoded = json.dumps(result)
    assert "NaN" not in encoded and "Infinity" not in encoded


def test_validate_stations_fewer_than_three_returns_none(rasters):
    lst, _ = rasters
    rows = [
        {"station_id": "a", "air_temp_c": 20.0, "x": float(lst.x[10]), "y": float(lst.y[10])},
        {"station_id": "b", "air_temp_c": 21.0, "x": float(lst.x[20]), "y": float(lst.y[20])},
        {"station_id": "c", "air_temp_c": np.nan, "x": float(lst.x[30]), "y": float(lst.y[30])},
    ]
    assert validate_stations(lst, _points(rows, "EPSG:32719"), crs="EPSG:32719") is None


def test_validate_stations_constant_values_have_null_correlation(rasters):
    lst, _ = rasters
    rows = []
    for i, (col, row) in enumerate([(10, 10), (20, 20), (30, 30)]):
        rows.append({
            "station_id": f"s{i}", "air_temp_c": 20.0,
            "x": float(lst.x[col]), "y": float(lst.y[row]),
        })
    result = validate_stations(lst, _points(rows, "EPSG:32719"), crs="EPSG:32719")
    assert result is not None and result["n"] == 3
    assert result["correlation"] is None and result["spearman"] is None
    encoded = json.dumps(result)
    assert "NaN" not in encoded
    assert json.loads(encoded)["correlation"] is None


def test_invalid_and_out_of_bounds_stations_are_dropped_without_shift(rasters):
    lst, _ = rasters
    dirty = lst.copy()
    dirty[10, 10] = np.nan
    dirty[11, 11] = 99.0  # vecino válido: no debe usarse
    dirty.attrs["nodata"] = -9999.0
    dirty[20, 20] = -9999.0
    masked = dirty.where(dirty < 90)  # enmascara el 99 del vecino y deja NaN
    rows = [
        {"station_id": "nan", "air_temp_c": 20.0, "x": float(lst.x[10]), "y": float(lst.y[10])},
        {"station_id": "nodata", "air_temp_c": 21.0, "x": float(lst.x[20]), "y": float(lst.y[20])},
        {"station_id": "mask", "air_temp_c": 22.0, "x": float(lst.x[11]), "y": float(lst.y[11])},
        {
            "station_id": "out", "air_temp_c": 23.0,
            "x": float(lst.x[0]) - 50, "y": float(lst.y[10]),
        },
        {"station_id": "ok1", "air_temp_c": 24.0, "x": float(lst.x[40]), "y": float(lst.y[40])},
        {"station_id": "ok2", "air_temp_c": 25.0, "x": float(lst.x[50]), "y": float(lst.y[50])},
        {"station_id": "ok3", "air_temp_c": 26.0, "x": float(lst.x[60]), "y": float(lst.y[60])},
    ]
    assert sample_pixel(masked, float(lst.x[10]), float(lst.y[10])) is None
    assert sample_pixel(dirty, float(lst.x[20]), float(lst.y[20])) is None
    result = validate_stations(masked, _points(rows, "EPSG:32719"), crs="EPSG:32719")
    assert result is not None and result["n"] == 3
    surface = [float(masked.isel(x=c, y=r)) for c, r in [(40, 40), (50, 50), (60, 60)]]
    expected = agreement(surface, [24.0, 25.0, 26.0])
    assert result["mean_bias_c"] == pytest.approx(expected["mean_diff"])
    # El píxel NaN no toma el 99 del vecino
    assert sample_pixel(dirty, float(lst.x[10]), float(lst.y[10])) is None


def test_validate_stations_reprojects_from_epsg4326(rasters):
    lst, _ = rasters
    lst = lst.rio.write_crs("EPSG:32719")
    rows = []
    surface, air = [], []
    for i, (col, row, temp) in enumerate([(15, 15, 21.0), (25, 35, 23.0), (45, 45, 27.0)]):
        lon, lat = _lonlat(float(lst.x[col]), float(lst.y[row]))
        rows.append({"station_id": f"s{i}", "air_temp_c": temp, "x": lon, "y": lat})
        surface.append(float(lst.isel(x=col, y=row)))
        air.append(temp)
    result = validate_stations(lst, _points(rows, "EPSG:4326"))
    expected = agreement(surface, air)
    assert result is not None and result["n"] == 3
    assert result["mean_bias_c"] == pytest.approx(expected["mean_diff"])
    assert result["correlation"] == pytest.approx(expected["pearson"])


def test_validate_stations_uses_fallback_crs_when_raster_has_none(rasters):
    lst, _ = rasters
    rows = []
    for i, (col, row, temp) in enumerate([(12, 18, 19.0), (22, 28, 22.0), (32, 38, 26.0)]):
        lon, lat = _lonlat(float(lst.x[col]), float(lst.y[row]))
        rows.append({"station_id": f"s{i}", "air_temp_c": temp, "x": lon, "y": lat})
    result = validate_stations(lst, _points(rows, "EPSG:4326"), crs="EPSG:32719")
    assert result is not None and result["n"] == 3
    with pytest.raises(ValueError, match="no CRS"):
        validate_stations(lst, _points(rows, "EPSG:4326"))


def test_validate_stations_flags_estimated_pixels(rasters):
    lst, _ = rasters
    estimated = xr.zeros_like(lst, dtype=bool)
    estimated[10, 10] = True
    rows = [
        {"station_id": "gap", "air_temp_c": 20.0, "x": float(lst.x[10]), "y": float(lst.y[10])},
        {"station_id": "ok1", "air_temp_c": 21.0, "x": float(lst.x[20]), "y": float(lst.y[20])},
        {"station_id": "ok2", "air_temp_c": 22.0, "x": float(lst.x[30]), "y": float(lst.y[30])},
    ]
    result = validate_stations(
        lst, _points(rows, "EPSG:32719"), crs="EPSG:32719", estimated=estimated
    )
    assert result is not None
    assert result["estimated_stations"] == ["gap"]


def _csv_city(city, tmp_path, rows):
    path = tmp_path / "stations.csv"
    path.write_text("station_id,lat,lon,time,air_temp_c\n" + rows)
    return replace(city, stations=(StationSource(connector="csv", options={"path": str(path)}),))


def test_pipeline_omits_validation_without_stations(city, rasters, tmp_path):
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    assert "validation" not in res.stats
    out = res.save(tmp_path, html=False, png=False)
    text = (out / "summary.json").read_text(encoding="utf-8")
    assert "validation" not in text
    assert "NaN" not in text
    assert json.loads(text) == res.stats


def test_pipeline_validation_null_when_fewer_than_three_matches(city, rasters, tmp_path):
    lst, ndvi = rasters
    city = _csv_city(
        city, tmp_path,
        "a,-33.45,-70.65,2025-01-10,20\n"
        "b,-33.46,-70.66,2025-01-10,21\n",
    )
    res = analyze(city, lst, ndvi, with_stations=True)
    assert res.stations is not None and len(res.stations) == 2
    assert "validation" in res.stats and res.stats["validation"] is None
    out = res.save(tmp_path / "out", html=False, png=False)
    payload = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert payload["validation"] is None
    assert "NaN" not in (out / "summary.json").read_text(encoding="utf-8")


def test_pipeline_adds_validation_when_stations_match(city, rasters, tmp_path, monkeypatch):
    lst, ndvi = rasters
    rows = []
    for i, (col, row, temp) in enumerate([(10, 10, 20.0), (25, 25, 22.0), (40, 40, 25.0)]):
        lon, lat = _lonlat(float(lst.x[col]), float(lst.y[row]))
        rows.append(f"s{i},{lat},{lon},2025-01-10,{temp}\n")
    city = _csv_city(city, tmp_path, "".join(rows))
    stations = _points(
        [
            {
                "station_id": f"s{i}",
                "name": f"s{i}",
                "air_temp_c": temp,
                "x": lon,
                "y": lat,
            }
            for i, (col, row, temp) in enumerate([(10, 10, 20.0), (25, 25, 22.0), (40, 40, 25.0)])
            for lon, lat in [_lonlat(float(lst.x[col]), float(lst.y[row]))]
        ],
        "EPSG:4326",
    )
    monkeypatch.setattr("openuhi.pipeline.station_data", lambda _city: stations)
    res = analyze(city, lst, ndvi, with_stations=True)
    validation = res.stats["validation"]
    assert validation is not None and validation["n"] == 3
    surface = [float(lst.isel(x=c, y=r)) for c, r in [(10, 10), (25, 25), (40, 40)]]
    expected = agreement(surface, [20.0, 22.0, 25.0])
    assert validation["mean_bias_c"] == pytest.approx(expected["mean_diff"])
    assert validation["rmse_c"] == pytest.approx(expected["rmse"])
    assert validation["correlation"] == pytest.approx(expected["pearson"])
    assert validation["spearman"] == pytest.approx(expected["spearman"])
    out = res.save(tmp_path / "out", html=False, png=False)
    text = (out / "summary.json").read_text(encoding="utf-8")
    assert "NaN" not in text
    assert json.loads(text)["validation"]["n"] == 3
