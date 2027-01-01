import datetime as dt
import io
import json
import subprocess
import sys
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pytest
from shapely.geometry import box

from openuhi import cli, pipeline
from openuhi.config import load_city


class _FakeResult:
    def __init__(self):
        self.stats = {"city": "Valparaíso", "n_hotspots": 1}

    def save(self, out, html=True, png=True):
        self.saved = {"html": html, "png": png}
        return out


def test_module_lists_cities(capsys):
    result = subprocess.run(
        [sys.executable, "-m", "openuhi", "cities"], capture_output=True, text=True, check=True
    )
    assert "santiago" in result.stdout
    assert cli.main(["cities"]) == 0
    assert result.stdout == capsys.readouterr().out


def test_cities_shows_country_and_name(capsys):
    assert cli.main(["cities"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == cli.list_cities()
    assert ["valparaiso", "CL", "Valparaíso"] in [line.split(maxsplit=2) for line in lines]
    assert len({line.index(line.split()[1]) for line in lines}) == 1


def test_cities_lists_bundled(capsys):
    assert cli.main(["cities"]) == 0
    out = capsys.readouterr().out
    for slug in ("santiago", "valparaiso", "concepcion"):
        assert slug in out


def test_connectors_lists_builtin(capsys):
    assert cli.main(["connectors"]) == 0
    out = capsys.readouterr().out
    for name in ("csv", "dmc"):
        assert name in out


def test_info_santiago(capsys):
    assert cli.main(["info", "santiago"]) == 0

    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        "City: Santiago",
        "Country: CL",
        "Bounding box: (-70.82, -33.62, -70.5, -33.33)",
        "CRS: EPSG:32719",
        "Period: 2024-12-01 to 2025-03-15",
        "Max cloud cover: 15%",
    ]
    assert captured.err == ""


def test_info_json(capsys):
    assert cli.main(["info", "santiago", "--json"]) == 0

    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "slug": "santiago",
        "name": "Santiago",
        "country": "CL",
        "bbox": [-70.82, -33.62, -70.5, -33.33],
        "crs": "EPSG:32719",
        "period": {"start": "2024-12-01", "end": "2025-03-15"},
        "max_cloud": 15,
    }
    assert captured.err == ""


def test_info_json_keeps_accents(tmp_path, capsys):
    path = tmp_path / "city.yaml"
    path.write_text(
        "name: São Tomé\n"
        "slug: sao-tome\n"
        "country: ST\n"
        "bbox: [6.6, 0.2, 6.8, 0.4]\n"
        "crs: EPSG:32632\n"
        "period: {start: 2025-01-01, end: 2025-02-01}\n",
        encoding="utf-8",
    )

    assert cli.main(["info", str(path), "--json"]) == 0

    out = capsys.readouterr().out
    assert "São Tomé" in out
    assert json.loads(out)["name"] == "São Tomé"


def test_info_yaml_path(tmp_path, capsys):
    path = tmp_path / "custom city.yaml"
    path.write_text(
        "name: Ciudad de prueba\n"
        "slug: custom\n"
        "country: AR\n"
        "bbox: [-58.5, -34.7, -58.3, -34.5]\n"
        "crs: EPSG:32721\n"
        "period: {start: 2025-01-01, end: 2025-02-01}\n"
        "max_cloud: 12.5\n",
        encoding="utf-8",
    )

    assert cli.main(["info", str(path)]) == 0

    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        "City: Ciudad de prueba",
        "Country: AR",
        "Bounding box: (-58.5, -34.7, -58.3, -34.5)",
        "CRS: EPSG:32721",
        "Period: 2025-01-01 to 2025-02-01",
        "Max cloud cover: 12.5%",
    ]
    assert captured.err == ""


