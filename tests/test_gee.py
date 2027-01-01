import datetime as dt
import json
import logging
import os
import sys
import types
from dataclasses import dataclass, replace

import numpy as np
import pytest
import xarray as xr
from affine import Affine
from rasterio.io import MemoryFile

from openuhi.config import CityConfig, load_city
from openuhi.data import gee, satellite
from openuhi.data import satellite as S

K8 = (774.8853, 1321.0789)
K9 = (799.0284, 1329.2405)


def _clean_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith("OPENUHI_GEE_"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def clean_gee_env(monkeypatch):
    _clean_env(monkeypatch)


def _ms(value):
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        value = dt.datetime(value.year, value.month, value.day, 12, tzinfo=dt.UTC)
    elif isinstance(value, dt.datetime) and value.tzinfo is None:
        value = value.replace(tzinfo=dt.UTC)
    return int(value.timestamp() * 1000)


def _scene(index, when, bands, *, dtype=np.float64, footprint=None, **props):
    if isinstance(bands, dict):
        names = list(bands)
        values = np.stack([np.asarray(bands[name], dtype="float64") for name in names])
    else:
        names = props.pop("band_names")
        values = np.asarray(bands, dtype="float64")
        if values.ndim == 2:
            values = values[None, ...]
    props["system:index"] = index
    props["system:time_start"] = _ms(when)
    spec = {
        "index": index,
        "bands": values,
        "band_names": names,
        "dtype": dtype,
        "props": props,
    }
    if footprint is not None:
        spec["footprint"] = np.asarray(footprint, dtype=bool)
    return spec


class FakeCredentials:
    def __init__(self, *, email=None, key_file=None, key_data=None):
        self.email = email
        self.key_file = key_file
        self.key_data = key_data

    def __repr__(self):
        return f"FakeCredentials(email={self.email!r})"


@dataclass(frozen=True)
class FakeGeometry:
    coords: tuple


class FakeFilter:
    def __init__(self, name, value):
        self.name = name
        self.value = value

    @staticmethod
    def lt(name, value):
        return FakeFilter(name, value)


class FakeReducer:
    def __init__(self, name):
        self.name = name

    @staticmethod
    def mean():
        return FakeReducer("mean")

    @staticmethod
    def mode():
        return FakeReducer("mode")


class FakeImage:
    def __init__(
        self,
        values,
        *,
        valid=None,
        footprint=None,
        band_names=None,
        dtype=np.float64,
        props=None,
        ee=None,
        asset_id=None,
    ):
        arr = np.asarray(values, dtype="float64")
        if arr.ndim == 2:
            arr = arr[None, ...]
        self.values = arr
        if footprint is None:
            self.footprint = np.ones(arr.shape[1:], dtype=bool)
        else:
            self.footprint = np.asarray(footprint, dtype=bool)
        if valid is None:
            self.valid = np.broadcast_to(self.footprint, arr.shape).copy()
        else:
            self.valid = np.asarray(valid, dtype=bool) & np.broadcast_to(
                self.footprint, arr.shape
            )
        self.band_names = list(band_names) if band_names is not None else [
            f"b{i}" for i in range(arr.shape[0])
        ]
        self.dtype = np.dtype(dtype)
        self.props = props or {}
        self.ee = ee
        self.asset_id = asset_id

    def _new(self, values, *, valid=None, names=None, dtype=None, footprint=None):
        arr = np.asarray(values, dtype="float64")
        return FakeImage(
            arr,
            valid=self.valid if valid is None else valid,
            footprint=self.footprint if footprint is None else footprint,
            band_names=self.band_names if names is None else names,
            dtype=self.dtype if dtype is None else dtype,
            props=self.props,
            ee=self.ee,
            asset_id=self.asset_id,
        )

    def _align(self, other):
        if not isinstance(other, FakeImage):
            return None
        if len(other.band_names) == len(self.band_names):
            return other
        if len(other.band_names) == 1 and len(self.band_names) > 1:
            shape = (len(self.band_names),) + other.values.shape[1:]
            return FakeImage(
                np.broadcast_to(other.values, shape),
                valid=np.broadcast_to(other.valid, shape),
                footprint=other.footprint,
                band_names=self.band_names,
                dtype=other.dtype,
                ee=self.ee,
            )
        if len(self.band_names) == 1 and len(other.band_names) > 1:
            shape = (len(other.band_names),) + self.values.shape[1:]
            return FakeImage(
                np.broadcast_to(self.values, shape),
                valid=np.broadcast_to(self.valid, shape),
                footprint=self.footprint,
                band_names=other.band_names,
                dtype=self.dtype,
                ee=self.ee,
            )
        raise AssertionError(f"Band mismatch: {self.band_names} vs {other.band_names}")

    def _binary(self, other, func, *, bool_result=False):
        if isinstance(other, FakeImage):
            lhs = self
            rhs = self._align(other)
            if lhs.values.shape != rhs.values.shape:
                lhs, rhs = rhs, lhs
            ok = lhs.valid & rhs.valid
            values = func(lhs.values, rhs.values)
            names = lhs.band_names
        else:
            ok = self.valid
            values = func(self.values, other)
            names = self.band_names
        values = np.asarray(values, dtype="float64")
        values = np.where(ok, values, 0.0)
        dtype = np.float64 if (isinstance(other, FakeImage) or bool_result) else self.dtype
        return self._new(values, valid=ok, names=names, dtype=dtype)

    def select(self, selectors=None, names=None, *args):
        if isinstance(selectors, str):
            selectors = [selectors]
        selectors = list(selectors or args)
        if not selectors:
            raise AssertionError("empty select")
        indices = []
        for selector in selectors:
            if isinstance(selector, int):
                indices.append(selector)
            else:
                indices.append(self.band_names.index(selector))
        out_names = [self.band_names[i] for i in indices]
        if names is not None:
            out_names = list(names)
        return FakeImage(
            self.values[indices],
            valid=self.valid[indices],
            footprint=self.footprint,
            band_names=out_names,
            dtype=self.dtype,
            props=self.props,
            ee=self.ee,
            asset_id=self.asset_id,
        )

    def rename(self, names, *args):
        if args or isinstance(names, str):
            new_names = [names, *args]
        else:
            new_names = list(names)
        if len(new_names) != len(self.band_names):
            raise AssertionError("rename length mismatch")
        return self._new(self.values, names=new_names)

    def addBands(self, srcImg, names=None, overwrite=None):
        del names, overwrite
        if srcImg.values.shape[1:] != self.values.shape[1:]:
            raise AssertionError("spatial mismatch in addBands")
        values = np.concatenate([self.values, srcImg.values], axis=0)
        valid = np.concatenate([self.valid, srcImg.valid], axis=0)
        dtype = (
            self.dtype
            if np.dtype(self.dtype) == np.dtype(srcImg.dtype)
            else np.float64
        )
        return self._new(
            values,
            valid=valid,
            names=self.band_names + srcImg.band_names,
            dtype=dtype,
        )

    def updateMask(self, mask):
        if mask.values.shape[0] == 1 and len(self.band_names) > 1:
            shape = self.values.shape
            mask_valid = np.broadcast_to(mask.valid, shape)
            mask_values = np.broadcast_to(mask.values, shape)
        else:
            mask_valid = mask.valid
            mask_values = mask.values
        valid = self.valid & mask_valid & (mask_values != 0)
        return self._new(self.values, valid=valid)

    def unmask(self, value=None, sameFootprint=None):
        if self.ee is not None:
            self.ee.unmask_calls.append(sameFootprint)
        if isinstance(value, FakeImage):
            other = self._align(value)
            values = np.where(self.valid, self.values, other.values)
            valid = self.valid | other.valid
            if sameFootprint is False:
                footprint = self.footprint | other.footprint
            else:
                footprint = self.footprint
                valid = valid & np.broadcast_to(footprint, valid.shape)
            return self._new(
                values, valid=valid, dtype=np.float64, footprint=footprint
            )
        fill = 0.0 if value is None else float(value)
        values = np.where(self.valid, self.values, fill)
        if sameFootprint is False:
            footprint = np.ones_like(self.footprint, dtype=bool)
            valid = np.broadcast_to(footprint, self.valid.shape).copy()
        else:
            footprint = self.footprint
            valid = np.broadcast_to(footprint, self.valid.shape).copy()
        return self._new(values, valid=valid, footprint=footprint)

    def multiply(self, other):
        return self._binary(other, np.multiply)

    def add(self, other):
        return self._binary(other, np.add)

    def subtract(self, other):
        return self._binary(other, np.subtract)

    def divide(self, other):
        with np.errstate(divide="ignore", invalid="ignore"):
            return self._binary(other, np.divide)

    def _compare(self, other, func):
        result = self._binary(other, lambda a, b: func(a, b).astype("float64"),
                              bool_result=True)
        return result

    def gt(self, other):
        return self._compare(other, np.greater)

    def gte(self, other):
        return self._compare(other, np.greater_equal)

    def lt(self, other):
        return self._compare(other, np.less)

    def lte(self, other):
        return self._compare(other, np.less_equal)

    def eq(self, other):
        return self._compare(other, np.equal)

    def neq(self, other):
        return self._compare(other, np.not_equal)

    def And(self, other):
        return self._binary(other, lambda a, b: ((a != 0) & (b != 0)).astype("float64"),
                            bool_result=True)

    def Or(self, other):
        return self._binary(other, lambda a, b: ((a != 0) | (b != 0)).astype("float64"),
                            bool_result=True)

    def bitwiseAnd(self, other):
        if isinstance(other, FakeImage):
            lhs = self
            rhs = self._align(other)
            ok = lhs.valid & rhs.valid
            values = np.bitwise_and(
                lhs.values.astype("int64"), rhs.values.astype("int64")
            ).astype("float64")
        else:
            ok = self.valid
            values = np.bitwise_and(
                self.values.astype("int64"), int(other)
            ).astype("float64")
        return self._new(np.where(ok, values, 0.0), valid=ok)

    def clamp(self, low, high):
        return self._new(np.clip(self.values, low, high))

    def toInt32(self):
        return self._new(np.trunc(self.values), dtype=np.int32)

    def toFloat(self):
        return self._new(self.values, dtype=np.float64)

    def toUint8(self):
        return self._new(np.round(self.values), dtype=np.uint8)

    def reduceResolution(self, reducer, bestEffort=None, maxPixels=None):
        if self.ee is not None:
            self.ee.reducer_calls.append((reducer.name, tuple(self.band_names)))
            self.ee.reduction_calls.append(
                {
                    "reducer": reducer.name,
                    "bands": tuple(self.band_names),
                    "bestEffort": bestEffort,
                    "maxPixels": maxPixels,
                }
            )
        return self._new(self.values)

    def clip(self, geometry):
        del geometry
        return self._new(self.values)

    def resample(self, mode=None):
        del mode
        return self._new(self.values)


class FakeNumber:
    def __init__(self, value):
        self.value = value

    def getInfo(self):
        return self.value


class FakeList:
    def __init__(self, values):
        self.values = values

    def getInfo(self):
        return list(self.values)


class FakeImageCollection:
    def __init__(self, ee, images=None, asset_id=None):
        self.ee = ee
        self.images = list(images or [])
        self.asset_id = asset_id

    def _clone(self, images):
        return FakeImageCollection(self.ee, images=images, asset_id=self.asset_id)

    def filterBounds(self, geometry):
        self.ee.filter_calls.append((self.asset_id, "filterBounds", geometry))
        return self._clone(self.images)

    def filterDate(self, start, end=None):
        self.ee.filter_calls.append((self.asset_id, "filterDate", (start, end)))
        start_dt = dt.datetime.fromisoformat(str(start)).replace(tzinfo=dt.UTC)
        end_dt = dt.datetime.fromisoformat(str(end)).replace(tzinfo=dt.UTC)
        kept = []
        for image in self.images:
            timestamp = image.props.get("system:time_start")
            if timestamp is None:
                kept.append(image)
                continue
            instant = dt.datetime.fromtimestamp(float(timestamp) / 1000.0, tz=dt.UTC)
            if start_dt <= instant < end_dt:
                kept.append(image)
        return self._clone(kept)

    def filter(self, filt):
        self.ee.filter_calls.append((self.asset_id, "filter", filt))
        kept = []
        for image in self.images:
            if filt.name not in image.props:
                continue
            if float(image.props[filt.name]) < float(filt.value):
                kept.append(image)
        return self._clone(kept)

    def merge(self, other):
        self.ee.merge_calls.append((self.asset_id, other.asset_id))
        merged_id = f"{self.asset_id}|{other.asset_id}"
        return FakeImageCollection(
            self.ee, images=self.images + other.images, asset_id=merged_id
        )

    def size(self):
        return FakeNumber(len(self.images))

    def aggregate_array(self, prop):
        return FakeList([image.props.get(prop) for image in self.images])

    def first(self):
        if not self.images:
            raise AssertionError("empty collection")
        return self.images[0]

    def median(self):
        if not self.images:
            raise AssertionError("median of empty collection")
        names = self.images[0].band_names
        values = np.stack(
            [
                np.where(image.valid, image.values, np.nan)
                for image in self.images
            ],
            axis=0,
        )
        valid_stack = np.stack([image.valid for image in self.images], axis=0)
        with np.errstate(all="ignore"):
            median = np.nanmedian(values, axis=0)
        valid = np.any(valid_stack, axis=0)
        median = np.where(valid, np.nan_to_num(median), 0.0)
        return FakeImage(
            median,
            valid=valid,
            band_names=names,
            dtype=np.float64,
            ee=self.ee,
        )

    def map(self, func, dropNulls=None):
        del dropNulls
        return self._clone([func(image) for image in self.images])


class FakeData:
    def __init__(self, ee):
        self.ee = ee

    def computePixels(self, params):
        grid = params["grid"]
        affine = grid["affineTransform"]
        full = self.ee.full_geobox
        col = round((affine["translateX"] - full.affine.c) / full.affine.a)
        row = round((affine["translateY"] - full.affine.f) / full.affine.e)
        width = grid["dimensions"]["width"]
        height = grid["dimensions"]["height"]
        image = params["expression"]
        self.ee.compute_calls.append(
            {
                "params": {
                    "fileFormat": params.get("fileFormat"),
                    "grid": grid,
                },
                "band_names": tuple(image.band_names),
            }
        )
        values = image.values[:, row:row + height, col:col + width]
        valid = image.valid[:, row:row + height, col:col + width]
        values = np.where(valid, values, 0.0)
        dtype = np.dtype(image.dtype)
        if dtype.kind == "f":
            out_dtype = "float32"
            cast = values.astype("float32")
        elif dtype.kind in "iu":
            out_dtype = dtype.name
            cast = np.round(values).astype(dtype)
        else:
            out_dtype = "float32"
            cast = values.astype("float32")
        transform = Affine(
            affine["scaleX"],
            affine["shearX"],
            affine["translateX"],
            affine["shearY"],
            affine["scaleY"],
            affine["translateY"],
        )
        with MemoryFile() as mem:
            with mem.open(
                driver="GTiff",
                height=height,
                width=width,
                count=values.shape[0],
                dtype=out_dtype,
                crs=grid["crsCode"],
                transform=transform,
            ) as dst:
                dst.write(cast)
            return mem.read()


class FakeEE:
    def __init__(self, geobox):
        self.full_geobox = geobox
        self.collections = {}
        self.images_by_id = {}
        self.initialize_calls = []
        self.filter_calls = []
        self.merge_calls = []
        self.opened_collections = []
        self.compute_calls = []
        self.reducer_calls = []
        self.reduction_calls = []
        self.unmask_calls = []
        self.service_account_calls = []
        self.data = FakeData(self)
        self.Geometry = types.SimpleNamespace(Rectangle=self._rectangle)
        self.Filter = FakeFilter
        self.Reducer = FakeReducer

    @staticmethod
    def _rectangle(coords):
        return FakeGeometry(tuple(coords))

    def add_collection(self, asset_id, scenes):
        images = []
        for spec in scenes:
            if isinstance(spec, FakeImage):
                image = spec
                if image.ee is None:
                    image.ee = self
                images.append(image)
                continue
            image = FakeImage(
                spec["bands"],
                band_names=spec["band_names"],
                dtype=spec.get("dtype", np.float64),
                props=spec["props"],
                ee=self,
                asset_id=f"{asset_id}/{spec['index']}",
                footprint=spec.get("footprint"),
            )
            images.append(image)
            self.images_by_id[image.asset_id] = image
        self.collections.setdefault(asset_id, []).extend(images)

    def Image(self, asset_id):
        if isinstance(asset_id, FakeImage):
            return asset_id
        if asset_id not in self.images_by_id:
            raise KeyError(f"Imagen no registrada en el fake: {asset_id}")
        return self.images_by_id[asset_id]

    def ImageCollection(self, assets):
        if isinstance(assets, str):
            self.opened_collections.append(assets)
            return FakeImageCollection(
                self, images=self.collections.get(assets, []), asset_id=assets
            )
        if isinstance(assets, FakeImage):
            assets = [assets]
        return FakeImageCollection(self, images=list(assets), asset_id=None)

    def Initialize(self, credentials=None, project=None):
        self.initialize_calls.append(
            {"credentials": credentials, "project": project}
        )

    def ServiceAccountCredentials(self, email=None, key_file=None, key_data=None):
        credential = FakeCredentials(email=email, key_file=key_file, key_data=key_data)
        self.service_account_calls.append(credential)
        return credential


@pytest.fixture
def gee_city(city):
    return replace(
        city,
        backend="gee",
        analysis=replace(city.analysis, resolution=150),
    )


@pytest.fixture
def fake_ee(gee_city):
    return FakeEE(gee._city_geobox(gee_city))


@pytest.fixture
def new_fake():
    def make(geobox):
        return FakeEE(geobox)
    return make


@pytest.fixture
def inject_ee(monkeypatch):
    def inject(fake):
        monkeypatch.setitem(sys.modules, "ee", fake)
        return fake
    return inject


def _set_service_account_env(monkeypatch):
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "my-project")
    monkeypatch.setenv("OPENUHI_GEE_SERVICE_ACCOUNT", "bot@example.com")
    monkeypatch.setenv(
        "OPENUHI_GEE_PRIVATE_KEY", "-----BEGIN PRIVATE KEY-----\\nabc\\n-----END PRIVATE KEY-----"
    )


