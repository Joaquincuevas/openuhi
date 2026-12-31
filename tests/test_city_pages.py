"""Páginas por ciudad del sitio (``scripts/mkdocs_hooks.py``): sin red y sin mkdocs."""

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "scripts" / "mkdocs_hooks.py"
SITE = "https://example.org/openuhi/"

if not HOOKS.exists():  # la imagen Docker de CI solo copia src/ y tests/
    pytest.skip("requiere el repositorio completo (scripts/ y docs/)", allow_module_level=True)

spec = importlib.util.spec_from_file_location("mkdocs_hooks", HOOKS)
hooks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hooks)

RESULTS = json.loads((ROOT / "docs" / "results.json").read_text(encoding="utf-8"))
PAGES = hooks.city_pages(ROOT, SITE)


def front(page: str) -> dict:
    return yaml.safe_load(page.split("---\n")[1])


def test_every_city_has_both_pages():
    expected = {f"{d}/{slug}.md" for slug in RESULTS for d in ("cities", "es/ciudades")}
    assert expected <= set(PAGES)
    assert len(PAGES) == len(RESULTS) * len(hooks.TEXTS)


def test_titles_and_descriptions_are_unique_and_say_surface():
    metas = {uri: front(page) for uri, page in PAGES.items()}
    for key in ("title", "description"):
        assert len({m[key] for m in metas.values()}) == len(metas)
    words = {"en": "surface", "es": "superficie"}
    for uri, m in metas.items():
        lang, slug = m["city_page"]["lang"], Path(uri).stem
        code = hooks._city_meta(ROOT, slug).get("country")
        country = hooks.TEXTS[lang]["countries"].get(code, code) or ""
        for text in (m["title"], m["description"]):
            assert RESULTS[slug]["city"] in text and country in text
            if lang in words:
                assert words[lang] in text.lower()


@pytest.mark.parametrize(
    ("lang", "word", "missing"), [("en", "surface", "not available"), ("es", "superficie", "no disponible")]
)
def test_city_without_optional_fields(tmp_path, lang, word, missing):
    page = hooks.city_page("nueva", {"city": "Nueva"}, {}, lang, tmp_path, SITE)
    meta = front(page)["city_page"]
    assert word in page
    assert missing in page
    assert "| 0 |" not in page
    assert "<iframe" not in page and "![" not in page
    assert meta["image"] is None
    assert "variableMeasured" not in meta["dataset"]
    assert "temporalCoverage" not in meta["dataset"]
    assert "license" not in meta["dataset"]


def test_zero_is_a_value_and_search_needs_a_map_that_has_it(tmp_path):
    (tmp_path / "docs" / "maps").mkdir(parents=True)
    map_html = tmp_path / "docs" / "maps" / "nueva.html"
    map_html.write_text("<html></html>", encoding="utf-8")
    stats = {"city": "Nueva", "n_hotspots": 0, "hotspot_area_km2": 0.0, "n_hotspots_open_land": 0}
    page = hooks.city_page("nueva", stats, {"country": "CL"}, "en", tmp_path, SITE)
    assert "| Hotspot cells | 0 |" in page
    assert "| Hotspot cells on open land | 0 |" in page
    assert "Nominatim" not in page
    map_html.write_text("addMapTools(map, layers, {});", encoding="utf-8")
    assert "Nominatim" in hooks.city_page("nueva", stats, {}, "en", tmp_path, SITE)


def test_gallery_links_to_city_pages_and_keeps_anchors():
    gallery = hooks._gallery()
    for slug, stats in RESULTS.items():
        assert f"[{stats['city']}](cities/{slug}.md)" in gallery
        if (ROOT / "docs" / "maps" / f"{slug}.html").exists():  # la sección existe si hay mapa
            assert f"{{ #{slug} }}" in gallery


def test_city_page_says_when_part_of_the_map_is_estimated():
    stats = {"city": "Nueva", "estimated_frac": 0.494, "estimated_rmse_c": 0.84}
    for lang, text in {"en": "About 49% of the area is estimated", "es": "Cerca del 49 % del área es estimado"}.items():
        assert text in hooks.city_page("nueva", stats, {}, lang, ROOT, "https://example.org/")
        assert text not in hooks.city_page("nueva", {"city": "Nueva"}, {}, lang, ROOT, "https://example.org/")


@pytest.mark.parametrize(("asked", "real", "k"), [(250, 240, 8), (200, 210, 7), (100, 90, 3)])
def test_page_gives_the_real_cell_size(tmp_path, asked, real, k):
    """La celda es un número entero de píxeles de 30 m, así que no siempre mide lo pedido en el YAML."""
    page = hooks.city_page("x", {"city": "X"}, {"analysis": {"grid_size": asked}}, "en", tmp_path, SITE)
    assert f"on a {real} m grid: {k} × {k} pixels of 30 m" in page


@pytest.mark.parametrize(("lang", "text"), [("en", "Areas with no colour have no valid data"), ("es", "Las zonas sin color no tienen datos válidos")])
def test_city_page_explains_blank_areas(lang, text):
    assert text in hooks.city_page("nueva", {"city": "Nueva"}, {}, lang, ROOT, SITE)


_TREND_HEADER = (
    "period,uhi_urban_mean_c,uhi_p95_c,n_hotspots,hotspot_area_km2,"
    "n_landsat_scenes,reference_method\n"
)


