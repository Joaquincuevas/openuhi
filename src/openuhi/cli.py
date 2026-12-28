"""CLI: ``openuhi run santiago``, ``openuhi info santiago``, ``cities``, ``connectors``."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from importlib.metadata import version

from openuhi.config import list_cities, load_city


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="openuhi", description="Monitor abierto de micro-islas de calor")
    p.add_argument("--version", action="version", version=f"openuhi {version('openuhi')}")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="Procesa una o más ciudades (slug o ruta .yaml)")
    r.add_argument("cities", nargs="+")
    r.add_argument("-o", "--out", default="output")
    r.add_argument("--no-osm", action="store_true", help="Omitir métricas OpenStreetMap")
    pop = r.add_mutually_exclusive_group()
    pop.add_argument("--population", dest="population", action="store_const", const=True,
                     help="Download WorldPop population estimate even for large countries")
    pop.add_argument("--no-population", dest="population", action="store_const", const=False,
                     help="Skip WorldPop population estimate")
    r.set_defaults(population="auto")
    r.add_argument("--no-stations", action="store_true")
    r.add_argument("--no-html", action="store_true", help="Do not write the interactive map (map.html)")
    r.add_argument("--no-png", action="store_true", help="Do not write the static map (map.png)")
    sub.add_parser("cities", help="Lista ciudades incluidas")
    info = sub.add_parser("info", help="Muestra la configuración de una ciudad")
    info.add_argument("city", help="Slug de una ciudad incluida o ruta a un archivo YAML")
    info.add_argument("--json", action="store_true", help="Print the settings as one JSON object")
    sub.add_parser("connectors", help="Lista conectores de estaciones instalados")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if a.cmd == "cities":
        slugs = list_cities()
        width = max(map(len, slugs), default=0)
        for slug in slugs:
            city = load_city(slug)
            print(f"{city.slug:{width}s}  {city.country}  {city.name}")
    elif a.cmd == "info":
        try:
            city = load_city(a.city)
        except (FileNotFoundError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 1

        if a.json:
            data = {
                "slug": city.slug,
                "name": city.name,
                "country": city.country,
                "bbox": city.bbox,
                "crs": city.crs,
                "period": {
                    "start": city.period.start.isoformat(),
                    "end": city.period.end.isoformat(),
                },
                "max_cloud": city.max_cloud,
            }
            print(json.dumps(data, indent=2, ensure_ascii=False))
            return 0

        print(f"Ciudad: {city.name}")
        print(f"País: {city.country}")
        print(f"BBox: {city.bbox}")
        print(f"CRS: {city.crs}")
        print(f"Período de análisis: {city.period.start} a {city.period.end}")
        print(f"Cobertura máxima de nubes: {city.max_cloud}%")
    elif a.cmd == "connectors":
        from openuhi.connectors import available

        for name, cls in sorted(available().items()):
            print(f"{name:12s} {cls.description}")
    else:
        from openuhi.pipeline import run

        try:
            cities = [load_city(c) for c in a.cities]
        except (FileNotFoundError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 1

        for city in cities:
            res = run(
                city,
                with_osm=not a.no_osm,
                with_stations=not a.no_stations,
                with_population=a.population,
            )
            out = res.save(a.out, html=not a.no_html, png=not a.no_png)
            print(json.dumps(res.stats, indent=2, ensure_ascii=False))
            print(f"Resultados en {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