def test_backend_default_and_invalid_config():
    base = {
        "name": "X",
        "slug": "x",
        "country": "CL",
        "bbox": [-70.7, -33.5, -70.6, -33.4],
        "crs": "EPSG:32719",
        "period": {"start": "2025-01-01", "end": "2025-02-01"},
    }
    assert CityConfig.from_dict(base).backend == "planetary"
    assert load_city("santiago").backend == "planetary"
    assert CityConfig.from_dict({**base, "backend": "gee"}).backend == "gee"
    for invalid in ("earth-engine", ["gee"], {"name": "gee"}):
        with pytest.raises(ValueError, match="backend"):
            CityConfig.from_dict({**base, "backend": invalid})


def test_get_backend_dispatch_and_missing_extra(city, gee_city, fake_ee, monkeypatch):
    assert isinstance(satellite.get_backend(city), satellite._PlanetaryBackend)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    assert satellite.get_backend(gee_city) is gee
    assert satellite.get_backend(city).load_lst.__name__ == "_planetary_load_lst"

    monkeypatch.setitem(sys.modules, "ee", None)
    with pytest.raises(ImportError, match=r'pip install "openuhi\[gee\]"'):
        satellite.load_lst(gee_city)


def test_credentials_errors_name_variables(monkeypatch):
    fake = object()
    with pytest.raises(ValueError, match="OPENUHI_GEE_PROJECT"):
        gee._load_credentials(fake)

    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "my-project")
    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE") as exc:
        gee._load_credentials(fake)
    assert "OPENUHI_GEE_SERVICE_ACCOUNT" in str(exc.value)
    assert "OPENUHI_GEE_PRIVATE_KEY" in str(exc.value)

    monkeypatch.setenv("OPENUHI_GEE_SERVICE_ACCOUNT", "bot@example.com")
    with pytest.raises(ValueError, match="OPENUHI_GEE_PRIVATE_KEY"):
        gee._load_credentials(fake)

    monkeypatch.setenv("OPENUHI_GEE_PRIVATE_KEY", "secret-key-material")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", "/tmp/creds.json")
    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE") as exc:
        gee._load_credentials(fake)
    assert "OPENUHI_GEE_SERVICE_ACCOUNT" in str(exc.value)
    assert "secret-key-material" not in str(exc.value)

    monkeypatch.delenv("OPENUHI_GEE_CREDENTIALS_FILE")
    monkeypatch.delenv("OPENUHI_GEE_SERVICE_ACCOUNT")
    monkeypatch.delenv("OPENUHI_GEE_PRIVATE_KEY")
    monkeypatch.setenv("GEE_SERVICE_ACCOUNT", "fallback@example.com")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "/tmp/does-not-exist.json")
    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE"):
        gee._load_credentials(fake)


