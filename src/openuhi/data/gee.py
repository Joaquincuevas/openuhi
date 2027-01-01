"""Backend opcional de Google Earth Engine para LST, NDVI y cobertura ESA WorldCover.

Reutiliza la misma grilla, escalado y cálculo de OpenUHI que el backend de
Microsoft Planetary Computer. Las credenciales se leen únicamente de variables
de entorno ``OPENUHI_GEE_*``; nunca se guardan ni se escriben en los resultados.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib
import io
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import xarray as xr

from openuhi.data import satellite as S

if TYPE_CHECKING:
    from openuhi.config import CityConfig

MISSING_EE_MESSAGE = (
    "El backend GEE requiere earthengine-api. "
    'Instala las dependencias opcionales con: pip install "openuhi[gee]"'
)

_ENV_PROJECT = "OPENUHI_GEE_PROJECT"
_ENV_CREDENTIALS_FILE = "OPENUHI_GEE_CREDENTIALS_FILE"
_ENV_SERVICE_ACCOUNT = "OPENUHI_GEE_SERVICE_ACCOUNT"
_ENV_PRIVATE_KEY = "OPENUHI_GEE_PRIVATE_KEY"

_LANDSAT_ASSETS = (
    ("LANDSAT/LC08/C02/T1_L2", "landsat-8"),
    ("LANDSAT/LC08/C02/T2_L2", "landsat-8"),
    ("LANDSAT/LC09/C02/T1_L2", "landsat-9"),
    ("LANDSAT/LC09/C02/T2_L2", "landsat-9"),
)
_S2_ASSET = "COPERNICUS/S2_SR_HARMONIZED"
_WC_ASSETS = ("ESA/WorldCover/v200", "ESA/WorldCover/v100")

_SENTINEL = -9999.0
_NATIVE_GRID_RESOLUTION = 10.0
_MAX_TILE_BYTES = 8 * 1024 * 1024
_MAX_TILE_SIDE = 1024


def require_ee():
    """Importa ``ee`` solo cuando se usa el backend GEE."""
    try:
        import ee
    except ImportError as exc:
        raise ImportError(MISSING_EE_MESSAGE) from exc
    return ee


def _authorized_user_credentials(path: Path):
    """Carga explícitamente un JSON de usuario de ``gcloud auth application-default login``."""
    try:
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise ImportError(MISSING_EE_MESSAGE) from exc
    # Sin `scopes` explícitos: así se conservan los permisos concedidos por gcloud y
    # el refresco del token no falla con invalid_scope.
    return Credentials.from_authorized_user_file(str(path))


def _earthengine_oauth(ee_mod):
    """Obtiene ``ee.oauth`` de forma perezosa (solo si se usan credenciales de Earth Engine)."""
    oauth = getattr(ee_mod, "oauth", None)
    if oauth is not None:
        return oauth
    try:
        return importlib.import_module("ee.oauth")
    except ImportError as exc:
        raise ImportError(MISSING_EE_MESSAGE) from exc


def _earthengine_user_credentials(ee_mod, info: dict):
    """Construye credenciales a partir del JSON de ``earthengine authenticate``."""
    try:
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise ImportError(MISSING_EE_MESSAGE) from exc
    oauth = _earthengine_oauth(ee_mod)
    client_id = info.get("client_id") or oauth.CLIENT_ID
    client_secret = info.get("client_secret") or oauth.CLIENT_SECRET
    kwargs = {
        "refresh_token": info["refresh_token"],
        "client_id": client_id,
        "client_secret": client_secret,
        "token_uri": oauth.TOKEN_URI,
    }
    if "scopes" in info and info["scopes"] is not None:
        kwargs["scopes"] = info["scopes"]
    elif hasattr(oauth, "SCOPES"):
        kwargs["scopes"] = oauth.SCOPES
    return Credentials(None, **kwargs)


def _credentials_from_file(ee_mod, path_value: str):
    path = Path(path_value).expanduser()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise ValueError(
            f"No se pudo leer {_ENV_CREDENTIALS_FILE}. Debe apuntar a una clave JSON válida"
        ) from None
    try:
        info = json.loads(text)
    except json.JSONDecodeError:
        raise ValueError(
            f"{_ENV_CREDENTIALS_FILE} no contiene un JSON de credenciales válido"
        ) from None
    if not isinstance(info, dict):
        raise ValueError(  # noqa: TRY004
            f"{_ENV_CREDENTIALS_FILE} no contiene un JSON de credenciales válido"
        )

    kind = info.get("type")
    if kind == "service_account" or ("client_email" in info and "private_key" in info):
        try:
            return ee_mod.ServiceAccountCredentials(
                info.get("client_email"), key_file=str(path)
            )
        except Exception:  # noqa: BLE001 - no exponer detalles de la credencial
            raise ValueError(
                f"No se pudo cargar la cuenta de servicio desde {_ENV_CREDENTIALS_FILE}"
            ) from None
    if kind == "authorized_user" and all(
        k in info for k in ("client_id", "client_secret", "refresh_token")
    ):
        try:
            return _authorized_user_credentials(path)
        except Exception:  # noqa: BLE001 - no exponer detalles de la credencial
            raise ValueError(
                f"No se pudieron cargar las credenciales de usuario desde {_ENV_CREDENTIALS_FILE}"
            ) from None
    refresh_token = info.get("refresh_token")
    if (
        kind is None
        and isinstance(refresh_token, str)
        and refresh_token.strip()
    ):
        try:
            return _earthengine_user_credentials(ee_mod, info)
        except Exception:  # noqa: BLE001 - no exponer detalles de la credencial
            raise ValueError(
                f"No se pudieron cargar las credenciales de usuario desde {_ENV_CREDENTIALS_FILE}"
            ) from None
    raise ValueError(
        f"{_ENV_CREDENTIALS_FILE} debe ser una clave de cuenta de servicio "
        "o un archivo de credenciales de usuario (authorized_user)"
    )


def _load_credentials(ee_mod) -> tuple[str, Any]:
    """Lee proyecto y credenciales exclusivamente de las variables OPENUHI_GEE_*."""
    project = os.environ.get(_ENV_PROJECT, "").strip()
    if not project:
        raise ValueError(
            f"Falta {_ENV_PROJECT}: debe indicar un proyecto de Google Cloud habilitado para Earth Engine"
        )

    credentials_file = os.environ.get(_ENV_CREDENTIALS_FILE, "").strip()
    service_account = os.environ.get(_ENV_SERVICE_ACCOUNT, "").strip()
    private_key = os.environ.get(_ENV_PRIVATE_KEY, "").strip()

    if credentials_file and (service_account or private_key):
        raise ValueError(
            f"Usa solo un método de credenciales: {_ENV_CREDENTIALS_FILE} "
            f"o {_ENV_SERVICE_ACCOUNT}+{_ENV_PRIVATE_KEY}, no ambos"
        )

    if credentials_file:
        return project, _credentials_from_file(ee_mod, credentials_file)

    if service_account or private_key:
        if not (service_account and private_key):
            raise ValueError(
                f"{_ENV_SERVICE_ACCOUNT} y {_ENV_PRIVATE_KEY} deben definirse juntos"
            )
        key_data = (
            private_key
            if private_key.lstrip().startswith("{")
            else private_key.replace("\\n", "\n")
        )
        try:
            credentials = ee_mod.ServiceAccountCredentials(
                service_account, key_data=key_data
            )
        except Exception:  # noqa: BLE001 - no exponer detalles de la credencial
            raise ValueError(
                f"No se pudo construir la credencial de {_ENV_SERVICE_ACCOUNT} "
                f"y {_ENV_PRIVATE_KEY}"
            ) from None
        return project, credentials

    raise ValueError(
        f"Define {_ENV_CREDENTIALS_FILE} o {_ENV_SERVICE_ACCOUNT}+{_ENV_PRIVATE_KEY} "
        "para autenticar el backend GEE"
    )


def _initialize():
    ee_mod = require_ee()
    project, credentials = _load_credentials(ee_mod)
    ee_mod.Initialize(credentials=credentials, project=project)
    return ee_mod


def _require_no_items(items: list | None) -> None:
    if items is not None:
        raise ValueError(
            "El backend GEE no acepta una lista de items externa; usa la búsqueda de Earth Engine"
        )


def _geometry(ee_mod, city: CityConfig):
    return ee_mod.Geometry.Rectangle(list(city.bbox))


def _query_collection(ee_mod, asset_id: str, city: CityConfig, geometry, cloud_property: str):
    end = (city.period.end + dt.timedelta(days=1)).isoformat()
    return (
        ee_mod.ImageCollection(asset_id)
        .filterBounds(geometry)
        .filterDate(city.period.start.isoformat(), end)
        .filter(ee_mod.Filter.lt(cloud_property, city.max_cloud))
    )


def _merge(ee_mod, collections: list):
    merged = collections[0]
    for collection in collections[1:]:
        merged = merged.merge(collection)
    return merged


def _count(collection) -> int:
    value = collection.size().getInfo()
    return int(value or 0)


@dataclass(frozen=True)
class _Scene:
    asset_id: str
    index: str
    time: dt.datetime
    solar_day: dt.date
    offset_group: int = 0
    platform: str | None = None


def _baseline_offset(value: Any) -> int:
    try:
        return int(S._S2_BOA_OFFSET) if float(str(value)) >= 4.0 else 0
    except (TypeError, ValueError):
        return 0


def _scenes_from_collections(
    ee_mod,
    tagged_collections: list[tuple[Any, str, str | None]],
    solar_offset: int,
    *,
    with_baseline: bool = False,
) -> list[_Scene]:
    scenes: list[_Scene] = []
    for collection, asset_id, platform in tagged_collections:
        ids = collection.aggregate_array("system:index").getInfo() or []
        if not ids:
            continue
        times = collection.aggregate_array("system:time_start").getInfo() or []
        if with_baseline:
            baselines = collection.aggregate_array("PROCESSING_BASELINE").getInfo() or []
        else:
            baselines = []
        for offset, (scene_id, millis) in enumerate(zip(ids, times)):
            instant = dt.datetime.fromtimestamp(float(millis) / 1000.0, tz=dt.UTC)
            baseline = baselines[offset] if offset < len(baselines) else None
            scenes.append(
                _Scene(
                    asset_id=f"{asset_id}/{scene_id}",
                    index=str(scene_id),
                    time=instant,
                    solar_day=(instant + dt.timedelta(hours=solar_offset)).date(),
                    offset_group=_baseline_offset(baseline) if with_baseline else 0,
                    platform=platform,
                )
            )
    return scenes


def _city_geobox(city: CityConfig):
    from odc.stac import output_geobox

    geobox = output_geobox(
        [],
        bbox=city.bbox,
        crs=city.crs,
        resolution=city.analysis.resolution,
    )
    if geobox is None:
        raise ValueError(f"No se pudo construir la grilla para {city.slug}")
    return geobox


def _crs_code(crs) -> str:
    to_epsg = getattr(crs, "to_epsg", None)
    if callable(to_epsg):
        try:
            epsg = to_epsg()
        except Exception:  # noqa: BLE001 - CRS sin código EPSG
            epsg = None
        if epsg:
            return f"EPSG:{epsg}"
    return str(crs)


def _geobox_from_like(like: xr.DataArray, city: CityConfig):
    try:
        geobox = like.odc.geobox
    except Exception:  # noqa: BLE001 - xarray sin acceso odc
        geobox = None
    if geobox is not None and geobox.crs is not None:
        return geobox

    from affine import Affine
    from odc.geo.geobox import GeoBox

    xs = np.asarray(like.x.values, dtype="float64")
    ys = np.asarray(like.y.values, dtype="float64")
    if xs.size == 0 or ys.size == 0:
        raise ValueError("La grilla de referencia está vacía")
    resolution = float(city.analysis.resolution)
    dx = float(xs[1] - xs[0]) if xs.size > 1 else resolution
    dy = float(ys[1] - ys[0]) if ys.size > 1 else -resolution
    x0 = float(xs[0]) - dx / 2.0
    y0 = float(ys[0]) - dy / 2.0
    crs = city.crs
    with contextlib.suppress(Exception):
        import rioxarray  # noqa: F401

        if like.rio.crs is not None:
            crs = _crs_code(like.rio.crs)
    return GeoBox((ys.size, xs.size), Affine(dx, 0.0, x0, 0.0, dy, y0), crs)


def _solar_offset(geobox) -> int:
    ((lon, _),) = geobox.extent.centroid.to_crs("epsg:4326").points
    return int(float(lon) / 15.0)


def _max_pixels_for_resolution(
    resolution: float, source_resolution: float = _NATIVE_GRID_RESOLUTION
) -> int:
    """Píxeles fuente máximos por píxel destino al remuestrear (con margen de proyección)."""
    ratio = float(resolution) / source_resolution
    return max(64, math.ceil(ratio * ratio * 4))


def _reduction_max_pixels(geobox, source_resolution: float = _NATIVE_GRID_RESOLUTION) -> int:
    resolution = geobox.resolution
    target = max(abs(float(resolution.x)), abs(float(resolution.y)))
    return _max_pixels_for_resolution(target, source_resolution)


def _group_days(scenes: list[_Scene], *, group_offset: bool = False) -> list[list[_Scene]]:
    groups: dict[Any, list[_Scene]] = {}
    for scene in scenes:
        key = (scene.offset_group, scene.solar_day) if group_offset else scene.solar_day
        groups.setdefault(key, []).append(scene)
    return [
        sorted(groups[key], key=lambda scene: (scene.time, scene.index))
        for key in sorted(groups)
    ]


def _first_valid_mosaic(ee_mod, images: list):
    if not images:
        raise ValueError("No hay imágenes para componer")
    out = images[0]
    for image in images[1:]:
        out = out.unmask(image, sameFootprint=False)
    return out


def _daily_mosaics(ee_mod, scenes: list[_Scene], transform, *, group_offset: bool = False):
    mosaics = []
    days = []
    for group in _group_days(scenes, group_offset=group_offset):
        images = [transform(ee_mod, ee_mod.Image(scene.asset_id)) for scene in group]
        mosaics.append(_first_valid_mosaic(ee_mod, images))
        days.append(group[0].solar_day)
    return days, mosaics


def _temporal_median(ee_mod, images: list):
    return ee_mod.ImageCollection(images).median()


def _landsat_qa_valid(qa):
    bad_bits = sum(1 << bit for bit in S._LANDSAT_BAD_BITS)
    return qa.gt(0).And(qa.bitwiseAnd(bad_bits).eq(0))


def _landsat_lst_image(ee_mod, image):
    del ee_mod
    dn = image.select("ST_B10")
    qa = image.select("QA_PIXEL")
    celsius = dn.multiply(S.LST_SCALE).add(S.LST_OFFSET - S.KELVIN)
    valid = dn.gt(0).And(_landsat_qa_valid(qa))
    return celsius.updateMask(valid).rename("lst")


def _landsat_gap_scene(ee_mod, image):
    del ee_mod
    bands = image.select(
        ["ST_TRAD", "ST_ATRAN", "ST_URAD", "ST_DRAD", "ST_EMIS", "QA_PIXEL"]
    ).rename(["trad", "atran", "urad", "drad", "emis", "qa_pixel"])
    inter = bands.select(["trad", "atran", "urad", "drad", "emis"])
    inter = inter.updateMask(inter.gt(_SENTINEL))
    return inter.addBands(bands.select("qa_pixel"))


def _prepare_gap_image(ee_mod, image):
    del ee_mod
    inter = (
        image.select(["trad", "atran", "urad", "drad", "emis"])
        .unmask(_SENTINEL, sameFootprint=False)
        .toInt32()
    )
    qa = image.select("qa_pixel").unmask(0, sameFootprint=False).toInt32()
    return inter.addBands(qa)


def _scl_valid(scl):
    valid = scl.eq(S._S2_VALID_SCL[0])
    for value in S._S2_VALID_SCL[1:]:
        valid = valid.Or(scl.eq(value))
    return valid


def _s2_ndvi_image(ee_mod, image, *, max_pixels: int = 64):
    averaged = image.select(["B4", "B8"]).reduceResolution(
        ee_mod.Reducer.mean(), maxPixels=max_pixels
    )
    red = averaged.select("B4")
    nir = averaged.select("B8")
    scl = image.select("SCL")
    valid = _scl_valid(scl).And(red.gt(0))
    den = nir.add(red)
    ndvi = nir.subtract(red).divide(den).updateMask(den.neq(0)).clamp(-1.0, 1.0)
    return ndvi.updateMask(valid).rename("ndvi")


def _tile_grids(geobox, bytes_per_pixel: int):
    max_pixels = max(1, _MAX_TILE_BYTES // max(1, bytes_per_pixel))
    tile_side = min(_MAX_TILE_SIDE, max(1, math.isqrt(max_pixels)))
    affine = geobox.affine
    width = geobox.width
    height = geobox.height
    crs = _crs_code(geobox.crs)
    for row in range(0, height, tile_side):
        tile_height = min(tile_side, height - row)
        for col in range(0, width, tile_side):
            tile_width = min(tile_side, width - col)
            translate_x = affine.a * col + affine.b * row + affine.c
            translate_y = affine.d * col + affine.e * row + affine.f
            yield row, col, {
                "crsCode": crs,
                "dimensions": {"width": int(tile_width), "height": int(tile_height)},
                "affineTransform": {
                    "scaleX": float(affine.a),
                    "shearX": float(affine.b),
                    "translateX": float(translate_x),
                    "shearY": float(affine.d),
                    "scaleY": float(affine.e),
                    "translateY": float(translate_y),
                },
            }


def _read_tile(data) -> np.ndarray:
    import rioxarray

    raw = bytes(data)
    with rioxarray.open_rasterio(io.BytesIO(raw), masked=False) as tile:
        values = np.asarray(tile.values, dtype="float64")
    if values.ndim == 2:
        values = values[None, ...]
    return values


def _download_bands(ee_mod, image, geobox, *, bands: int, bytes_per_pixel: int) -> np.ndarray:
    height = geobox.height
    width = geobox.width
    out = np.full((bands, height, width), np.nan, dtype="float64")
    for row, col, grid in _tile_grids(geobox, bytes_per_pixel):
        params = {
            "expression": image,
            "fileFormat": "GEO_TIFF",
            "grid": grid,
        }
        raw = ee_mod.data.computePixels(params)
        tile = _read_tile(raw)
        if tile.shape[0] != bands:
            raise RuntimeError(
                f"Earth Engine devolvió {tile.shape[0]} bandas y se esperaban {bands}"
            )
        tile_height = grid["dimensions"]["height"]
        tile_width = grid["dimensions"]["width"]
        if tile.shape[1:] != (tile_height, tile_width):
            raise RuntimeError(
                f"Earth Engine devolvió una tesela {tile.shape[1:]} "
                f"en lugar de {(tile_height, tile_width)}"
            )
        out[:, row:row + tile_height, col:col + tile_width] = tile
    return out[0] if bands == 1 else out


def _restore_nan(values: np.ndarray) -> np.ndarray:
    out = np.asarray(values, dtype="float64").copy()
    missing = ~np.isfinite(out) | (out <= _SENTINEL + 1e-3)
    out[missing] = np.nan
    return out


def _dataarray(values: np.ndarray, geobox, name: str, dtype) -> xr.DataArray:
    from odc.geo.xr import xr_coords

    return xr.DataArray(
        np.asarray(values, dtype=dtype),
        dims=("y", "x"),
        coords=xr_coords(geobox),
        name=name,
    )


def load_lst(city: CityConfig, items: list | None = None) -> xr.DataArray:
    """Mediana temporal de LST (°C) desde Landsat 8/9 Collection 2 T1 + T2."""
    _require_no_items(items)
    ee_mod = _initialize()
    geobox = _city_geobox(city)
    geometry = _geometry(ee_mod, city)
    tagged = []
    for asset_id, platform in _LANDSAT_ASSETS:
        collection = _query_collection(ee_mod, asset_id, city, geometry, "CLOUD_COVER")
        tagged.append((collection, asset_id, platform))
    merged = _merge(ee_mod, [collection for collection, _, _ in tagged])
    n_scenes = _count(merged)
    if n_scenes == 0:
        raise RuntimeError(f"Sin escenas Landsat para {city.slug} en {city.period.stac}")

    scenes = _scenes_from_collections(
        ee_mod, tagged, _solar_offset(geobox), with_baseline=False
    )
    _, mosaics = _daily_mosaics(ee_mod, scenes, _landsat_lst_image)
    composite = _temporal_median(ee_mod, mosaics).unmask(_SENTINEL, sameFootprint=False)
    values = _restore_nan(
        _download_bands(
            ee_mod, composite, geobox, bands=1, bytes_per_pixel=4
        )
    )
    out = _dataarray(values, geobox, "lst", np.float32)
    out.attrs.update(
        units="degC",
        n_scenes=n_scenes,
        source="Landsat 8/9 C2 L2 ST_B10",
    )
    return out


def load_ndvi(city: CityConfig, items: list | None = None) -> xr.DataArray:
    """Mediana temporal de NDVI Sentinel-2 L2A (colección harmonizada de GEE)."""
    _require_no_items(items)
    ee_mod = _initialize()
    geobox = _city_geobox(city)
    geometry = _geometry(ee_mod, city)
    collection = _query_collection(
        ee_mod, _S2_ASSET, city, geometry, "CLOUDY_PIXEL_PERCENTAGE"
    )
    n_scenes = _count(collection)
    if n_scenes == 0:
        raise RuntimeError(f"Sin escenas Sentinel-2 para {city.slug} en {city.period.stac}")

    scenes = _scenes_from_collections(
        ee_mod,
        [(collection, _S2_ASSET, None)],
        _solar_offset(geobox),
        with_baseline=True,
    )
    max_pixels = _reduction_max_pixels(geobox)

    def transform(ee_mod, image):
        return _s2_ndvi_image(ee_mod, image, max_pixels=max_pixels)

    _, mosaics = _daily_mosaics(
        ee_mod, scenes, transform, group_offset=True
    )
    composite = _temporal_median(ee_mod, mosaics).unmask(_SENTINEL, sameFootprint=False)
    values = _restore_nan(
        _download_bands(
            ee_mod, composite, geobox, bands=1, bytes_per_pixel=4
        )
    )
    out = _dataarray(values, geobox, "ndvi", np.float32)
    out.attrs.update(n_scenes=n_scenes, source="Sentinel-2 L2A")
    return out


def load_landcover(city: CityConfig, like: xr.DataArray) -> xr.DataArray:
    """ESA WorldCover por moda en la grilla de ``like`` (v200, o v100 si v200 no tiene datos)."""
    ee_mod = _initialize()
    geobox = _geobox_from_like(like, city)
    geometry = _geometry(ee_mod, city)
    image = None
    for asset_id in _WC_ASSETS:
        collection = ee_mod.ImageCollection(asset_id).filterBounds(geometry)
        if _count(collection) > 0:
            image = collection.first().select("Map")
            break
    if image is None:
        raise RuntimeError(f"Sin ESA WorldCover para {city.slug}")
    max_pixels = max(
        _reduction_max_pixels(geobox),
        _max_pixels_for_resolution(city.analysis.resolution),
    )
    image = image.reduceResolution(
        ee_mod.Reducer.mode(), maxPixels=max_pixels
    ).unmask(0, sameFootprint=False)
    values = _download_bands(ee_mod, image, geobox, bands=1, bytes_per_pixel=1)
    values = np.where(np.isfinite(values) & (values >= 0), values, 0.0)
    out = _dataarray(np.clip(np.round(values), 0, 255), geobox, "landcover", np.uint8)
    return out


def load_gap_bands(
    city: CityConfig, like: xr.DataArray, items: list | None = None
) -> list[tuple[xr.Dataset, tuple[float, float]]]:
    """Bandas intermedias Landsat por plataforma para ``fill_lst_gaps()``."""
    _require_no_items(items)
    ee_mod = _initialize()
    geobox = _geobox_from_like(like, city)
    geometry = _geometry(ee_mod, city)
    solar_offset = _solar_offset(geobox)
    parts: list[tuple[xr.Dataset, tuple[float, float]]] = []

    for platform, constants in S._B10_K.items():
        tagged = []
        for asset_id, asset_platform in _LANDSAT_ASSETS:
            if asset_platform != platform:
                continue
            collection = _query_collection(
                ee_mod, asset_id, city, geometry, "CLOUD_COVER"
            )
            tagged.append((collection, asset_id, platform))
        merged = _merge(ee_mod, [collection for collection, _, _ in tagged])
        if _count(merged) == 0:
            continue
        scenes = _scenes_from_collections(ee_mod, tagged, solar_offset)
        days, mosaics = _daily_mosaics(ee_mod, scenes, _landsat_gap_scene)
        day_arrays = []
        for mosaic in mosaics:
            prepared = _prepare_gap_image(ee_mod, mosaic)
            day_arrays.append(
                _download_bands(
                    ee_mod, prepared, geobox, bands=6, bytes_per_pixel=24
                )
            )
        stack = np.stack(day_arrays, axis=0)  # (time, banda, y, x)
        inter = np.asarray(stack[:, :5], dtype="float32").copy()
        missing = ~np.isfinite(inter) | (inter <= _SENTINEL)
        inter[missing] = _SENTINEL
        qa_raw = np.asarray(stack[:, 5], dtype="float64")
        qa = np.where(np.isfinite(qa_raw), qa_raw, 0.0)
        qa = np.clip(np.round(qa), 0, 65535).astype("uint16")

        from odc.geo.xr import xr_coords

        coords = dict(xr_coords(geobox))
        coords["time"] = np.array(
            [np.datetime64(day.isoformat()) for day in days], dtype="datetime64[ns]"
        )
        ds = xr.Dataset(
            {
                "trad": (("time", "y", "x"), inter[:, 0]),
                "atran": (("time", "y", "x"), inter[:, 1]),
                "urad": (("time", "y", "x"), inter[:, 2]),
                "drad": (("time", "y", "x"), inter[:, 3]),
                "emis": (("time", "y", "x"), inter[:, 4]),
                "qa_pixel": (("time", "y", "x"), qa),
            },
            coords=coords,
        )
        parts.append((ds, constants))
    return parts
