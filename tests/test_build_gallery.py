"""Tests sin red para scripts/build_gallery.py."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from openuhi.config import Period, period_for_year, resolve_period
from openuhi.timeseries import read_timeseries, write_timeseries

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "build_gallery.py"

if not SCRIPT_PATH.exists():  # la imagen Docker de CI solo copia src/ y tests/
    pytest.skip("requiere el repositorio completo (scripts/)", allow_module_level=True)


def _load_module():
    spec = importlib.util.spec_from_file_location("build_gallery", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_gallery = _load_module()


@dataclass
class _FakeResult:
    slug: str
    stats: dict
    marker: str = "new"

    def save(self, out_dir: str | Path) -> Path:
        out = Path(out_dir) / self.slug
        out.mkdir(parents=True, exist_ok=True)
        (out / "map.png").write_bytes(f"png-{self.slug}-{self.marker}".encode())
        (out / "map.html").write_text(f"<html>{self.slug}-{self.marker}</html>", encoding="utf-8")
        return out


def _seed_docs(docs_dir: Path, entries: dict[str, dict]) -> None:
    (docs_dir / "img").mkdir(parents=True, exist_ok=True)
    (docs_dir / "maps").mkdir(parents=True, exist_ok=True)
    for slug in entries:
        (docs_dir / "img" / f"{slug}.png").write_bytes(f"old-png-{slug}".encode())
        (docs_dir / "maps" / f"{slug}.html").write_text(f"<html>old-{slug}</html>", encoding="utf-8")
    (docs_dir / "results.json").write_text(
        json.dumps(entries, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _sample_stats(name: str, *, with_osm: bool = True) -> dict:
    stats = {
        "city": name,
        "period": "2024-12-01/2025-03-15",
        "uhi_urban_mean_c": 4.2,
        "n_hotspots": 10,
        "hotspot_area_km2": 1.5,
        "n_landsat_scenes": 8,
    }
    if with_osm:
        stats["green_frac_hotspots"] = 0.1
        stats["green_frac_rest_urban"] = 0.2
    return stats


def test_single_city_merges_and_keeps_others(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    _seed_docs(
        docs_dir,
        {
            "concepcion": _sample_stats("Concepción", with_osm=True),
            "santiago": _sample_stats("Santiago", with_osm=True),
            "valparaiso": _sample_stats("Valparaíso", with_osm=False),
        },
    )

    def fake_run(city, *, with_osm=True, with_stations=True):
        return _FakeResult(city.slug, _sample_stats(city.name, with_osm=with_osm), marker="fresh")

    monkeypatch.setattr(build_gallery, "run", fake_run)

    rc = build_gallery.main(["valparaiso"], docs_dir=docs_dir, out_dir=tmp_path / "out", osm_retry_wait=0)
    assert rc == 0

    raw = (docs_dir / "results.json").read_text(encoding="utf-8")
    assert raw.endswith("\n")
    data = json.loads(raw)
    assert list(data.keys()) == ["concepcion", "santiago", "valparaiso"]
    assert data["concepcion"] == _sample_stats("Concepción", with_osm=True)
    assert data["santiago"] == _sample_stats("Santiago", with_osm=True)
    assert data["valparaiso"]["osm"] is True
    dt.date.fromisoformat(data["valparaiso"]["updated_utc"])
    assert (docs_dir / "img" / "valparaiso.png").read_bytes() == b"png-valparaiso-fresh"
    assert (docs_dir / "maps" / "valparaiso.html").read_text(encoding="utf-8") == "<html>valparaiso-fresh</html>"
    assert (docs_dir / "img" / "santiago.png").read_bytes() == b"old-png-santiago"


def test_osm_failure_keeps_existing_osm_entry_and_files(tmp_path, monkeypatch, caplog):
    docs_dir = tmp_path / "docs"
    old_santiago = _sample_stats("Santiago", with_osm=True)
    _seed_docs(docs_dir, {"santiago": old_santiago})

    calls: list[bool] = []
    sleeps: list[float] = []

    def fake_run(city, *, with_osm=True, with_stations=True):
        calls.append(with_osm)
        raise TimeoutError("Overpass timeout")

    monkeypatch.setattr(build_gallery, "run", fake_run)
    monkeypatch.setattr(build_gallery.time, "sleep", sleeps.append)

    with caplog.at_level("INFO", logger="openuhi.gallery"):
        rc = build_gallery.main(["santiago"], docs_dir=docs_dir, out_dir=tmp_path / "out", osm_retry_wait=5.0)

    assert rc == 0
    assert calls == [True, True, True]
    assert sleeps == [5.0, 10.0]
    assert "kept" in caplog.text
    assert json.loads((docs_dir / "results.json").read_text(encoding="utf-8"))["santiago"] == old_santiago
    assert (docs_dir / "img" / "santiago.png").read_bytes() == b"old-png-santiago"
    assert (docs_dir / "maps" / "santiago.html").read_text(encoding="utf-8") == "<html>old-santiago</html>"


def test_osm_failure_on_non_osm_entry_falls_back_without_osm(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    _seed_docs(docs_dir, {"valparaiso": _sample_stats("Valparaíso", with_osm=False)})

    calls: list[bool] = []

    def fake_run(city, *, with_osm=True, with_stations=True):
        calls.append(with_osm)
        if with_osm:
            raise TimeoutError("Overpass timeout")
        return _FakeResult(city.slug, _sample_stats(city.name, with_osm=False), marker="no-osm")

    monkeypatch.setattr(build_gallery, "run", fake_run)

    rc = build_gallery.main(["valparaiso"], docs_dir=docs_dir, out_dir=tmp_path / "out", osm_retry_wait=0)
    assert rc == 0
    assert calls == [True, True, True, False]
    entry = json.loads((docs_dir / "results.json").read_text(encoding="utf-8"))["valparaiso"]
    assert entry["osm"] is False
    dt.date.fromisoformat(entry["updated_utc"])


def test_failed_city_does_not_stop_the_rest_and_exits_nonzero(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    _seed_docs(docs_dir, {"valparaiso": _sample_stats("Valparaíso", with_osm=False)})

    def fake_run(city, *, with_osm=True, with_stations=True):
        if city.slug == "valparaiso":
            raise RuntimeError("STAC unavailable")
        return _FakeResult(city.slug, _sample_stats(city.name, with_osm=with_osm), marker="ok")

    monkeypatch.setattr(build_gallery, "run", fake_run)

    rc = build_gallery.main(
        ["valparaiso", "concepcion"],
        docs_dir=docs_dir,
        out_dir=tmp_path / "out",
        osm_retries=2,
        osm_retry_wait=0,
    )
    assert rc == 1
    data = json.loads((docs_dir / "results.json").read_text(encoding="utf-8"))
    assert "concepcion" in data
    assert data["concepcion"]["osm"] is True
    assert (docs_dir / "maps" / "concepcion.html").read_text(encoding="utf-8") == "<html>concepcion-ok</html>"


def test_unknown_slug_gives_clear_error(tmp_path, caplog):
    docs_dir = tmp_path / "docs"
    with caplog.at_level("ERROR", logger="openuhi.gallery"):
        rc = build_gallery.main(["atlantis"], docs_dir=docs_dir, out_dir=tmp_path / "out")

    assert rc == 1
    assert "atlantis" in caplog.text
    assert "Ciudad desconocida" in caplog.text

    with pytest.raises(ValueError, match="atlantis"):
        build_gallery.resolve_cities(["atlantis"])


def test_artifact_mode_and_merge_preserves_other_cities(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    artifacts_dir = tmp_path / "artifacts"
    _seed_docs(
        docs_dir,
        {
            "concepcion": _sample_stats("Concepción", with_osm=True),
            "santiago": _sample_stats("Santiago", with_osm=True),
        },
    )

    def fake_run(city, *, with_osm=True, with_stations=True):
        if city.slug == "santiago":
            raise TimeoutError("Overpass timeout")
        return _FakeResult(city.slug, _sample_stats(city.name, with_osm=with_osm), marker="art")

    monkeypatch.setattr(build_gallery, "run", fake_run)

    assert (
        build_gallery.main(
            ["valparaiso"],
            docs_dir=docs_dir,
            out_dir=tmp_path / "out",
            artifact_dir=artifacts_dir,
            osm_retry_wait=0,
        )
        == 0
    )
    assert (
        build_gallery.main(
            ["santiago"],
            docs_dir=docs_dir,
            out_dir=tmp_path / "out",
            artifact_dir=artifacts_dir,
            osm_retry_wait=0,
        )
        == 0
    )

    # docs/ no se toca hasta el paso de fusión
    assert "valparaiso" not in json.loads((docs_dir / "results.json").read_text(encoding="utf-8"))

    rc = build_gallery.cli(["--merge-from", str(artifacts_dir), "--docs-dir", str(docs_dir)])
    assert rc == 0

    data = json.loads((docs_dir / "results.json").read_text(encoding="utf-8"))
    assert list(data.keys()) == ["concepcion", "santiago", "valparaiso"]
    assert data["santiago"] == _sample_stats("Santiago", with_osm=True)
    assert data["valparaiso"]["osm"] is True
    assert (docs_dir / "maps" / "valparaiso.html").read_text(encoding="utf-8") == "<html>valparaiso-art</html>"


def test_list_json_reads_env_and_validates(monkeypatch, capsys):
    monkeypatch.setenv("CITIES_INPUT", "valparaiso santiago")
    assert build_gallery.cli(["--list-json"]) == 0
    assert json.loads(capsys.readouterr().out) == ["valparaiso", "santiago"]

    monkeypatch.setenv("CITIES_INPUT", "")
    assert build_gallery.cli(["--list-json"]) == 0
    on_disk = {p.stem for p in (SCRIPT_PATH.parents[1] / "src/openuhi/cities").glob("*.yaml")}
    assert set(json.loads(capsys.readouterr().out)) == on_disk >= {"concepcion", "santiago", "valparaiso"}

    monkeypatch.setenv("CITIES_INPUT", "valparaiso nope")
    assert build_gallery.cli(["--list-json"]) == 1


def test_local_run_writes_timeseries_and_seeds_previous(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    old = _sample_stats("Valparaíso", with_osm=True)
    _seed_docs(docs_dir, {"valparaiso": old})
    fresh = _sample_stats("Valparaíso", with_osm=True)
    fresh.update(
        period="2025-12-01/2026-03-15",
        uhi_urban_mean_c=6.5,
        hotspot_area_km2=12.0,
    )

    def fake_run(city, *, with_osm=True, with_stations=True):
        return _FakeResult(city.slug, fresh, marker="fresh")

    monkeypatch.setattr(build_gallery, "run", fake_run)

    rc = build_gallery.main(
        ["valparaiso"], docs_dir=docs_dir, out_dir=tmp_path / "out", osm_retry_wait=0
    )
    assert rc == 0

    path = docs_dir / "timeseries" / "valparaiso.csv"
    rows = read_timeseries(path)
    assert [row["period"] for row in rows] == [old["period"], fresh["period"]]
    assert rows[0]["uhi_urban_mean_c"] == "4.20"
    assert rows[0]["hotspot_area_km2"] == "1.50"
    assert rows[0]["uhi_p95_c"] == ""
    assert rows[1]["uhi_urban_mean_c"] == "6.50"
    assert rows[1]["hotspot_area_km2"] == "12.00"


def test_kept_city_leaves_timeseries_untouched(tmp_path, monkeypatch, caplog):
    docs_dir = tmp_path / "docs"
    old = _sample_stats("Santiago", with_osm=True)
    _seed_docs(docs_dir, {"santiago": old})
    history = docs_dir / "timeseries" / "santiago.csv"
    write_timeseries(history, [old])
    before = history.read_bytes()

    def fake_run(city, *, with_osm=True, with_stations=True):
        raise TimeoutError("Overpass timeout")

    monkeypatch.setattr(build_gallery, "run", fake_run)
    with caplog.at_level("INFO", logger="openuhi.gallery"):
        rc = build_gallery.main(
            ["santiago"],
            docs_dir=docs_dir,
            out_dir=tmp_path / "out",
            osm_retries=1,
            osm_retry_wait=0,
        )
    assert rc == 0
    assert "kept" in caplog.text
    assert history.read_bytes() == before


def test_artifact_mode_does_not_touch_timeseries_and_merge_updates_only_updated(
    tmp_path, monkeypatch
):
    docs_dir = tmp_path / "docs"
    artifacts_dir = tmp_path / "artifacts"
    old = _sample_stats("Valparaíso", with_osm=True)
    _seed_docs(
        docs_dir,
        {
            "valparaiso": old,
            "santiago": _sample_stats("Santiago", with_osm=True),
        },
    )
    history = docs_dir / "timeseries" / "valparaiso.csv"
    write_timeseries(
        history,
        [dict(old, period="2023-12-01/2024-03-15", uhi_urban_mean_c=2.0)],
    )
    before = history.read_bytes()
    fresh = _sample_stats("Valparaíso", with_osm=True)
    fresh.update(
        period="2025-12-01/2026-03-15",
        uhi_urban_mean_c=7.5,
        hotspot_area_km2=11.11,
    )

    def fake_run(city, *, with_osm=True, with_stations=True):
        if city.slug == "santiago":
            raise TimeoutError("Overpass timeout")
        return _FakeResult(city.slug, fresh, marker="art")

    monkeypatch.setattr(build_gallery, "run", fake_run)

    assert (
        build_gallery.main(
            ["valparaiso"],
            docs_dir=docs_dir,
            out_dir=tmp_path / "out",
            artifact_dir=artifacts_dir,
            osm_retry_wait=0,
        )
        == 0
    )
    assert (
        build_gallery.main(
            ["santiago"],
            docs_dir=docs_dir,
            out_dir=tmp_path / "out",
            artifact_dir=artifacts_dir,
            osm_retries=1,
            osm_retry_wait=0,
        )
        == 0
    )

    # El modo artefactos no toca el historial ni crea CSV de ciudades "kept".
    assert history.read_bytes() == before
    assert not (docs_dir / "timeseries" / "santiago.csv").exists()

    rc = build_gallery.cli(["--merge-from", str(artifacts_dir), "--docs-dir", str(docs_dir)])
    assert rc == 0

    rows = read_timeseries(history)
    assert [row["period"] for row in rows] == [
        "2023-12-01/2024-03-15",
        "2025-12-01/2026-03-15",
    ]
    assert rows[-1]["uhi_urban_mean_c"] == "7.50"
    assert rows[-1]["hotspot_area_km2"] == "11.11"
    assert not (docs_dir / "timeseries" / "santiago.csv").exists()


_SAMPLE_EN = """# Cities