def test_credentials_service_account_and_file(monkeypatch, tmp_path, fake_ee):
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    project = "ee-project"
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", project)
    monkeypatch.setenv("OPENUHI_GEE_SERVICE_ACCOUNT", "bot@example.com")
    monkeypatch.setenv(
        "OPENUHI_GEE_PRIVATE_KEY",
        "-----BEGIN PRIVATE KEY-----\\nkey-body\\n-----END PRIVATE KEY-----",
    )
    p, creds = gee._load_credentials(fake_ee)
    assert p == project
    assert creds.email == "bot@example.com"
    assert creds.key_data == "-----BEGIN PRIVATE KEY-----\nkey-body\n-----END PRIVATE KEY-----"
    gee._initialize()
    assert len(fake_ee.initialize_calls) == 1
    assert fake_ee.initialize_calls[0]["project"] == project
    assert fake_ee.initialize_calls[0]["credentials"].email == "bot@example.com"

    monkeypatch.delenv("OPENUHI_GEE_SERVICE_ACCOUNT")
    monkeypatch.delenv("OPENUHI_GEE_PRIVATE_KEY")
    key_file = tmp_path / "service-account.json"
    key_file.write_text(
        json.dumps(
            {
                "type": "service_account",
                "client_email": "file-bot@example.com",
                "private_key": "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(key_file))
    p, creds = gee._load_credentials(fake_ee)
    assert p == project
    assert creds.key_file == str(key_file)


def test_credentials_authorized_user_file(monkeypatch, tmp_path, fake_ee):
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    project = "ee-project"
    adc = tmp_path / "adc.json"
    adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "cid",
                "client_secret": "csecret",
                "refresh_token": "rtoken",
                "quota_project_id": "quota",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", project)
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(adc))

    called = {}
    fake_google = types.ModuleType("google")
    fake_oauth2 = types.ModuleType("google.oauth2")
    fake_credentials_mod = types.ModuleType("google.oauth2.credentials")

    class FakeUserCredentials:
        @classmethod
        def from_authorized_user_file(cls, path, scopes=None):
            called["path"] = path
            called["scopes"] = scopes
            return FakeCredentials(email="user@example.com")

    fake_credentials_mod.Credentials = FakeUserCredentials
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.oauth2", fake_oauth2)
    monkeypatch.setitem(sys.modules, "google.oauth2.credentials", fake_credentials_mod)

    p, creds = gee._load_credentials(fake_ee)
    assert p == project and creds.email == "user@example.com"
    assert called["path"] == str(adc)
    assert called["scopes"] is None


def test_authorized_user_credentials_retain_file_scopes(tmp_path):
    pytest.importorskip("google.oauth2.credentials")
    scopes = [
        "openid",
        "https://www.googleapis.com/auth/earthengine",
        "https://www.googleapis.com/auth/cloud-platform",
    ]
    adc = tmp_path / "adc.json"
    adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "cid",
                "client_secret": "csecret",
                "refresh_token": "rtoken",
                "scopes": scopes,
            }
        ),
        encoding="utf-8",
    )
    creds = gee._authorized_user_credentials(adc)
    assert creds.scopes == scopes