@pytest.mark.parametrize("command", ["info", "run"])
def test_invalid_city_fields_reported_without_traceback(command, tmp_path, capsys):
    path = tmp_path / "city.yaml"
    path.write_text("name: X\nslug: x\ncountry: AR\nbbox: [1, 1, 2, 2]\nmax_clouds: 20\n",
                    encoding="utf-8")

    assert cli.main([command, str(path)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.splitlines()) == 1
    for key in ("max_clouds", "crs", "period"):
        assert key in captured.err


def test_info_unknown_city(capsys):
    assert cli.main(["info", "atlantis"]) != 0

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Ciudad 'atlantis' no encontrada." in captured.err
    assert "Disponibles:" in captured.err
    assert "santiago" in captured.err


@pytest.mark.parametrize("cities", [["atlantis"], ["santiago", "atlantis"]])
def test_run_unknown_city(monkeypatch, capsys, cities):
    """Un nombre mal escrito se detecta antes de procesar cualquier ciudad."""
    processed = []

    def fake_run(city, **kwargs):
        processed.append(city.slug)
        return _FakeResult()

    monkeypatch.setattr(pipeline, "run", fake_run)

    assert cli.main(["run", *cities]) == 1

    captured = capsys.readouterr()
    assert processed == []
    assert captured.out == ""
    assert "Ciudad 'atlantis' no encontrada." in captured.err
    assert "santiago" in captured.err


@pytest.mark.parametrize(
    ("flags", "saved"),
    [
        ([], {"html": True, "png": True}),
        (["--no-html"], {"html": False, "png": True}),
        (["--no-png"], {"html": True, "png": False}),
        (["--no-html", "--no-png"], {"html": False, "png": False}),
    ],
)
def test_run_map_flags_reach_save(monkeypatch, flags, saved):
    result = _FakeResult()
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: result)

    assert cli.main(["run", "santiago", *flags]) == 0
    assert result.saved == saved


@pytest.mark.parametrize(
    ("run_errors", "save_errors", "expected_status"),
    [
        ((), (), 0),
        (("santiago",), (), 1),
        ((), ("santiago",), 1),
        (("santiago", "valparaiso"), (), 1),
        (("santiago",), ("valparaiso",), 1),
    ],
)
def test_run_batch_continues_after_city_failure(
    monkeypatch, tmp_path, capsys, run_errors, save_errors, expected_status
):
    slugs = ("santiago", "valparaiso")
    calls = []

    class BatchResult(_FakeResult):
        def __init__(self, slug):
            super().__init__()
            self.slug = slug
            self.stats = {"city": slug, "n_hotspots": 1}

        def save(self, out, html=True, png=True):
            calls.append(("save", self.slug, out, html, png))
            if self.slug in save_errors:
                raise OSError("cannot save")
            super().save(out, html=html, png=png)
            return Path(out) / self.slug

    def fake_run(city, **kwargs):
        calls.append(("run", city.slug))
        if city.slug in run_errors:
            raise RuntimeError("no scenes")
        return BatchResult(city.slug)

    monkeypatch.setattr(pipeline, "run", fake_run)

    out = str(tmp_path)
    assert cli.main(["run", *slugs, "-o", out, "--no-html", "--no-png"]) == expected_status

    captured = capsys.readouterr()
    expected_calls = []
    expected_stats = []
    expected_stderr = []
    for slug in slugs:
        expected_calls.append(("run", slug))
        if slug in run_errors:
            expected_stderr.append(f"{slug}: no scenes")
            continue
        expected_calls.append(("save", slug, out, False, False))
        if slug in save_errors:
            expected_stderr.append(f"{slug}: cannot save")
            continue
        expected_stats.append({"city": slug, "n_hotspots": 1})
        expected_stderr.append(f"Results in {tmp_path / slug}")

    assert calls == expected_calls
    assert captured.err.splitlines() == expected_stderr
    assert captured.out == "".join(
        json.dumps(stats, indent=2, ensure_ascii=False) + "\n" for stats in expected_stats
    )


@pytest.mark.parametrize(("grid_size", "effective"), [(100, 90), (250, 240), (None, None)])
def test_run_grid_size_override(monkeypatch, tmp_path, capsys, grid_size, effective):
    """La opción modifica solo la malla y comunica el tamaño efectivo en metros."""
    original = load_city("valparaiso")
    assert original.analysis.grid_size == 200
    assert original.analysis.resolution == 30
    processed = []

    def fake_run(city, **kwargs):
        processed.append(city)
        return _FakeResult()

    monkeypatch.setattr(cli, "load_city", lambda slug: original)
    monkeypatch.setattr(pipeline, "run", fake_run)
    args = ["run", "valparaiso", "-o", str(tmp_path)]
    if grid_size is not None:
        args += ["--grid-size", str(grid_size)]

    assert cli.main(args) == 0

    expected = original if grid_size is None else replace(
        original, analysis=replace(original.analysis, grid_size=grid_size)
    )
    assert processed == [expected]
    assert original.analysis.grid_size == 200
    captured = capsys.readouterr()
    assert json.loads(captured.out) == _FakeResult().stats
    assert f"Results in {tmp_path}" in captured.err
    if effective is None:
        assert captured.err == f"Results in {tmp_path}\n"
    else:
        assert f"agregación efectiva: {effective} m" in captured.err


