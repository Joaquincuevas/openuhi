"""Procesa ciudades incluidas y publica PNG/HTML/JSON en docs/ para el README y el sitio."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import math
import os
import re
import shutil
import sys
import time
from pathlib import Path

from openuhi import list_cities, load_city
from openuhi.timeseries import record_result

DOCS = Path(__file__).resolve().parents[1] / "docs"

README_FILES = (
    ("README.md", "."),
    ("README.es.md", ","),
    ("README.pt-BR.md", ","),
)
_MAPS_LINK_RE = re.compile(r"maps/([^/\s()?#]+)\.html")


def run(city, *, with_osm: bool = True, with_stations: bool = True):
    """Wrapper liviano sobre ``openuhi.pipeline.run`` para evitar importar GIS innecesariamente."""
    from openuhi.pipeline import run as pipeline_run

    return pipeline_run(city, with_osm=with_osm, with_stations=with_stations)


OSM_METRIC_KEYS = (
    "green_frac_hotspots",
    "green_frac_rest_urban",
    "n_hotspots_open_land",
    "hotspot_area_open_land_km2",
)
DEFAULT_OSM_RETRIES = 3
DEFAULT_OSM_RETRY_WAIT = 30.0


def load_results(docs_dir: Path) -> dict[str, dict]:
    """Lee ``docs/results.json`` si existe; si no, devuelve un diccionario vacío."""
    path = docs_dir / "results.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_results(docs_dir: Path, results: dict[str, dict]) -> Path:
    """Escribe ``docs/results.json`` con claves ordenadas y salto de línea final."""
    ordered = {slug: results[slug] for slug in sorted(results)}
    path = docs_dir / "results.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _format_readme_value(value, suffix: str, decimal: str) -> str | None:
    """Formatea un número para la tabla del README; ``None`` si falta o no es finito."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    if number == 0:
        number = 0.0
    text = f"{number:.2f}"
    if decimal != ".":
        text = text.replace(".", decimal)
    return f"{text} {suffix}"


def _replace_markdown_cell(line: str, index: int, content: str) -> str:
    """Reemplaza el contenido de una celda markdown conservando espacios y tuberías."""
    parts = line.split("|")
    if index >= len(parts):
        return line
    match = re.match(r"^(\s*)(.*?)(\s*)$", parts[index], flags=re.DOTALL)
    if match is None:
        return line
    leading, current, trailing = match.groups()
    if current == content:
        return line
    parts[index] = f"{leading}{content}{trailing}"
    return "|".join(parts)


def sync_readme_table(text: str, results: dict, *, decimal: str = ".") -> str:
    """Actualiza en el texto las celdas de SUHI y área de hotspots de cada ciudad.

    Solo toca las filas de la tabla que enlazan ``maps/<slug>.html`` y cuya
    ciudad aparece en ``results``; el resto del texto se conserva tal cual.
    """
    lines = text.splitlines(keepends=True)
    changed = False
    output: list[str] = []
    for line in lines:
        body = line
        ending = ""
        if body.endswith("\r\n"):
            body, ending = body[:-2], "\r\n"
        elif body.endswith("\n"):
            body, ending = body[:-1], "\n"
        elif body.endswith("\r"):
            body, ending = body[:-1], "\r"
        if "|" not in body or "maps/" not in body:
            output.append(line)
            continue
        match = _MAPS_LINK_RE.search(body)
        if match is None:
            output.append(line)
            continue
        slug = match.group(1)
        entry = results.get(slug)
        if not isinstance(entry, dict):
            output.append(line)
            continue
        parts = body.split("|")
        if len(parts) <= 4:
            output.append(line)
            continue
        new_body = body
        uhi = _format_readme_value(entry.get("uhi_urban_mean_c"), "°C", decimal)
        if uhi is not None:
            new_body = _replace_markdown_cell(new_body, 3, uhi)
        hotspot = _format_readme_value(entry.get("hotspot_area_km2"), "km²", decimal)
        if hotspot is not None:
            new_body = _replace_markdown_cell(new_body, 4, hotspot)
        if new_body != body:
            changed = True
            output.append(new_body + ending)
        else:
            output.append(line)
    if not changed:
        return text
    return "".join(output)


def sync_readmes(repo_root: Path, results: dict) -> list[Path]:
    """Sincroniza las tablas de los tres README; devuelve las rutas modificadas."""
    root = Path(repo_root)
    changed: list[Path] = []
    for filename, decimal in README_FILES:
        path = root / filename
        if not path.exists():
            continue
        original = path.read_bytes()
        text = original.decode("utf-8")
        updated = sync_readme_table(text, results, decimal=decimal)
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))
            changed.append(path)
    return changed


