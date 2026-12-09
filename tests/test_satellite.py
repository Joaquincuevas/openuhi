import numpy as np
import xarray as xr

from openuhi.data.satellite import dn_to_celsius, landsat_qa_mask, ndvi_from_bands


def test_dn_to_celsius():
    t = dn_to_celsius(xr.DataArray([0, 44000]))
    assert np.isnan(t[0]) and abs(float(t[1]) - (44000 * 0.00341802 + 149 - 273.15)) < 1e-6


def test_qa_mask():
    clear, cloud, shadow = 21824, 1 << 3 | 1, 1 << 4 | 1
    m = landsat_qa_mask(xr.DataArray([clear, cloud, shadow, 0]))
    assert m.values.tolist() == [True, False, False, False]


def test_ndvi_offset():
    v = ndvi_from_bands(xr.DataArray([1000 + 500]), xr.DataArray([1000 + 1500]), offset=1000)
    assert abs(float(v[0]) - 0.5) < 1e-6
