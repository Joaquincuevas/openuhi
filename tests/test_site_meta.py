"""Título, descripción, tarjetas sociales y enlaces a ciudades del sitio: sin red y sin mkdocs."""

import importlib.util
import json
import re
from html import unescape
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
HOOKS = ROOT / "scripts" / "mkdocs_hooks.py"
SITE = "https://example.org/openuhi/"

if not HOOKS.exists():  # la imagen Docker de CI solo copia src/ y tests/
    pytest.skip("requiere el repositorio completo (scripts/ y docs/)", allow_module_level=True)

jinja2 = pytest.importorskip("jinja2")  # llega con folium

spec = importlib.util.spec_from_file_location("mkdocs_hooks", HOOKS)
hooks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hooks)

RESULTS = json.loads((DOCS / "results.json").read_text(encoding="utf-8"))
SOURCES = {p.relative_to(DOCS).as_posix(): p.read_text(encoding="utf-8") for p in DOCS.rglob("*.md")}
CITY_PAGES = hooks.city_pages(ROOT, SITE)


class _Loader(yaml.SafeLoader):
    """Lee ``mkdocs.yml`` sin importar los objetos de sus etiquetas ``!!python/name``."""


_Loader.add_multi_constructor("tag:yaml.org,2002:python/", lambda *_: None)
CONFIG = yaml.load((ROOT / "mkdocs.yml").read_text(encoding="utf-8"), Loader=_Loader)


def nav_titles(items: list) -> dict[str, str]:
    """``{archivo: título}`` del menú, con sus secciones anidadas."""
    found = {}
    for item in items:
        if isinstance(item, dict):
            for title, target in item.items():
                found |= nav_titles(target) if isinstance(target, list) else {target: title}
    return found


NAV = nav_titles(CONFIG["nav"])


def meta_of(uri: str, text: str) -> dict:
    """Front matter más el título que usa mkdocs: front matter, menú o primer encabezado."""
    meta = yaml.safe_load(text.split("---\n")[1]) if text.startswith("---\n") else {}
    heading = re.search(r"^# (.+)$", text, re.MULTILINE)
    title = meta.get("title") or NAV.get(uri) or (heading and heading[1])
    return {**meta, "title": title}


METAS = {uri: meta_of(uri, text) for uri, text in (SOURCES | CITY_PAGES).items()}


def render(uri: str, meta: dict) -> str:
    """Bloque ``extrahead`` de ``overrides/main.html`` sobre una base vacía."""
    env = jinja2.Environment(
        loader=jinja2.ChoiceLoader(
            [
                jinja2.DictLoader({"base.html": "{% block extrahead %}{% endblock %}"}),
                jinja2.FileSystemLoader(ROOT / "overrides"),
            ]
        )
    )
    path = "" if uri == "index.md" else uri.removesuffix(".md") + "/"
    page = SimpleNamespace(
        meta={k: v for k, v in meta.items() if k != "title" or uri not in NAV or uri == "index.md"},
        title=meta["title"],
        canonical_url=SITE + path,
        is_homepage=uri == "index.md",
    )
    config = {**{k: CONFIG[k] for k in ("site_name", "site_description", "repo_url")}, "site_url": SITE}
    return env.get_template("main.html").render(page=page, config=config)


def tags(html: str) -> dict[str, str]:
    found = re.findall(r'<meta (?:property|name)="([^"]+)" content="([^"]*)">', html)
    assert len(found) == len(dict(found)), "etiquetas repetidas"
    return {key: unescape(value) for key, value in found}


def test_every_page_has_a_unique_title_and_description():
    for key in ("title", "description"):
        seen = {}
        for uri, meta in METAS.items():
            assert meta.get(key), f"docs/{uri}: falta `{key}` en el front matter"
            assert meta[key] not in seen, f"{uri} y {seen.get(meta[key])} repiten `{key}`"
            seen[meta[key]] = uri


@pytest.mark.parametrize("uri", METAS)
def test_descriptions_fit_in_a_search_result(uri):
    assert len(METAS[uri]["description"]) <= 160


def test_home_uses_the_words_people_search():
    meta = METAS["index.md"]
    text = f"{meta['title']} {meta['description']}".lower()
    for words in ("urban heat island map", "surface temperature", "not air temperature", "landsat", "python"):
        assert words in text


def test_home_links_to_every_city_before_the_rest():
    home = hooks.on_page_markdown(SOURCES["index.md"])
    assert hooks.CITIES_MARKER not in home
    first = home.split("## ")[0]
    for slug, stats in RESULTS.items():
        assert re.search(rf"\[{re.escape(stats['city'])}[^\]]*\]\(cities/{slug}\.md\)", first)
    assert "colab.research.google.com" in first