def _install_fake_earthengine_credentials(monkeypatch):
    called = {}
    fake_google = types.ModuleType("google")
    fake_oauth2 = types.ModuleType("google.oauth2")
    fake_credentials_mod = types.ModuleType("google.oauth2.credentials")

    class FakeEECredentials:
        def __init__(
            self,
            token=None,
            *,
            refresh_token=None,
            client_id=None,
            client_secret=None,
            token_uri=None,
            scopes=None,
        ):
            self.token = token
            self.refresh_token = refresh_token
            self.client_id = client_id
            self.client_secret = client_secret
            self.token_uri = token_uri
            self.scopes = scopes
            called["credentials"] = self

    fake_credentials_mod.Credentials = FakeEECredentials
    fake_oauth = types.ModuleType("ee.oauth")
    fake_oauth.CLIENT_ID = "builtin-client-id"
    fake_oauth.CLIENT_SECRET = "builtin-client-secret"
    fake_oauth.TOKEN_URI = "https://oauth2.example.test/token"
    fake_oauth.SCOPES = [
        "https://www.googleapis.com/auth/earthengine",
        "https://www.googleapis.com/auth/cloud-platform",
    ]
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.oauth2", fake_oauth2)
    monkeypatch.setitem(sys.modules, "google.oauth2.credentials", fake_credentials_mod)
    monkeypatch.setitem(sys.modules, "ee.oauth", fake_oauth)
    return called, fake_oauth