def has_osm_metrics(entry: dict | None) -> bool:
    """Indica si una entrada publicada ya cuenta con métricas de OpenStreetMap."""
    if not entry:
        return False
    if "osm" in entry:
        return bool(entry["osm"])
    return any(key in entry for key in OSM_METRIC_KEYS)


def resolve_cities(requested: list[str] | None, known: list[str] | None = None) -> list[str]:
    """Valida slugs solicitados contra las ciudades conocidas; vacío significa todas."""
    available = list(known if known is not None else list_cities())
    if not requested:
        return available
    seen: list[str] = []
    unknown: list[str] = []
    for raw in requested:
        slug = raw.strip()
        if not slug:
            continue
        if slug not in available:
            if slug not in unknown:
                unknown.append(slug)
        elif slug not in seen:
            seen.append(slug)
    if unknown:
        raise ValueError(
            f"Ciudad desconocida: {', '.join(unknown)}. Disponibles: {', '.join(available)}"
        )
    return seen or available


def _utc_today() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def _run_with_osm_retries(
    slug: str,
    retries: int,
    retry_wait: float,
    log: logging.Logger,
):
    """Ejecuta el pipeline con OSM reintentando con pausa ante fallos de Overpass."""
    attempts = max(1, retries)
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return run(load_city(slug), with_osm=True)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < attempts:
                pause = retry_wait * attempt
                log.warning(
                    "[%s] intento %d/%d con OSM falló (%s); esperando %.0fs…",
                    slug,
                    attempt,
                    attempts,
                    exc,
                    pause,
                )
                if pause > 0:
                    time.sleep(pause)
            else:
                log.warning("[%s] intento %d/%d con OSM falló: %s", slug, attempt, attempts, exc)
    assert last_exc is not None
    raise last_exc


def process_city(
    slug: str,
    existing_entry: dict | None,
    *,
    out_dir: Path,
    osm_retries: int = DEFAULT_OSM_RETRIES,
    osm_retry_wait: float = DEFAULT_OSM_RETRY_WAIT,
    log: logging.Logger,
) -> tuple[str, dict | None, Path | None]:
    """Procesa una ciudad y devuelve ``(estado, stats, carpeta_salida)``.

    Estados posibles: ``"updated"``, ``"kept"``, ``"failed"``.
    """
    osm_used = True
    try:
        res = _run_with_osm_retries(slug, osm_retries, osm_retry_wait, log)
    except Exception as exc:  # noqa: BLE001
        if has_osm_metrics(existing_entry):
            log.warning(
                "[%s] kept: OSM falló (%s); se conserva la versión publicada con OSM",
                slug,
                exc,
            )
            return "kept", None, None
        try:
            log.warning("[%s] reintento sin OSM: %s", slug, exc)
            res = run(load_city(slug), with_osm=False)
            osm_used = False
        except Exception as exc2:  # noqa: BLE001
            log.error("[%s] falló: %s", slug, exc2)
            return "failed", None, None

    out = res.save(out_dir)
    stats = dict(res.stats)
    stats["osm"] = osm_used
    stats["updated_utc"] = _utc_today()
    log.info("[%s] updated (osm=%s)", slug, osm_used)
    return "updated", stats, out


