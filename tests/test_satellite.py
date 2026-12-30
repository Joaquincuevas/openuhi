import logging
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import xarray as xr

from openuhi.data import satellite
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


class _FakeCatalog:
    """Catálogo STAC mínimo: registra las consultas y devuelve los items configurados."""

    def __init__(self, items=()):
        self.items = list(items)
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        items = list(self.items)
        return SimpleNamespace(item_collection=lambda: items, items=lambda: items)


def _s2_dataset(offset):
    """Escena Sentinel-2 sintética con los DN crudos de la baseline indicada."""
    red = np.array([[500, 2500, 0, 300]], dtype="float32")
    nir = np.array([[1500, 2500, 2000, 700]], dtype="float32")
    raw_red = red + offset * np.array([[1, 1, 0, 1]], dtype="float32")
    raw_nir = nir + offset
    scl = np.array([[4, 9, 6, 7]], dtype="uint8")
    return xr.Dataset(
        {
            "B04": (("time", "y", "x"), raw_red[None, ...]),
            "B08": (("time", "y", "x"), raw_nir[None, ...]),
            "SCL": (("time", "y", "x"), scl[None, ...]),
        },
        coords={"time": [0], "y": [0.0], "x": np.arange(4, dtype="float64")},
    )


def test_catalog_opens_planetary_computer_client(monkeypatch):
    sign = object()
    opened = {}

    class FakeClient:
        @staticmethod
        def open(url, modifier=None):
            opened.update(url=url, modifier=modifier)
            return "cliente"

    monkeypatch.setitem(sys.modules, "planetary_computer", SimpleNamespace(sign_inplace=sign))
    monkeypatch.setitem(sys.modules, "pystac_client", SimpleNamespace(Client=FakeClient))

    assert satellite._catalog() == "cliente"
    assert opened == {"url": satellite.STAC_URL, "modifier": sign}


def test_search_landsat_queries_stac_with_platform_and_cloud_filters(city, monkeypatch):
    items = [object(), object()]
    catalog = _FakeCatalog(items)
    monkeypatch.setattr(satellite, "_catalog", lambda: catalog)

    assert satellite.search_landsat(city) == items
    assert catalog.calls == [
        {
            "collections": ["landsat-c2-l2"],
            "bbox": city.bbox,
            "datetime": city.period.stac,
            "query": {
                "eo:cloud_cover": {"lt": city.max_cloud},
                "platform": {"in": ["landsat-8", "landsat-9"]},
            },
        }
    ]


def test_search_sentinel2_queries_stac_with_cloud_filter(city, monkeypatch):
    items = [object()]
    catalog = _FakeCatalog(items)
    monkeypatch.setattr(satellite, "_catalog", lambda: catalog)

    assert satellite.search_sentinel2(city) == items
    assert catalog.calls == [
        {
            "collections": ["sentinel-2-l2a"],
            "bbox": city.bbox,
            "datetime": city.period.stac,
            "query": {"eo:cloud_cover": {"lt": city.max_cloud}},
        }
    ]


def test_load_lst_without_scenes_raises(city, monkeypatch):
    monkeypatch.setattr("odc.stac.load", lambda *a, **kw: pytest.fail("no debe descargar nada"))

    with pytest.raises(RuntimeError, match="Sin escenas Landsat para test"):
        satellite.load_lst(city, [])


