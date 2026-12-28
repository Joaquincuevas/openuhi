[Español](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md) · [Português (Brasil)](CONTRIBUTING.pt-BR.md)

# Contribuir a OpenUHI

¡Gracias! 🌡️ Toda ayuda suma: una ciudad, una traducción, un test o una idea.

*English speakers are welcome: write your issues and PRs in English. The
[docs](https://joaquincuevas.github.io/openuhi/) explain how to
[add a city](https://joaquincuevas.github.io/openuhi/add-city/) and
[write a connector](https://joaquincuevas.github.io/openuhi/connectors/).*

*New here? [Your first pull request](docs/first-contribution.md), from the browser.*

1. Elige un issue: [first-timers-only](https://github.com/Joaquincuevas/openuhi/labels/first-timers-only) · [good first issue](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue) · [help wanted](https://github.com/Joaquincuevas/openuhi/labels/help%20wanted) · [hoja de ruta](ROADMAP.md).
2. Comenta en el issue (*"I'd like to work on this"* o `/take` basta): un bot te lo **asigna al instante** si está libre.
3. Fork → rama → PR con `Closes #N`.

## Reglas para tomar un issue

- **Claim-first.** Comenta y espera la asignación antes de abrir un PR. Así dos personas no hacen el
  mismo trabajo. En `good first issue` y `help wanted` (salvo `dificultad: alta`) el bot asigna al
  instante; en el resto respondemos en menos de 48 h; si no, menciona a @Joaquincuevas.
- **Un issue a la vez** hasta que tu primer PR esté mergeado.
- **`first-timers-only`** es solo para quien **nunca** ha contribuido a OpenUHI. Si ya tienes un PR
  mergeado aquí, elige un `good first issue` o `help wanted`: deja los fáciles para quien llega.
- Si no hay avance en **7 días** desde la asignación, el issue vuelve a estar libre (te avisamos el día 5).
  Cuenta como avance un comentario tuyo en el issue o un PR abierto que lo mencione.
- PRs sin issue asignado pueden cerrarse; los arreglos de typos de una línea no necesitan issue.

> **English:** comment on the issue (`/take` works) and a bot assigns it to you right away if it's free (claim-first).
> `first-timers-only` issues are reserved for people who have never contributed to OpenUHI.
> One issue at a time until your first PR is merged. Assignments are released after 7 days
> without activity.

Dudas → [Discussions](https://github.com/Joaquincuevas/openuhi/discussions). Al participar aceptas el [código de conducta](CODE_OF_CONDUCT.md).

## Preparar el entorno

**Sin instalar nada:** *Code → Codespaces → Create codespace* en GitHub. El contenedor ya trae las
dependencias y los hooks. También funciona con *Dev Containers* en VS Code.

**En tu máquina** necesitas Python 3.11 o superior y git. No hacen falta cuentas, tokens ni
credenciales (ni Earth Engine ni ninguna API). Haz fork, clona tu fork y entra a la carpeta:

```bash
git clone https://github.com/<tu-usuario>/openuhi
cd openuhi
```

Luego son **tres comandos**. Solo el segundo cambia según tu sistema:

```bash
python -m venv .venv
```

| Sistema | Activar el entorno |
|---|---|
| Linux / macOS | `source .venv/bin/activate` |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd) | `.venv\Scripts\activate.bat` |

```bash
python -m pip install -e ".[dev]" pre-commit
```

Si `python` no existe en tu sistema, usa `python3` (Linux/macOS) o `py` (Windows) en el primer
comando; con el entorno activado, `python` ya funciona.

Comprueba que todo quedó bien (sin red, tarda unos segundos):

```bash
python -m pytest -q
```

Opcional: `pre-commit install` hace que los chequeos corran solos en cada commit.

## Correr con Docker · Run with Docker

Con Docker instalado, desde la raíz del repositorio:

```bash
docker build -t openuhi .
docker run --rm --network none openuhi cities
docker run --rm -v "$PWD/output:/output" openuhi run valparaiso --no-osm -o /output
```

El último comando necesita internet para descargar las imágenes de satélite y deja
`output/valparaiso/map.html` y los otros archivos en tu máquina. No requiere cuentas ni
credenciales. La imagen usa una base Python slim con GDAL; su entrypoint es `openuhi`.
Por defecto Docker ejecuta la imagen como root para permitir escribir en un volumen recién
creado. En Linux, para evitar archivos de salida de root, crea el directorio y
ejecuta con tu UID/GID: añade `--user "$(id -u):$(id -g)"` antes de `-v`.

La imagen de ejecución no incluye las dependencias de desarrollo. El objetivo opcional
`test` extiende esa misma imagen y permite ejecutar la suite sin red:

```bash
docker build --target test -t openuhi:test .
docker run --rm --network none --entrypoint pytest openuhi:test -q
```

El `.devcontainer` sigue disponible y no cambia.

## Tests sin red

Toda la suite corre **offline**: usa rásters y respuestas sintéticas (`tests/conftest.py`), no descarga
imágenes y no lee credenciales.

```bash
python -m pytest -q                          # toda la suite
python -m pytest -q tests/test_config.py     # un solo archivo
python -m pytest -q -k dmc                   # los tests cuyo nombre contiene "dmc"
ruff check src tests                         # estilo, lo mismo que corre CI
```

Solo `openuhi run <ciudad>` necesita internet (descarga imágenes de Microsoft Planetary Computer, sin
cuenta). `openuhi cities` y `openuhi connectors` funcionan sin red.

¿Quieres entender el código antes de tocarlo? Lee [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): mapa
de módulos y flujo de datos en una página.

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

Comprueba sin red que el archivo carga (cambia `lima` por tu slug):

```bash
python -c "from openuhi import load_city; print(load_city('lima').name)"
```

Si tienes internet, genera el mapa (no pide cuentas ni claves) y adjunta `output/lima/map.png` al PR:

```bash
openuhi run lima --no-osm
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

Antes de abrir el PR, corre lo mismo que CI:

```bash
ruff check src tests
python -m pytest -q
```

Los hooks de `pre-commit` corren `ruff` y chequeos básicos en cada commit. Los tests no usan red.

## Documentación

```bash
python -m pip install -r requirements-docs.txt
mkdocs serve
```

## Reconocimiento

Reconocemos todo tipo de aporte (código, ciudades, datos, ideas, traducciones) con
[All Contributors](https://allcontributors.org/). Un mantenedor comenta
`@all-contributors please add @usuario for code` y el bot actualiza el README.
