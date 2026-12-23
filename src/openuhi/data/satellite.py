"""Descarga de LST (Landsat 8/9 C2 L2) y NDVI (Sentinel-2 L2A) desde Microsoft Planetary Computer.

No requiere credenciales: las URLs se firman con ``planetary_computer.sign_inplace``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import xarray as xr

if TYPE_CHECKING:
    from openuhi.config import CityConfig

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

# Landsat Collection 2 Level-2, banda ST_B10 -> Kelvin
LST_SCALE = 0.00341802
LST_OFFSET = 149.0
KELVIN = 273.15

# QA_PIXEL bits: 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow, 5 snow, 7 water
_LANDSAT_BAD_BITS = (1, 2, 3, 4, 5)

# Sentinel-2 SCL válidas: 4 vegetación, 5 suelo desnudo, 6 agua, 7 sin clasificar (nubes bajas prob.)
_S2_VALID_SCL = (4, 5, 6, 7)
# Desde processing baseline 04.00 (ene-2022) los DN incluyen un offset de +1000
_S2_BOA_OFFSET = 1000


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


def load_lst(city: CityConfig, items: list | None = None) -> xr.DataArray:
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


def load_ndvi(city: CityConfig, items: list | None = None) -> xr.DataArray:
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


def load_landcover(city: CityConfig, like: xr.DataArray) -> xr.DataArray:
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


def align(ref: xr.DataArray, other: xr.DataArray) -> xr.DataArray:
    """Reproyecta ``other`` a la grilla de ``ref`` si difieren."""
    if other.shape == ref.shape and np.allclose(other.x, ref.x) and np.allclose(other.y, ref.y):
        return other
    import rioxarray  # noqa: F401

    return other.rio.reproject_match(ref)
