"""Procesa todas las ciudades incluidas y publica PNG/HTML/JSON en docs/ para el README."""

from __future__ import annotations

import json
import logging
import shutil
import sys
from pathlib import Path

from openuhi import list_cities, load_city
from openuhi.pipeline import run

DOCS = Path(__file__).resolve().parents[1] / "docs"


def main(cities: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log = logging.getLogger("openuhi.gallery")
    results, failed = {}, []
    for slug in cities:
        try:
            res = run(load_city(slug))
        except Exception as e:  # noqa: BLE001
            try:  # reintento sin OSM (Overpass puede fallar o saturarse)
                log.warning("[%s] reintento sin OSM: %s", slug, e)
                res = run(load_city(slug), with_osm=False)
            except Exception as e2:  # noqa: BLE001
                log.error("[%s] falló: %s", slug, e2)
                failed.append(slug)
                continue
        out = res.save("output")
        shutil.copy(out / "map.png", DOCS / "img" / f"{slug}.png")
        shutil.copy(out / "map.html", DOCS / "maps" / f"{slug}.html")
        results[slug] = res.stats
    if results:
        (DOCS / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    return 1 if failed and not results else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or list_cities()))
