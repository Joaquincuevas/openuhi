"""Los notebooks de examples/ se publican limpios y su código compila (sin red)."""

import json
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
if not EXAMPLES.exists():  # la imagen Docker de CI solo copia src/ y tests/
    pytest.skip("requiere el repositorio completo (examples/)", allow_module_level=True)
NOTEBOOKS = sorted(EXAMPLES.glob("*.ipynb"))


def test_hay_notebooks():
    assert NOTEBOOKS


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_limpio_y_compila(path):
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    for i, cell in enumerate(c for c in cells if c["cell_type"] == "code"):
        name = f"{path.name}, celda de código {i}"
        assert cell["outputs"] == [], f"{name}: tiene salidas guardadas"
        lines = "".join(cell["source"]).splitlines()
        source = "\n".join(line for line in lines if not line.lstrip().startswith(("%", "!")))
        compile(source, name, "exec")
