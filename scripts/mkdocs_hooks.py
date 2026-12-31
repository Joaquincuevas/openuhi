"""Genera la página de mapas, los enlaces de la portada y una página por ciudad a partir de ``docs/results.json`` y los YAML.

Así, cada vez que el workflow Gallery agrega una ciudad, el sitio la muestra sin editar nada.
El texto se arma con funciones puras; ``mkdocs`` solo se importa dentro del hook que lo necesita.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
from html import escape
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MARKER = "<!-- gallery -->"
CITIES_MARKER = "<!-- cities -->"
REPO = "https://github.com/Joaquincuevas/openuhi/blob/main"
ISSUE_VALIDATION = "https://github.com/Joaquincuevas/openuhi/issues/29"

# Un diccionario por idioma: para agregar portugués, sumar "pt" aquí y su carpeta a ``not_in_nav``.
# El primero es el idioma por defecto (hreflang x-default).
TEXTS = {
    "en": {
        "dir": "cities",
        "locale": "en_US",
        "decimal": ".",
        "countries": {
            "AR": "Argentina", "BO": "Bolivia", "BR": "Brazil", "CL": "Chile", "CO": "Colombia",
            "CR": "Costa Rica", "CU": "Cuba", "DO": "Dominican Republic", "EC": "Ecuador",
            "ES": "Spain", "GT": "Guatemala", "HN": "Honduras", "MX": "Mexico", "NI": "Nicaragua",
            "PA": "Panama", "PE": "Peru", "PT": "Portugal", "PY": "Paraguay", "SV": "El Salvador",
            "US": "United States", "UY": "Uruguay", "VE": "Venezuela",
        },
        "title": "{place}: surface temperature and heat island map",
        "description": (
            "Map of surface temperature in {place}, from Landsat 8/9: urban heat island hotspots, "
            "figures and limits. Not air temperature."
        ),
        "heading": "Surface temperature map of {place}",
        "finding": "In {place}, {when}{mean}, and {hotspots}.",
        "when": "from {start} to {end}, ",
        "mean_above": "the surface temperature of urban cells averaged {value} °C above the cool reference",
        "mean_below": "the surface temperature of urban cells averaged {value} °C below the cool reference",
        "mean_missing": "the mean urban surface temperature difference is not available",
        "hotspots": "{n} cells were flagged as hotspots{area}",
        "hotspots_one": "1 cell was flagged as a hotspot{area}",
        "hotspots_missing": "the number of hotspot cells is not available",
        "area": " ({value} km²)",
        "alt": (
            "Static map of the surface heat island in {place}: red areas have a hotter surface than "
            "blue ones; outlined cells are hotspots."
        ),
        "interactive": "Interactive map",
        "iframe_title": "Surface temperature map of {place}",
        "full_screen": "Open the map full screen",
        "search_hint": (
            "Click the map, or search an address, to read the surface temperature there and copy a "
            "link to that place. The search sends the text you type to "
            "[OpenStreetMap's Nominatim](https://nominatim.org/), only when you press Search."
        ),
        "figures": "Figures",
        "figure": "Measure",
        "value": "Value",
        "period": "Period",
        "period_value": "{start} to {end}",
        "scenes": "Landsat scenes",
        "urban_mean": "Mean urban surface heat island (°C)",
        "n_hotspots": "Hotspot cells",
        "area_km2": "Hotspot area (km²)",
        "open_land": "Hotspot cells on open land",
        "pop_exposed": "Residents in hotspots (modelled estimate)",
        "pop_note": (
            "Residents are a modelled estimate of where people sleep, from "
            "[WorldPop](https://doi.org/10.5258/SOTON/WP00839) "
            "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), adapted to this grid: "
            "[how it is worked out]({methodology}#7-population-exposure)."
        ),
        "missing": "not available",
        "source": "Source of these figures: [results.json]({link}).",
        "how": "How to read this map",
        "how_items": [
            (
                "Colours show how much hotter or cooler each surface is than a cool reference for this "
                "city (see [Methodology]({methodology})). Red is hotter, blue is cooler."
            ),
            (
                "Outlined cells are hotspots: groups of urban cells whose surface is significantly hotter "
                "than the rest of the city (Getis-Ord Gi\\*)."
            ),
            "Areas with no colour have no valid data for this period. Water is always left blank.",
            "Each city has its own reference and settings, so compare cities with care.",
        ],
        "how_cell": (
            "Hotspots are computed on a {size} m grid: {k} × {k} pixels of {resolution} m, the whole number "
            "of pixels closest to the `grid_size` in its [settings]({yaml})."
        ),
        "how_estimated": (
            "About {percent}% of the area is estimated, because the satellite product has a gap there "
            "(typical error {error} °C). The map says so on those spots."
        ),
        "how_open_land": (
            "A dashed outline is a hot area on open land, such as a runway or a cargo yard."
        ),
        "limits": "Limits",
        "limit_items": [
            "This is the temperature of the **surface** (roofs, pavement, ground), not of the air.",
            "Daytime only: Landsat passes in the late morning, so the night is not observed.",
            "Not yet validated against weather stations ([issue #29]({issue})).",
            "See all [limitations]({methodology}#limitations).",
        ],
        "sources": "Data sources and credits",
        "credits": (
            "[Landsat 8/9](https://www.usgs.gov/landsat-missions) (USGS/NASA), "
            "[Sentinel-2](https://dataspace.copernicus.eu/) (ESA Copernicus) and "
            "[ESA WorldCover](https://esa-worldcover.org/), accessed through "
            "[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/). "
            "Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)."
        ),
        "yaml": "[Settings of this city (YAML)]({yaml})",
        "add_city": "[Add your city]({add_city})",
        "switch": "Read this page in English",
        "others": "Other published cities",
        "trend": "Trend over time",
        "trend_single": "One period recorded ({period}); the trend will appear after another period.",
        "trend_chart_title": "Mean urban surface heat island over time (°C)",
        "trend_reference_changed": (
            "Reference method changed between periods ({methods}); compare values with care."
        ),
        "trend_download": "Download data (CSV)",
        "trend_more": "City page and time series",
        "uhi_p95": "95th percentile surface heat island (°C)",
        "reference_method": "Reference method",
    },
    "es": {
        "dir": "es/ciudades",
        "locale": "es_CL",
        "decimal": ",",
        "countries": {
            "AR": "Argentina", "BO": "Bolivia", "BR": "Brasil", "CL": "Chile", "CO": "Colombia",
            "CR": "Costa Rica", "CU": "Cuba", "DO": "República Dominicana", "EC": "Ecuador",
            "ES": "España", "GT": "Guatemala", "HN": "Honduras", "MX": "México", "NI": "Nicaragua",
            "PA": "Panamá", "PE": "Perú", "PT": "Portugal", "PY": "Paraguay", "SV": "El Salvador",
            "US": "Estados Unidos", "UY": "Uruguay", "VE": "Venezuela",
        },
        "title": "{place}: mapa de isla de calor y temperatura de superficie",
        "description": (
            "Mapa de temperatura de superficie en {place}, con Landsat 8/9: zonas calientes, cifras "
            "y límites. No es temperatura del aire."
        ),
        "heading": "Mapa de temperatura de superficie de {place}",
        "finding": "En {place}, {when}{mean} y {hotspots}.",
        "when": "entre el {start} y el {end}, ",
        "mean_above": (
            "la temperatura de superficie de las celdas urbanas estuvo en promedio {value} °C sobre "
            "la referencia fresca"
        ),
        "mean_below": (
            "la temperatura de superficie de las celdas urbanas estuvo en promedio {value} °C bajo "
            "la referencia fresca"
        ),
        "mean_missing": "la diferencia media urbana de temperatura de superficie no está disponible",
        "hotspots": "{n} celdas se marcaron como zonas calientes{area}",
        "hotspots_one": "1 celda se marcó como zona caliente{area}",
        "hotspots_missing": "el número de celdas calientes no está disponible",
        "area": " ({value} km²)",
        "alt": (
            "Mapa estático de la isla de calor superficial en {place}: las zonas rojas tienen una "
            "superficie más caliente que las azules; las celdas con borde son zonas calientes."
        ),
        "interactive": "Mapa interactivo",
        "iframe_title": "Mapa de temperatura de superficie de {place}",
        "full_screen": "Abrir el mapa en pantalla completa",
        "search_hint": (
            "Haz clic en el mapa, o busca una dirección, para leer la temperatura de superficie en "
            "ese punto y copiar un enlace al lugar. La búsqueda envía el texto que escribes a "
            "[Nominatim de OpenStreetMap](https://nominatim.org/), solo cuando presionas Search."
        ),
        "figures": "Cifras",
        "figure": "Medida",
        "value": "Valor",
        "period": "Período",
        "period_value": "{start} a {end}",
        "scenes": "Escenas Landsat",
        "urban_mean": "Isla de calor superficial urbana media (°C)",
        "n_hotspots": "Celdas calientes",
        "area_km2": "Área caliente (km²)",
        "open_land": "Celdas calientes en terreno abierto",
        "pop_exposed": "Residentes en zonas calientes (estimación modelada)",
        "pop_note": (
            "Los residentes son una estimación modelada de dónde duerme la gente, de "
            "[WorldPop](https://doi.org/10.5258/SOTON/WP00839) "
            "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), adaptada a esta grilla: "
            "[cómo se calcula, en inglés]({methodology}#7-population-exposure)."
        ),
        "missing": "no disponible",
        "source": "Fuente de estas cifras: [results.json]({link}).",
        "how": "Cómo leer este mapa",
        "how_items": [
            (
                "Los colores muestran cuánto más caliente o más fresca está cada superficie que una "
                "referencia fresca de esta ciudad (ver [Metodología, en inglés]({methodology})). El rojo "
                "es más caliente y el azul, más fresco."
            ),
            (
                "Las celdas con borde son zonas calientes: grupos de celdas urbanas con una superficie "
                "significativamente más caliente que el resto de la ciudad (Getis-Ord Gi\\*)."
            ),
            "Las zonas sin color no tienen datos válidos en este período. El agua siempre queda en blanco.",
            "Cada ciudad usa su propia referencia y configuración: compara ciudades con cuidado.",
        ],
        "how_cell": (
            "Las zonas calientes se calculan en una grilla de {size} m: {k} × {k} píxeles de {resolution} m, "
            "el número entero de píxeles más cercano al `grid_size` de su [configuración]({yaml})."
        ),
        "how_estimated": (
            "Cerca del {percent} % del área es estimado, porque el producto satelital tiene un hueco ahí "
            "(error típico de {error} °C). El mapa lo dice en esos puntos."
        ),
        "how_open_land": (
            "Un borde segmentado es una zona caliente en terreno abierto, como una pista de "
            "aterrizaje o un patio de carga."
        ),
        "limits": "Límites",
        "limit_items": [
            "Es la temperatura de la **superficie** (techos, pavimento, suelo), no la del aire.",
            "Solo de día: Landsat pasa a media mañana, así que no observa la noche.",
            "Todavía no está validado con estaciones meteorológicas ([issue #29]({issue})).",
            "Ver todas las [limitaciones, en inglés]({methodology}#limitations).",
        ],
        "sources": "Fuentes de datos y créditos",
        "credits": (
            "[Landsat 8/9](https://www.usgs.gov/landsat-missions) (USGS/NASA), "
            "[Sentinel-2](https://dataspace.copernicus.eu/) (ESA Copernicus) y "
            "[ESA WorldCover](https://esa-worldcover.org/), obtenidos desde "
            "[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/). "
            "Datos de mapa © [colaboradores de OpenStreetMap]"
            "(https://www.openstreetmap.org/copyright)."
        ),
        "yaml": "[Configuración de esta ciudad (YAML)]({yaml})",
        "add_city": "[Agrega tu ciudad (en inglés)]({add_city})",
        "switch": "Leer esta página en español",
        "others": "Otras ciudades publicadas",
        "trend": "Evolución en el tiempo",
        "trend_single": (
            "Hay un período registrado ({period}); la tendencia aparecerá después de otro período."
        ),
        "trend_chart_title": "Isla de calor superficial urbana media en el tiempo (°C)",
        "trend_reference_changed": (
            "El método de referencia cambió entre períodos ({methods}); "
            "compara los valores con cuidado."
        ),
        "trend_download": "Descargar datos (CSV)",
        "trend_more": "Página de la ciudad y serie temporal",
        "uhi_p95": "Percentil 95 de isla de calor superficial (°C)",
        "reference_method": "Método de referencia",
    },
}

TREND_COLUMNS = (
    "period",
    "uhi_urban_mean_c",
    "uhi_p95_c",
    "n_hotspots",
    "hotspot_area_km2",
    "n_landsat_scenes",
    "reference_method",
)


def _city_meta(root: Path, slug: str) -> dict:
    """YAML de la ciudad, o vacío si no existe."""
    path = root / "src" / "openuhi" / "cities" / f"{slug}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def _place(slug: str, stats: dict, meta: dict, lang: str) -> str:
    """``Ciudad, País`` en el idioma pedido; sin país si el YAML no lo dice."""
    name = stats.get("city") or meta.get("name") or slug
    code = meta.get("country")
    return f"{name}, {TEXTS[lang]['countries'].get(code, code)}" if code else name


def city_links(results: dict, root: Path, lang: str, prefix: str = "", skip: str | None = None) -> str:
    """Enlaces Markdown a las ciudades de ``results.json``, menos ``skip``; vacío si no queda ninguna."""
    return " · ".join(
        f"[{_place(slug, stats, _city_meta(root, slug), lang)}]({prefix}{slug}.md)"
        for slug, stats in results.items()
        if slug != skip
    )


def _number(value, t: dict) -> str:
    """Valor de ``results.json`` tal cual; lo que falta se declara, nunca se muestra como 0."""
    return t["missing"] if value is None else str(value).replace(".", t["decimal"])


def _hundreds(value, t: dict) -> str:
    """Redondea conteos de personas a centenas para lectura humana."""
    rounded = int(round(value, -2))
    sep = "." if t["decimal"] == "," else ","
    return f"{rounded:,}".replace(",", sep)


def _period_bounds(value: str | None) -> tuple[dt.date, dt.date] | None:
    if not isinstance(value, str) or value.count("/") != 1:
        return None
    start_text, end_text = value.split("/")
    try:
        start = dt.date.fromisoformat(start_text)
        end = dt.date.fromisoformat(end_text)
    except ValueError:
        return None
    if end < start:
        return None
    return start, end


def _finite_number(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _read_timeseries(path: Path) -> list[dict[str, str]]:
    """Lee el CSV directamente (sin importar ``openuhi``) y devuelve las filas ordenadas."""
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != TREND_COLUMNS:
                return []
            rows = []
            for raw in reader:
                if any(raw.get(column) is None for column in TREND_COLUMNS):
                    continue
                rows.append({column: (raw.get(column) or "").strip() for column in TREND_COLUMNS})
    except (OSError, UnicodeDecodeError, csv.Error):
        return []

    def sort_key(row: dict[str, str]):
        bounds = _period_bounds(row.get("period"))
        return (bounds is None, bounds or (dt.date.min, dt.date.min))

    return sorted(rows, key=sort_key)


def _city_timeseries(root: Path, slug: str) -> list[dict[str, str]]:
    return _read_timeseries(root / "docs" / "timeseries" / f"{slug}.csv")


def _trend_cell(row: dict[str, str], column: str, t: dict) -> str:
    value = row.get(column, "")
    if value is None or not str(value).strip():
        return t["missing"]
    return _number(value, t)


def _trend_svg(rows: list[dict[str, str]], t: dict, *, compact: bool = False) -> str:
    width, height = (300, 120) if compact else (480, 200)
    if compact:
        left, right, top, bottom = 42, 12, 12, 24
        font = 9
    else:
        left, right, top, bottom = 56, 16, 18, 30
        font = 10
    plot_w = width - left - right
    plot_h = height - top - bottom

    points: list[tuple[dt.date, float | None]] = []
    for row in rows:
        bounds = _period_bounds(row.get("period"))
        if bounds is None:
            continue
        points.append((bounds[0], _finite_number(row.get("uhi_urban_mean_c"))))
    if not points:
        return ""

    min_day = min(day for day, _ in points)
    max_day = max(day for day, _ in points)
    span = (max_day - min_day).days

    values = [value for _, value in points if value is not None]
    if values:
        y_min, y_max = min(values), max(values)
        if y_min == y_max:
            padding = max(1.0, abs(y_min) * 0.1)
        else:
            padding = (y_max - y_min) * 0.15
        y_min -= padding
        y_max += padding
    else:
        y_min, y_max = 0.0, 1.0

    def x_for(day: dt.date) -> float:
        if not span:
            return left + plot_w / 2
        return left + (day - min_day).days / span * plot_w

    def y_for(value: float) -> float:
        return top + (y_max - value) / (y_max - y_min) * plot_h

    segments: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    for day, value in points:
        if value is None:
            if current:
                segments.append(current)
                current = []
        else:
            current.append((x_for(day), y_for(value)))
    if current:
        segments.append(current)

    title = escape(t["trend_chart_title"])
    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{title}" '
            f'style="max-width: {width}px; width: 100%; height: auto;">'
        ),
        f"<title>{title}</title>",
        (
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
            'stroke="currentColor" stroke-width="1" opacity="0.35"/>'
        ),
        (
            f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" '
            f'y2="{top + plot_h}" stroke="currentColor" stroke-width="1" opacity="0.35"/>'
        ),
    ]
    for value, y_pos in ((y_max, top), (y_min, top + plot_h)):
        label = escape(_number(round(value, 1), t))
        parts.append(
            f'<text x="{left - 6}" y="{y_pos + 3:.1f}" text-anchor="end" '
            f'font-size="{font}" fill="currentColor">{label}</text>'
        )
    for day, x_pos, anchor in (
        (min_day, left, "start"),
        (max_day, left + plot_w, "end"),
    ):
        parts.append(
            f'<text x="{x_pos:.1f}" y="{height - 6}" text-anchor="{anchor}" '
            f'font-size="{font}" fill="currentColor">{escape(day.isoformat())}</text>'
        )
    stroke_width = 1.5 if compact else 2
    radius = 2 if compact else 3
    for segment in segments:
        if len(segment) >= 2:
            d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in segment)
            parts.append(
                f'<path d="{d}" fill="none" stroke="currentColor" '
                f'stroke-width="{stroke_width}" stroke-linejoin="round" stroke-linecap="round"/>'
            )
        for x, y in segment:
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="currentColor"/>'
            )
    parts.append("</svg>")
    return "\n".join(parts)


def trend(
    rows: list[dict[str, str]],
    lang: str,
    *,
    csv_link: str | None = None,
    compact: bool = False,
) -> str:
    """Markdown puro con la tendencia de una ciudad a partir de las filas del CSV."""
    t = TEXTS[lang]
    rows = list(rows)
    if not rows:
        return ""
    if len(rows) == 1:
        period = rows[0].get("period") or t["missing"]
        return t["trend_single"].format(period=period)

    svg = _trend_svg(rows, t, compact=compact)
    if compact:
        return svg

    lines: list[str] = [f"## {t['trend']}", ""]
    if svg:
        lines += [svg, ""]

    methods: list[str] = []
    for row in rows:
        method = (row.get("reference_method") or "").strip()
        if method and method not in methods:
            methods.append(method)
    if len(methods) > 1:
        lines += [
            f"**{t['trend_reference_changed'].format(methods=', '.join(methods))}**",
            "",
        ]

    headers = [
        t["period"],
        t["urban_mean"],
        t["uhi_p95"],
        t["n_hotspots"],
        t["area_km2"],
        t["scenes"],
        t["reference_method"],
    ]
    lines += [f"| {' | '.join(headers)} |", "|---|---:|---:|---:|---:|---:|---|"]
    for row in rows:
        cells = [
            row.get("period") or t["missing"],
            _trend_cell(row, "uhi_urban_mean_c", t),
            _trend_cell(row, "uhi_p95_c", t),
            _trend_cell(row, "n_hotspots", t),
            _trend_cell(row, "hotspot_area_km2", t),
            _trend_cell(row, "n_landsat_scenes", t),
            row.get("reference_method") or t["missing"],
        ]
        lines.append(f"| {' | '.join(cells)} |")
    if csv_link:
        lines += ["", f"[{t['trend_download']}]({csv_link}){{ download }}"]
    return "\n".join(lines)


def _dataset(page: dict, stats: dict, meta: dict, site_url: str, lang: str) -> dict:
    """JSON-LD ``Dataset`` de schema.org solo con campos que tenemos. Sin ``license``: no está documentada."""
    t = TEXTS[lang]
    data = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": page["title"],
        "description": page["description"],
        "url": site_url + page["url"],
        "inLanguage": lang,
        "distribution": {
            "@type": "DataDownload",
            "encodingFormat": "application/json",
            "contentUrl": site_url + "results.json",
        },
        "spatialCoverage": {"@type": "Place", "name": page["place"]},
    }
    if stats.get("period"):
        data["temporalCoverage"] = stats["period"]
    if meta.get("bbox"):
        west, south, east, north = meta["bbox"]
        data["spatialCoverage"]["geo"] = {"@type": "GeoShape", "box": f"{south} {west} {north} {east}"}
    measured = [
        {"@type": "PropertyValue", "name": t[label], "value": stats[key]}
        for key, label in (
            ("n_landsat_scenes", "scenes"),
            ("uhi_urban_mean_c", "urban_mean"),
            ("n_hotspots", "n_hotspots"),
            ("hotspot_area_km2", "area_km2"),
            ("n_hotspots_open_land", "open_land"),
            ("pop_exposed", "pop_exposed"),
        )
        if stats.get(key) is not None
    ]
    for item in measured:
        if item["name"] == t["pop_exposed"]:
            item["value"] = int(round(item["value"], -2))
    if measured:
        data["variableMeasured"] = measured
    return data


def city_page(
    slug: str, stats: dict, meta: dict, lang: str, root: Path, site_url: str, others: str = ""
) -> str:
    """Markdown completo (con front matter) de la página de una ciudad en un idioma.

    ``others``: enlaces a las demás ciudades (ver ``city_links``); sin ellos no hay sección.
    """
    t = TEXTS[lang]
    place = _place(slug, stats, meta, lang)
    start, _, end = (stats.get("period") or "").partition("/")

    # Rutas: los enlaces Markdown son relativos al archivo fuente (mkdocs los reescribe y valida);
    # el HTML crudo (iframe) es relativo a la URL servida, que tiene un nivel más.
    depth = t["dir"].count("/") + 1
    docs, served = "../" * depth, "../" * (depth + 1)
    yaml_url = f"{REPO}/src/openuhi/cities/{slug}.yaml"
    links = {
        "methodology": f"{docs}methodology.md",
        "add_city": f"{docs}add-city.md",
        "yaml": yaml_url,
        "issue": ISSUE_VALIDATION,
        "link": f"{docs}results.json",
    }

    mean = stats.get("uhi_urban_mean_c")
    if mean is None:
        mean_text = t["mean_missing"]
    else:
        key = "mean_below" if mean < 0 else "mean_above"
        mean_text = t[key].format(value=_number(abs(mean), t))
    n = stats.get("n_hotspots")
    area = stats.get("hotspot_area_km2")
    area_text = "" if area is None else t["area"].format(value=_number(area, t))
    if n is None:
        hotspots = t["hotspots_missing"]
    else:
        hotspots = t["hotspots_one" if n == 1 else "hotspots"].format(n=n, area=area_text)
    when = t["when"].format(start=start, end=end) if start and end else ""

    image = f"img/{slug}.png"
    has_image = (root / "docs" / image).exists()
    map_file = root / "docs" / "maps" / f"{slug}.html"
    alt = t["alt"].format(place=place)

    lines = [
        f"# {t['heading'].format(place=place)}",
        "",
        t["finding"].format(place=place, when=when, mean=mean_text, hotspots=hotspots),
        "",
    ]
    lines += [
        f"[{other['switch']}]({docs}{other['dir']}/{slug}.md)"
        f"{{ hreflang={code_} lang={code_} }}"
        for code_, other in TEXTS.items()
        if code_ != lang
    ]
    if has_image:
        lines += ["", f"![{alt}]({docs}{image})"]
    if map_file.exists():
        lines += ["", f"## {t['interactive']}", ""]
        # Solo se promete el buscador si el mapa publicado ya lo trae.
        if "addMapTools(" in map_file.read_text(encoding="utf-8"):
            lines += [t["search_hint"], ""]
        lines += [
            (
                f'<iframe class="uhi-map" src="{served}maps/{slug}.html" loading="lazy" '
                f'title="{escape(t["iframe_title"].format(place=place))}"></iframe>'
            ),
            "",
            f"[{t['full_screen']}]({docs}maps/{slug}.html){{ target=_blank }}",
        ]

    missing = t["missing"]
    rows = [
        (t["period"], t["period_value"].format(start=start, end=end) if start and end else missing),
        (t["scenes"], _number(stats.get("n_landsat_scenes"), t)),
        (t["urban_mean"], _number(mean, t)),
        (t["n_hotspots"], _number(n, t)),
        (t["area_km2"], _number(area, t)),
    ]
    open_land = stats.get("n_hotspots_open_land")
    if open_land is not None:
        rows.append((t["open_land"], _number(open_land, t)))
    pop_exposed = stats.get("pop_exposed")
    if pop_exposed is not None:
        rows.append((t["pop_exposed"], _hundreds(pop_exposed, t)))
    lines += ["", f"## {t['figures']}", "", f"| {t['figure']} | {t['value']} |", "|---|---:|"]
    lines += [f"| {label} | {value} |" for label, value in rows]
    lines += ["", t["source"].format(**links)]
    if pop_exposed is not None:
        lines += ["", t["pop_note"].format(**links)]

    history = _city_timeseries(root, slug)
    if history:
        rendered = trend(history, lang, csv_link=f"{docs}timeseries/{slug}.csv")
        if rendered:
            lines += ["", rendered]

    how = [item.format(**links) for item in t["how_items"]]
    analysis = meta.get("analysis") or {}
    if analysis.get("grid_size"):
        # Igual que ``uhi.grid_cells``: la celda es un número entero de píxeles, no el valor pedido.
        resolution = analysis.get("resolution", 30)
        k = max(1, round(analysis["grid_size"] / resolution))
        how.append(t["how_cell"].format(size=k * resolution, k=k, resolution=resolution, **links))
    if open_land:
        how.append(t["how_open_land"])
    if stats.get("estimated_frac"):
        percent, error = round(100 * stats["estimated_frac"]), _number(stats.get("estimated_rmse_c"), t)
        how.append(t["how_estimated"].format(percent=percent, error=error))
    lines += ["", f"## {t['how']}", ""] + [f"- {item}" for item in how]
    lines += ["", f"## {t['limits']}", ""] + [f"- {item.format(**links)}" for item in t["limit_items"]]
    lines += ["", f"## {t['sources']}", "", t["credits"]]
    lines += ["", f"{t['yaml'].format(**links)} · {t['add_city'].format(**links)}", ""]
    if others:
        lines += [f"## {t['others']}", "", others, ""]

    page = {
        "title": t["title"].format(place=place),
        "description": t["description"].format(place=place),
        "place": place,
        "url": f"{t['dir']}/{slug}/",
    }
    front = {
        "title": page["title"],
        "description": page["description"],
        "city_page": {
            "lang": lang,
            "locale": t["locale"],
            "url": page["url"],
            "image": image if has_image else None,
            "image_alt": alt,
            "alternates": {code_: f"{other['dir']}/{slug}/" for code_, other in TEXTS.items()},
            "default_lang": next(iter(TEXTS)),
            "dataset": _dataset(page, stats, meta, site_url, lang),
        },
    }
    # JSON es YAML válido: así los acentos y los dos puntos no rompen el front matter.
    return f"---\n{json.dumps(front, ensure_ascii=False, indent=1)}\n---\n\n" + "\n".join(lines)


def city_pages(root: Path, site_url: str) -> dict[str, str]:
    """``{uri dentro de docs: contenido}`` de todas las páginas de ciudad."""
    results = json.loads((root / "docs" / "results.json").read_text(encoding="utf-8"))
    return {
        f"{t['dir']}/{slug}.md": city_page(
            slug, stats, _city_meta(root, slug), lang, root, site_url,
            others=city_links(results, root, lang, skip=slug),
        )
        for slug, stats in results.items()
        for lang, t in TEXTS.items()
    }


def on_files(files, config):
    from mkdocs.structure.files import File

    for uri, content in city_pages(ROOT, config.site_url).items():
        files.append(File.generated(config, uri, content=content))
    return files


def on_post_page(output: str, page, **_) -> str:
    """``<html lang>`` queda fuera de los bloques del tema: se corrige en las páginas traducidas."""
    lang = (page.meta.get("city_page") or {}).get("lang")
    if not lang or lang == "en":
        return output
    old = '<html lang="en"'
    if old not in output:
        raise ValueError(f"no se encontró {old!r} en {page.file.src_uri}")
    return output.replace(old, f'<html lang="{lang}"', 1)


def _gallery(root: Path | None = None) -> str:
    root = root or ROOT
    results = json.loads((root / "docs" / "results.json").read_text(encoding="utf-8"))
    ranked = sorted(results.items(), key=lambda kv: -(kv[1].get("uhi_urban_mean_c") or 0))
    lines = [
        "| City | Mean urban SUHI (°C) | Hotspot cells | On open land | Hotspot area (km²) | Config |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for slug, s in ranked:
        lines.append(
            f"| [{s['city']}](cities/{slug}.md) | {s.get('uhi_urban_mean_c', '–')} | {s.get('n_hotspots', '–')} "
            f"| {s.get('n_hotspots_open_land', '–')} "
            f"| {s.get('hotspot_area_km2', '–')} | [YAML]({REPO}/src/openuhi/cities/{slug}.yaml) |"
        )
    for slug, s in ranked:
        if not (root / "docs" / "maps" / f"{slug}.html").exists():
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
        history = _city_timeseries(root, slug)
        if history:
            chart = trend(history, "en", compact=True)
            if chart:
                lines += ["", chart]
            lines += ["", f"[{TEXTS['en']['trend_more']}](cities/{slug}.md)"]
    return "\n".join(lines)


def on_page_markdown(markdown: str, **_) -> str:
    if MARKER in markdown:
        markdown = markdown.replace(MARKER, _gallery())
    if CITIES_MARKER in markdown:
        results = json.loads((ROOT / "docs" / "results.json").read_text(encoding="utf-8"))
        markdown = markdown.replace(CITIES_MARKER, city_links(results, ROOT, "en", prefix="cities/"))
    return markdown
