import datetime as dt

import numpy as np
import pytest
import xarray as xr

from openuhi.config import CityConfig, Period


@pytest.fixture
def city():
    return CityConfig(
        name="Test", slug="test", country="CL", bbox=(-70.70, -33.50, -70.60, -33.40),
        crs="EPSG:32719", period=Period(dt.date(2025, 1, 1), dt.date(2025, 2, 1)),
    )


@pytest.fixture
def rasters():
    """LST con un núcleo caliente central y NDVI inverso (vegetación fría en bordes)."""
    rng = np.random.default_rng(0)
    n = 90
    x = 345_000 + np.arange(n) * 30.0
    y = 6_310_000 - np.arange(n) * 30.0
    yy, xx = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, n), indexing="ij")
    core = np.exp(-(xx**2 + yy**2) / 0.08)
    lst = 30 + 12 * core + rng.normal(0, 0.3, (n, n))
    ndvi = 0.7 - 0.6 * core
    coords = {"y": y, "x": x}
    return (
        xr.DataArray(lst, coords, ("y", "x"), name="lst", attrs={"n_scenes": 3}),
        xr.DataArray(ndvi, coords, ("y", "x"), name="ndvi"),
    )
