# Contribuir a OpenUHI

¡Gracias! 🌡️ Toda ayuda suma: una ciudad, una traducción, un test o una idea.

*English speakers are welcome: write your issues and PRs in English. The
[docs](https://joaquincuevas.github.io/openuhi/) explain how to
[add a city](https://joaquincuevas.github.io/openuhi/add-city/) and
[write a connector](https://joaquincuevas.github.io/openuhi/connectors/).*

1. Elige un issue: [good first issue](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue) · [help wanted](https://github.com/Joaquincuevas/openuhi/labels/help%20wanted) · [hoja de ruta](https://github.com/Joaquincuevas/openuhi/issues/33).
2. Comenta en el issue para que te lo asignemos.
3. Fork → rama → PR con `Closes #N`.

Dudas → [Discussions](https://github.com/Joaquincuevas/openuhi/discussions). Al participar aceptas el [código de conducta](CODE_OF_CONDUCT.md).

## Preparar el entorno

**Sin instalar nada:** *Code → Codespaces → Create codespace* en GitHub. El contenedor ya trae las
dependencias y los hooks. También funciona con *Dev Containers* en VS Code.

**En tu máquina** (Python 3.11+):

```bash
git clone https://github.com/<tu-usuario>/openuhi && cd openuhi
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]" pre-commit
pre-commit install
```

## Agregar una ciudad (solo un YAML)

Crea `src/openuhi/cities/<slug>.yaml`. No hay que tocar código.

```yaml
name: Lima
slug: lima                               # igual al nombre del archivo
country: PE                              # ISO 3166-1 alpha-2
bbox: [-77.15, -12.20, -76.90, -11.95]   # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32718                          # UTM local
period:                                  # verano local
  start: 2025-01-01
  end: 2025-03-31
max_cloud: 20                            # % de nubes máximo por escena
analysis:
  grid_size: 250                         # m
  reference:
    method: percentile                   # ciudad árida; si hay vegetación, usa green
    percentile: 10
```

| Campo | Cómo elegirlo |
|---|---|
| `bbox` | [boundingbox.klokantech.com](https://boundingbox.klokantech.com), formato CSV. Menos de 3° × 3°; mejor empezar chico |
| `crs` | `zona = floor((lon + 180) / 6) + 1`. Norte `EPSG:326<zona>`, sur `EPSG:327<zona>` |
| `period` | Verano local; en el trópico, la estación seca |
| `reference` | `green` (defecto, `ndvi_min: 0.5`) o `percentile` para ciudades desérticas |
| `stations` | Opcional. `dmc` solo cubre Chile; `csv` sirve para cualquier fuente |

Pruébalo y adjunta la imagen al PR:

```bash
openuhi run src/openuhi/cities/<slug>.yaml
# → output/<slug>/map.png
```

Si no puedes correrlo, dilo en el PR y lo probamos nosotros. Los mapas públicos se regeneran con el
workflow Gallery **después** del merge.

## Nuevo conector de estaciones

1. Crea `src/openuhi/connectors/<red>.py` subclasificando `StationConnector` y decorando con `@register("<red>")`.
2. `fetch()` debe devolver `self.to_standard(df)` con `station_id, lat, lon, time (UTC), air_temp_c`.
3. Agrega el entry point en `pyproject.toml` e importa el módulo en `connectors/__init__.py`.
4. Tests sin red: parsea un payload de ejemplo (ver `tests/test_connectors.py`).
5. Credenciales siempre por variable de entorno `OPENUHI_<RED>_*`, nunca en el YAML.

## Calidad

```bash
ruff check src tests && pytest -q
```

Los hooks de `pre-commit` corren `ruff` y chequeos básicos en cada commit. Los tests no usan red.

## Documentación

```bash
pip install -r requirements-docs.txt
mkdocs serve
```

## Reconocimiento

Reconocemos todo tipo de aporte (código, ciudades, datos, ideas, traducciones) con
[All Contributors](https://allcontributors.org/). Un mantenedor comenta
`@all-contributors please add @usuario for code` y el bot actualiza el README.
