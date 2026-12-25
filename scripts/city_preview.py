"""Vista previa de ciudades nuevas o modificadas en un pull request (workflow City preview).

Uso: ``python scripts/city_preview.py <ciudad.yaml> [...]``. Por cada archivo cuenta escenas, corre
``openuhi run --no-osm --no-stations`` y escribe un resumen en inglés (stdout y, en Actions,
``GITHUB_STEP_SUMMARY``). Los mapas quedan en ``preview/<slug>/``. El contenido de los YAML viene de
quien abre el PR: se trata como dato no confiable.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from openuhi.config import CityConfig, load_city
from openuhi.data import satellite as S

MAX_CITIES = 3
MIN_SCENES = 3
RUN_TIMEOUT_S = 12 * 60  # tres ciudades caben en el timeout del job
CLOUD_STEPS = (30, 40, 50, 60, 70, 80)
OUT = Path("preview")
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]*")
GUIDE = (
    "Compare it with the example in "
    "[Add your city](https://joaquincuevas.github.io/openuhi/add-city/)."
)
NOTE = "All values are land **surface temperature** from Landsat 8/9, not air temperature."


def clean(text: object, limit: int = 300) -> str:
    """Deja un texto no confiable en una línea y sin marcas de Markdown o HTML."""
    return re.sub(r"[`<>\[\]|*_#\r\n]+", " ", str(text)).strip()[:limit]


def code(text: object, limit: int = 300) -> str:
    """Texto no confiable como código: conserva ``_`` y ``]``, que ayudan a ver el error."""
    return "`" + " ".join(str(text).replace("`", "'").split())[:limit] + "`"


def read_city(path: Path) -> CityConfig:
    city = load_city(path)
    if city.slug != path.stem or not SLUG.fullmatch(city.slug):
        raise ValueError(
            f"slug must match the file name ({path.stem}) and use only a-z, 0-9, '-' and '_'"
        )
    west, south, east, north = city.bbox
    if east - west >= 3 or north - south >= 3:
        raise ValueError("bbox must be smaller than 3 x 3 degrees")
    return city


def count(city: CityConfig) -> tuple[int, int, int]:
    """Escenas Landsat, fechas distintas entre ellas y escenas Sentinel-2."""
    landsat = S.search_landsat(city)
    dates = {item.datetime.date() for item in landsat}
    return len(landsat), len(dates), len(S.search_sentinel2(city))


def advice(city: CityConfig) -> list[str]:
    """Qué cambiar cuando faltan escenas, con conteos consultados (no estimados)."""
    wide = S.search_landsat(dataclasses.replace(city, max_cloud=101))
    clouds = [item.properties["eo:cloud_cover"] for item in wide]
    lines = ["", "**What to change**", ""]
    options = [(step, sum(c < step for c in clouds)) for step in CLOUD_STEPS if step > city.max_cloud]
    useful = []
    for step, n in options:
        if n > (useful[-1][1] if useful else 0):
            useful.append((step, n))
        if n >= MIN_SCENES:
            break
    for step, n in useful:
        lines.append(f"- `max_cloud: {step}` gives {n} Landsat scene(s) in the same period.")
    if not useful or useful[-1][1] < MIN_SCENES:
        lines.append(
            f"- Raising `max_cloud` up to {CLOUD_STEPS[-1]} does not reach {MIN_SCENES} scenes: "
            "widen `period` within the same season, or use the same months of another year."
        )
    else:
        lines.append("- You can also widen `period` within the same season.")
    lines.append(
        "\nEdit the YAML in this pull request's branch (the pencil icon on GitHub) "
        "and the preview runs again. Until your first contribution is merged, "
        "a maintainer may have to approve each new run."
    )
    return lines


def figures(stats: dict) -> list[str]:
    rows = [
        ("Reference surface temperature (°C)", "reference_temperature_c"),
        ("Mean urban surface heat island (°C)", "uhi_urban_mean_c"),
        ("95th percentile surface heat island (°C)", "uhi_p95_c"),
        ("Maximum surface heat island (°C)", "uhi_max_c"),
        ("Hotspot cells", "n_hotspots"),
        ("Hotspot area (km²)", "hotspot_area_km2"),
        ("Urban cells", "n_urban_cells"),
    ]
    lines = ["", "| Figure | Value |", "|---|---:|"]
    for label, key in rows:
        value = stats.get(key)
        lines.append(f"| {label} | {'missing' if value is None else value} |")
    return lines


def run_openuhi(path: Path, work: Path) -> tuple[bool, str]:
    cmd = [
        sys.executable, "-m", "openuhi.cli", "run", str(path),
        "--no-osm", "--no-stations", "--no-population",
    ]
    try:
        done = subprocess.run(
            [*cmd, "-o", str(work)],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUN_TIMEOUT_S,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
    except subprocess.TimeoutExpired:
        return False, f"the run took more than {RUN_TIMEOUT_S // 60} minutes; try a smaller bbox"
    print(done.stdout, done.stderr, sep="\n", file=sys.stderr)
    if done.returncode:
        last = (done.stderr.strip().splitlines() or ["unknown error"])[-1]
        return False, last
    return True, ""


def preview(path: Path) -> tuple[bool, list[str]]:
    """Devuelve si hubo mapa y las líneas del resumen de una ciudad."""
    head = [f"## {code(path.name)}", ""]
    try:
        city = read_city(path)
    except Exception as exc:  # noqa: BLE001 - cualquier YAML malo se explica, no rompe el resto
        return False, head + [
            f"❌ The file could not be loaded: {code(f'{type(exc).__name__}: {exc}')}",
            "",
            GUIDE,
        ]
    head = [f"## {clean(city.name, 80)} ({code(path.name)})", ""]
    try:
        landsat, dates, sentinel = count(city)
        head += [
            f"Period {city.period.start} → {city.period.end}, `max_cloud: {city.max_cloud:g}`.",
            "",
            f"**Scenes used:** {landsat} Landsat 8/9 on {dates} date(s), {sentinel} Sentinel-2.",
        ]
        tips = advice(city) if landsat < MIN_SCENES else []
        if not landsat or not sentinel:
            missing = "Landsat" if not landsat else "Sentinel-2"
            if landsat:
                tips = ["", "**What to change:** raise `max_cloud` or widen `period`."]
            return False, head + ["", f"❌ No {missing} scenes, so there is no map."] + tips

        with tempfile.TemporaryDirectory() as tmp:
            ok, error = run_openuhi(path, Path(tmp))
            if not ok:
                return False, head + ["", f"❌ `openuhi run` failed: {code(error)}"] + tips
            result = Path(tmp) / city.slug
            stats = json.loads((result / "summary.json").read_text(encoding="utf-8"))
            (OUT / city.slug).mkdir(parents=True, exist_ok=True)
            for name in ("map.png", "map.html"):
                shutil.copy(result / name, OUT / city.slug / name)
    except Exception as exc:  # noqa: BLE001 - fallos de red o de datos quedan en el resumen
        return False, head + ["", f"❌ Preview failed: {code(f'{type(exc).__name__}: {exc}')}"]

    status = "✅ Map generated." if landsat >= MIN_SCENES else (
        f"⚠️ Map generated from fewer than {MIN_SCENES} Landsat scenes: treat it as weak."
    )
    note = f"Download `map.png` and `map.html` from the artifacts of this run. {NOTE}"
    return True, head + ["", status] + figures(stats) + ["", note] + tips


def main(argv: list[str]) -> int:
    # Archivos borrados o ajenos a la carpeta de ciudades no llegan desde el workflow.
    paths = [Path(a) for a in argv]
    lines = ["# City preview", ""]
    failed = False
    if not paths:
        lines.append("No city YAML was added or changed.")
    for path in paths[:MAX_CITIES]:
        ok, section = preview(path)
        failed |= not ok
        lines += section + [""]
    if len(paths) > MAX_CITIES:
        skipped = ", ".join(code(p.name) for p in paths[MAX_CITIES:])
        lines.append(f"Only {MAX_CITIES} cities are previewed per pull request. Skipped: {skipped}.")
    text = "\n".join(lines) + "\n"
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text)
    return 1 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main(sys.argv[1:]))
