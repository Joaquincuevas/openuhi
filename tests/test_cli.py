import io
import json
import subprocess
import sys
from importlib.metadata import version

import pytest

from openuhi import cli, pipeline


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
        "Ciudad: Santiago",
        "País: CL",
        "BBox: (-70.82, -33.62, -70.5, -33.33)",
        "CRS: EPSG:32719",
        "Período de análisis: 2024-12-01 a 2025-03-15",
        "Cobertura máxima de nubes: 15%",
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
        "Ciudad: Ciudad de prueba",
        "País: AR",
        "BBox: (-58.5, -34.7, -58.3, -34.5)",
        "CRS: EPSG:32721",
        "Período de análisis: 2025-01-01 a 2025-02-01",
        "Cobertura máxima de nubes: 12.5%",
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


def test_run_on_cp1252_console(monkeypatch):
    """La consola por defecto de Windows no puede codificar caracteres como '→'."""
    buf = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buf, encoding="cp1252"))
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: _FakeResult())

    assert cli.main(["run", "valparaiso", "-o", "salida"]) == 0
    sys.stdout.flush()
    assert b"salida" in buf.getvalue()


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])

    assert exc.value.code == 0

    captured = capsys.readouterr()
    assert captured.out.strip() == f"openuhi {version('openuhi')}"

