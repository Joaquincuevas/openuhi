"""Comparación de la temperatura superficial (LST) con la temperatura del aire de estaciones."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
import xarray as xr

MIN_PAIRS = 3


def agreement(surface: Sequence[float], air: Sequence[float]) -> dict[str, float | int | None]:
    """n, diferencia media (superficie - aire), RMSE, Pearson y Spearman de los pares completos.

    Con menos de 3 pares las métricas son ``None``. Las correlaciones también lo son si una de
    las dos series no varía, porque no están definidas.
    """
    pairs = pd.DataFrame({"surface": surface, "air": air}, dtype="float64").dropna()
    out: dict[str, float | int | None] = {
        "n": len(pairs), "mean_diff": None, "rmse": None, "pearson": None, "spearman": None,
    }
    if len(pairs) < MIN_PAIRS:
        return out
    diff = pairs["surface"] - pairs["air"]
    out["mean_diff"] = float(diff.mean())
    out["rmse"] = float(np.sqrt((diff**2).mean()))
    if (pairs.nunique() > 1).all():
        ranks = pairs.rank()
        out["pearson"] = float(np.corrcoef(pairs["surface"], pairs["air"])[0, 1])
        out["spearman"] = float(np.corrcoef(ranks["surface"], ranks["air"])[0, 1])
    return out


def _inside(raster: xr.DataArray, x: float, y: float) -> bool:
    xs, ys = raster.x.values, raster.y.values
    half_x, half_y = abs(xs[1] - xs[0]) / 2, abs(ys[1] - ys[0]) / 2
    return bool(
        xs.min() - half_x <= x <= xs.max() + half_x and ys.min() - half_y <= y <= ys.max() + half_y
    )


def sample_radius(raster: xr.DataArray, x: float, y: float, radius: float = 100.0) -> float | None:
    """Mediana de los píxeles válidos cuyo centro está a ``radius`` m o menos del punto.

    ``None`` si el punto cae fuera del ráster o no hay píxeles válidos.
    """
    if not _inside(raster, x, y):
        return None
    near = (raster.x - x) ** 2 + (raster.y - y) ** 2 <= radius**2
    values = raster.where(near).values
    values = values[np.isfinite(values)]
    return float(np.median(values)) if values.size else None


def sample_cell(
    raster: xr.DataArray, x: float, y: float, grid_size: float = 250.0, resolution: float = 30.0
) -> float | None:
    """Media de los píxeles válidos de la celda que contiene el punto, con la grilla de ``uhi.grid_cells``.

    ``None`` si el punto cae fuera de la grilla o la celda no tiene píxeles válidos.
    """
    k = max(1, round(grid_size / resolution))
    if not _inside(raster, x, y):
        return None
    col = int(np.abs(raster.x.values - x).argmin()) // k
    row = int(np.abs(raster.y.values - y).argmin()) // k
    if col >= raster.sizes["x"] // k or row >= raster.sizes["y"] // k:  # borde que el mapa recorta
        return None
    values = raster.transpose("y", "x").values[row * k : (row + 1) * k, col * k : (col + 1) * k]
    values = values[np.isfinite(values)]
    return float(values.mean()) if values.size else None


def nearest_reading(
    readings: pd.Series, when: pd.Timestamp, max_minutes: float = 30.0
) -> tuple[pd.Timestamp, float] | None:
    """Lectura válida más cercana a ``when``, o ``None`` si ninguna está a ``max_minutes`` o menos."""
    readings = readings.dropna()
    if readings.empty:
        return None
    gap = np.abs(readings.index - when)
    i = int(gap.argmin())
    if gap[i] > pd.Timedelta(minutes=max_minutes):
        return None
    return readings.index[i], float(readings.iloc[i])
