import io
import sys
from importlib.metadata import version

import pytest

from openuhi import cli, pipeline


class _FakeResult:
    def __init__(self):
        self.stats = {"city": "Valparaíso", "n_hotspots": 1}

    def save(self, out):
        return out


def test_cities_shows_country_and_name(capsys):
    assert cli.main(["cities"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == cli.list_cities()
    assert ["valparaiso", "CL", "Valparaíso"] in [line.split(maxsplit=2) for line in lines]
    assert len({line.index(line.split()[1]) for line in lines}) == 1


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

