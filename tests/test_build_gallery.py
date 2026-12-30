"""Tests sin red para scripts/build_gallery.py."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path

import pytest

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