@pytest.mark.parametrize("grid_size", [0, -1])
def test_run_grid_size_rejects_nonpositive(monkeypatch, capsys, grid_size):
    """Un tamaño no positivo se rechaza sin iniciar el procesamiento."""
    def fake_run(*args, **kwargs):
        pytest.fail("No se debe iniciar el pipeline con una malla no válida")

    monkeypatch.setattr(pipeline, "run", fake_run)

    with pytest.raises(SystemExit) as exc:
        cli.main(["run", "valparaiso", "--grid-size", str(grid_size)])

    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--grid-size" in captured.err


def test_run_on_cp1252_console(monkeypatch):
    """La consola por defecto de Windows no puede codificar caracteres como '→'."""
    buf = io.BytesIO()
    err_buf = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buf, encoding="cp1252"))
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(err_buf, encoding="cp1252"))
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: _FakeResult())

    assert cli.main(["run", "valparaiso", "-o", "salida"]) == 0
    sys.stdout.flush()
    sys.stderr.flush()
    assert b"salida" in err_buf.getvalue()


def test_run_stdout_is_only_json(monkeypatch, capsys):
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: _FakeResult())

    assert cli.main(["run", "santiago"]) == 0

    captured = capsys.readouterr()
    assert json.loads(captured.out)["n_hotspots"] == 1
    assert "Results in" in captured.err


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])

    assert exc.value.code == 0

    captured = capsys.readouterr()
    assert captured.out.strip() == f"openuhi {version('openuhi')}"


def _place_gdf(
    name="Lima",
    display_name="Lima, Province of Lima, Lima Metropolitan Area, Lima, 15001, Peru",
    bbox=(-77.1906, -12.206, -76.8706, -11.886),
):
    west, south, east, north = bbox
    return gpd.GeoDataFrame(
        {
            "name": [name],
            "bbox_west": [west],
            "bbox_south": [south],
            "bbox_east": [east],
            "bbox_north": [north],
            "display_name": [display_name],
        },
        geometry=[box(west, south, east, north)],
        crs="EPSG:4326",
    )


def test_new_city_writes_loadable_yaml(monkeypatch, tmp_path, capsys):
    calls = []

    def fake_geocode(name, **kwargs):
        calls.append((name, kwargs))
        return _place_gdf()

    monkeypatch.setattr(ox, "geocode_to_gdf", fake_geocode)
    out = tmp_path / "lima.yaml"

    assert cli.main(["new-city", "Lima, Peru", "-o", str(out)]) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    assert calls == [("Lima, Peru", {"which_result": 1})]
    assert captured.out.splitlines() == [
        f"Escrito {out}",
        "  slug: lima",
        "  país: PE",
        "  bbox: [-77.1906, -12.206, -76.8706, -11.886]",
        "  CRS: EPSG:32718",
        "  período sugerido: " + str(cli.suggested_period(-12.046).start) + " a "
        + str(cli.suggested_period(-12.046).end),
        "  aviso: latitud tropical; ajusta el período a la estación seca local.",
    ]
    city = load_city(out)
    assert (city.name, city.slug, city.country) == ("Lima", "lima", "PE")
    assert city.bbox == (-77.1906, -12.206, -76.8706, -11.886)
    assert city.crs == "EPSG:32718"
    assert city.period.start.month == 12 and city.period.end.month == 3
    assert city.period.end < dt.date.today()


def test_new_city_northern_hemisphere_and_accented_name(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        ox,
        "geocode_to_gdf",
        lambda name, **kwargs: _place_gdf(
            name="Mexico City",
            display_name="Mexico City, Cuauhtémoc, Mexico City, Mexico",
            bbox=(-99.315, 19.2419, -98.975, 19.5796),
        ),
    )
    out = tmp_path / "mexico-city.yaml"

    assert cli.main(["new-city", "Mexico City", "-o", str(out)]) == 0

    city = load_city(out)
    assert (city.name, city.slug, city.country) == ("Mexico City", "mexico-city", "MX")
    assert city.crs == "EPSG:32614"
    assert city.period.start.month == 6 and city.period.end.month == 8
    assert city.period.end < dt.date.today()
    assert "aviso: latitud tropical" in capsys.readouterr().out


