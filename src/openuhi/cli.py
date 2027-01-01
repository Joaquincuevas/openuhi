"""CLI: ``openuhi run santiago``, ``openuhi info santiago``, ``cities``, ``connectors``,
``new-city``."""

from __future__ import annotations

import argparse
import json
import logging
import math
import re
import sys
import unicodedata
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path

import yaml

from openuhi.config import CityConfig, list_cities, load_city, suggested_period, utm_epsg

CITIES_DIR = Path("src/openuhi/cities")

# Nombres de país en inglés (como los devuelve Nominatim) -> ISO 3166-1 alfa-2.
_COUNTRY_CODES: dict[str, str] = {
    "afghanistan": "AF", "aland islands": "AX", "albania": "AL", "algeria": "DZ",
    "american samoa": "AS", "andorra": "AD", "angola": "AO", "anguilla": "AI", "antarctica": "AQ",
    "antigua and barbuda": "AG", "argentina": "AR", "armenia": "AM", "aruba": "AW", "australia": "AU",
    "austria": "AT", "azerbaijan": "AZ", "bahamas": "BS", "bahrain": "BH", "bangladesh": "BD",
    "barbados": "BB", "belarus": "BY", "belgium": "BE", "belize": "BZ", "benin": "BJ", "bermuda": "BM",
    "bhutan": "BT", "bolivarian republic of venezuela": "VE", "bolivia": "BO",
    "bolivia plurinational state of": "BO", "bonaire sint eustatius and saba": "BQ",
    "bosnia and herzegovina": "BA", "botswana": "BW", "bouvet island": "BV", "brazil": "BR",
    "british indian ocean territory": "IO", "british virgin islands": "VG", "brunei": "BN",
    "brunei darussalam": "BN", "bulgaria": "BG", "burkina faso": "BF", "burma": "MM", "burundi": "BI",
    "cabo verde": "CV", "cambodia": "KH", "cameroon": "CM", "canada": "CA", "cape verde": "CV",
    "cayman islands": "KY", "central african republic": "CF", "chad": "TD", "chile": "CL",
    "china": "CN", "christmas island": "CX", "cocos keeling islands": "CC", "colombia": "CO",
    "comoros": "KM", "congo": "CG", "congo brazzaville": "CG",
    "congo democratic republic of the": "CD", "congo kinshasa": "CD", "cook islands": "CK",
    "costa rica": "CR", "cote d ivoire": "CI", "croatia": "HR", "cuba": "CU", "curacao": "CW",
    "cyprus": "CY", "czech republic": "CZ", "czechia": "CZ",
    "democratic people s republic of korea": "KP", "democratic republic of the congo": "CD",
    "denmark": "DK", "djibouti": "DJ", "dominica": "DM", "dominican republic": "DO", "dr congo": "CD",
    "east timor": "TL", "ecuador": "EC", "egypt": "EG", "el salvador": "SV", "equatorial guinea": "GQ",
    "eritrea": "ER", "estonia": "EE", "eswatini": "SZ", "ethiopia": "ET",
    "falkland islands malvinas": "FK", "faroe islands": "FO", "federal republic of germany": "DE",
    "fiji": "FJ", "finland": "FI", "france": "FR", "french guiana": "GF", "french polynesia": "PF",
    "french southern territories": "TF", "gabon": "GA", "gambia": "GM", "georgia": "GE",
    "germany": "DE", "ghana": "GH", "gibraltar": "GI", "great britain": "GB", "greece": "GR",
    "greenland": "GL", "grenada": "GD", "guadeloupe": "GP", "guam": "GU", "guatemala": "GT",
    "guernsey": "GG", "guinea": "GN", "guinea bissau": "GW", "guyana": "GY", "haiti": "HT",
    "heard island and mcdonald islands": "HM", "holy see": "VA", "holy see vatican city state": "VA",
    "honduras": "HN", "hong kong": "HK", "hungary": "HU", "iceland": "IS", "india": "IN",
    "indonesia": "ID", "iran": "IR", "iran islamic republic of": "IR", "iraq": "IQ", "ireland": "IE",
    "isle of man": "IM", "israel": "IL", "italy": "IT", "ivory coast": "CI", "jamaica": "JM",
    "japan": "JP", "jersey": "JE", "jordan": "JO", "kazakhstan": "KZ", "kenya": "KE",
    "kingdom of the netherlands": "NL", "kiribati": "KI",
    "korea democratic people s republic of": "KP", "korea republic of": "KR", "kuwait": "KW",
    "kyrgyzstan": "KG", "lao people s democratic republic": "LA", "laos": "LA", "latvia": "LV",
    "lebanon": "LB", "lesotho": "LS", "liberia": "LR", "libya": "LY", "liechtenstein": "LI",
    "lithuania": "LT", "luxembourg": "LU", "macao": "MO", "macau": "MO", "macedonia": "MK",
    "madagascar": "MG", "malawi": "MW", "malaysia": "MY", "maldives": "MV", "mali": "ML",
    "malta": "MT", "marshall islands": "MH", "martinique": "MQ", "mauritania": "MR", "mauritius": "MU",
    "mayotte": "YT", "mexico": "MX", "micronesia": "FM", "micronesia federated states of": "FM",
    "moldova": "MD", "moldova republic of": "MD", "monaco": "MC", "mongolia": "MN", "montenegro": "ME",
    "montserrat": "MS", "morocco": "MA", "mozambique": "MZ", "myanmar": "MM", "namibia": "NA",
    "nauru": "NR", "nepal": "NP", "netherlands": "NL", "netherlands kingdom of the": "NL",
    "new caledonia": "NC", "new zealand": "NZ", "nicaragua": "NI", "niger": "NE", "nigeria": "NG",
    "niue": "NU", "norfolk island": "NF", "north korea": "KP", "north macedonia": "MK",
    "northern mariana islands": "MP", "norway": "NO", "oman": "OM", "pakistan": "PK", "palau": "PW",
    "palestine": "PS", "palestine state of": "PS", "panama": "PA", "papua new guinea": "PG",
    "paraguay": "PY", "peru": "PE", "philippines": "PH", "pitcairn": "PN",
    "plurinational state of bolivia": "BO", "poland": "PL", "portugal": "PT", "puerto rico": "PR",
    "qatar": "QA", "republic of ireland": "IE", "republic of korea": "KR",
    "republic of the congo": "CG", "reunion": "RE", "romania": "RO", "russia": "RU",
    "russian federation": "RU", "rwanda": "RW", "saint barthelemy": "BL",
    "saint helena ascension and tristan da cunha": "SH", "saint kitts and nevis": "KN",
    "saint lucia": "LC", "saint martin french part": "MF", "saint pierre and miquelon": "PM",
    "saint vincent and the grenadines": "VC", "samoa": "WS", "san marino": "SM",
    "sao tome and principe": "ST", "saudi arabia": "SA", "senegal": "SN", "serbia": "RS",
    "seychelles": "SC", "sierra leone": "SL", "singapore": "SG", "sint maarten dutch part": "SX",
    "slovakia": "SK", "slovenia": "SI", "solomon islands": "SB", "somalia": "SO", "south africa": "ZA",
    "south georgia and the south sandwich islands": "GS", "south korea": "KR", "south sudan": "SS",
    "spain": "ES", "sri lanka": "LK", "st vincent and the grenadines": "VC",
    "state of palestine": "PS", "sudan": "SD", "suriname": "SR", "svalbard and jan mayen": "SJ",
    "swaziland": "SZ", "sweden": "SE", "switzerland": "CH", "syria": "SY",
    "syrian arab republic": "SY", "taiwan": "TW", "taiwan province of china": "TW", "tajikistan": "TJ",
    "tanzania": "TZ", "tanzania united republic of": "TZ", "thailand": "TH", "timor leste": "TL",
    "togo": "TG", "tokelau": "TK", "tonga": "TO", "trinidad and tobago": "TT", "tunisia": "TN",
    "turkey": "TR", "turkiye": "TR", "turkmenistan": "TM", "turks and caicos islands": "TC",
    "tuvalu": "TV", "u s virgin islands": "VI", "uganda": "UG", "uk": "GB", "ukraine": "UA",
    "united arab emirates": "AE", "united kingdom": "GB",
    "united kingdom of great britain and northern ireland": "GB", "united republic of tanzania": "TZ",
    "united states": "US", "united states minor outlying islands": "UM",
    "united states of america": "US", "uruguay": "UY", "us virgin islands": "VI", "usa": "US",
    "uzbekistan": "UZ", "vanuatu": "VU", "vatican city": "VA", "venezuela": "VE",
    "venezuela bolivarian republic of": "VE", "viet nam": "VN", "vietnam": "VN",
    "virgin islands british": "VG", "virgin islands u s": "VI", "wallis and futuna": "WF",
    "western sahara": "EH", "yemen": "YE", "zambia": "ZM", "zimbabwe": "ZW",
}
_ISO2 = frozenset(_COUNTRY_CODES.values())


