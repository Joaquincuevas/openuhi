import numpy as np
import pandas as pd
import pytest
import xarray as xr

from openuhi.analysis.uhi import grid_cells
from openuhi.analysis.validation import agreement, nearest_reading, sample_cell, sample_radius
from openuhi.config import AnalysisConfig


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
