import io
import sys

from openuhi import cli, pipeline


class _FakeResult:
    def __init__(self):
        self.stats = {"city": "Valparaíso", "n_hotspots": 1}

    def save(self, out):
        return out


def test_run_on_cp1252_console(monkeypatch):
    """La consola por defecto de Windows no puede codificar caracteres como '→'."""
    buf = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buf, encoding="cp1252"))
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: _FakeResult())

    assert cli.main(["run", "valparaiso", "-o", "salida"]) == 0
    sys.stdout.flush()
    assert b"salida" in buf.getvalue()
