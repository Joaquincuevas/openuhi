"""Comparación de la temperatura superficial (LST) con la temperatura del aire de estaciones."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import geopandas as gpd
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


def _finite(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _raster_crs(raster: xr.DataArray, crs: str | None) -> Any:
    """CRS del ráster, o ``crs`` si el ráster no trae uno."""
    found = None
    try:
        import rioxarray  # noqa: F401

        found = raster.rio.crs
    except Exception:  # noqa: BLE001 - rioxarray es opcional en rásters sintéticos
        found = None
    if found is None and "spatial_ref" in raster.coords:
        spatial = raster.coords["spatial_ref"]
        found = spatial.attrs.get("crs_wkt") or spatial.attrs.get("spatial_ref")
    if found is None and raster.attrs.get("crs"):
        found = raster.attrs["crs"]
    return found or crs


def _nodata_values(raster: xr.DataArray) -> list[float]:
    values: list[float] = []
    for source in (raster.attrs, getattr(raster, "encoding", {}) or {}):
        for key in ("_FillValue", "nodata", "missing_value"):
            number = _finite(source.get(key)) if key in source else None
            if number is not None:
                values.append(number)
    try:
        import rioxarray  # noqa: F401

        nodata = _finite(raster.rio.nodata)
        if nodata is not None:
            values.append(nodata)
    except Exception:  # noqa: BLE001 - rioxarray no está activo en todos los rásters
        return values
    return values


def sample_pixel(raster: xr.DataArray, x: float, y: float) -> float | None:
    """LST del píxel que contiene ``(x, y)``, sin interpolar ni moverse al vecino.

    ``None`` si el punto cae fuera del ráster o el píxel es NaN, nodata o está enmascarado.
    """
    if raster.sizes.get("x", 0) < 2 or raster.sizes.get("y", 0) < 2:
        return None
    if not _inside(raster, float(x), float(y)):
        return None
    col = int(np.abs(raster.x.values - x).argmin())
    row = int(np.abs(raster.y.values - y).argmin())
    raw = raster.isel(x=col, y=row).values
    if np.ma.isMaskedArray(raw) and bool(np.ma.is_masked(raw)):
        return None
    value = _finite(np.asarray(raw).reshape(-1)[0] if np.asarray(raw).size else None)
    if value is None:
        return None
    if any(value == nodata for nodata in _nodata_values(raster)):
        return None
    return value


def _pixel_flag(mask: xr.DataArray, x: float, y: float) -> bool:
    if mask.sizes.get("x", 0) < 2 or mask.sizes.get("y", 0) < 2 or not _inside(mask, x, y):
        return False
    col = int(np.abs(mask.x.values - x).argmin())
    row = int(np.abs(mask.y.values - y).argmin())
    raw = mask.isel(x=col, y=row).values
    if np.ma.isMaskedArray(raw) and bool(np.ma.is_masked(raw)):
        return False
    value = np.asarray(raw).reshape(-1)
    if value.size == 0:
        return False
    flag = value[0]
    if isinstance(flag, (bool, np.bool_)):
        return bool(flag)
    number = _finite(flag)
    return bool(number) if number is not None else False


def _stations_in_raster_crs(
    stations: gpd.GeoDataFrame, raster: xr.DataArray, crs: str | None
) -> gpd.GeoDataFrame:
    target = _raster_crs(raster, crs)
    if target is None:
        raise ValueError("LST raster has no CRS; pass crs= (for example city.crs)")
    points = stations
    if points.crs is None:
        points = points.set_crs("EPSG:4326")
    if points.crs != target:
        points = points.to_crs(target)
    return points


def validate_stations(
    lst: xr.DataArray,
    stations: gpd.GeoDataFrame,
    crs: str | None = None,
    estimated: xr.DataArray | None = None,
) -> dict[str, float | int | list[str] | None] | None:
    """Compara la LST del píxel de cada estación con ``air_temp_c``.

    Reproyecta las estaciones al CRS del ráster (o a ``crs`` si el ráster no tiene CRS) y toma
    el píxel que contiene cada punto, sin interpolar. Descarta estaciones fuera del ráster y
    pares con aire ausente o no finito, o con LST NaN, nodata o enmascarada (incluida el agua),
    sin moverlos a un píxel vecino.

    Reutiliza ``agreement()`` y devuelve ``n``, ``mean_bias_c`` (LST − aire), ``rmse_c``,
    Pearson en ``correlation`` y ``spearman``. Con menos de 3 pares válidos devuelve ``None``.
    Si una serie es constante, las correlaciones son ``None``. Nunca incluye NaN.
    ``estimated_stations`` lista las estaciones cuyo píxel está marcado en ``estimated``.
    """
    if stations is None or stations.empty:
        return None
    points = _stations_in_raster_crs(stations, lst, crs)
    surface: list[float] = []
    air: list[float] = []
    estimated_ids: list[str] = []
    for index, row in points.iterrows():
        air_temp = _finite(row.get("air_temp_c"))
        if air_temp is None:
            continue
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        lst_value = sample_pixel(lst, float(geom.x), float(geom.y))
        if lst_value is None:
            continue
        surface.append(lst_value)
        air.append(air_temp)
        if estimated is not None and _pixel_flag(estimated, float(geom.x), float(geom.y)):
            station_id = row["station_id"] if "station_id" in row and pd.notna(row["station_id"]) else index
            estimated_ids.append(str(station_id))
    metrics = agreement(surface, air)
    if int(metrics["n"]) < MIN_PAIRS:
        return None
    return {
        "n": int(metrics["n"]),
        "mean_bias_c": _finite(metrics["mean_diff"]),
        "rmse_c": _finite(metrics["rmse"]),
        "correlation": _finite(metrics["pearson"]),
        "spearman": _finite(metrics["spearman"]),
        "estimated_stations": estimated_ids,
    }