def test_new_city_slug_strips_accents(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        ox,
        "geocode_to_gdf",
        lambda name, **kwargs: _place_gdf(
            name="São Paulo",
            display_name="São Paulo, Brazil",
            bbox=(-46.8, -23.7, -46.4, -23.4),
        ),
    )
    out = tmp_path / "sao-paulo.yaml"

    assert cli.main(["new-city", "São Paulo, Brazil", "-o", str(out)]) == 0

    assert load_city(out).slug == "sao-paulo"
    assert load_city(out).name == "São Paulo"
    assert "São Paulo" in out.read_text(encoding="utf-8")
    assert "aviso" not in capsys.readouterr().out


def test_new_city_default_path_is_repo_city_dir(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "openuhi" / "cities").mkdir(parents=True)
    monkeypatch.setattr(ox, "geocode_to_gdf", lambda name, **kwargs: _place_gdf())

    assert cli.main(["new-city", "Lima, Peru"]) == 0

    target = tmp_path / "src" / "openuhi" / "cities" / "lima.yaml"
    assert target.is_file()
    assert load_city(target).slug == "lima"
    expected = f"Escrito {Path('src/openuhi/cities/lima.yaml')}"
    assert capsys.readouterr().out.splitlines()[0] == expected


def test_new_city_outside_repo_writes_to_current_folder(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ox, "geocode_to_gdf", lambda name, **kwargs: _place_gdf())

    assert cli.main(["new-city", "Lima, Peru"]) == 0

    target = tmp_path / "lima.yaml"
    assert target.is_file()
    assert not (tmp_path / "src").exists()
    assert load_city(target).slug == "lima"
    assert capsys.readouterr().out.splitlines()[-1] == "  Siguiente paso: openuhi run lima.yaml"


def test_new_city_refuses_to_overwrite_without_force(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ox, "geocode_to_gdf", lambda name, **kwargs: _place_gdf())
    out = tmp_path / "lima.yaml"
    out.write_text("name: Mía\n", encoding="utf-8")

    assert cli.main(["new-city", "Lima, Peru", "-o", str(out)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "ya existe" in captured.err and "--force" in captured.err
    assert out.read_text(encoding="utf-8") == "name: Mía\n"

    assert cli.main(["new-city", "Lima, Peru", "-o", str(out), "--force"]) == 0
    assert load_city(out).slug == "lima"


@pytest.mark.parametrize("error", [RuntimeError("Nominatim unavailable"), ValueError("bad query")])
def test_new_city_geocoding_errors_are_reported(monkeypatch, tmp_path, capsys, error):
    def fail(name, **kwargs):
        raise error

    monkeypatch.setattr(ox, "geocode_to_gdf", fail)
    out = tmp_path / "lima.yaml"

    assert cli.main(["new-city", "Atlantis", "-o", str(out)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.splitlines()) == 1
    assert "No se pudo geocodificar 'Atlantis'" in captured.err
    assert str(error) in captured.err
    assert not out.exists()


def test_new_city_empty_geocoding_result(monkeypatch, tmp_path, capsys):
    empty = gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    monkeypatch.setattr(ox, "geocode_to_gdf", lambda name, **kwargs: empty)
    out = tmp_path / "nowhere.yaml"

    assert cli.main(["new-city", "Nowhere", "-o", str(out)]) == 1

    assert "No se encontró 'Nowhere'" in capsys.readouterr().err
    assert not out.exists()


def test_new_city_unknown_country(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        ox,
        "geocode_to_gdf",
        lambda name, **kwargs: _place_gdf(name="X", display_name="X, Atlantida"),
    )
    out = tmp_path / "x.yaml"

    assert cli.main(["new-city", "X", "-o", str(out)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "No se pudo determinar el país" in captured.err
    assert not out.exists()


def test_new_city_on_cp1252_console(monkeypatch, tmp_path):
    buf = io.BytesIO()
    monkeypatch.setattr(ox, "geocode_to_gdf", lambda name, **kwargs: _place_gdf())
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buf, encoding="cp1252"))

    assert cli.main(["new-city", "Lima, Peru", "-o", "lima.yaml"]) == 0
    sys.stdout.flush()
    assert b"Escrito" in buf.getvalue()
    assert (tmp_path / "lima.yaml").is_file()