def _normalize_name(text: str) -> str:
    """Minúsculas, sin tildes ni signos: 'Côte d'Ivoire' -> 'cote d ivoire'."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _slugify(text: str) -> str:
    """Minúsculas ASCII para el slug: 'São Paulo' -> 'sao-paulo'."""
    specials = {"ß": "ss", "ø": "o", "ł": "l", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe"}
    text = text.lower().translate(str.maketrans(specials))
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def _country_code(query: str, display_name: str) -> str | None:
    """ISO 3166-1 alfa-2 a partir del último tramo del nombre geocodificado o de la consulta."""
    candidates = [part.strip() for part in display_name.split(",") if part.strip()][-1:]
    candidates += [part.strip() for part in query.split(",") if part.strip()][-1:]
    for candidate in candidates:
        code = _COUNTRY_CODES.get(_normalize_name(candidate))
        if code:
            return code
        if len(candidate) == 2 and candidate.isupper() and candidate in _ISO2:
            return candidate
    return None


def _geocode(name: str):
    import osmnx as ox

    use_cache = ox.settings.use_cache
    ox.settings.use_cache = False  # no dejar una carpeta cache/ en el directorio actual
    try:
        return ox.geocode_to_gdf(name, which_result=1)
    finally:
        ox.settings.use_cache = use_cache


def _new_city(name: str, out: str | None, force: bool) -> int:
    try:
        gdf = _geocode(name)
    except Exception as exc:  # noqa: BLE001 - error legible, sin traza, como en info/run
        print(f"No se pudo geocodificar {name!r}: {exc}", file=sys.stderr)
        return 1

    if gdf is None or len(gdf) == 0:
        print(f"No se encontró {name!r}. Prueba con 'Ciudad, País', p. ej. 'Lima, Peru'.",
              file=sys.stderr)
        return 1

    row = gdf.iloc[0]
    try:
        west, south, east, north = (
            round(float(row[f"bbox_{side}"]), 4) for side in ("west", "south", "east", "north")
        )
    except (KeyError, TypeError, ValueError):
        print(f"La geocodificación de {name!r} no devolvió un bbox válido.", file=sys.stderr)
        return 1
    if (not all(math.isfinite(v) for v in (west, south, east, north))
            or west >= east or south >= north):
        print(f"La geocodificación de {name!r} no devolvió un bbox válido.", file=sys.stderr)
        return 1

    lat, lon = (south + north) / 2, (west + east) / 2
    try:
        crs = utm_epsg(lat, lon)
    except ValueError as exc:
        print(f"BBox fuera de rango para {name!r}: {exc}", file=sys.stderr)
        return 1
    period = suggested_period(lat)

    raw_name = row.get("name")
    city_name = (
        raw_name.strip() if isinstance(raw_name, str) and raw_name.strip()
        else name.split(",")[0].strip()
    )
    slug = _slugify(city_name)
    if not slug:
        print(f"No se pudo derivar un slug ASCII de {city_name!r}; usa otro nombre.", file=sys.stderr)
        return 1

    raw_display = row.get("display_name")
    country = _country_code(name, raw_display if isinstance(raw_display, str) else name)
    if not country:
        print(f"No se pudo determinar el país de {name!r}; incluye el país en el nombre, "
              "p. ej. 'Lima, Peru'.", file=sys.stderr)
        return 1

    bbox = [west, south, east, north]
    data = {
        "name": city_name,
        "slug": slug,
        "country": country,
        "bbox": bbox,
        "crs": crs,
        "period": {"start": period.start, "end": period.end},
    }
    try:
        CityConfig.from_dict(data)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1

    wrote_to_cwd = False
    if out:
        path = Path(out)
    elif CITIES_DIR.is_dir():
        path = CITIES_DIR / f"{slug}.yaml"
    else:
        path = Path(f"{slug}.yaml")
        wrote_to_cwd = True
    if path.exists() and not force:
        print(f"{path} ya existe; usa -o RUTA para otro archivo o --force para sobrescribirlo.",
              file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=None),
        encoding="utf-8",
    )

    print(f"Escrito {path}")
    print(f"  slug: {slug}")
    print(f"  país: {country}")
    print(f"  bbox: {bbox}")
    print(f"  CRS: {crs}")
    print(f"  período sugerido: {period.start} a {period.end}")
    if abs(lat) < 23.44:
        print("  aviso: latitud tropical; ajusta el período a la estación seca local.")
    if wrote_to_cwd:
        print(f"  Siguiente paso: openuhi run {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="openuhi", description="Open monitor of urban heat micro-islands"
    )
    p.add_argument("--version", action="version", version=f"openuhi {version('openuhi')}")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="Process one or more cities (slug or .yaml path)")
    r.add_argument("cities", nargs="+")
    r.add_argument("-o", "--out", default="output")
    r.add_argument("--grid-size", type=int, help="Requested grid cell size in meters (positive integer)")
    r.add_argument("--no-osm", action="store_true", help="Skip OpenStreetMap metrics")
    pop = r.add_mutually_exclusive_group()
    pop.add_argument("--population", dest="population", action="store_const", const=True,
                     help="Download WorldPop population estimate even for large countries")
    pop.add_argument("--no-population", dest="population", action="store_const", const=False,
                     help="Skip WorldPop population estimate")
    r.set_defaults(population="auto")
    r.add_argument("--no-stations", action="store_true", help="Skip weather station connectors")
    r.add_argument("--no-html", action="store_true", help="Do not write the interactive map (map.html)")
    r.add_argument("--no-png", action="store_true", help="Do not write the static map (map.png)")
    sub.add_parser("cities", help="List included cities")
    info = sub.add_parser("info", help="Show the settings for a city")
    info.add_argument("city", help="Slug of an included city or path to a YAML file")
    info.add_argument("--json", action="store_true", help="Print the settings as one JSON object")
    sub.add_parser("connectors", help="List installed weather station connectors")
    nc = sub.add_parser("new-city", help="Generate a city YAML file from its name")
    nc.add_argument(
        "name", help="Place name, e.g. 'Lima, Peru' (requires internet)"
    )
    nc.add_argument("-o", "--out", default=None,
                    help="YAML path (default: src/openuhi/cities/<slug>.yaml)")
    nc.add_argument("--force", action="store_true", help="Overwrite the file if it already exists")
    a = p.parse_args(argv)
    if a.cmd == "run" and a.grid_size is not None and a.grid_size <= 0:
        r.error("--grid-size debe ser un entero positivo")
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

        print(f"City: {city.name}")
        print(f"Country: {city.country}")
        print(f"Bounding box: {city.bbox}")
        print(f"CRS: {city.crs}")
        print(f"Period: {city.period.start} to {city.period.end}")
        print(f"Max cloud cover: {city.max_cloud}%")
    elif a.cmd == "connectors":
        from openuhi.connectors import available

        for name, cls in sorted(available().items()):
            print(f"{name:12s} {cls.description}")
    elif a.cmd == "new-city":
        return _new_city(a.name, a.out, a.force)
    else:
        from openuhi.pipeline import run

        try:
            cities = [load_city(c) for c in a.cities]
        except (FileNotFoundError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 1

        exit_code = 0
        for city in cities:
            try:
                if a.grid_size is not None:
                    city = replace(city, analysis=replace(city.analysis, grid_size=a.grid_size))
                    resolution = city.analysis.resolution
                    effective = max(1, round(a.grid_size / resolution)) * resolution
                    print(
                        f"{city.slug}: tamaño de celda solicitado: {a.grid_size} m; "
                        f"ventana de agregación efectiva: {effective:g} m",
                        file=sys.stderr,
                    )
                res = run(
                    city,
                    with_osm=not a.no_osm,
                    with_stations=not a.no_stations,
                    with_population=a.population,
                )
                out = res.save(a.out, html=not a.no_html, png=not a.no_png)
            except Exception as exc:  # noqa: BLE001 - continue processing the other cities
                print(f"{city.slug}: {exc}", file=sys.stderr)
                exit_code = 1
                continue
            print(json.dumps(res.stats, indent=2, ensure_ascii=False))
            print(f"Results in {out}", file=sys.stderr)
        return exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
