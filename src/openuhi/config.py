"""Configuración por ciudad: un archivo YAML = una ciudad."""

from __future__ import annotations

import datetime as dt
from dataclasses import MISSING, dataclass, field, fields
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

CITIES_PACKAGE = "openuhi.cities"


@dataclass(frozen=True)
class Period:
    start: dt.date
    end: dt.date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"period.end ({self.end}) es anterior a period.start ({self.start})")

    @property
    def stac(self) -> str:
        return f"{self.start.isoformat()}/{self.end.isoformat()}"


def suggested_period(lat: float, today: dt.date | None = None) -> Period:
    """Verano local más reciente que ya terminó en ``today`` (por defecto, hoy).

    Hemisferio sur: 1 de diciembre a 15 de marzo. Hemisferio norte: 1 de junio a 31 de agosto.
    En el trópico (``abs(lat) < 23.44``) conviene cambiarlo por la estación seca local.
    """
    today = today or dt.date.today()
    if lat < 0:
        year = today.year if today > dt.date(today.year, 3, 15) else today.year - 1
        return Period(dt.date(year - 1, 12, 1), dt.date(year, 3, 15))
    year = today.year if today > dt.date(today.year, 8, 31) else today.year - 1
    return Period(dt.date(year, 6, 1), dt.date(year, 8, 31))


def utm_epsg(lat: float, lon: float) -> str:
    """Código EPSG de la zona UTM que contiene el punto (lat, lon) en grados.

    Zona = floor((lon + 180) / 6) + 1; norte: EPSG:326<zona>, sur: EPSG:327<zona>.
    """
    if not -90 <= lat <= 90:
        raise ValueError(f"latitud fuera de rango: {lat!r}")
    if not -180 <= lon <= 180:
        raise ValueError(f"longitud fuera de rango: {lon!r}")
    zone = min(int((lon + 180) // 6) + 1, 60)
    return f"EPSG:{(32700 if lat < 0 else 32600) + zone}"


@dataclass(frozen=True)
class ReferenceConfig:
    """Cómo se define la temperatura de referencia 'no urbana'.

    - ``green``: mediana de LST en píxeles con NDVI >= ``ndvi_min``.
    - ``percentile``: percentil ``percentile`` de LST de toda la escena.
    """

    method: str = "green"
    ndvi_min: float = 0.5
    percentile: float = 10.0

    def __post_init__(self) -> None:
        if self.method not in {"green", "percentile"}:
            raise ValueError(f"reference.method inválido: {self.method!r}")
        if not 0 <= self.percentile <= 100:
            raise ValueError(f"reference.percentile debe estar entre 0 y 100: {self.percentile!r}")


@dataclass(frozen=True)
class AnalysisConfig:
    resolution: int = 30  # m, resolución de trabajo (Landsat TIRS remuestreado)
    grid_size: int = 250  # m, celda para micro-islas
    hotspot_z: float = 2.58  # Gi* mínimo para micro-isla (2.58 ≈ p<0.01)
    urban_min: float = 0.25  # fracción construida mínima (WorldCover) para celda urbana
    building_min: float = 0.05  # bajo esta fracción edificada (OSM) una zona caliente puede ser terreno abierto…
    road_min: float = 10.0  # …si además tiene menos calles que esto (km/km²): hay barrios sin casas mapeadas
    pop_min: float = 100.0  # …y menos residentes estimados por celda (bajo esto puede ser derrame del modelo)
    reference: ReferenceConfig = field(default_factory=ReferenceConfig)


@dataclass(frozen=True)
class StationSource:
    connector: str
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CityConfig:
    name: str
    slug: str
    country: str
    bbox: tuple[float, float, float, float]  # lon_min, lat_min, lon_max, lat_max (EPSG:4326)
    crs: str
    period: Period
    max_cloud: float = 20.0
    analysis: AnalysisConfig = field(default_factory=AnalysisConfig)
    stations: tuple[StationSource, ...] = ()
    attribution: str = ""

    def __post_init__(self) -> None:
        x0, y0, x1, y1 = self.bbox
        if not (-180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90):
            raise ValueError(f"bbox inválido para {self.slug}: {self.bbox}")

        from pyproj import CRS
        crs = CRS.from_user_input(self.crs)
        if not crs.is_projected:
            raise ValueError(
                f"crs {self.crs} no es un sistema de coordenadas proyectado. "
                "Se necesita un CRS proyectado en metros. "
                "Ver regla de zona UTM en docs/add-city.md"
            )
        unit = crs.axis_info[0].unit_name.lower() if crs.axis_info else ""
        if unit != "metre":
            raise ValueError(
                f"crs {self.crs} no usa metros como unidad. "
                f"Unidad detectada: {unit}. "
                "Se necesita un CRS proyectado en metros. "
                "Ver regla de zona UTM en docs/add-city.md"
            )

    @property
    def center(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.bbox
        return ((y0 + y1) / 2, (x0 + x1) / 2)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CityConfig:
        d = dict(d)
        city_fields = fields(cls)
        unknown = d.keys() - {f.name for f in city_fields}
        missing = [
            f.name for f in city_fields
            if f.default is MISSING and f.default_factory is MISSING and f.name not in d
        ]
        errors = []
        if unknown:
            errors.append("Campos desconocidos: " + ", ".join(sorted(map(repr, unknown))))
        if missing:
            errors.append("Faltan campos obligatorios: " + ", ".join(missing))
        if errors:
            raise ValueError(". ".join(errors))

        p = d.pop("period")
        period = Period(_date(p["start"]), _date(p["end"]))
        a = dict(d.pop("analysis", {}) or {})
        ref = ReferenceConfig(**(a.pop("reference", {}) or {}))
        analysis = AnalysisConfig(reference=ref, **a)
        stations = tuple(StationSource(**s) for s in d.pop("stations", []) or [])
        return cls(
            bbox=tuple(float(v) for v in d.pop("bbox")),  # type: ignore[arg-type]
            period=period,
            analysis=analysis,
            stations=stations,
            **d,
        )


def _date(v: str | dt.date) -> dt.date:
    return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v))


def load_city(name_or_path: str | Path) -> CityConfig:
    """Carga una ciudad por slug incluido (``santiago``) o por ruta a un ``.yaml``."""
    p = Path(name_or_path)
    if p.suffix in {".yaml", ".yml"} and p.exists():
        text = p.read_text(encoding="utf-8")
    else:
        res = resources.files(CITIES_PACKAGE) / f"{name_or_path}.yaml"
        if not res.is_file():
            raise FileNotFoundError(
                f"Ciudad '{name_or_path}' no encontrada. Disponibles: {', '.join(list_cities())}"
            )
        text = res.read_text(encoding="utf-8")
    return CityConfig.from_dict(yaml.safe_load(text))


def list_cities() -> list[str]:
    return sorted(
        f.name.removesuffix(".yaml")
        for f in resources.files(CITIES_PACKAGE).iterdir()
        if f.name.endswith(".yaml")
    )