def test_load_lst_returns_celsius_cloud_masked_median(city, monkeypatch):
    items = [SimpleNamespace(properties={}) for _ in range(3)]
    clear, cloudy = 21824, (1 << 3) | 1
    celsius = np.array(
        [
            [[20.0, 30.0], [40.0, 50.0]],
            [[22.0, 32.0], [42.0, 52.0]],
            [[24.0, 34.0], [44.0, 54.0]],
        ]
    )
    dn = (celsius + KELVIN - satellite.LST_OFFSET) / satellite.LST_SCALE
    # (0, 1) está nublado en la escena 1; (1, 1) está nublado en las tres.
    qa = np.array(
        [
            [[clear, clear], [clear, cloudy]],
            [[clear, cloudy], [clear, cloudy]],
            [[clear, clear], [clear, cloudy]],
        ],
        dtype="uint16",
    )
    ds = xr.Dataset(
        {
            "lwir11": (("time", "y", "x"), dn),
            "qa_pixel": (("time", "y", "x"), qa),
        },
        coords={"time": [0, 1, 2], "y": [6310005.0, 6309975.0], "x": [345015.0, 345045.0]},
    )
    calls = []

    def fake_load(*args, **kwargs):
        calls.append((args, kwargs))
        return ds

    monkeypatch.setattr("odc.stac.load", fake_load)

    out = satellite.load_lst(city, items)

    np.testing.assert_allclose(
        out.transpose("y", "x").values, [[22.0, 32.0], [42.0, np.nan]], rtol=0, atol=1e-4
    )
    assert out.name == "lst"
    assert out.attrs["units"] == "degC"
    assert out.attrs["n_scenes"] == 3
    assert out.attrs["source"] == "Landsat 8/9 C2 L2 ST_B10"
    assert calls[0][0] == (items,)
    assert calls[0][1] == {
        "bands": ["lwir11", "qa_pixel"],
        "bbox": city.bbox,
        "crs": city.crs,
        "resolution": city.analysis.resolution,
        "groupby": "solar_day",
        "chunks": {},
    }


def test_load_ndvi_without_scenes_raises(city, monkeypatch):
    monkeypatch.setattr("odc.stac.load", lambda *a, **kw: pytest.fail("no debe descargar nada"))

    with pytest.raises(RuntimeError, match="Sin escenas Sentinel-2 para test"):
        satellite.load_ndvi(city, [])


def test_load_ndvi_applies_baseline_offset_and_masks_invalid_pixels(city, monkeypatch):
    old = SimpleNamespace(properties={"s2:processing_baseline": "03.01"})
    new = SimpleNamespace(properties={"s2:processing_baseline": "05.09"})
    items = [old, new]
    calls = []

    def fake_load(subset, **kwargs):
        offsets = {_s2_offset(item) for item in subset}
        assert len(offsets) == 1
        offset = offsets.pop()
        calls.append((subset, kwargs, offset))
        return _s2_dataset(offset)

    monkeypatch.setattr("odc.stac.load", fake_load)

    out = satellite.load_ndvi(city, items)

    # Píxel 0: SCL válido y NDVI 0.5; píxel 1: SCL nublado; píxel 2: B04 = 0; píxel 3: NDVI 0.4.
    np.testing.assert_allclose(
        out.values[0], [0.5, np.nan, np.nan, 0.4], rtol=0, atol=1e-6
    )
    assert out.name == "ndvi"
    assert out.attrs["n_scenes"] == 2
    assert out.attrs["source"] == "Sentinel-2 L2A"
    assert [(c[0], c[2]) for c in calls] == [([old], 0.0), ([new], 1000.0)]
    for _, kwargs, _ in calls:
        assert kwargs == {
            "bands": ["B04", "B08", "SCL"],
            "bbox": city.bbox,
            "crs": city.crs,
            "resolution": city.analysis.resolution,
            "groupby": "solar_day",
            "chunks": {},
            "resampling": {"SCL": "nearest", "*": "average"},
        }