def test_credentials_earthengine_file_uses_oauth_defaults(
    monkeypatch, tmp_path, fake_ee
):
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    called, fake_oauth = _install_fake_earthengine_credentials(monkeypatch)
    creds_file = tmp_path / "earthengine-credentials"
    creds_file.write_text(
        json.dumps(
            {
                "refresh_token": "ee-refresh-token",
                "redirect_uri": "urn:ietf:wg:oauth:2.0:oob",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "ee-project")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(creds_file))

    project, creds = gee._load_credentials(fake_ee)

    assert project == "ee-project"
    assert creds.refresh_token == "ee-refresh-token"
    assert creds.client_id == fake_oauth.CLIENT_ID
    assert creds.client_secret == fake_oauth.CLIENT_SECRET
    assert creds.token_uri == fake_oauth.TOKEN_URI
    assert creds.scopes == fake_oauth.SCOPES
    assert called["credentials"] is creds


def test_credentials_earthengine_file_uses_own_client_fields(
    monkeypatch, tmp_path, fake_ee
):
    called, fake_oauth = _install_fake_earthengine_credentials(monkeypatch)
    creds_file = tmp_path / "earthengine-credentials"
    creds_file.write_text(
        json.dumps(
            {
                "refresh_token": "ee-refresh-token",
                "client_id": "file-client-id",
                "client_secret": "file-client-secret",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "ee-project")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(creds_file))

    _, creds = gee._load_credentials(fake_ee)

    assert creds.client_id == "file-client-id"
    assert creds.client_secret == "file-client-secret"
    assert creds.client_id != fake_oauth.CLIENT_ID
    assert creds.client_secret != fake_oauth.CLIENT_SECRET
    assert called["credentials"] is creds


def test_credentials_earthengine_file_keeps_scopes(monkeypatch, tmp_path, fake_ee):
    _install_fake_earthengine_credentials(monkeypatch)
    scopes = [
        "openid",
        "https://www.googleapis.com/auth/earthengine",
        "https://www.googleapis.com/auth/cloud-platform",
    ]
    creds_file = tmp_path / "earthengine-credentials"
    creds_file.write_text(
        json.dumps(
            {
                "refresh_token": "ee-refresh-token",
                "scopes": scopes,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "ee-project")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(creds_file))

    _, creds = gee._load_credentials(fake_ee)

    assert creds.scopes == scopes


@pytest.mark.parametrize(
    "payload",
    [
        {"scopes": ["https://www.googleapis.com/auth/earthengine"]},
        {"refresh_token": "", "redirect_uri": "do-not-leak-this-value"},
        {"type": None, "refresh_token": "   ", "client_secret": "hidden-secret"},
    ],
)
def test_credentials_earthengine_file_without_refresh_token_rejected(
    monkeypatch, tmp_path, fake_ee, payload
):
    _install_fake_earthengine_credentials(monkeypatch)
    creds_file = tmp_path / "earthengine-credentials"
    creds_file.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "ee-project")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(creds_file))

    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE") as exc:
        gee._load_credentials(fake_ee)
    for value in payload.values():
        if isinstance(value, str) and value.strip() and value.startswith(("do-", "hidden-")):
            assert value not in str(exc.value)


def test_credentials_file_errors(monkeypatch, tmp_path, fake_ee):
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "p")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(tmp_path / "missing.json"))
    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE"):
        gee._load_credentials(fake_ee)

    bad = tmp_path / "bad.json"
    bad.write_text("not-json", encoding="utf-8")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(bad))
    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE"):
        gee._load_credentials(fake_ee)

    other = tmp_path / "other.json"
    other.write_text(json.dumps({"type": "external_account"}), encoding="utf-8")
    monkeypatch.setenv("OPENUHI_GEE_CREDENTIALS_FILE", str(other))
    with pytest.raises(ValueError, match="OPENUHI_GEE_CREDENTIALS_FILE"):
        gee._load_credentials(fake_ee)


def test_items_override_rejected_for_gee(gee_city, fake_ee, monkeypatch):
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    _set_service_account_env(monkeypatch)
    for loader in (satellite.load_lst, satellite.load_ndvi):
        with pytest.raises(ValueError, match="items"):
            loader(gee_city, [])


