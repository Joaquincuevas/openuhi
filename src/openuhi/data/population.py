"""Población estimada desde WorldPop Global 2 (R2025A, 100 m, constrained).

Fuente: https://hub.worldpop.org/geodata/listing?id=135 (CC BY 4.0, DOI 10.5258/SOTON/WP00839).
No requiere cuenta ni credenciales. Si el servidor acepta peticiones por rango (HTTP 206), lee solo
la ventana de la ciudad; si no, descarga el GeoTIFF del país una vez a la carpeta de caché del
usuario y lee la ventana desde ahí.
"""

from __future__ import annotations

import logging
import math
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import requests
import xarray as xr

if TYPE_CHECKING:
    from openuhi.config import CityConfig

log = logging.getLogger("openuhi")

WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/"
    "R2025A/{year}/{iso3_upper}/v1/100m/constrained/{iso3_lower}_pop_{year}_CN_100m_R2025A_v1.tif"
)
WORLDPOP_MIN_YEAR = 2015
WORLDPOP_MAX_YEAR = 2030
TIMEOUT_S = 60
# Límite automático (100 MB): cubre PER (57), CHL (63), COL (64) y ARG (98 MB) y evita
# descargas grandes sin aviso en MEX (153), BRA (480) o USA (1514 MB).
AUTO_DOWNLOAD_MAX_BYTES = 100_000_000

# ISO 3166-1 alfa-2 -> alfa-3 (sin dependencias externas).
ISO2_TO_ISO3: dict[str, str] = {
    "AD": "AND", "AE": "ARE", "AF": "AFG", "AG": "ATG", "AI": "AIA", "AL": "ALB", "AM": "ARM",
    "AO": "AGO", "AQ": "ATA", "AR": "ARG", "AS": "ASM", "AT": "AUT", "AU": "AUS", "AW": "ABW",
    "AX": "ALA", "AZ": "AZE", "BA": "BIH", "BB": "BRB", "BD": "BGD", "BE": "BEL", "BF": "BFA",
    "BG": "BGR", "BH": "BHR", "BI": "BDI", "BJ": "BEN", "BL": "BLM", "BM": "BMU", "BN": "BRN",
    "BO": "BOL", "BQ": "BES", "BR": "BRA", "BS": "BHS", "BT": "BTN", "BV": "BVT", "BW": "BWA",
    "BY": "BLR", "BZ": "BLZ", "CA": "CAN", "CC": "CCK", "CD": "COD", "CF": "CAF", "CG": "COG",
    "CH": "CHE", "CI": "CIV", "CK": "COK", "CL": "CHL", "CM": "CMR", "CN": "CHN", "CO": "COL",
    "CR": "CRI", "CU": "CUB", "CV": "CPV", "CW": "CUW", "CX": "CXR", "CY": "CYP", "CZ": "CZE",
    "DE": "DEU", "DJ": "DJI", "DK": "DNK", "DM": "DMA", "DO": "DOM", "DZ": "DZA", "EC": "ECU",
    "EE": "EST", "EG": "EGY", "EH": "ESH", "ER": "ERI", "ES": "ESP", "ET": "ETH", "FI": "FIN",
    "FJ": "FJI", "FK": "FLK", "FM": "FSM", "FO": "FRO", "FR": "FRA", "GA": "GAB", "GB": "GBR",
    "GD": "GRD", "GE": "GEO", "GF": "GUF", "GG": "GGY", "GH": "GHA", "GI": "GIB", "GL": "GRL",
    "GM": "GMB", "GN": "GIN", "GP": "GLP", "GQ": "GNQ", "GR": "GRC", "GS": "SGS", "GT": "GTM",
    "GU": "GUM", "GW": "GNB", "GY": "GUY", "HK": "HKG", "HM": "HMD", "HN": "HND", "HR": "HRV",
    "HT": "HTI", "HU": "HUN", "ID": "IDN", "IE": "IRL", "IL": "ISR", "IM": "IMN", "IN": "IND",
    "IO": "IOT", "IQ": "IRQ", "IR": "IRN", "IS": "ISL", "IT": "ITA", "JE": "JEY", "JM": "JAM",
    "JO": "JOR", "JP": "JPN", "KE": "KEN", "KG": "KGZ", "KH": "KHM", "KI": "KIR", "KM": "COM",
    "KN": "KNA", "KP": "PRK", "KR": "KOR", "KW": "KWT", "KY": "CYM", "KZ": "KAZ", "LA": "LAO",
    "LB": "LBN", "LC": "LCA", "LI": "LIE", "LK": "LKA", "LR": "LBR", "LS": "LSO", "LT": "LTU",
    "LU": "LUX", "LV": "LVA", "LY": "LBY", "MA": "MAR", "MC": "MCO", "MD": "MDA", "ME": "MNE",
    "MF": "MAF", "MG": "MDG", "MH": "MHL", "MK": "MKD", "ML": "MLI", "MM": "MMR", "MN": "MNG",
    "MO": "MAC", "MP": "MNP", "MQ": "MTQ", "MR": "MRT", "MS": "MSR", "MT": "MLT", "MU": "MUS",
    "MV": "MDV", "MW": "MWI", "MX": "MEX", "MY": "MYS", "MZ": "MOZ", "NA": "NAM", "NC": "NCL",
    "NE": "NER", "NF": "NFK", "NG": "NGA", "NI": "NIC", "NL": "NLD", "NO": "NOR", "NP": "NPL",
    "NR": "NRU", "NU": "NIU", "NZ": "NZL", "OM": "OMN", "PA": "PAN", "PE": "PER", "PF": "PYF",
    "PG": "PNG", "PH": "PHL", "PK": "PAK", "PL": "POL", "PM": "SPM", "PN": "PCN", "PR": "PRI",
    "PS": "PSE", "PT": "PRT", "PW": "PLW", "PY": "PRY", "QA": "QAT", "RE": "REU", "RO": "ROU",
    "RS": "SRB", "RU": "RUS", "RW": "RWA", "SA": "SAU", "SB": "SLB", "SC": "SYC", "SD": "SDN",
    "SE": "SWE", "SG": "SGP", "SH": "SHN", "SI": "SVN", "SJ": "SJM", "SK": "SVK", "SL": "SLE",
    "SM": "SMR", "SN": "SEN", "SO": "SOM", "SR": "SUR", "SS": "SSD", "ST": "STP", "SV": "SLV",
    "SX": "SXM", "SY": "SYR", "SZ": "SWZ", "TC": "TCA", "TD": "TCD", "TF": "ATF", "TG": "TGO",
    "TH": "THA", "TJ": "TJK", "TK": "TKL", "TL": "TLS", "TM": "TKM", "TN": "TUN", "TO": "TON",
    "TR": "TUR", "TT": "TTO", "TV": "TUV", "TW": "TWN", "TZ": "TZA", "UA": "UKR", "UG": "UGA",
    "UM": "UMI", "US": "USA", "UY": "URY", "UZ": "UZB", "VA": "VAT", "VC": "VCT", "VE": "VEN",
    "VG": "VGB", "VI": "VIR", "VN": "VNM", "VU": "VUT", "WF": "WLF", "WS": "WSM", "XK": "XKX",
    "YE": "YEM", "YT": "MYT", "ZA": "ZAF", "ZM": "ZMB", "ZW": "ZWE",
}
_ISO3_VALUES = frozenset(ISO2_TO_ISO3.values())