def _write_artifact(artifact_dir: Path, slug: str, status: str, stats: dict | None, out: Path | None) -> None:
    target = artifact_dir / slug
    target.mkdir(parents=True, exist_ok=True)
    payload: dict = {"slug": slug, "status": status}
    if status == "updated" and stats is not None and out is not None:
        shutil.copy(out / "map.png", target / "map.png")
        shutil.copy(out / "map.html", target / "map.html")
        payload["stats"] = stats
    (target / "result.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def merge_artifacts(artifacts_dir: Path, docs_dir: Path, log: logging.Logger) -> tuple[list[str], list[str]]:
    """Fusiona artefactos por ciudad en ``docs/`` sin perder ciudades existentes."""
    results = load_results(docs_dir)
    updated: list[str] = []
    kept: list[str] = []

    if not artifacts_dir.exists():
        log.warning("Carpeta de artefactos no encontrada: %s", artifacts_dir)
        return updated, kept

    (docs_dir / "img").mkdir(parents=True, exist_ok=True)
    (docs_dir / "maps").mkdir(parents=True, exist_ok=True)

    for meta_path in sorted(artifacts_dir.rglob("result.json")):
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        slug = data["slug"]
        status = data["status"]
        city_dir = meta_path.parent
        if status == "updated":
            shutil.copy(city_dir / "map.png", docs_dir / "img" / f"{slug}.png")
            shutil.copy(city_dir / "map.html", docs_dir / "maps" / f"{slug}.html")
            previous = results.get(slug)
            results[slug] = data["stats"]
            record_result(docs_dir, slug, data["stats"], previous)
            updated.append(slug)
            log.info("[%s] fusionado (updated)", slug)
        elif status == "kept":
            kept.append(slug)
            log.info("[%s] conservado (kept)", slug)

    if updated:
        write_results(docs_dir, results)
        sync_readmes(docs_dir.parent, results)
    return updated, kept


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Procesa ciudades y actualiza docs/results.json, mapas e imágenes."
    )
    parser.add_argument("cities", nargs="*", help="Slugs a procesar (vacío = todas)")
    parser.add_argument("--docs-dir", type=Path, default=DOCS, help="Carpeta docs/")
    parser.add_argument("--out-dir", type=Path, default=Path("output"), help="Carpeta temporal de salida")
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=None,
        help="Si se indica, guarda resultados por ciudad ahí sin modificar docs/",
    )
    parser.add_argument(
        "--merge-from",
        type=Path,
        default=None,
        help="Fusiona artefactos generados con --artifact-dir dentro de docs/",
    )
    parser.add_argument(
        "--list-json",
        action="store_true",
        help="Valida slugs (argumentos o env CITIES_INPUT) y los imprime como arreglo JSON",
    )
    parser.add_argument(
        "--osm-retries",
        type=int,
        default=DEFAULT_OSM_RETRIES,
        help="Máximo de intentos con OSM antes de rendirse (por defecto 3)",
    )
    parser.add_argument(
        "--osm-retry-wait",
        type=float,
        default=DEFAULT_OSM_RETRY_WAIT,
        help="Pausa base en segundos entre reintentos de OSM",
    )
    return parser.parse_args(argv)


def main(
    cities: list[str] | None = None,
    *,
    docs_dir: Path = DOCS,
    out_dir: Path = Path("output"),
    artifact_dir: Path | None = None,
    osm_retries: int = DEFAULT_OSM_RETRIES,
    osm_retry_wait: float = DEFAULT_OSM_RETRY_WAIT,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log = logging.getLogger("openuhi.gallery")

    try:
        slugs = resolve_cities(cities)
    except ValueError as exc:
        log.error("%s", exc)
        return 1

    results = load_results(docs_dir)
    updated: list[str] = []
    kept: list[str] = []
    failed: list[str] = []

    if artifact_dir is None:
        (docs_dir / "img").mkdir(parents=True, exist_ok=True)
        (docs_dir / "maps").mkdir(parents=True, exist_ok=True)

    for slug in slugs:
        previous = results.get(slug)
        status, stats, out = process_city(
            slug,
            previous,
            out_dir=out_dir,
            osm_retries=osm_retries,
            osm_retry_wait=osm_retry_wait,
            log=log,
        )
        if status == "updated" and stats is not None and out is not None:
            updated.append(slug)
            if artifact_dir is not None:
                _write_artifact(artifact_dir, slug, status, stats, out)
            else:
                shutil.copy(out / "map.png", docs_dir / "img" / f"{slug}.png")
                shutil.copy(out / "map.html", docs_dir / "maps" / f"{slug}.html")
                results[slug] = stats
                record_result(docs_dir, slug, stats, previous)
        elif status == "kept":
            kept.append(slug)
            if artifact_dir is not None:
                _write_artifact(artifact_dir, slug, status, None, None)
        else:
            failed.append(slug)

    if artifact_dir is None and updated:
        write_results(docs_dir, results)
        sync_readmes(docs_dir.parent, results)

    log.info("Resumen: updated=%s kept=%s failed=%s", updated, kept, failed)
    return 1 if failed else 0


def cli(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log = logging.getLogger("openuhi.gallery")

    if args.list_json:
        raw = args.cities or os.environ.get("CITIES_INPUT", "").split()
        try:
            slugs = resolve_cities(raw)
        except ValueError as exc:
            log.error("%s", exc)
            return 1
        print(json.dumps(slugs))
        return 0

    if args.merge_from is not None:
        merge_artifacts(args.merge_from, args.docs_dir, log)
        return 0

    return main(
        args.cities,
        docs_dir=args.docs_dir,
        out_dir=args.out_dir,
        artifact_dir=args.artifact_dir,
        osm_retries=args.osm_retries,
        osm_retry_wait=args.osm_retry_wait,
    )


if __name__ == "__main__":
    raise SystemExit(cli(sys.argv[1:]))