| City | Country | Mean urban SUHI | Hotspot area | Map | Config |
|---|---|---:|---:|---|---|
| Valparaíso | 🇨🇱 Chile | 9.99 °C | 99.99 km² | [open](https://example.org/maps/valparaiso.html) | [YAML](y) |
| Otra | 🌎 | 1.00 °C | 2.00 km² | [open](https://example.org/maps/otra.html) | [YAML](y) |
| **Your city** | 🌎 | | | [add it](#add) | |

footer
"""

_SAMPLE_ES = """# Ciudades

| Ciudad | País | SUHI urbana media | Área de hotspots | Mapa | Config |
|---|---|---:|---:|---|---|
| Valparaíso | 🇨🇱 Chile | 9,99 °C | 99,99 km² | [abrir](https://example.org/maps/valparaiso.html) | [YAML](y) |
| **Tu ciudad** | 🌎 | | | [agrégala](#add) | |
"""

_SAMPLE_PT = """# Cidades

| Cidade | País | SUHI urbano médio | Área de hotspots | Mapa | Config |
|---|---|---:|---:|---|---|
| Valparaíso | 🇨🇱 Chile | 9,99 °C | 99,99 km² | [abrir](https://example.org/maps/valparaiso.html) | [YAML](y) |
| **Sua cidade** | 🌎 | | | [adicione](#add) | |
"""


def test_sync_readme_table_updates_numbers_per_language_and_preserves_rest():
    results = {"valparaiso": {"uhi_urban_mean_c": 3.33, "hotspot_area_km2": 9.08}}

    updated_en = build_gallery.sync_readme_table(_SAMPLE_EN, results, decimal=".")
    assert updated_en == _SAMPLE_EN.replace("9.99 °C", "3.33 °C").replace(
        "99.99 km²", "9.08 km²"
    )
    assert "| Otra | 🌎 | 1.00 °C | 2.00 km² |" in updated_en
    assert "| **Your city** | 🌎 | | | [add it](#add) | |" in updated_en
    assert build_gallery.sync_readme_table(updated_en, results, decimal=".") is updated_en

    updated_es = build_gallery.sync_readme_table(_SAMPLE_ES, results, decimal=",")
    assert updated_es == _SAMPLE_ES.replace("9,99 °C", "3,33 °C").replace(
        "99,99 km²", "9,08 km²"
    )
    assert "| **Tu ciudad** | 🌎 | | | [agrégala](#add) | |" in updated_es

    updated_pt = build_gallery.sync_readme_table(_SAMPLE_PT, results, decimal=",")
    assert updated_pt == _SAMPLE_PT.replace("9,99 °C", "3,33 °C").replace(
        "99,99 km²", "9,08 km²"
    )
    assert "| **Sua cidade** | 🌎 | | | [adicione](#add) | |" in updated_pt


def test_sync_readme_table_preserves_spacing_and_skips_missing_values():
    text = (
        "| City | Country | Mean urban SUHI | Hotspot area | Map | Config |\n"
        "|---|---|---:|---:|---|---|\n"
        "| Valparaíso | Chile |  9.99 °C  | 99.99 km²| "
        "[open](https://example.org/maps/valparaiso.html) | [YAML](y) |\n"
    )
    partial = {"valparaiso": {"uhi_urban_mean_c": 1.1, "hotspot_area_km2": None}}
    updated = build_gallery.sync_readme_table(text, partial, decimal=".")
    assert "| Valparaíso | Chile |  1.10 °C  | 99.99 km²| " in updated

    unchanged = build_gallery.sync_readme_table(
        text, {"valparaiso": {"uhi_urban_mean_c": None, "hotspot_area_km2": None}}
    )
    assert unchanged is text


def test_sync_readmes_updates_existing_readmes_and_is_idempotent(tmp_path):
    expected = {"valparaiso": {"uhi_urban_mean_c": 3.33, "hotspot_area_km2": 9.08}}
    for filename, content in (
        ("README.md", _SAMPLE_EN),
        ("README.es.md", _SAMPLE_ES),
        ("README.pt-BR.md", _SAMPLE_PT),
    ):
        (tmp_path / filename).write_text(content, encoding="utf-8")

    changed = build_gallery.sync_readmes(tmp_path, expected)
    assert {path.name for path in changed} == {"README.md", "README.es.md", "README.pt-BR.md"}
    assert "3.33 °C | 9.08 km²" in (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "3,33 °C | 9,08 km²" in (tmp_path / "README.es.md").read_text(encoding="utf-8")
    assert "3,33 °C | 9,08 km²" in (tmp_path / "README.pt-BR.md").read_text(encoding="utf-8")
    assert build_gallery.sync_readmes(tmp_path, expected) == []


def test_merge_updates_readme_copies_in_temp_repo_root(tmp_path):
    docs_dir = tmp_path / "docs"
    artifacts_dir = tmp_path / "artifacts"
    old = _sample_stats("Valparaíso", with_osm=True)
    _seed_docs(docs_dir, {"valparaiso": old})

    readmes = {
        "README.md": (
            "| City | Country | Mean urban SUHI | Hotspot area | Map | Config |\n"
            "|---|---|---:|---:|---|---|\n"
            "| Valparaíso | Chile | 4.20 °C | 1.50 km² | "
            "[open](https://example.org/maps/valparaiso.html) | [YAML](y) |\n"
            "| **Your city** | 🌎 | | | [add it](#add) | |\n"
        ),
        "README.es.md": (
            "| Ciudad | País | SUHI urbana media | Área de hotspots | Mapa | Config |\n"
            "|---|---|---:|---:|---|---|\n"
            "| Valparaíso | Chile | 4,20 °C | 1,50 km² | "
            "[abrir](https://example.org/maps/valparaiso.html) | [YAML](y) |\n"
            "| **Tu ciudad** | 🌎 | | | [agrégala](#add) | |\n"
        ),
        "README.pt-BR.md": (
            "| Cidade | País | SUHI urbano médio | Área de hotspots | Mapa | Config |\n"
            "|---|---|---:|---:|---|---|\n"
            "| Valparaíso | Chile | 4,20 °C | 1,50 km² | "
            "[abrir](https://example.org/maps/valparaiso.html) | [YAML](y) |\n"
            "| **Sua cidade** | 🌎 | | | [adicione](#add) | |\n"
        ),
    }
    for filename, content in readmes.items():
        (tmp_path / filename).write_text(content, encoding="utf-8")

    fresh = _sample_stats("Valparaíso", with_osm=True)
    fresh.update(
        period="2025-12-01/2026-03-15",
        uhi_urban_mean_c=7.5,
        hotspot_area_km2=11.11,
    )
    city_dir = artifacts_dir / "valparaiso"
    city_dir.mkdir(parents=True)
    (city_dir / "map.png").write_bytes(b"png-valparaiso")
    (city_dir / "map.html").write_text("<html>valparaiso</html>", encoding="utf-8")
    (city_dir / "result.json").write_text(
        json.dumps({"slug": "valparaiso", "status": "updated", "stats": fresh}),
        encoding="utf-8",
    )

    assert build_gallery.cli(["--merge-from", str(artifacts_dir), "--docs-dir", str(docs_dir)]) == 0

    assert "7.50 °C | 11.11 km²" in (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "7,50 °C | 11,11 km²" in (tmp_path / "README.es.md").read_text(encoding="utf-8")
    assert "7,50 °C | 11,11 km²" in (tmp_path / "README.pt-BR.md").read_text(encoding="utf-8")
    rows = read_timeseries(docs_dir / "timeseries" / "valparaiso.csv")
    assert [row["period"] for row in rows] == [old["period"], fresh["period"]]

    # Segunda fusión con los mismos artefactos no reescribe READMEs ni CSV.
    readme_bytes = {
        name: (tmp_path / name).read_bytes() for name in readmes
    }
    history = docs_dir / "timeseries" / "valparaiso.csv"
    history_before = history.read_bytes()
    assert build_gallery.cli(["--merge-from", str(artifacts_dir), "--docs-dir", str(docs_dir)]) == 0
    for name, content in readme_bytes.items():
        assert (tmp_path / name).read_bytes() == content
    assert history.read_bytes() == history_before


def test_repo_readmes_already_synced_with_results():
    repo_root = SCRIPT_PATH.parents[1]
    results_path = repo_root / "docs" / "results.json"
    if not results_path.exists():
        pytest.skip("requiere docs/results.json del repositorio completo")
    results = json.loads(results_path.read_text(encoding="utf-8"))
    for filename, decimal in build_gallery.README_FILES:
        path = repo_root / filename
        if not path.exists():
            continue
        text = path.read_bytes().decode("utf-8")
        assert build_gallery.sync_readme_table(text, results, decimal=decimal) == text


def test_latest_period_uses_cross_year_tropical_and_seven_day_delay():
    santiago = Period(dt.date(2024, 12, 1), dt.date(2025, 3, 15))
    # A 6 días del final todavía no hay datos: se queda en la temporada anterior.
    assert (
        resolve_period(
            santiago, mode="latest", today=dt.date(2025, 3, 21)
        ).stac
        == "2023-12-01/2024-03-15"
    )
    # A los 7 días exactos ya se analiza la temporada recién terminada.
    assert (
        resolve_period(
            santiago, mode="latest", today=dt.date(2025, 3, 22)
        ).stac
        == "2024-12-01/2025-03-15"
    )

    belo = Period(dt.date(2024, 8, 1), dt.date(2024, 10, 31))
    assert (
        resolve_period(
            belo, mode="latest", today=dt.date(2025, 8, 1)
        ).stac
        == "2024-08-01/2024-10-31"
    )
    assert (
        resolve_period(
            belo, mode="latest", today=dt.date(2025, 11, 7)
        ).stac
        == "2025-08-01/2025-10-31"
    )

    recife = Period(dt.date(2024, 10, 1), dt.date(2025, 1, 31))
    assert (
        resolve_period(
            recife, mode="latest", today=dt.date(2025, 2, 1)
        ).stac
        == "2023-10-01/2024-01-31"
    )
    assert (
        resolve_period(
            recife, mode="latest", today=dt.date(2025, 2, 7)
        ).stac
        == "2024-10-01/2025-01-31"
    )


def test_period_for_year_shifts_own_window_and_clamps_feb_29():
    assert (
        period_for_year(Period(dt.date(2024, 12, 1), dt.date(2025, 3, 15)), 2024).stac
        == "2023-12-01/2024-03-15"
    )
    assert (
        period_for_year(Period(dt.date(2024, 8, 1), dt.date(2024, 10, 31)), 2023).stac
        == "2023-08-01/2023-10-31"
    )
    leap = Period(dt.date(2024, 2, 1), dt.date(2024, 2, 29))
    assert period_for_year(leap, 2025).stac == "2025-02-01/2025-02-28"
    assert (
        resolve_period(
            leap, mode="latest", today=dt.date(2025, 3, 8)
        ).stac
        == "2025-02-01/2025-02-28"
    )
    assert (
        resolve_period(
            leap, mode="latest", today=dt.date(2025, 3, 1)
        ).stac
        == "2024-02-01/2024-02-29"
    )


def test_resolve_period_rejects_unfinished_dates_and_invalid_arguments():
    period = Period(dt.date(2024, 12, 1), dt.date(2025, 3, 15))
    with pytest.raises(ValueError, match="has not ended"):
        resolve_period(
            period, mode="year", year=2027, today=dt.date(2026, 12, 31)
        )
    with pytest.raises(ValueError, match="has not ended"):
        resolve_period(
            period, mode="configured", today=dt.date(2025, 3, 20)
        )
    with pytest.raises(ValueError, match="requires a year"):
        resolve_period(period, mode="year", today=dt.date(2026, 12, 31))
    with pytest.raises(ValueError, match="can only be used"):
        resolve_period(
            period, mode="latest", year=2025, today=dt.date(2026, 12, 31)
        )


def test_plan_json_resolves_periods_once_with_mode(monkeypatch, capsys):
    monkeypatch.setenv("CITIES_INPUT", "santiago belo_horizonte")
    monkeypatch.setattr(build_gallery, "_utc_today", lambda: "2026-12-31")

    assert build_gallery.cli(["--plan-json", "--period-mode", "latest"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"city": "santiago", "period": "2025-12-01/2026-03-15"},
        {"city": "belo_horizonte", "period": "2026-08-01/2026-10-31"},
    ]

    assert (
        build_gallery.cli(
            ["--plan-json", "--period-mode", "year", "--year", "2024"]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == [
        {"city": "santiago", "period": "2023-12-01/2024-03-15"},
        {"city": "belo_horizonte", "period": "2024-08-01/2024-10-31"},
    ]

    assert (
        build_gallery.cli(
            ["--plan-json", "--period-mode", "year", "--year", "2027"]
        )
        == 1
    )


def test_monthly_year_mode_replaces_city_period_in_memory(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    artifacts_dir = tmp_path / "artifacts"
    seen = []

    def fake_run(city, *, with_osm=True, with_stations=True):
        seen.append(city.period.stac)
        stats = _sample_stats(city.name, with_osm=with_osm)
        stats["period"] = city.period.stac
        return _FakeResult(city.slug, stats, marker="year")

    monkeypatch.setattr(build_gallery, "run", fake_run)
    rc = build_gallery.main(
        ["santiago"],
        docs_dir=docs_dir,
        out_dir=tmp_path / "out",
        artifact_dir=artifacts_dir,
        period_mode="year",
        year=2024,
        today=dt.date(2026, 12, 31),
        osm_retry_wait=0,
    )
    assert rc == 0
    assert seen == ["2023-12-01/2024-03-15"]
    assert (docs_dir / "results.json").exists() is False
    artifact = json.loads((artifacts_dir / "santiago" / "result.json").read_text(encoding="utf-8"))
    assert artifact["stats"]["period"] == "2023-12-01/2024-03-15"


def test_local_older_backfill_only_upserts_timeseries_and_preserves_published(
    tmp_path, monkeypatch
):
    root = tmp_path
    docs_dir = root / "docs"
    published = _sample_stats("Valparaíso", with_osm=True)
    published.update(
        period="2025-12-01/2026-03-15",
        uhi_urban_mean_c=7.5,
        hotspot_area_km2=11.11,
    )
    _seed_docs(docs_dir, {"valparaiso": published})
    readme = (
        "| City | Country | Mean urban SUHI | Hotspot area | Map | Config |\n"
        "|---|---|---:|---:|---|---|\n"
        "| Valparaíso | Chile | 7.50 °C | 11.11 km² | "
        "[open](https://example.org/maps/valparaiso.html) | [YAML](y) |\n"
    )
    (root / "README.md").write_text(readme, encoding="utf-8")
    map_before = (docs_dir / "maps" / "valparaiso.html").read_bytes()
    img_before = (docs_dir / "img" / "valparaiso.png").read_bytes()
    results_before = (docs_dir / "results.json").read_bytes()

    older = _sample_stats("Valparaíso", with_osm=True)
    older.update(
        period="2024-12-01/2025-03-15",
        uhi_urban_mean_c=3.33,
        hotspot_area_km2=9.08,
    )

    def fake_run(city, *, with_osm=True, with_stations=True):
        return _FakeResult(city.slug, older, marker="older")

    monkeypatch.setattr(build_gallery, "run", fake_run)
    rc = build_gallery.main(
        ["valparaiso"],
        docs_dir=docs_dir,
        out_dir=tmp_path / "out",
        osm_retry_wait=0,
        today=dt.date(2026, 12, 31),
    )
    assert rc == 0
    assert (docs_dir / "results.json").read_bytes() == results_before
    assert (docs_dir / "maps" / "valparaiso.html").read_bytes() == map_before
    assert (docs_dir / "img" / "valparaiso.png").read_bytes() == img_before
    assert (root / "README.md").read_text(encoding="utf-8") == readme

    rows = read_timeseries(docs_dir / "timeseries" / "valparaiso.csv")
    assert [row["period"] for row in rows] == [
        "2024-12-01/2025-03-15",
        "2025-12-01/2026-03-15",
    ]
    assert rows[0]["uhi_urban_mean_c"] == "3.33"
    assert rows[1]["uhi_urban_mean_c"] == "7.50"


@pytest.mark.parametrize(("period", "older"), [
    ("2025-11-01/2026-03-31", False),  # misma temporada, ahora más larga
    ("2025-12-15/2026-03-15", False),
    ("2024-11-01/2025-03-31", True),
])
def test_is_older_period_compares_season_end(period, older):
    published = {"period": "2025-12-15/2026-03-15"}
    assert build_gallery._is_older_period({"period": period}, published) is older


def test_merge_older_backfill_only_upserts_timeseries_and_preserves_published(tmp_path):
    root = tmp_path
    docs_dir = root / "docs"
    artifacts_dir = root / "artifacts"
    published = _sample_stats("Valparaíso", with_osm=True)
    published.update(
        period="2025-12-01/2026-03-15",
        uhi_urban_mean_c=7.5,
        hotspot_area_km2=11.11,
    )
    _seed_docs(docs_dir, {"valparaiso": published})
    readme = (
        "| City | Country | Mean urban SUHI | Hotspot area | Map | Config |\n"
        "|---|---|---:|---:|---|---|\n"
        "| Valparaíso | Chile | 7.50 °C | 11.11 km² | "
        "[open](https://example.org/maps/valparaiso.html) | [YAML](y) |\n"
    )
    (root / "README.md").write_text(readme, encoding="utf-8")
    map_before = (docs_dir / "maps" / "valparaiso.html").read_bytes()
    img_before = (docs_dir / "img" / "valparaiso.png").read_bytes()
    results_before = (docs_dir / "results.json").read_bytes()

    older = _sample_stats("Valparaíso", with_osm=True)
    older.update(
        period="2024-12-01/2025-03-15",
        uhi_urban_mean_c=3.33,
        hotspot_area_km2=9.08,
    )
    city_dir = artifacts_dir / "valparaiso"
    city_dir.mkdir(parents=True)
    (city_dir / "map.png").write_bytes(b"png-older")
    (city_dir / "map.html").write_text("<html>older</html>", encoding="utf-8")
    (city_dir / "result.json").write_text(
        json.dumps({"slug": "valparaiso", "status": "updated", "stats": older}),
        encoding="utf-8",
    )

    assert build_gallery.cli(["--merge-from", str(artifacts_dir), "--docs-dir", str(docs_dir)]) == 0
    assert (docs_dir / "results.json").read_bytes() == results_before
    assert (docs_dir / "maps" / "valparaiso.html").read_bytes() == map_before
    assert (docs_dir / "img" / "valparaiso.png").read_bytes() == img_before
    assert (root / "README.md").read_text(encoding="utf-8") == readme
    rows = read_timeseries(docs_dir / "timeseries" / "valparaiso.csv")
    assert [row["period"] for row in rows] == [
        "2024-12-01/2025-03-15",
        "2025-12-01/2026-03-15",
    ]
