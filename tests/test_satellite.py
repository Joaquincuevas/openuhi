from types import SimpleNamespace

import numpy as np
import pytest
import xarray as xr

from openuhi.data.satellite import (
    KELVIN,
    _s2_offset,
    dn_to_celsius,
    emissivity_by_ndvi,
    fill_lst_gaps,
    landsat_qa_mask,
    lst_from_radiance,
    ndvi_from_bands,
)
from openuhi.pipeline import analyze

K8 = (774.8853, 1321.0789)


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


@pytest.mark.parametrize(
    ("properties", "expected"),
    [
        ({"s2:processing_baseline": "05.09"}, 1000),
        ({"s2:processing_baseline": "04.00"}, 1000),
        ({"s2:processing_baseline": "03.01"}, 0.0),
        ({"s2:processing_baseline": "abc"}, 0.0),
        ({}, 0.0),
    ],
)
def test_s2_offset(properties, expected):
    item = SimpleNamespace(properties=properties)

    assert _s2_offset(item) == expected


def _scene(lst, emis, k):
    """Bandas intermedias (DN) que daría Landsat para esa temperatura y emisividad."""
    tau, up, down = 0.8, 1.5, 2.5
    surface = k[0] / (np.exp(k[1] / (lst + KELVIN)) - 1)
    trad = (emis * surface + (1 - emis) * down) * tau + up
    bands = {"trad": trad / 1e-3, "atran": trad * 0 + tau / 1e-4, "urad": trad * 0 + up / 1e-3,
             "drad": trad * 0 + down / 1e-3, "emis": emis / 1e-4, "qa_pixel": trad * 0 + 21824}
    return xr.Dataset(bands)


def test_lst_from_radiance_recovers_the_temperature(rasters):
    lst, _ = rasters
    emis = xr.full_like(lst, 0.97)
    assert np.allclose(lst_from_radiance(_scene(lst, emis, K8), emis, *K8), lst, atol=1e-6)


def test_emissivity_by_ndvi_uses_pixels_with_similar_vegetation(rasters):
    _, ndvi = rasters
    emis = xr.where(ndvi > 0.5, 0.985, 0.965).where(ndvi.x > ndvi.x[30])
    model = emissivity_by_ndvi(emis, ndvi)
    assert float(model.where(ndvi > 0.6).median()) == pytest.approx(0.985)
    assert float(model.where(ndvi < 0.4).median()) == pytest.approx(0.965)
    assert not model.isnull().any()


def test_fill_lst_gaps_estimates_only_the_missing_pixels(city, rasters, monkeypatch):
    truth, ndvi = rasters
    emis = xr.full_like(truth, 0.97)
    gap = truth.x < truth.x[30]
    lst = truth.where(~gap)
    scene = _scene(truth, emis, K8)
    scene["emis"] = scene["emis"].where(~gap, -9999)
    monkeypatch.setattr("odc.stac.load", lambda *a, **kw: scene.expand_dims("time"))
    items = [SimpleNamespace(properties={"platform": "landsat-8"})]

    out, estimated = fill_lst_gaps(city, lst, ndvi, items)
    assert np.allclose(out, truth, atol=0.01)
    assert estimated.values.tolist() == lst.isnull().values.tolist()
    assert out.attrs["n_scenes"] == 3 and out.attrs["gap_rmse_c"] < 0.01

    res = analyze(city, out, ndvi, estimated=estimated)
    assert res.stats["estimated_frac"] == pytest.approx(1 / 3, abs=0.01)
    assert set(res.cells.loc[res.cells.estimated_frac > 0, "geometry"].centroid.x < float(truth.x[33])) == {True}


def test_fill_lst_gaps_leaves_complete_scenes_alone(city, rasters, monkeypatch):
    lst, ndvi = rasters
    monkeypatch.setattr("odc.stac.load", lambda *a, **kw: pytest.fail("no debe descargar nada"))
    out, estimated = fill_lst_gaps(city, lst, ndvi, [])
    assert out is lst and estimated is None