def _write_history(root: Path, slug: str, rows: str) -> Path:
    path = root / "docs" / "timeseries" / f"{slug}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_TREND_HEADER + rows, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("lang", "note"),
    [
        ("en", "One period recorded (2024-12-01/2025-03-15); the trend will appear after another period."),
        ("es", "Hay un período registrado (2024-12-01/2025-03-15); la tendencia aparecerá después de otro período."),
    ],
)
def test_city_page_without_csv_has_no_trend_and_one_period_shows_note(tmp_path, lang, note):
    stats = {"city": "Nueva", "period": "2024-12-01/2025-03-15"}
    page = hooks.city_page("nueva", stats, {}, lang, tmp_path, SITE)
    assert note not in page
    assert "<svg" not in page
    assert "Trend over time" not in page and "Evolución en el tiempo" not in page

    _write_history(
        tmp_path,
        "nueva",
        "2024-12-01/2025-03-15,4.20,8.14,10,1.50,8,green\n",
    )
    page = hooks.city_page("nueva", stats, {}, lang, tmp_path, SITE)
    assert note in page
    assert "<svg" not in page
    assert ("| Reference method |" not in page and "| Método de referencia |" not in page)


@pytest.mark.parametrize(
    ("lang", "heading", "download", "warning"),
    [
        ("en", "## Trend over time", "Download data (CSV)", "Reference method changed between periods"),
        ("es", "## Evolución en el tiempo", "Descargar datos (CSV)", "El método de referencia cambió entre períodos"),
    ],
)
def test_city_page_with_several_periods_renders_chart_table_warning_and_csv_link(
    tmp_path, lang, heading, download, warning
):
    _write_history(
        tmp_path,
        "nueva",
        "2024-12-01/2025-03-15,4.20,8.14,10,1.50,8,green\n"
        "2025-12-01/2026-03-15,5.80,9.10,12,2.25,9,percentile\n",
    )
    page = hooks.city_page(
        "nueva",
        {"city": "Nueva", "period": "2025-12-01/2026-03-15"},
        {},
        lang,
        tmp_path,
        SITE,
    )
    assert heading in page
    assert "<svg" in page
    assert 'role="img"' in page
    assert "<title>" in page
    assert "currentColor" in page
    assert "2024-12-01/2025-03-15" in page
    assert "2025-12-01/2026-03-15" in page
    assert ("4.20" if lang == "en" else "4,20") in page
    assert ("5.80" if lang == "en" else "5,80") in page
    assert ("1.50" if lang == "en" else "1,50") in page
    assert ("2.25" if lang == "en" else "2,25") in page
    assert warning in page
    assert download in page
    expected_link = (
        "../timeseries/nueva.csv" if lang == "en" else "../../timeseries/nueva.csv"
    )
    assert expected_link in page
    figures = "## Figures" if lang == "en" else "## Cifras"
    assert page.index(heading) > page.index(figures)


def test_trend_breaks_line_on_missing_values_and_omits_warning_when_method_stable(tmp_path):
    _write_history(
        tmp_path,
        "nueva",
        "2020-12-01/2021-03-15,4.00,8.00,10,1.00,8,green\n"
        "2021-12-01/2022-03-15,4.50,8.20,11,1.20,8,green\n"
        "2022-12-01/2023-03-15,,,,,8,green\n"
        "2023-12-01/2024-03-15,5.00,8.40,12,1.30,8,green\n"
        "2024-12-01/2025-03-15,5.50,8.60,13,1.40,8,green\n",
    )
    page = hooks.city_page(
        "nueva", {"city": "Nueva"}, {}, "en", tmp_path, SITE
    )
    assert page.count("<path ") == 2
    assert "nan" not in page.lower()
    assert "Reference method changed" not in page


def test_gallery_shows_compact_chart_and_link_but_not_full_table(tmp_path):
    docs = tmp_path / "docs"
    (docs / "maps").mkdir(parents=True)
    (docs / "maps" / "nueva.html").write_text("<html></html>", encoding="utf-8")
    (docs / "results.json").write_text(
        json.dumps(
            {
                "nueva": {
                    "city": "Nueva",
                    "period": "2025-12-01/2026-03-15",
                    "uhi_urban_mean_c": 5.8,
                    "n_hotspots": 12,
                    "hotspot_area_km2": 2.25,
                }
            }
        ),
        encoding="utf-8",
    )
    _write_history(
        tmp_path,
        "nueva",
        "2024-12-01/2025-03-15,4.20,8.14,10,1.50,8,green\n"
        "2025-12-01/2026-03-15,5.80,9.10,12,2.25,9,green\n",
    )
    gallery = hooks._gallery(tmp_path)
    assert "<svg" in gallery
    assert "cities/nueva.md" in gallery
    assert "City page and time series" in gallery
    assert "| Period |" not in gallery
    assert "Download data" not in gallery


def test_gallery_single_period_note_and_missing_csv_are_quiet(tmp_path):
    docs = tmp_path / "docs"
    (docs / "maps").mkdir(parents=True)
    (docs / "maps" / "nueva.html").write_text("<html></html>", encoding="utf-8")
    (docs / "results.json").write_text(
        json.dumps({"nueva": {"city": "Nueva", "period": "2024-12-01/2025-03-15"}}),
        encoding="utf-8",
    )
    gallery = hooks._gallery(tmp_path)
    assert "<svg" not in gallery
    assert "City page and time series" not in gallery

    _write_history(
        tmp_path,
        "nueva",
        "2024-12-01/2025-03-15,4.20,8.14,10,1.50,8,green\n",
    )
    gallery = hooks._gallery(tmp_path)
    assert "One period recorded (2024-12-01/2025-03-15)" in gallery
    assert "City page and time series" in gallery
