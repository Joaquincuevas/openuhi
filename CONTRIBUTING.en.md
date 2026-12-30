[Español](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md) · [Português (Brasil)](CONTRIBUTING.pt-BR.md)

# Contributing to OpenUHI

Thank you! 🌡️ Every contribution helps: a city, a translation, a test, or an idea.

English speakers are welcome. The [docs](https://joaquincuevas.github.io/openuhi/) explain how to [add a city](https://joaquincuevas.github.io/openuhi/add-city/) and [write a connector](https://joaquincuevas.github.io/openuhi/connectors/).

New here? [Your first pull request](docs/first-contribution.md), from the browser.

1. Choose an issue: [first-timers-only](https://github.com/Joaquincuevas/openuhi/labels/first-timers-only) · [good first issue](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue) · [help wanted](https://github.com/Joaquincuevas/openuhi/labels/help%20wanted) · [roadmap](ROADMAP.md).
2. Comment on the issue ("I'd like to work on this" or `/take` is enough): a bot **assigns it to you right away** if it is available.
3. Fork → branch → PR with `Closes #N`.

## Rules for claiming an issue

- **Claim-first.** Comment and wait for the assignment before opening a PR. This keeps two people from doing the same work. For `good first issue` and `help wanted` (except `dificultad: alta`), the bot assigns it right away; for other issues, we respond within 48 hours. If we do not, mention @Joaquincuevas.
- **One issue at a time** until your first PR is merged.
- **`first-timers-only`** is only for people who have **never** contributed to OpenUHI. If you already have a PR merged here, choose a `good first issue` or `help wanted`: leave the easier issues for newcomers.
- If there is no activity for **7 days** after assignment, the issue becomes available again (we will notify you on day 5). Activity means a comment from you on the issue or an open PR that references it.
- PRs without an assigned issue may be closed; one-line typo fixes do not need an issue.

> **Español:** comenta en el issue (`/take` funciona) y un bot te asigna al instante si está libre (claim-first).
> Los issues `first-timers-only` son solo para quien nunca ha contribuido a OpenUHI.
> Un issue a la vez hasta que tu primer PR esté mergeado. Las asignaciones se liberan tras 7 días
> sin actividad.

Questions? Join [Discussions](https://github.com/Joaquincuevas/openuhi/discussions). By participating, you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up the environment

**Without installing anything:** choose *Code → Codespaces → Create codespace* on GitHub. The container already includes the dependencies and hooks. *Dev Containers* in VS Code also works.

**On your machine,** you need Python 3.11 or later and git. No accounts, tokens, or credentials are needed (including Earth Engine or any API). Fork the repository, clone your fork, and enter its directory:

```bash
git clone https://github.com/<tu-usuario>/openuhi
cd openuhi
```

Then run **three commands**. Only the second one changes depending on your system:

```bash
python -m venv .venv
```

| System | Activate the environment |
|---|---|
| Linux / macOS | `source .venv/bin/activate` |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd) | `.venv\Scripts\activate.bat` |

```bash
python -m pip install -e ".[dev]" pre-commit
```

If `python` is not available on your system, use `python3` (Linux/macOS) or `py` (Windows) in the first command. With the environment activated, `python` will work.

Check that everything is set up correctly (offline; takes a few seconds):

```bash
python -m pytest -q
```

Optional: `pre-commit install` runs the checks automatically with each commit.

## Run with Docker

With Docker installed, run these commands from the repository root:

```bash
docker build -t openuhi .
docker run --rm --network none openuhi cities
docker run --rm -v "$PWD/output:/output" openuhi run valparaiso --no-osm -o /output
```

The last command needs internet access to download satellite images and leaves `output/valparaiso/map.html` and the other files on your machine. It does not require accounts or credentials. The image uses a slim Python base with GDAL; its entrypoint is `openuhi`.

By default, Docker runs the image as root so it can write to a newly created volume. On Linux, to avoid root-owned output files, create the directory and run with your UID/GID: add `--user "$(id -u):$(id -g)"` before `-v`.

The runtime image does not include development dependencies. The optional `test` target extends that same image and lets you run the suite offline:

```bash
docker build --target test -t openuhi:test .
docker run --rm --network none --entrypoint pytest openuhi:test -q
```

The `.devcontainer` is still available and unchanged.

## Offline tests

The full suite runs **offline**: it uses rasters and synthetic responses (`tests/conftest.py`), does not download images, and does not read credentials.

```bash
python -m pytest -q                          # toda la suite
python -m pytest -q tests/test_config.py     # un solo archivo
python -m pytest -q -k dmc                   # los tests cuyo nombre contiene "dmc"
ruff check src tests                         # estilo, lo mismo que corre CI
```

Only `openuhi run <city>` needs internet (it downloads images from Microsoft Planetary Computer, without an account). `openuhi cities` and `openuhi connectors` work offline.

Want to understand the code before changing it? Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): a one-page map of the modules and data flow.

## Add a city (one YAML file)

Create `src/openuhi/cities/<slug>.yaml`. No code changes are needed.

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

| Field | How to choose it |
|---|---|
| `bbox` | [boundingbox.klokantech.com](https://boundingbox.klokantech.com), CSV format. Keep it under 3° × 3°; smaller is better to start. |
| `crs` | `zone = floor((lon + 180) / 6) + 1`. North: `EPSG:326<zone>`; south: `EPSG:327<zone>`. |
| `period` | Local summer; in the tropics, the dry season. |
| `reference` | `green` (default, `ndvi_min: 0.5`) or `percentile` for desert cities. |
| `stations` | Optional. `dmc` covers Chile only; `csv` works with any source. |

Check offline that the file loads (replace `lima` with your slug):

```bash
python -c "from openuhi import load_city; print(load_city('lima').name)"
```

If you have internet, generate the map (no accounts or keys required) and attach `output/lima/map.png` to the PR:

```bash
openuhi run lima --no-osm
```

If you cannot run it, say so in the PR and we will test it. Public maps are regenerated by the Gallery workflow **after** the merge.

## Add a new station connector

1. Create `src/openuhi/connectors/<red>.py`, subclass `StationConnector`, and decorate it with `@register("<red>")`.
2. `fetch()` must return `self.to_standard(df)` with `station_id, lat, lon, time (UTC), air_temp_c`.
3. Add the entry point in `pyproject.toml` and import the module in `connectors/__init__.py`.
4. Offline tests: parse a sample payload (see `tests/test_connectors.py`).
5. Always provide credentials through the `OPENUHI_<RED>_*` environment variable, never in YAML.

## Quality

Before opening the PR, run the same checks as CI:

```bash
ruff check src tests
python -m pytest -q
```

`pre-commit` hooks run `ruff` and basic checks with each commit. Tests do not use the network.

## Documentation

```bash
python -m pip install -r requirements-docs.txt
mkdocs serve
```

## Recognition

We recognize all kinds of contributions (code, cities, data, ideas, translations) with [All Contributors](https://allcontributors.org/). A maintainer comments `@all-contributors please add @usuario for code`, and the bot updates the README.
