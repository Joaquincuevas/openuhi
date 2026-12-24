"""Genera la página de mapas a partir de ``docs/results.json`` y los YAML de ciudades.

Así, cada vez que el workflow Gallery agrega una ciudad, el sitio la muestra sin editar nada.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "<!-- gallery -->"
REPO = "https://github.com/Joaquincuevas/openuhi/blob/main"


def _gallery() -> str:
    results = json.loads((ROOT / "docs" / "results.json").read_text(encoding="utf-8"))
    ranked = sorted(results.items(), key=lambda kv: -(kv[1].get("uhi_urban_mean_c") or 0))
    lines = [
        "| City | Mean urban SUHI (°C) | Hotspot cells | On open land | Hotspot area (km²) | Config |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for slug, s in ranked:
        lines.append(
            f"| [{s['city']}](#{slug}) | {s.get('uhi_urban_mean_c', '–')} | {s['n_hotspots']} "
            f"| {s.get('n_hotspots_open_land', '–')} "
            f"| {s['hotspot_area_km2']} | [YAML]({REPO}/src/openuhi/cities/{slug}.yaml) |"
        )
    for slug, s in ranked:
        if not (ROOT / "docs" / "maps" / f"{slug}.html").exists():
            continue
        start, end = s["period"].split("/")
        period = (
            f"Period {start} → {end} · {s.get('n_landsat_scenes', '?')} Landsat scenes · "
            f"[open full screen](maps/{slug}.html){{ target=_blank }}"
        )
        iframe = (
            f'<iframe class="uhi-map" src="../maps/{slug}.html" loading="lazy" '
            f'title="Heat island map of {s["city"]}"></iframe>'
        )
        lines += ["", f"## {s['city']} {{ #{slug} }}", "", period, "", iframe]
    return "\n".join(lines)


def on_page_markdown(markdown: str, **_) -> str:
    return markdown.replace(MARKER, _gallery()) if MARKER in markdown else markdown
