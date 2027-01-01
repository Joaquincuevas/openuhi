"""Descarga de LST (Landsat 8/9 C2 L2) y NDVI (Sentinel-2 L2A) desde Microsoft Planetary Computer.

No requiere credenciales: las URLs se firman con ``planetary_computer.sign_inplace``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Protocol

import numpy as np
import xarray as xr

if TYPE_CHECKING:
    from openuhi.config import CityConfig

log = logging.getLogger("openuhi")

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

# Landsat Collection 2 Level-2, banda ST_B10 -> Kelvin
LST_SCALE = 0.00341802
LST_OFFSET = 149.0
KELVIN = 273.15

# MODIS Collection 6.1 LST diaria (modis-11A1-061): LST_Night_1km DN * 0.02 K
MODIS_COLLECTION = "modis-11A1-061"
MODIS_LST_SCALE = 0.02
MODIS_PLATFORM_PREFIX = {"aqua": "MYD11A1", "terra": "MOD11A1"}
MODIS_NIGHT_SOURCE = "MODIS MOD11A1/MYD11A1 v6.1 LST_Night_1km"
MODIS_NATIVE_RESOLUTION = "1 km (MODIS sinusoidal, ~926.6 m)"
# Rejilla sinusoidal MODIS: 1200 x 1200 pixeles por tile de 10 grados, esfera R=6371007.181 m
MODIS_RESOLUTION_M = 926.6254331383334
MODIS_SINUSOIDAL = "+proj=sinu +R=6371007.181 +units=m +no_defs"

# Constantes térmicas de la banda 10 (K1, K2), del MTL de cada satélite
_B10_K = {"landsat-8": (774.8853, 1321.0789), "landsat-9": (799.0284, 1329.2405)}
# Escala de las bandas intermedias de temperatura superficial; nodata = -9999
_ST_SCALE = {"trad": 0.001, "atran": 0.0001, "urad": 0.001, "drad": 0.001, "emis": 0.0001}
# Bajo esta fracción de píxeles sin LST no vale la pena bajar las bandas intermedias
_MIN_GAP = 0.01
_MIN_CALIBRATION_PIXELS = 1000

# QA_PIXEL bits: 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow, 5 snow, 7 water
_LANDSAT_BAD_BITS = (1, 2, 3, 4, 5)

# Sentinel-2 SCL válidas: 4 vegetación, 5 suelo desnudo, 6 agua, 7 sin clasificar (nubes bajas prob.)
_S2_VALID_SCL = (4, 5, 6, 7)
# Desde processing baseline 04.00 (ene-2022) los DN incluyen un offset de +1000
_S2_BOA_OFFSET = 1000


class SatelliteBackend(Protocol):
    """Common interface for the optional satellite data backends."""

    def load_lst(self, city: CityConfig, items: list | None = None) -> xr.DataArray: ...

    def load_ndvi(self, city: CityConfig, items: list | None = None) -> xr.DataArray: ...

    def load_landcover(self, city: CityConfig, like: xr.DataArray) -> xr.DataArray: ...


def _catalog():
    import planetary_computer
    import pystac_client

    return pystac_client.Client.open(STAC_URL, modifier=planetary_computer.sign_inplace)


def search_landsat(city: CityConfig) -> list:
    """Devuelve las escenas Landsat 8/9 C2 L2 que coinciden con la zona, el período
    y el límite de nubosidad (%) de la ciudad.
    """
    items = _catalog().search(
        collections=["landsat-c2-l2"],
        bbox=city.bbox,
        datetime=city.period.stac,
        query={
            "eo:cloud_cover": {"lt": city.max_cloud},
            "platform": {"in": ["landsat-8", "landsat-9"]},
        },
    ).item_collection()
    return list(items)


def search_sentinel2(city: CityConfig) -> list:
    """Devuelve las escenas Sentinel-2 L2A que coinciden con la zona, el período
    y el límite de nubosidad (%) de la ciudad.
    """
    items = _catalog().search(
        collections=["sentinel-2-l2a"],
        bbox=city.bbox,
        datetime=city.period.stac,
        query={"eo:cloud_cover": {"lt": city.max_cloud}},
    ).item_collection()
    return list(items)


def landsat_qa_mask(qa: xr.DataArray) -> xr.DataArray:
    """True donde el píxel es válido (sin nube, sombra, cirro ni nieve)."""
    q = qa.fillna(0).astype("uint16")
    bad = xr.zeros_like(q, dtype=bool)
    for b in _LANDSAT_BAD_BITS:
        bad = bad | ((q >> b) & 1).astype(bool)
    return ~bad & (qa > 0)


def dn_to_celsius(dn: xr.DataArray) -> xr.DataArray:
    """ST_B10 DN -> °C. DN = 0 es nodata."""
    t = dn.where(dn > 0) * LST_SCALE + LST_OFFSET - KELVIN
    t.attrs["units"] = "degC"
    return t


def _planetary_load_lst(city: CityConfig, items: list | None = None) -> xr.DataArray:
    """Mediana temporal de LST (°C) sin nubes en la grilla de la ciudad."""
    from odc.stac import load

    items = items if items is not None else search_landsat(city)
    if not items:
        raise RuntimeError(f"Sin escenas Landsat para {city.slug} en {city.period.stac}")
    ds = load(
        items,
        bands=["lwir11", "qa_pixel"],
        bbox=city.bbox,
        crs=city.crs,
        resolution=city.analysis.resolution,
        groupby="solar_day",
        chunks={},
    )
    lst = dn_to_celsius(ds["lwir11"]).where(landsat_qa_mask(ds["qa_pixel"]))
    out = lst.median("time", skipna=True).compute()
    out.name = "lst"
    out.attrs.update(units="degC", n_scenes=len(items), source="Landsat 8/9 C2 L2 ST_B10")
    return out


def _night_platform(
    city: CityConfig, platform: str | None = None, platforms: object | None = None
) -> str:
    """Valida y devuelve la plataforma MODIS nocturna (``aqua`` o ``terra``)."""
    if platforms is not None:
        if platform is not None:
            raise ValueError("Usa platform o platforms, no ambos")
        platform = platforms
    if platform is None:
        return city.analysis.night.platform
    if not isinstance(platform, str):
        values = tuple(platform)
        if len(set(values)) != 1:
            raise ValueError(
                "Solo se puede usar una plataforma MODIS nocturna (aqua o terra); "
                "no se pueden mezclar Terra y Aqua en una misma mediana"
            )
        platform = values[0]
    p = platform.strip().lower()
    if p not in MODIS_PLATFORM_PREFIX:
        raise ValueError(
            f"Plataforma MODIS nocturna inválida: {platform!r}. Usa: aqua o terra"
        )
    return p


def _night_item_platform(item) -> str | None:
    item_id = getattr(item, "id", None)
    if not isinstance(item_id, str):
        return None
    upper = item_id.upper()
    for name, prefix in MODIS_PLATFORM_PREFIX.items():
        if upper.startswith(prefix):
            return name
    return None


def search_lst_night(
    city: CityConfig, platform: str | None = None, platforms: object | None = None
) -> list:
    """Escenas MODIS LST/E diaria (v6.1) de una sola plataforma para la ciudad.

    Aqua (``MYD11A1``, ~01:30 hora solar local) es la plataforma por defecto;
    Terra (``MOD11A1``, ~22:30) es opcional. Nunca se mezclan Terra y Aqua.
    """
    p = _night_platform(city, platform, platforms)
    items = _catalog().search(
        collections=[MODIS_COLLECTION],
        bbox=city.bbox,
        datetime=city.period.stac,
    ).item_collection()
    return [item for item in items if _night_item_platform(item) == p]


def modis_night_to_celsius(dn: xr.DataArray) -> xr.DataArray:
    """``LST_Night_1km`` DN -> °C según MODIS v6.1 (escala 0.02 K). DN = 0 es nodata."""
    t = dn.where(dn > 0) * MODIS_LST_SCALE - KELVIN
    t.attrs["units"] = "degC"
    return t


def modis_qc_night_mask(qc: xr.DataArray) -> xr.DataArray:
    """True donde ``QC_Night`` permite usar la LST nocturna.

    Definición de bits del producto MOD11A1/MYD11A1 Collection 6.1 (MODIS LST
    User's Guide): bits 0-1 = QA obligatorio (0 bueno, 1 otra calidad, 2 sin
    LST por nubes, 3 sin LST por otros motivos); bits 6-7 = error de LST
    (0 <= 1 K, 1 <= 2 K, 2 <= 3 K, 3 > 3 K). Se conservan QA 0 y 1 y se
    descartan QA 2 y 3, el relleno/nodata y los píxeles con error > 3 K.
    """
    q = qc.fillna(255).astype("uint8")
    mandatory = q & 0b11
    lst_error = (q >> 6) & 0b11
    return (mandatory <= 1) & (lst_error < 3)


def load_lst_night(
    city: CityConfig,
    items: list | None = None,
    platform: str | None = None,
    platforms: object | None = None,
) -> xr.DataArray:
    """Mediana temporal de LST nocturna MODIS (°C) en la grilla de la ciudad.

    Carga ``LST_Night_1km`` y ``QC_Night`` de ``modis-11A1-061`` para una sola
    plataforma (Aqua por defecto, Terra opcional), convierte a °C y enmascara
    relleno, QA obligatorio 2/3 y error de LST > 3 K. La resolución nativa de
    MODIS es de ~1 km en la rejilla sinusoidal (~926.6 m); remuestrearla a la
    grilla de la ciudad no agrega detalle.
    """
    from odc.stac import load

    p = _night_platform(city, platform, platforms)
    if items is None:
        items = search_lst_night(city, p)
    else:
        items = list(items)
        tagged = [_night_item_platform(item) for item in items]
        if any(tag is not None for tag in tagged):
            # Nunca mezclar plataformas aunque el caller pase items de ambas.
            items = [item for item, tag in zip(items, tagged) if tag == p]
    if not items:
        raise RuntimeError(f"Sin escenas MODIS para {city.slug} en {city.period.stac}")
    ds = load(
        items,
        bands=["LST_Night_1km", "QC_Night"],
        bbox=city.bbox,
        crs=city.crs,
        resolution=city.analysis.resolution,
        groupby="solar_day",
        chunks={},
    )
    lst = modis_night_to_celsius(ds["LST_Night_1km"]).where(
        modis_qc_night_mask(ds["QC_Night"])
    )
    out = lst.median("time", skipna=True).compute()
    out.name = "lst_night"
    out.attrs.update(
        units="degC",
        n_scenes=len(items),
        source=MODIS_NIGHT_SOURCE,
        platform=p,
        native_resolution=MODIS_NATIVE_RESOLUTION,
        native_resolution_m=MODIS_RESOLUTION_M,
    )
    return out


def _modis_grid_template(city: CityConfig) -> xr.DataArray:
    """Plantilla vacía de la rejilla nativa sinusoidal MODIS que cubre ``city.bbox``."""
    import math

    import rioxarray  # noqa: F401
    from pyproj import CRS, Transformer
    from rasterio.transform import from_origin

    crs = CRS.from_proj4(MODIS_SINUSOIDAL)
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    x0, y0, x1, y1 = city.bbox
    xs: list[float] = []
    ys: list[float] = []
    steps = 16
    for i in range(steps + 1):
        t = i / steps
        for lon, lat in (
            (x0 + (x1 - x0) * t, y0),
            (x0 + (x1 - x0) * t, y1),
            (x0, y0 + (y1 - y0) * t),
            (x1, y0 + (y1 - y0) * t),
        ):
            px, py = transformer.transform(lon, lat)
            xs.append(px)
            ys.append(py)
    res = MODIS_RESOLUTION_M
    i0 = math.floor(min(xs) / res)
    i1 = math.ceil(max(xs) / res)
    j0 = math.floor(min(ys) / res)
    j1 = math.ceil(max(ys) / res)
    width = max(1, i1 - i0)
    height = max(1, j1 - j0)
    west = i0 * res
    north = j1 * res
    template = xr.DataArray(
        np.zeros((height, width), dtype="float32"),
        dims=("y", "x"),
        coords={
            "y": north - (np.arange(height) + 0.5) * res,
            "x": west + (np.arange(width) + 0.5) * res,
        },
    )
    return template.rio.write_crs(crs).rio.write_transform(
        from_origin(west, north, res, res)
    )


def modis_pixel_average(data: xr.DataArray, city: CityConfig) -> xr.DataArray:
    """Promedio de ``data`` en cada píxel nativo sinusoidal MODIS (~926.6 m).

    Reprojects/averages valid 30 m values (not nearest-neighbour or a threshold
    on 30 m green pixels) onto the actual MODIS 1 km grid. NaN/nodata pixels do
    not contribute to the per-cell average.
    """
    import rioxarray  # noqa: F401
    from rasterio.enums import Resampling

    src = data
    if src.rio.crs is None:
        src = src.rio.write_crs(city.crs)
    target = _modis_grid_template(city)
    out = src.rio.reproject(
        target.rio.crs,
        transform=target.rio.transform(),
        shape=target.shape,
        resampling=Resampling.average,
        nodata=np.nan,
    )
    out = out.where(np.isfinite(out))
    out.name = data.name
    out.attrs.update(getattr(data, "attrs", {}))
    out.attrs.update(
        native_resolution=MODIS_NATIVE_RESOLUTION,
        native_resolution_m=MODIS_RESOLUTION_M,
    )
    return out

def _planetary_load_gap_bands(
    city: CityConfig, like: xr.DataArray, items: list | None = None
) -> list[tuple[xr.Dataset, tuple[float, float]]]:
    from odc.stac import load

    items = items if items is not None else search_landsat(city)
    parts = []
    for platform, constants in _B10_K.items():
        sub = [i for i in items if i.properties.get("platform") == platform]
        if sub:
            ds = load(sub, bands=[*_ST_SCALE, "qa_pixel"], like=like, groupby="solar_day", chunks={})
            parts.append((ds.compute(), constants))
    return parts


def emissivity_by_ndvi(emis: xr.DataArray, ndvi: xr.DataArray, step: float = 0.1) -> xr.DataArray:
    """Emisividad estimada en toda la grilla: la mediana medida de cada tramo de NDVI en la misma ciudad."""
    out = xr.full_like(emis, float(emis.median(skipna=True)))
    for low in np.arange(-1, 1, step):
        band = (ndvi >= low) & (ndvi < low + step)
        known = emis.where(band)
        if int(known.count()) >= 50:
            out = out.where(~band, float(known.median(skipna=True)))
    return out


def lst_from_radiance(ds: xr.Dataset, emis: xr.DataArray, k1: float, k2: float) -> xr.DataArray:
    """LST (°C) con la ecuación de transferencia radiativa y una emisividad dada."""
    b = {n: ds[n].where(ds[n] > -9999) * _ST_SCALE[n] for n in ("trad", "atran", "urad", "drad")}
    surface = ((b["trad"] - b["urad"]) / b["atran"] - (1 - emis) * b["drad"]) / emis
    return k2 / np.log(k1 / surface.where(surface > 0) + 1) - KELVIN


def fill_lst_gaps(
    city: CityConfig, lst: xr.DataArray, ndvi: xr.DataArray, items: list | None = None
) -> tuple[xr.DataArray, xr.DataArray | None]:
    """Estima la LST donde el producto de USGS no la trae por falta de emisividad (ASTER GED).

    El hueco es fijo: está en todas las escenas, y en Concepción cubre más de la mitad de la ciudad. La radiancia
    y la atmósfera sí vienen, así que solo falta la emisividad, que se estima con el NDVI. Devuelve la LST y qué
    píxeles son estimados, o ``None`` si no había nada que estimar. ``attrs["gap_rmse_c"]`` es el error de aplicar
    el mismo método donde la LST sí existe.

    https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature-data-gaps-due-missing-aster-ged
    """
    if city.backend == "gee" and items is not None:
        raise ValueError(
            "El backend GEE no acepta una lista de items externa; usa la búsqueda de Earth Engine"
        )
    if float(lst.isnull().mean()) < _MIN_GAP:
        return lst, None
    parts = get_backend(city).load_gap_bands(city, lst, items)
    emis = xr.concat([ds["emis"].where(ds["emis"] > 0) for ds, _ in parts], "time").median("time") * _ST_SCALE["emis"]
    if int(emis.where(ndvi.notnull()).count()) < _MIN_CALIBRATION_PIXELS:
        log.warning("[%s] Sin emisividad suficiente para estimar la LST que falta", city.slug)
        return lst, None
    model = emissivity_by_ndvi(emis, ndvi)
    est = xr.concat(
        [lst_from_radiance(ds, model, *k).where(landsat_qa_mask(ds["qa_pixel"])) for ds, k in parts], "time"
    ).median("time", skipna=True)

    error = (est - lst).where(lst.notnull() & (ndvi >= 0))  # donde sí hay LST; NDVI < 0 suele ser agua
    filled = lst.isnull() & est.notnull()
    out = lst.where(~filled, est)
    out.attrs = {**lst.attrs, "gap_rmse_c": round(float(np.sqrt((error**2).mean())), 2)}
    log.info(
        "[%s] LST estimada en %.0f %% de los píxeles (error %.2f °C)",
        city.slug, 100 * float(filled.mean()), out.attrs["gap_rmse_c"],
    )
    return out, filled


def ndvi_from_bands(red: xr.DataArray, nir: xr.DataArray, offset: float = 0.0) -> xr.DataArray:
    """Calcula el NDVI adimensional entre -1 y 1 a partir de las bandas roja e
    infrarroja cercana, restando el offset en DN a ambas bandas.
    """
    red = red.astype("float32") - offset
    nir = nir.astype("float32") - offset
    den = nir + red
    ndvi = ((nir - red) / den.where(den != 0)).clip(-1, 1)
    ndvi.name = "ndvi"
    return ndvi


def _s2_offset(item) -> float:
    """Devuelve el offset en DN de una escena Sentinel-2: 1000 para baseline
    >= 4.0 y 0 en otro caso o si el valor es inválido.
    """
    baseline = str(item.properties.get("s2:processing_baseline", "0"))
    try:
        return _S2_BOA_OFFSET if float(baseline) >= 4.0 else 0.0
    except ValueError:
        return 0.0


def _planetary_load_ndvi(city: CityConfig, items: list | None = None) -> xr.DataArray:
    """Mediana temporal de NDVI Sentinel-2 en la misma grilla que la LST."""
    from odc.stac import load

    items = items if items is not None else search_sentinel2(city)
    if not items:
        raise RuntimeError(f"Sin escenas Sentinel-2 para {city.slug} en {city.period.stac}")
    composites = []
    # Agrupa por offset para no mezclar baselines con distinto DN
    for off in sorted({_s2_offset(i) for i in items}):
        sub = [i for i in items if _s2_offset(i) == off]
        ds = load(
            sub,
            bands=["B04", "B08", "SCL"],
            bbox=city.bbox,
            crs=city.crs,
            resolution=city.analysis.resolution,
            groupby="solar_day",
            chunks={},
            resampling={"SCL": "nearest", "*": "average"},
        )
        valid = ds["SCL"].isin(_S2_VALID_SCL) & (ds["B04"] > 0)
        composites.append(ndvi_from_bands(ds["B04"], ds["B08"], off).where(valid))
    out = xr.concat(composites, "time").median("time", skipna=True).compute()
    out.name = "ndvi"
    out.attrs.update(n_scenes=len(items), source="Sentinel-2 L2A")
    return out


# ESA WorldCover: 50 = construido, 80 = agua permanente
WC_BUILT = 50
WC_WATER = 80


def _planetary_load_landcover(city: CityConfig, like: xr.DataArray) -> xr.DataArray:
    """Clases ESA WorldCover (10 m, versión más reciente) remuestreadas por moda a la grilla de ``like``."""
    from odc.stac import load

    items = list(_catalog().search(collections=["esa-worldcover"], bbox=city.bbox).items())
    if not items:
        raise RuntimeError(f"Sin ESA WorldCover para {city.slug}")
    latest = max(i.datetime or i.properties.get("start_datetime") for i in items)
    items = [i for i in items if (i.datetime or i.properties.get("start_datetime")) == latest]
    ds = load(items, bands=["map"], like=like, resampling="mode", groupby="solar_day", chunks={})
    out = ds["map"].max("time").compute()
    out.name = "landcover"
    return out


class _PlanetaryBackend:
    load_lst = staticmethod(_planetary_load_lst)
    load_ndvi = staticmethod(_planetary_load_ndvi)
    load_landcover = staticmethod(_planetary_load_landcover)
    load_gap_bands = staticmethod(_planetary_load_gap_bands)


_PLANETARY_BACKEND = _PlanetaryBackend()


def get_backend(city: CityConfig) -> SatelliteBackend:
    """Devuelve el backend configurado en la ciudad; GEE se importa solo si se pide."""
    if city.backend == "gee":
        try:
            from openuhi.data import gee

            require_ee = getattr(gee, "require_ee", None)
            if require_ee is not None:
                require_ee()
        except ImportError as exc:
            raise ImportError(
                "El backend GEE requiere earthengine-api. "
                'Instala las dependencias opcionales con: pip install "openuhi[gee]"'
            ) from exc
        return gee
    if city.backend == "planetary":
        return _PLANETARY_BACKEND
    raise ValueError(f"backend inválido: {city.backend!r}. Usa: planetary, gee")


def load_lst(city: CityConfig, items: list | None = None) -> xr.DataArray:
    """Mediana temporal de LST (°C) sin nubes en la grilla de la ciudad."""
    return get_backend(city).load_lst(city, items)


def load_ndvi(city: CityConfig, items: list | None = None) -> xr.DataArray:
    """Mediana temporal de NDVI Sentinel-2 en la misma grilla que la LST."""
    return get_backend(city).load_ndvi(city, items)


def load_landcover(city: CityConfig, like: xr.DataArray) -> xr.DataArray:
    """Clases ESA WorldCover (10 m, versión más reciente) remuestreadas por moda a la grilla de ``like``."""
    return get_backend(city).load_landcover(city, like)


def align(ref: xr.DataArray, other: xr.DataArray) -> xr.DataArray:
    """Reproyecta ``other`` a la grilla de ``ref`` si difieren."""
    if other.shape == ref.shape and np.allclose(other.x, ref.x) and np.allclose(other.y, ref.y):
        return other
    import rioxarray  # noqa: F401

    return other.rio.reproject_match(ref)