def test_landsat_filters_merge_tiers_and_counts(gee_city, fake_ee, monkeypatch):
    h, w = fake_ee.full_geobox.height, fake_ee.full_geobox.width
    clear = 21824
    scenes = {
        "LANDSAT/LC08/C02/T1_L2": [
            _scene(
                "t1_8", dt.date(2025, 1, 5),
                {"ST_B10": np.full((h, w), 44000.0), "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=5.0,
            ),
            _scene(
                "cloudy", dt.date(2025, 1, 9),
                {"ST_B10": np.full((h, w), 44000.0), "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=50.0,
            ),
            _scene(
                "after_period", dt.date(2025, 2, 2),
                {"ST_B10": np.full((h, w), 44000.0), "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=5.0,
            ),
        ],
        "LANDSAT/LC08/C02/T2_L2": [
            _scene(
                "t2_8", dt.date(2025, 1, 6),
                {"ST_B10": np.full((h, w), 44000.0), "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=5.0,
            )
        ],
        "LANDSAT/LC09/C02/T1_L2": [
            _scene(
                "t1_9", dt.date(2025, 1, 7),
                {"ST_B10": np.full((h, w), 44000.0), "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=5.0,
            )
        ],
        "LANDSAT/LC09/C02/T2_L2": [
            _scene(
                "t2_9", dt.date(2025, 2, 1),  # el último día del período sí entra
                {"ST_B10": np.full((h, w), 44000.0), "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=5.0,
            )
        ],
    }
    for asset_id, entries in scenes.items():
        fake_ee.add_collection(asset_id, entries)
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)

    out = satellite.load_lst(gee_city)

    assert set(fake_ee.opened_collections) == set(scenes)
    assert len(fake_ee.merge_calls) == 3
    assert out.attrs["n_scenes"] == 4
    assert out.attrs["units"] == "degC"
    assert out.attrs["source"] == "Landsat 8/9 C2 L2 ST_B10"
    assert out.dtype == np.float32
    bounds_calls = [
        call for call in fake_ee.filter_calls if call[1] == "filterBounds"
    ]
    assert len(bounds_calls) == 4
    for _, _, geometry in bounds_calls:
        assert geometry.coords == gee_city.bbox
    date_calls = [call for call in fake_ee.filter_calls if call[1] == "filterDate"]
    assert len(date_calls) == 4
    for _, _, args in date_calls:
        assert args == ("2025-01-01", "2025-02-02")
    cloud_calls = [call for call in fake_ee.filter_calls if call[1] == "filter"]
    assert len(cloud_calls) == 4
    for _, _, filt in cloud_calls:
        assert filt.name == "CLOUD_COVER"
        assert filt.value == gee_city.max_cloud


def test_satellite_no_scenes_errors_for_gee(gee_city, fake_ee, monkeypatch):
    for asset_id in (
        "LANDSAT/LC08/C02/T1_L2",
        "LANDSAT/LC08/C02/T2_L2",
        "LANDSAT/LC09/C02/T1_L2",
        "LANDSAT/LC09/C02/T2_L2",
    ):
        fake_ee.add_collection(asset_id, [])
    fake_ee.add_collection("COPERNICUS/S2_SR_HARMONIZED", [])
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    with pytest.raises(RuntimeError, match="Sin escenas Landsat para test"):
        satellite.load_lst(gee_city)
    with pytest.raises(RuntimeError, match="Sin escenas Sentinel-2 para test"):
        satellite.load_ndvi(gee_city)


def test_landsat_scaling_masking_median_and_tier2(gee_city, fake_ee, monkeypatch):
    h, w = fake_ee.full_geobox.height, fake_ee.full_geobox.width
    clear, cloudy = 21824, (1 << 3) | 1

    def celsius_to_dn(c):
        return (c + S.KELVIN - S.LST_OFFSET) / S.LST_SCALE

    day1_a = np.full((h, w), celsius_to_dn(20.0))
    day1_b = np.full((h, w), celsius_to_dn(99.0))  # mismo día: no debe ganar
    day2 = np.full((h, w), celsius_to_dn(30.0))
    day2[0, 2] = 0.0  # nodata DN también en el día 2
    day1_a[0, 1] = celsius_to_dn(20.0)
    day1_a[0, 2] = 0.0  # nodata DN
    day1_qa = np.full((h, w), clear)
    day1_qa[0, 1] = cloudy
    day1_qa[0, 2] = cloudy
    day1_b_qa = np.full((h, w), clear)
    day1_b_qa[0, 1] = cloudy
    day1_b_qa[0, 2] = cloudy
    day2_qa = np.full((h, w), clear)

    fake_ee.add_collection(
        "LANDSAT/LC08/C02/T1_L2",
        [
            _scene(
                "day1_a", dt.datetime(2025, 1, 5, 10, tzinfo=dt.UTC),
                {"ST_B10": day1_a, "QA_PIXEL": day1_qa},
                CLOUD_COVER=5.0,
            ),
            _scene(
                "day1_b", dt.datetime(2025, 1, 5, 12, tzinfo=dt.UTC),
                {"ST_B10": day1_b, "QA_PIXEL": day1_b_qa},
                CLOUD_COVER=5.0,
            ),
        ],
    )
    fake_ee.add_collection(
        "LANDSAT/LC09/C02/T2_L2",
        [
            _scene(
                "day2_t2", dt.date(2025, 1, 6),
                {"ST_B10": day2, "QA_PIXEL": day2_qa},
                CLOUD_COVER=5.0,
            )
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)

    out = satellite.load_lst(gee_city)

    expected = np.full((h, w), 25.0, dtype="float32")
    expected[0, 1] = 30.0  # día 1 nublado; solo vale el día 2
    expected[0, 2] = np.nan  # DN 0 en todas las escenas válidas
    np.testing.assert_allclose(out.values, expected, atol=1e-4, equal_nan=True)
    assert out.name == "lst"
    assert out.attrs["n_scenes"] == 3
    assert out.shape == (h, w)
    assert out.dims == ("y", "x")
    assert "spatial_ref" in out.coords
    assert out.odc.geobox.crs.to_epsg() == 32719
    assert fake_ee.unmask_calls
    assert all(call is False for call in fake_ee.unmask_calls)


def test_s2_ndvi_uses_harmonized_values_without_second_offset(gee_city, fake_ee, monkeypatch):
    h, w = fake_ee.full_geobox.height, fake_ee.full_geobox.width
    b4 = np.full((h, w), 800.0)
    b8 = np.full((h, w), 2400.0)
    scl = np.full((h, w), 4.0)
    b4[0, 1] = 0.0  # B04 inválido
    scl[0, 2] = 9.0  # nube
    b4[0, 3] = 100.0
    b8[0, 3] = 300.0  # NDVI 0.5
    b8[0, 4] = 0.0
    b4[0, 4] = 100.0  # NDVI -1
    fake_ee.add_collection(
        "COPERNICUS/S2_SR_HARMONIZED",
        [
            _scene(
                "s2_old", dt.date(2025, 1, 5),
                {"B4": b4, "B8": b8, "SCL": scl},
                CLOUDY_PIXEL_PERCENTAGE=5.0,
                PROCESSING_BASELINE="03.01",
            ),
            _scene(
                "s2_new", dt.date(2025, 1, 6),
                {"B4": b4, "B8": b8, "SCL": scl},
                CLOUDY_PIXEL_PERCENTAGE=5.0,
                PROCESSING_BASELINE="05.09",
            ),
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)

    out = satellite.load_ndvi(gee_city)

    expected = np.full((h, w), 0.5, dtype="float32")
    expected[0, 1] = np.nan
    expected[0, 2] = np.nan
    expected[0, 4] = -1.0
    np.testing.assert_allclose(out.values, expected, atol=1e-6, equal_nan=True)
    assert out.name == "ndvi"
    assert out.attrs["n_scenes"] == 2
    assert out.attrs["source"] == "Sentinel-2 L2A"
    assert out.dtype == np.float32
    assert ("mean", ("B4", "B8")) in fake_ee.reducer_calls
    assert all("SCL" not in bands for _, bands in fake_ee.reducer_calls)
    cloud = next(c for c in fake_ee.filter_calls if c[1] == "filter")[2]
    assert cloud.name == "CLOUDY_PIXEL_PERCENTAGE"
    assert cloud.value == gee_city.max_cloud
    assert fake_ee.unmask_calls
    assert all(call is False for call in fake_ee.unmask_calls)


def test_missing_footprint_becomes_nan(gee_city, fake_ee, monkeypatch):
    h, w = fake_ee.full_geobox.height, fake_ee.full_geobox.width
    clear = 21824
    footprint = np.zeros((h, w), dtype=bool)
    footprint[: h // 2, : w // 2] = True
    fake_ee.add_collection(
        "LANDSAT/LC08/C02/T1_L2",
        [
            _scene(
                "partial",
                dt.date(2025, 1, 5),
                {
                    "ST_B10": np.full((h, w), 44000.0),
                    "QA_PIXEL": np.full((h, w), clear),
                },
                CLOUD_COVER=5.0,
                footprint=footprint,
            )
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)

    out = satellite.load_lst(gee_city)

    expected = 44000.0 * S.LST_SCALE + S.LST_OFFSET - S.KELVIN
    np.testing.assert_allclose(out.values[footprint], expected, atol=1e-4)
    assert np.all(np.isnan(out.values[~footprint]))
    assert fake_ee.unmask_calls
    assert all(call is False for call in fake_ee.unmask_calls)


@pytest.mark.parametrize("resolution", [100, 250])
def test_reduce_resolution_scales_max_pixels(
    gee_city, new_fake, monkeypatch, resolution
):
    from odc.geo.xr import xr_coords

    city = replace(
        gee_city, analysis=replace(gee_city.analysis, resolution=resolution)
    )
    geobox = gee._city_geobox(city)
    h, w = geobox.height, geobox.width
    minimum = (resolution / 10.0) ** 2

    fake = new_fake(geobox)
    fake.add_collection(
        "COPERNICUS/S2_SR_HARMONIZED",
        [
            _scene(
                "s2",
                dt.date(2025, 1, 5),
                {
                    "B4": np.full((h, w), 1000.0),
                    "B8": np.full((h, w), 3000.0),
                    "SCL": np.full((h, w), 4.0),
                },
                CLOUDY_PIXEL_PERCENTAGE=5.0,
                PROCESSING_BASELINE="05.09",
            )
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake)
    out = satellite.load_ndvi(city)
    assert out.shape == (h, w)
    mean_calls = [c for c in fake.reduction_calls if c["reducer"] == "mean"]
    assert mean_calls and all(c["maxPixels"] >= minimum for c in mean_calls)

    fake_wc = new_fake(geobox)
    fake_wc.add_collection(
        "ESA/WorldCover/v200",
        [
            {
                "index": "2021",
                "bands": np.full((1, h, w), 50, dtype=np.uint8),
                "band_names": ["Map"],
                "dtype": np.uint8,
                "props": {
                    "system:index": "2021",
                    "system:time_start": _ms(dt.date(2021, 1, 1)),
                },
            }
        ],
    )
    monkeypatch.setitem(sys.modules, "ee", fake_wc)
    like = xr.DataArray(
        np.zeros((h, w), dtype="float32"),
        dims=("y", "x"),
        coords=xr_coords(geobox),
    )
    out_wc = satellite.load_landcover(city, like)
    np.testing.assert_array_equal(out_wc.values, np.full((h, w), 50, dtype="uint8"))
    mode_calls = [c for c in fake_wc.reduction_calls if c["reducer"] == "mode"]
    assert mode_calls and all(c["maxPixels"] >= minimum for c in mode_calls)


def test_grid_tiling_and_compute_pixels_format(gee_city, fake_ee, monkeypatch):
    h, w = fake_ee.full_geobox.height, fake_ee.full_geobox.width
    clear = 21824
    dn = np.arange(h * w, dtype="float64").reshape(h, w) + 20000.0
    fake_ee.add_collection(
        "LANDSAT/LC08/C02/T1_L2",
        [
            _scene(
                "only", dt.date(2025, 1, 5),
                {"ST_B10": dn, "QA_PIXEL": np.full((h, w), clear)},
                CLOUD_COVER=5.0,
            )
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    monkeypatch.setattr(gee, "_MAX_TILE_SIDE", 15)

    out = satellite.load_lst(gee_city)

    assert len(fake_ee.compute_calls) > 1
    grid = fake_ee.full_geobox
    covered = set()
    for call in fake_ee.compute_calls:
        params = call["params"]
        assert params["fileFormat"] == "GEO_TIFF"
        tile_grid = params["grid"]
        assert tile_grid["crsCode"] == gee_city.crs
        affine = tile_grid["affineTransform"]
        assert affine["scaleX"] == grid.affine.a
        assert affine["scaleY"] == grid.affine.e
        assert affine["shearX"] == 0.0 and affine["shearY"] == 0.0
        col = round((affine["translateX"] - grid.affine.c) / grid.affine.a)
        row = round((affine["translateY"] - grid.affine.f) / grid.affine.e)
        tile_w = tile_grid["dimensions"]["width"]
        tile_h = tile_grid["dimensions"]["height"]
        assert 1 <= tile_w <= 15 and 1 <= tile_h <= 15
        for yy in range(row, row + tile_h):
            for xx in range(col, col + tile_w):
                covered.add((yy, xx))
    assert len(covered) == h * w

    expected = dn * S.LST_SCALE + S.LST_OFFSET - S.KELVIN
    np.testing.assert_allclose(out.values, expected, atol=1e-3)
    np.testing.assert_allclose(
        out.x.values, grid.affine.c + (np.arange(w) + 0.5) * grid.affine.a
    )
    np.testing.assert_allclose(
        out.y.values, grid.affine.f + (np.arange(h) + 0.5) * grid.affine.e
    )
    assert str(out.rio.crs) == gee_city.crs


def test_santiago_geobox_matches_planetary_grid():
    city = load_city("santiago")
    geobox = gee._city_geobox(city)
    assert (geobox.width, geobox.height) == (1009, 1088)
    from odc.stac import output_geobox

    expected = output_geobox(
        [], bbox=city.bbox, crs=city.crs, resolution=city.analysis.resolution
    )
    assert geobox == expected


def test_landcover_mode_and_fallback(city, gee_city, new_fake, monkeypatch):
    like = xr.DataArray(
        np.zeros((4, 5), dtype="float32"),
        dims=("y", "x"),
        coords={
            "y": 6310000 - np.arange(4) * 30.0,
            "x": 345000 + np.arange(5) * 30.0,
        },
    )
    geobox = gee._geobox_from_like(like, gee_city)
    fake = new_fake(geobox)
    values = np.array(
        [
            [10, 50, 80, 0, 20],
            [50, 50, 60, 70, 30],
            [10, 10, 10, 10, 10],
            [80, 80, 80, 80, 80],
        ],
        dtype="uint8",
    )
    fake.add_collection(
        "ESA/WorldCover/v200",
        [
            {
                "index": "2021",
                "bands": values[None, ...],
                "band_names": ["Map"],
                "dtype": np.uint8,
                "props": {"system:index": "2021", "system:time_start": _ms(dt.date(2021, 1, 1))},
            }
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake)

    out = satellite.load_landcover(gee_city, like)

    assert out.name == "landcover"
    assert out.dtype == np.uint8
    np.testing.assert_array_equal(out.values, values)
    assert fake.opened_collections == ["ESA/WorldCover/v200"]
    assert ("mode", ("Map",)) in fake.reducer_calls
    assert fake.unmask_calls
    assert all(call is False for call in fake.unmask_calls)

    fake_v1 = new_fake(geobox)
    fake_v1.add_collection(
        "ESA/WorldCover/v200",
        [],
    )
    fake_v1.add_collection(
        "ESA/WorldCover/v100",
        [
            {
                "index": "2020",
                "bands": np.full((1, 4, 5), 20, dtype="uint8"),
                "band_names": ["Map"],
                "dtype": np.uint8,
                "props": {"system:index": "2020", "system:time_start": _ms(dt.date(2020, 1, 1))},
            }
        ],
    )
    monkeypatch.setitem(sys.modules, "ee", fake_v1)
    out = satellite.load_landcover(gee_city, like)
    assert fake_v1.opened_collections == ["ESA/WorldCover/v200", "ESA/WorldCover/v100"]
    np.testing.assert_array_equal(out.values, np.full((4, 5), 20, dtype="uint8"))

    fake_empty = new_fake(geobox)
    fake_empty.add_collection("ESA/WorldCover/v200", [])
    fake_empty.add_collection("ESA/WorldCover/v100", [])
    monkeypatch.setitem(sys.modules, "ee", fake_empty)
    with pytest.raises(RuntimeError, match="Sin ESA WorldCover para test"):
        satellite.load_landcover(gee_city, like)


def _radiance_scene(lst, emis, constants, gap):
    tau, up, down = 0.8, 1.5, 2.5
    k1, k2 = constants
    surface = k1 / (np.exp(k2 / (lst + S.KELVIN)) - 1)
    trad = (emis * surface + (1 - emis) * down) * tau + up
    bands = {
        "ST_TRAD": np.round(trad / S._ST_SCALE["trad"]),
        "ST_ATRAN": np.round(np.full_like(trad, tau) / S._ST_SCALE["atran"]),
        "ST_URAD": np.round(np.full_like(trad, up) / S._ST_SCALE["urad"]),
        "ST_DRAD": np.round(np.full_like(trad, down) / S._ST_SCALE["drad"]),
        "ST_EMIS": np.round(emis / S._ST_SCALE["emis"]),
        "QA_PIXEL": np.full_like(trad, 21824),
    }
    bands["ST_EMIS"] = np.where(gap, -9999.0, bands["ST_EMIS"])
    return bands


def test_gap_filling_uses_gee_and_restores_sentinel(gee_city, new_fake, monkeypatch):
    geobox = gee._city_geobox(gee_city)
    fake = new_fake(geobox)
    h, w = geobox.height, geobox.width
    yy, xx = np.meshgrid(np.arange(h), np.arange(w), indexing="ij")
    gap = xx < w // 3
    truth = np.full((h, w), 30.0) + 0.01 * yy
    emis = np.full((h, w), 0.97)
    ndvi = np.full((h, w), 0.6)
    bands8 = _radiance_scene(truth, emis, K8, gap)
    bands9 = _radiance_scene(truth, emis, K9, gap)
    fake.add_collection(
        "LANDSAT/LC08/C02/T1_L2",
        [
            _scene(
                "gap8", dt.date(2025, 1, 5), bands8, CLOUD_COVER=5.0
            )
        ],
    )
    fake.add_collection(
        "LANDSAT/LC09/C02/T2_L2",
        [
            _scene(
                "gap9", dt.date(2025, 1, 6), bands9, CLOUD_COVER=5.0
            )
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake)
    monkeypatch.setattr(
        "odc.stac.load", lambda *a, **kw: pytest.fail("no debe usar Planetary Computer")
    )
    from odc.geo.xr import xr_coords

    lst = xr.DataArray(
        np.where(gap, np.nan, truth).astype("float32"),
        dims=("y", "x"),
        coords=xr_coords(geobox),
        name="lst",
        attrs={"n_scenes": 2},
    )
    ndvi_da = xr.DataArray(
        ndvi.astype("float32"), dims=("y", "x"), coords=xr_coords(geobox), name="ndvi"
    )

    parts = gee.load_gap_bands(gee_city, lst)
    assert len(parts) == 2
    for ds, _ in parts:
        assert set(ds.data_vars) == {"trad", "atran", "urad", "drad", "emis", "qa_pixel"}
        assert ds["time"].size == 1
        assert np.all(ds["emis"].values[:, gap] == -9999.0)
    assert fake.unmask_calls
    assert all(call is False for call in fake.unmask_calls)

    out, estimated = satellite.fill_lst_gaps(gee_city, lst, ndvi_da)
    assert estimated is not None
    assert estimated.values.tolist() == gap.tolist()
    np.testing.assert_allclose(out.values, truth, atol=0.05)
    assert out.attrs["gap_rmse_c"] < 0.05
    assert any(len(call["band_names"]) == 6 for call in fake.compute_calls)


def test_gap_bands_preserve_zero_negative_and_first_valid(
    gee_city, new_fake, monkeypatch
):
    from odc.geo.xr import xr_coords

    geobox = gee._city_geobox(gee_city)
    h, w = geobox.height, geobox.width
    like = xr.DataArray(
        np.zeros((h, w), dtype="float32"),
        dims=("y", "x"),
        coords=xr_coords(geobox),
    )
    first = {
        "ST_TRAD": np.full((h, w), 10000.0),
        "ST_ATRAN": np.full((h, w), 8000.0),
        "ST_URAD": np.full((h, w), 1500.0),
        "ST_DRAD": np.full((h, w), 2500.0),
        "ST_EMIS": np.full((h, w), 9700.0),
        "QA_PIXEL": np.full((h, w), 21824.0),
    }
    first["ST_TRAD"][0, 0] = 0.0
    first["ST_TRAD"][0, 1] = -9999.0
    first["ST_ATRAN"][0, 1] = -5.0
    first["ST_URAD"][0, 2] = -9999.0
    first["ST_DRAD"][0, 3] = -10000.0
    first["ST_EMIS"][0, 4] = 0.0
    first["ST_EMIS"][0, 5] = -9999.0
    second = {
        "ST_TRAD": np.full((h, w), 11000.0),
        "ST_ATRAN": np.full((h, w), 8100.0),
        "ST_URAD": np.full((h, w), 1600.0),
        "ST_DRAD": np.full((h, w), 2600.0),
        "ST_EMIS": np.full((h, w), 9700.0),
        "QA_PIXEL": np.full((h, w), 21824.0),
    }
    second["ST_EMIS"][0, 5] = -9999.0
    fake = new_fake(geobox)
    fake.add_collection(
        "LANDSAT/LC08/C02/T1_L2",
        [
            _scene(
                "a",
                dt.datetime(2025, 1, 5, 10, tzinfo=dt.UTC),
                first,
                CLOUD_COVER=5.0,
            ),
            _scene(
                "b",
                dt.datetime(2025, 1, 5, 12, tzinfo=dt.UTC),
                second,
                CLOUD_COVER=5.0,
            ),
        ],
    )
    _set_service_account_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "ee", fake)

    parts = gee.load_gap_bands(gee_city, like)

    assert len(parts) == 1
    ds = parts[0][0]
    assert ds["time"].size == 1
    trad = ds["trad"].values[0]
    atran = ds["atran"].values[0]
    urad = ds["urad"].values[0]
    drad = ds["drad"].values[0]
    emis = ds["emis"].values[0]
    assert trad[0, 0] == 0.0  # zero válido y primero gana
    assert atran[0, 1] == -5.0  # negativo > -9999 válido
    assert urad[0, 2] == 1600.0  # primera escena faltante, la segunda rellena
    assert drad[0, 3] == 2600.0  # < -9999 también es faltante
    assert emis[0, 4] == 0.0
    assert emis[0, 5] == -9999.0  # faltante en todas las escenas queda en -9999
    assert trad[0, 1] == 11000.0  # la segunda escena rellena solo lo faltante


def test_fill_lst_gaps_rejects_items_for_gee(gee_city, rasters):
    lst, ndvi = rasters
    with pytest.raises(ValueError, match="items"):
        satellite.fill_lst_gaps(gee_city, lst, ndvi, [])


def test_no_credentials_logged_on_errors(monkeypatch, caplog, fake_ee):
    monkeypatch.setenv("OPENUHI_GEE_PROJECT", "p")
    monkeypatch.setenv("OPENUHI_GEE_SERVICE_ACCOUNT", "bot@example.com")
    secret = "super-secret-key-value"
    monkeypatch.setenv("OPENUHI_GEE_PRIVATE_KEY", secret)
    monkeypatch.setitem(sys.modules, "ee", fake_ee)
    with caplog.at_level(logging.DEBUG):
        gee._initialize()
    assert secret not in caplog.text
