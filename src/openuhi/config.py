"""Configuración por ciudad: un archivo YAML = una ciudad."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import MISSING, dataclass, field, fields
from importlib import resources
from pathlib import Path
from typing import Any, Literal

import yaml

CITIES_PACKAGE = "openuhi.cities"


@dataclass(frozen=True)
class Period:
    start: dt.date
    end: dt.date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"period.end ({self.end}) is earlier than period.start ({self.start})")

    @property
    def stac(self) -> str:
        return f"{self.start.isoformat()}/{self.end.isoformat()}"


PERIOD_MODES = ("latest", "configured", "year")
PERIOD_READY_DAYS = 7


def _shift_date(date: dt.date, year: int) -> dt.date:
    """Mueve una fecha a otro año; 29 de febrero se ajusta al 28 si el año no es bisiesto."""
    if date.month == 2 and date.day == 29:
        try:
            return dt.date(year, 2, 29)
        except ValueError:
            return dt.date(year, 2, 28)
    return dt.date(year, date.month, date.day)


def shift_period(period: Period, years: int) -> Period:
    """Desplaza ambas fechas del período la misma cantidad de años."""
    return Period(
        _shift_date(period.start, period.start.year + years),
        _shift_date(period.end, period.end.year + years),
    )


def period_for_year(period: Period, end_year: int) -> Period:
    """Ventana propia de la ciudad en el año calendario en que termina la temporada."""
    return shift_period(period, end_year - period.end.year)


def latest_completed_period(
    period: Period,
    today: dt.date | None = None,
    *,
    delay_days: int = PERIOD_READY_DAYS,
) -> Period:
    """Ocurrencia más reciente de la ventana configurada ya terminada y con datos disponibles."""
    today = today or dt.datetime.now(dt.UTC).date()
    years = today.year - period.end.year
    candidate = shift_period(period, years)
    while candidate.end + dt.timedelta(days=delay_days) > today:
        years -= 1
        candidate = shift_period(period, years)
    return candidate


def resolve_period(
    period: Period,
    *,
    mode: str = "configured",
    year: int | None = None,
    today: dt.date | None = None,
    delay_days: int = PERIOD_READY_DAYS,
) -> Period:
    """Elige el período a analizar según el modo, rechazando fechas aún no terminadas."""
    today = today or dt.datetime.now(dt.UTC).date()
    if mode not in PERIOD_MODES:
        raise ValueError(f"Invalid period_mode: {mode!r}. Use: {', '.join(PERIOD_MODES)}")
    if mode == "year":
        if year is None:
            raise ValueError("period_mode=year requires a year")
        if isinstance(year, bool) or not isinstance(year, int):
            raise ValueError(f"Invalid year: {year!r}")
        selected = period_for_year(period, year)
    elif mode == "latest":
        if year is not None:
            raise ValueError("--year can only be used with period_mode=year")
        selected = latest_completed_period(period, today, delay_days=delay_days)
    else:
        if year is not None:
            raise ValueError("--year can only be used with period_mode=year")
        selected = period
    if selected.end + dt.timedelta(days=delay_days) > today:
        raise ValueError(
            f"The period {selected.stac} has not ended yet or its data is not yet available "
            f"(expected {delay_days} days after {selected.end.isoformat()})"
        )
    return selected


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
        raise ValueError(f"Latitude out of range: {lat!r}")
    if not -180 <= lon <= 180:
        raise ValueError(f"Longitude out of range: {lon!r}")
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
            raise ValueError(f"Invalid reference.method: {self.method!r}")
        if not 0 <= self.percentile <= 100:
            raise ValueError(f"reference.percentile must be between 0 and 100: {self.percentile!r}")


NIGHT_PLATFORMS = ("aqua", "terra")


@dataclass(frozen=True)
class NightConfig:
    """Capa opcional de LST nocturna MODIS (Aqua MYD11A1 o Terra MOD11A1).

    Desactivada por defecto. Solo se puede elegir una plataforma: Terra (~22:30)
    y Aqua (~01:30) pasan con 4-5 h de diferencia y no se deben mezclar en una
    misma mediana. Aqua es la opción por defecto.
    """

    enabled: bool = False
    platforms: tuple[str, ...] = ("aqua",)

    def __post_init__(self) -> None:
        raw = (self.platforms,) if isinstance(self.platforms, str) else tuple(self.platforms)
        if not raw:
            raise ValueError(
                "analysis.night.platforms must include a platform: aqua or terra"
            )
        bad = [p for p in raw if p not in NIGHT_PLATFORMS]
        if bad:
            raise ValueError(
                "Invalid analysis.night.platforms: "
                + ", ".join(map(repr, bad))
                + f". Choose one of: {', '.join(NIGHT_PLATFORMS)}"
            )
        unique = tuple(dict.fromkeys(raw))
        if len(unique) > 1:
            raise ValueError(
                "analysis.night.platforms must select exactly one platform "
                "(aqua or terra). Cannot combine Terra and Aqua in the same median"
            )
        object.__setattr__(self, "platforms", unique)

    @property
    def platform(self) -> str:
        """Plataforma seleccionada (``aqua`` o ``terra``)."""
        return self.platforms[0]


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
    night: NightConfig = field(default_factory=NightConfig)


@dataclass(frozen=True)
class StationSource:
    connector: str
    options: dict[str, Any] = field(default_factory=dict)


def _check_fields(schema: type, data: dict[str, Any], section: str = "") -> None:
    prefix = f"{section}: " if section else ""
    if not isinstance(data, dict):
        raise ValueError(f"{prefix}expected an object")  # noqa: TRY004 - error del YAML para la CLI
    config_fields = fields(schema)
    unknown = data.keys() - {f.name for f in config_fields}
    missing = [
        f.name for f in config_fields
        if f.default is MISSING and f.default_factory is MISSING and f.name not in data
    ]
    errors = []
    if unknown:
        errors.append("Unknown fields: " + ", ".join(sorted(map(repr, unknown))))
    if missing:
        errors.append("Missing required fields: " + ", ".join(missing))
    if errors:
        raise ValueError(prefix + ". ".join(errors))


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
    backend: Literal["planetary", "gee"] = "planetary"

    def __post_init__(self) -> None:
        if self.backend not in ("planetary", "gee"):
            raise ValueError(f"Invalid backend: {self.backend!r}. Use: planetary, gee")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.slug):
            raise ValueError(
                f"Invalid slug: {self.slug!r}. Use only lowercase letters, "
                "digits, '-' and '_' (a simple filename)."
            )
        x0, y0, x1, y1 = self.bbox
        if not (-180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90):
            raise ValueError(f"Invalid bbox for {self.slug}: {self.bbox}")

        from pyproj import CRS
        crs = CRS.from_user_input(self.crs)
        if not crs.is_projected:
            raise ValueError(
                f"CRS {self.crs} is not a projected coordinate system. "
                "A projected CRS in meters is required. "
                "See the UTM zone rule in docs/add-city.md"
            )
        unit = crs.axis_info[0].unit_name.lower() if crs.axis_info else ""
        if unit != "metre":
            raise ValueError(
                f"CRS {self.crs} does not use meters. "
                f"Detected unit: {unit}. "
                "A projected CRS in meters is required. "
                "See the UTM zone rule in docs/add-city.md"
            )

    @property
    def center(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.bbox
        return ((y0 + y1) / 2, (x0 + x1) / 2)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CityConfig:
        d = dict(d)
        _check_fields(cls, d)

        p = d.pop("period")
        _check_fields(Period, p, "period")
        period = Period(_date(p["start"]), _date(p["end"]))

        raw_analysis = d.pop("analysis", None) or {}
        _check_fields(AnalysisConfig, raw_analysis, "analysis")
        a = dict(raw_analysis)
        raw_ref = a.pop("reference", None) or {}
        _check_fields(ReferenceConfig, raw_ref, "analysis.reference")
        ref = ReferenceConfig(**raw_ref)
        raw_night = a.pop("night", None) or {}
        if not isinstance(raw_night, dict):
            raise TypeError("analysis.night must be an object with enabled and platforms")
        raw_night = dict(raw_night)
        if "platform" in raw_night:
            if "platforms" in raw_night:
                raise ValueError("analysis.night: use either 'platforms' or 'platform', not both")
            raw_night["platforms"] = (raw_night.pop("platform"),)
        try:
            night = NightConfig(**raw_night)
        except TypeError as exc:
            raise ValueError(f"Invalid analysis.night: {exc}") from exc
        analysis = AnalysisConfig(reference=ref, night=night, **a)
        stations = []
        for i, source in enumerate(d.pop("stations", None) or []):
            _check_fields(StationSource, source, f"stations[{i}]")
            stations.append(StationSource(**source))
        return cls(
            bbox=tuple(float(v) for v in d.pop("bbox")),  # type: ignore[arg-type]
            period=period,
            analysis=analysis,
            stations=tuple(stations),
            **d,
        )


def _date(v: str | dt.date) -> dt.date:
    return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v))


def load_city(name_or_path: str | Path) -> CityConfig:
    """Carga una ciudad por slug incluido (``santiago``) o por ruta a un ``.yaml``."""
    p = Path(name_or_path)
    if p.suffix in {".yaml", ".yml"} and p.exists():
        text = p.read_text(encoding="utf-8")
        filename = p.name
    else:
        res = resources.files(CITIES_PACKAGE) / f"{name_or_path}.yaml"
        if not res.is_file():
            raise FileNotFoundError(
                f"City '{name_or_path}' not found. Available: {', '.join(list_cities())}"
            )
        text = res.read_text(encoding="utf-8")
        filename = res.name
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        location = filename
        if mark is not None:
            location += f", line {mark.line + 1}"
        elif isinstance(exc, yaml.reader.ReaderError):
            line = text.count("\n", 0, exc.position) + 1
            location += f", line {line}"
        detail = getattr(exc, "problem", None) or str(exc)
        detail = " ".join(detail.split())
        raise ValueError(f"{location}: invalid YAML: {detail}") from exc
    if data is None:
        raise ValueError(f"{filename}: empty city YAML")
    if not isinstance(data, dict):
        raise ValueError(  # noqa: TRY004 - error del YAML para la CLI
            f"{filename}: expected a YAML mapping of key: value fields"
        )
    return CityConfig.from_dict(data)


def load_city_period(name: str) -> Period:
    """Lee solo el período configurado de una ciudad incluida, sin validar el resto del YAML.

    Sirve para trabajos ligeros (por ejemplo, el job ``list`` de la galería) que no
    tienen instaladas las dependencias geoespaciales.
    """
    res = resources.files(CITIES_PACKAGE) / f"{name}.yaml"
    if not res.is_file():
        raise FileNotFoundError(
            f"City '{name}' not found. Available: {', '.join(list_cities())}"
        )
    data = yaml.safe_load(res.read_text(encoding="utf-8"))
    p = data["period"]
    return Period(_date(p["start"]), _date(p["end"]))


def list_cities() -> list[str]:
    return sorted(
        f.name.removesuffix(".yaml")
        for f in resources.files(CITIES_PACKAGE).iterdir()
        if f.name.endswith(".yaml")
    )