def test_a_new_city_appears_by_itself(tmp_path):
    (tmp_path / "docs").mkdir()
    results = {"uno": {"city": "Uno"}, "dos": {"city": "Dos"}}
    (tmp_path / "docs" / "results.json").write_text(json.dumps(results), encoding="utf-8")
    assert hooks.city_links(results, tmp_path, "en", prefix="cities/") == (
        "[Uno](cities/uno.md) · [Dos](cities/dos.md)"
    )
    pages = hooks.city_pages(tmp_path, SITE)
    assert pages["cities/uno.md"].endswith("## Other published cities\n\n[Dos](dos.md)\n")
    assert pages["es/ciudades/dos.md"].endswith("## Otras ciudades publicadas\n\n[Uno](uno.md)\n")


def test_city_pages_link_to_the_other_cities_in_their_language():
    for lang, t in hooks.TEXTS.items():
        for slug in RESULTS:
            page = CITY_PAGES[f"{t['dir']}/{slug}.md"]
            alone = hooks.city_page(slug, RESULTS[slug], hooks._city_meta(ROOT, slug), lang, ROOT, SITE)
            assert page.startswith(alone)  # lo único nuevo va al final
            links = re.findall(r"\]\((\w[\w-]*)\.md\)", page.removeprefix(alone))
            assert links == [other for other in RESULTS if other != slug]
    assert hooks.TEXTS["en"]["others"] not in hooks.city_page("x", {"city": "X"}, {}, "en", ROOT, SITE)


@pytest.mark.parametrize("uri", SOURCES)
def test_other_pages_have_social_cards(uri):
    html = render(uri, METAS[uri])
    found = tags(html)
    path = "" if uri == "index.md" else uri.removesuffix(".md") + "/"
    assert found["og:title"] == found["twitter:title"] == METAS[uri]["title"]
    assert found["og:description"] == found["twitter:description"] == METAS[uri]["description"]
    assert found["og:url"] == SITE + path
    assert found["og:image"] == found["twitter:image"] == f"{SITE}img/social-preview.png"
    assert found["twitter:card"] == "summary_large_image"
    assert (DOCS / "img" / "social-preview.png").exists()
    assert ("application/ld+json" in html) == (uri == "index.md")


def test_social_cards_escape_quotes():
    html = render("x.md", {"title": 'A "b" & c', "description": '<d> "e"'})
    assert tags(html)["og:title"] == 'A "b" & c'
    assert tags(html)["og:description"] == '<d> "e"'


def test_home_json_ld_only_has_known_fields():
    html = render("index.md", METAS["index.md"])
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)[1])
    assert data == {
        "@context": "https://schema.org",
        "@type": "SoftwareSourceCode",
        "name": "OpenUHI",
        "description": METAS["index.md"]["description"],
        "url": SITE,
        "codeRepository": "https://github.com/Joaquincuevas/openuhi",
        "license": "https://spdx.org/licenses/MIT.html",
        "programmingLanguage": "Python",
    }


def test_city_tags_do_not_change(tmp_path):
    """Copia literal de las etiquetas de una página de ciudad: si cambian, este test avisa."""
    (tmp_path / "docs" / "img").mkdir(parents=True)
    (tmp_path / "docs" / "img" / "nueva.png").touch()
    page = hooks.city_page("nueva", {"city": "Nueva"}, {"country": "CL"}, "en", tmp_path, SITE, others="[X](x.md)")
    html = render("cities/nueva.md", meta_of("cities/nueva.md", page))
    title = "Nueva, Chile: surface temperature and heat island map"
    description = (
        "Map of surface temperature in Nueva, Chile, from Landsat 8/9: urban heat island hotspots, "
        "figures and limits. Not air temperature."
    )
    alt = (
        "Static map of the surface heat island in Nueva, Chile: red areas have a hotter surface than blue ones; "
        "outlined cells are hotspots."
    )
    assert tags(html) == {
        "og:type": "website",
        "og:site_name": "OpenUHI",
        "og:locale": "en_US",
        "og:title": title,
        "og:description": description,
        "og:url": f"{SITE}cities/nueva/",
        "twitter:title": title,
        "twitter:description": description,
        "og:image": f"{SITE}img/nueva.png",
        "og:image:alt": alt,
        "twitter:card": "summary_large_image",
        "twitter:image": f"{SITE}img/nueva.png",
        "twitter:image:alt": alt,
    }
    assert re.findall(r'hreflang="([^"]+)" href="([^"]+)"', html) == [
        ("en", f"{SITE}cities/nueva/"),
        ("es", f"{SITE}es/ciudades/nueva/"),
        ("x-default", f"{SITE}cities/nueva/"),
    ]
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)[1])
    assert data["@type"] == "Dataset"