def country_iso3(code: str) -> str:
    """Convierte un código de país ISO 3166-1 alfa-2 (o alfa-3) a alfa-3 en mayúsculas."""
    clean = code.strip().upper()
    if len(clean) == 2 and clean in ISO2_TO_ISO3:
        return ISO2_TO_ISO3[clean]
    if len(clean) == 3 and clean in _ISO3_VALUES:
        return clean
    raise ValueError(f"Código de país desconocido para WorldPop: {code!r}")


def population_year(city: CityConfig) -> int:
    """Año de WorldPop correspondiente al período de la ciudad (acotado a 2015–2030)."""
    year = city.period.end.year
    if year < WORLDPOP_MIN_YEAR or year > WORLDPOP_MAX_YEAR:
        clamped = min(max(year, WORLDPOP_MIN_YEAR), WORLDPOP_MAX_YEAR)
        log.warning(
            "[%s] WorldPop Global 2 cubre %d–%d; se usa %d en lugar de %d",
            city.slug, WORLDPOP_MIN_YEAR, WORLDPOP_MAX_YEAR, clamped, year,
        )
        return clamped
    return year


def worldpop_url(country: str, year: int) -> str:
    """URL del GeoTIFF de población constrained 100 m (R2025A v1) para un país y año."""
    iso3 = country_iso3(country)
    return WORLDPOP_URL.format(year=year, iso3_upper=iso3, iso3_lower=iso3.lower())


