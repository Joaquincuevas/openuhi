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