def test_load_landcover_uses_latest_scene_and_mode_resampling(city, rasters, monkeypatch):
    like, _ = rasters
    old = SimpleNamespace(datetime="2020-01-01T00:00:00Z", properties={})
    latest = SimpleNamespace(datetime="2022-01-01T00:00:00Z", properties={})
    latest_alt = SimpleNamespace(datetime=None, properties={"start_datetime": "2022-01-01T00:00:00Z"})
    catalog = _FakeCatalog([old, latest, latest_alt])
    monkeypatch.setattr(satellite, "_catalog", lambda: catalog)
    data = np.array([[[10, 50], [80, 0]], [[20, 60], [70, 5]]], dtype="float32")
    ds = xr.Dataset(
        {"map": (("time", "y", "x"), data)},
        coords={"time": [0, 1], "y": [1.0, 0.0], "x": [0.0, 1.0]},
    )
    calls = []

    def fake_load(subset, **kwargs):
        calls.append((subset, kwargs))
        return ds

    monkeypatch.setattr("odc.stac.load", fake_load)

    out = satellite.load_landcover(city, like)

    assert calls[0][0] == [latest, latest_alt]
    assert calls[0][1] == {
        "bands": ["map"],
        "like": like,
        "resampling": "mode",
        "groupby": "solar_day",
        "chunks": {},
    }
    assert catalog.calls == [{"collections": ["esa-worldcover"], "bbox": city.bbox}]
    assert out.name == "landcover"
    np.testing.assert_array_equal(out.values, [[20, 60], [80, 5]])


def test_load_landcover_without_scenes_raises(city, rasters, monkeypatch):
    like, _ = rasters
    monkeypatch.setattr(satellite, "_catalog", lambda: _FakeCatalog())
    monkeypatch.setattr("odc.stac.load", lambda *a, **kw: pytest.fail("no debe descargar nada"))

    with pytest.raises(RuntimeError, match="Sin ESA WorldCover para test"):
        satellite.load_landcover(city, like)


def test_fill_lst_gaps_warns_when_emissivity_is_too_sparse(city, rasters, monkeypatch, caplog):
    truth, ndvi = rasters
    emis = xr.full_like(truth, 0.97)
    lst = truth.where(~(truth.x < truth.x[30]))
    scene = _scene(truth, emis, K8)
    keep = np.zeros(truth.shape, dtype=bool)
    keep[:5, :5] = True
    scene["emis"] = scene["emis"].where(xr.DataArray(keep, coords=truth.coords, dims=("y", "x")), -9999)
    items = [SimpleNamespace(properties={"platform": "landsat-8"})]
    monkeypatch.setattr("odc.stac.load", lambda *a, **kw: scene.expand_dims("time"))

    with caplog.at_level(logging.WARNING, logger="openuhi"):
        out, estimated = satellite.fill_lst_gaps(city, lst, ndvi, items)

    assert out is lst and estimated is None
    assert "Sin emisividad suficiente" in caplog.text


def test_align_returns_other_when_grid_matches(rasters):
    ref, other = rasters

    assert satellite.align(ref, other) is other


@pytest.mark.filterwarnings("ignore::PendingDeprecationWarning")
def test_align_reprojects_when_grid_differs():
    import rioxarray  # noqa: F401
    from rasterio.transform import from_origin

    xs = np.array([345015.0 + 30 * k for k in range(4)])
    ys = np.array([6310005.0 - 30 * k for k in range(4)])
    ref = xr.DataArray(np.ones((4, 4), dtype="float32"), coords={"y": ys, "x": xs}, dims=("y", "x"))
    ref = ref.rio.write_crs("EPSG:32719").rio.write_transform(from_origin(345000, 6310020, 30, 30))
    xs_fine = 345007.5 + 15 * np.arange(8)
    ys_fine = 6310012.5 - 15 * np.arange(8)
    other = xr.DataArray(
        np.full((8, 8), 7.0, dtype="float32"), coords={"y": ys_fine, "x": xs_fine}, dims=("y", "x")
    )
    other = other.rio.write_crs("EPSG:32719").rio.write_transform(from_origin(345000, 6310020, 15, 15))

    out = satellite.align(ref, other)

    assert out.shape == ref.shape
    np.testing.assert_allclose(out.x.values, ref.x.values)
    np.testing.assert_allclose(out.y.values, ref.y.values)
    np.testing.assert_allclose(out.values, 7.0)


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