def default_cache_dir() -> Path:
    """Carpeta de caché del usuario para los GeoTIFF descargados de WorldPop."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "openuhi" / "worldpop"


def _supports_range(url: str, timeout: float = 15.0) -> bool:
    """Comprueba si el servidor honra peticiones por rango (HTTP 206 Partial Content)."""
    with requests.get(url, headers={"Range": "bytes=0-0"}, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        return resp.status_code == 206


def _parse_content_length(value: str | None) -> int | None:
    """Convierte el encabezado Content-Length a entero positivo, o None si falta o no es válido."""
    if not value:
        return None
    try:
        n = int(value)
    except ValueError:
        return None
    return n if n > 0 else None


def _remote_size(url: str, timeout: float = 15.0) -> int | None:
    """Tamaño en bytes informado por Content-Length mediante HEAD, o None si no se informa."""
    try:
        resp = requests.head(url, timeout=timeout, allow_redirects=True)
    except requests.RequestException:
        return None
    if resp.status_code >= 400:
        return None
    return _parse_content_length(resp.headers.get("Content-Length"))


def _download_once(url: str, dest: Path, timeout: float = TIMEOUT_S) -> Path:
    """Descarga ``url`` en ``dest`` de forma atómica verificando Content-Length."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".part", dir=dest.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh, requests.get(url, stream=True, timeout=timeout) as resp:
            resp.raise_for_status()
            expected = _parse_content_length(resp.headers.get("Content-Length"))
            received = 0
            for chunk in resp.iter_content(chunk_size=1 << 20):
                if chunk:
                    fh.write(chunk)
                    received += len(chunk)
            if received == 0:
                raise OSError(f"Descarga vacía desde {url}")
            if expected is not None and received != expected:
                raise OSError(f"Descarga incompleta desde {url}: {received} de {expected} bytes")
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return dest


def _read_window(source: str | Path, bbox: tuple[float, float, float, float], year: int, url: str) -> xr.DataArray:
    """Lee solo la ventana que cubre ``bbox`` (lon/lat) y devuelve un DataArray con NaN en nodata."""
    import rasterio
    import rioxarray  # noqa: F401
    from rasterio.windows import Window, from_bounds

    with rasterio.open(source) as src:
        west, south, east, north = bbox
        pad_x, pad_y = abs(src.res[0]), abs(src.res[1])
        win = from_bounds(west - pad_x, south - pad_y, east + pad_x, north + pad_y, src.transform)
        col_off = max(0, math.floor(win.col_off))
        row_off = max(0, math.floor(win.row_off))
        col_end = min(src.width, math.ceil(win.col_off + win.width))
        row_end = min(src.height, math.ceil(win.row_off + win.height))
        if col_end <= col_off or row_end <= row_off:
            raise ValueError(f"bbox {bbox} fuera del ráster de población ({src.bounds})")
        clipped = Window(col_off, row_off, col_end - col_off, row_end - row_off)
        data = src.read(1, window=clipped).astype("float64")
        if src.nodata is not None:
            data[data == src.nodata] = np.nan
        data[~np.isfinite(data)] = np.nan
        tf = src.window_transform(clipped)
        xs = tf.c + (np.arange(clipped.width) + 0.5) * tf.a
        ys = tf.f + (np.arange(clipped.height) + 0.5) * tf.e
        da = xr.DataArray(
            data,
            coords={"y": ys, "x": xs},
            dims=("y", "x"),
            name="pop",
            attrs={"year": year, "source": "WorldPop Global 2 R2025A", "url": url},
        )
        da = da.rio.write_crs(src.crs).rio.write_transform(tf)
        return da


def load_population(
    city: CityConfig,
    bbox: tuple[float, float, float, float] | None = None,
    cache_dir: Path | None = None,
    max_bytes: int | None = AUTO_DOWNLOAD_MAX_BYTES,
) -> xr.DataArray | None:
    """Carga la ventana de población WorldPop (100 m) que cubre ``bbox`` (por defecto, la ciudad).

    Si el servidor no soporta HTTP 206 por rango y el archivo supera ``max_bytes`` (cuando no es
    ``None``), registra una línea indicando el tamaño y cómo incluirlo y devuelve ``None``.
    """
    bbox = bbox or city.bbox
    year = population_year(city)
    iso3 = country_iso3(city.country)
    url = worldpop_url(city.country, year)
    cached = (cache_dir or default_cache_dir()) / Path(url).name
    if cached.exists() and cached.stat().st_size > 0:
        return _read_window(cached, bbox, year, url)
    if _supports_range(url):
        return _read_window(url, bbox, year, url)
    size = _remote_size(url)
    if size is not None and max_bytes is not None and size > max_bytes:
        log.warning(
            "[%s] WorldPop para %s pesa %.1f MB (límite automático %.0f MB); se omite. "
            "Usa --population o with_population=True para descargarlo.",
            city.slug, iso3, size / 1e6, max_bytes / 1e6,
        )
        return None
    size_txt = f"{size / 1e6:.1f} MB" if size is not None else "tamaño desconocido"
    log.info(
        "[%s] WorldPop sin lectura por rango; descargando %s (%s) una vez a %s",
        city.slug, iso3, size_txt, cached,
    )
    _download_once(url, cached)
    return _read_window(cached, bbox, year, url)
