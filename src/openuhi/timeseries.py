"""Historial CSV de resultados periódicos por ciudad.

Cada ciudad publicada en la galería mantiene una fila por período en
``docs/timeseries/<slug>.csv``. El módulo es puro (solo biblioteca estándar) y
nunca sobrescribe historial mal formado de forma silenciosa.
"""

from __future__ import annotations

import csv
import datetime as dt
import math
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

COLUMNS = (
    "period",
    "uhi_urban_mean_c",
    "uhi_p95_c",
    "n_hotspots",
    "hotspot_area_km2",
    "n_landsat_scenes",
    "reference_method",
)

_DECIMAL_COLUMNS = ("uhi_urban_mean_c", "uhi_p95_c", "hotspot_area_km2")
_INTEGER_COLUMNS = ("n_hotspots", "n_landsat_scenes")
_STRING_COLUMNS = ("reference_method",)

Row = dict[str, str]


def _parse_period(value: Any) -> tuple[dt.date, dt.date]:
    """Valida un período ``YYYY-MM-DD/YYYY-MM-DD`` y devuelve sus fechas."""
    if not isinstance(value, str):
        raise ValueError(f"Período inválido: {value!r}")  # noqa: TRY004
    parts = value.split("/")
    if len(parts) != 2:
        raise ValueError(f"Período inválido: {value!r}")
    dates: list[dt.date] = []
    for part in parts:
        if (
            len(part) != 10
            or part[4] != "-"
            or part[7] != "-"
            or not (part[:4].isdigit() and part[5:7].isdigit() and part[8:].isdigit())
        ):
            raise ValueError(f"Período inválido: {value!r}")
        try:
            parsed = dt.date.fromisoformat(part)
        except ValueError as exc:
            raise ValueError(f"Período inválido: {value!r}") from exc
        if parsed.isoformat() != part:
            raise ValueError(f"Período inválido: {value!r}")
        dates.append(parsed)
    start, end = dates
    if end < start:
        raise ValueError(f"Período inválido: {value!r} (fin anterior al inicio)")
    return start, end


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    return isinstance(value, str) and not value.strip()


def _normalize_decimal(value: Any) -> str:
    if _is_empty(value):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Número decimal inválido: {value!r}") from exc
    if not math.isfinite(number):
        return ""
    if number == 0:
        number = 0.0
    return f"{number:.2f}"


def _normalize_integer(value: Any) -> str:
    if _is_empty(value):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Número entero inválido: {value!r}") from exc
    if not math.isfinite(number):
        return ""
    if not number.is_integer():
        raise ValueError(f"Número entero inválido: {value!r}")
    return str(int(number))


def _normalize_string(value: Any) -> str:
    if _is_empty(value):
        return ""
    return str(value)


def _normalize_row(row: Mapping[str, Any]) -> Row:
    """Construye una fila normalizada y validada con las columnas fijas."""
    if not isinstance(row, Mapping):
        raise ValueError("Fila inválida: se esperaba un diccionario")  # noqa: TRY004
    period = row.get("period")
    _parse_period(period)
    normalized: Row = {"period": str(period)}
    for column in _DECIMAL_COLUMNS:
        normalized[column] = _normalize_decimal(row.get(column))
    for column in _INTEGER_COLUMNS:
        normalized[column] = _normalize_integer(row.get(column))
    for column in _STRING_COLUMNS:
        normalized[column] = _normalize_string(row.get(column))
    return {column: normalized[column] for column in COLUMNS}


def _sort_rows(rows: list[Row]) -> list[Row]:
    return sorted(rows, key=lambda row: (_parse_period(row["period"]), row["period"]))


def upsert_row(rows: list[Row], stats: Mapping[str, Any]) -> list[Row]:
    """Inserta o reemplaza completa la fila del período de ``stats``.

    No muta ``rows`` ni ``stats``. Devuelve una lista nueva, normalizada y
    ordenada cronológicamente por ``(inicio, fin)``.
    """
    new_row = _normalize_row(stats)
    by_period: dict[str, Row] = {}
    for row in rows:
        normalized = _normalize_row(row)
        period = normalized["period"]
        if period in by_period:
            raise ValueError(f"Período duplicado: {period}")
        by_period[period] = normalized
    by_period[new_row["period"]] = new_row
    return _sort_rows(list(by_period.values()))


def read_timeseries(path: str | os.PathLike[str]) -> list[Row]:
    """Lee un CSV de series temporales; devuelve ``[]`` si el archivo no existe.

    Un archivo mal formado, cabecera desconocida, columnas incorrectas o
    períodos inválidos/duplicados lanzan ``ValueError``.
    """
    path = Path(path)
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            raw_rows = list(csv.reader(handle))
    except (csv.Error, UnicodeDecodeError) as exc:
        raise ValueError(f"CSV de series temporales mal formado: {path}") from exc
    if not raw_rows:
        raise ValueError(f"CSV de series temporales vacío: {path}")
    header = raw_rows[0]
    if tuple(header) != COLUMNS:
        raise ValueError(f"Cabecera de series temporales inválida en {path}: {header!r}")

    rows: list[Row] = []
    seen: set[str] = set()
    for line_no, raw in enumerate(raw_rows[1:], start=2):
        if len(raw) != len(COLUMNS):
            raise ValueError(
                f"Fila {line_no} con {len(raw)} columnas (se esperaban {len(COLUMNS)}): {path}"
            )
        normalized = _normalize_row(dict(zip(COLUMNS, raw)))
        period = normalized["period"]
        if period in seen:
            raise ValueError(f"Período duplicado {period} en {path}")
        seen.add(period)
        rows.append(normalized)
    return _sort_rows(rows)


def write_timeseries(path: str | os.PathLike[str], rows: list[Row]) -> bool:
    """Escribe el CSV normalizado y ordenado de forma atómica.

    Devuelve ``True`` si los bytes del archivo cambiaron y ``False`` si el
    contenido resultante es idéntico al existente (en ese caso no reescribe).
    """
    path = Path(path)
    # Normaliza y valida todas las filas, rechazando duplicados.
    by_period: dict[str, Row] = {}
    for row in rows:
        normalized_row = _normalize_row(row)
        period = normalized_row["period"]
        if period in by_period:
            raise ValueError(f"Período duplicado: {period}")
        by_period[period] = normalized_row
    ordered = _sort_rows(list(by_period.values()))

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(ordered)
        if path.exists() and path.read_bytes() == tmp_path.read_bytes():
            return False
        # mkstemp crea el temporal con modo 0600; conserva el modo previo o usa 0644.
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
        tmp_path = None
        return True
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def record_result(
    docs_dir: str | os.PathLike[str],
    slug: str,
    stats: Mapping[str, Any],
    previous: Mapping[str, Any] | None = None,
) -> bool:
    """Registra un resultado en ``docs_dir/timeseries/<slug>.csv``.

    Si el CSV aún no existe y ``previous`` (la entrada previa de
    ``results.json``) tiene un período válido, se usa como semilla histórica.
    Devuelve si el archivo fue reescrito.
    """
    path = Path(docs_dir) / "timeseries" / f"{slug}.csv"
    rows = read_timeseries(path)
    if not path.exists() and isinstance(previous, Mapping):
        try:
            seed = _normalize_row(previous)
        except ValueError:
            seed = None
        if seed is not None:
            rows = [seed]
    rows = upsert_row(rows, stats)
    return write_timeseries(path, rows)
