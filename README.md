<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/brand/banner-dark.svg"/>
  <img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/brand/banner-light.svg" width="70%" alt="OpenUHI"/>
</picture>

**Find your city's urban heat micro-islands.**

Open satellite data + OpenStreetMap → maps of which blocks run hotter, and what is around them.

**English** · [Español](https://github.com/Joaquincuevas/openuhi/blob/main/README.es.md) · [Português](https://github.com/Joaquincuevas/openuhi/blob/main/README.pt-BR.md)

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openuhi?label=PyPI&color=3775a9)](https://pypi.org/project/openuhi/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3775a9)](https://pypi.org/project/openuhi/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Joaquincuevas/openuhi/blob/main/LICENSE)
[![good first issues](https://img.shields.io/github/issues/Joaquincuevas/openuhi/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee)

<a href="https://joaquincuevas.github.io/openuhi/gallery/"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/hero.gif" width="620" alt="Surface urban heat island maps of Santiago, Mexico City, Rio de Janeiro, Montevideo and Rosario"/></a>

**[Explore the interactive maps](https://joaquincuevas.github.io/openuhi/gallery/)**

[Maps](#cities) · [Quickstart](#quickstart) · [Contributing](#contributing) · [How it works](#how-it-works) · [Roadmap](#roadmap) · [Documentation](https://joaquincuevas.github.io/openuhi/)

</div>

## What is OpenUHI?

OpenUHI is a Python library and CLI that turns a city described in one YAML file into a map of its
surface urban heat island. It combines Landsat 8/9 land surface temperature, Sentinel-2 vegetation,
ESA WorldCover land cover and OpenStreetMap, and flags the ~250 m cells that form statistically
significant hot clusters. All data is open: no accounts or API keys.

For each city you get:

| File | What is inside |
|---|---|
| `map.html` | Interactive map of heat intensity and hotspots |
| `map.png` | Static map for reports |
| `cells.geojson` | Grid cells with heat intensity, hotspot flag, NDVI, green and built fractions |
| `uhi.tif` | Heat intensity raster |
| `summary.json` | Mean, p95 and max intensity, hotspot count and area |
| `uhi_night.tif` | Optional night-time heat intensity raster (MODIS 1 km, when `analysis.night.enabled: true`) |

## Why it matters

Heat killed about 489,000 people a year worldwide between 2000 and 2019, and its effects are worse in
cities because of the urban heat island effect ([WHO](https://www.who.int/health-topics/heatwaves)).
Daytime temperatures in urban areas run about 1–7 °F (roughly 0.5–4 °C) above those of surrounding
areas ([US EPA](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). OpenUHI shows
*which blocks* run hottest, so trees, shade and cool roofs can go where they help most.

## Cities

Black outlines mark the hotspots: groups of cells that are significantly hotter than the rest of the city.
Click a map to open the interactive version.

<table>
  <tr>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/bogota.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/bogota.png" width="260" alt="Surface heat island map of Bogotá"/></a><br/><b>Bogotá</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/porto-alegre.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/porto-alegre.png" width="260" alt="Surface heat island map of Porto Alegre"/></a><br/><b>Porto Alegre</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/buenos_aires.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/buenos_aires.png" width="260" alt="Surface heat island map of Buenos Aires"/></a><br/><b>Buenos Aires</b></td>
  </tr>
  <tr>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/belo_horizonte.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/belo_horizonte.png" width="260" alt="Surface heat island map of Belo Horizonte"/></a><br/><b>Belo Horizonte</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/recife.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/recife.png" width="260" alt="Surface heat island map of Recife"/></a><br/><b>Recife</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/valparaiso.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/valparaiso.png" width="260" alt="Surface heat island map of Valparaíso"/></a><br/><b>Valparaíso</b></td>
  </tr>
</table>

<details>
<summary><b>Results for all 15 cities</b></summary>

| City | Country | Mean urban SUHI | Hotspot area | Map | Config |
|---|---|---:|---:|---|---|
| Belo Horizonte | 🇧🇷 Brazil | 4.75 °C | 45.39 km² | [open](https://joaquincuevas.github.io/openuhi/maps/belo_horizonte.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/belo_horizonte.yaml) |
| Bogotá | 🇨🇴 Colombia | 6.71 °C | 58.35 km² | [open](https://joaquincuevas.github.io/openuhi/maps/bogota.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/bogota.yaml) |
| Buenos Aires | 🇦🇷 Argentina | 1.11 °C | 46.54 km² | [open](https://joaquincuevas.github.io/openuhi/maps/buenos_aires.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/buenos_aires.yaml) |
| Ciudad de México | 🇲🇽 Mexico | 6.39 °C | 132.25 km² | [open](https://joaquincuevas.github.io/openuhi/maps/cdmx.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/cdmx.yaml) |
| Concepción | 🇨🇱 Chile | 7.92 °C | 9.73 km² | [open](https://joaquincuevas.github.io/openuhi/maps/concepcion.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/concepcion.yaml) |
| Córdoba | 🇦🇷 Argentina | 1.28 °C | 27.30 km² | [open](https://joaquincuevas.github.io/openuhi/maps/cordoba.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/cordoba.yaml) |
| Montevideo | 🇺🇾 Uruguay | 2.60 °C | 35.19 km² | [open](https://joaquincuevas.github.io/openuhi/maps/montevideo.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/montevideo.yaml) |
| Porto Alegre | 🇧🇷 Brazil | 6.96 °C | 29.43 km² | [open](https://joaquincuevas.github.io/openuhi/maps/porto-alegre.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/porto-alegre.yaml) |
| Quito | 🇪🇨 Ecuador | 6.93 °C | 55.07 km² | [open](https://joaquincuevas.github.io/openuhi/maps/quito.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/quito.yaml) |
| Recife | 🇧🇷 Brazil | 7.74 °C | 18.55 km² | [open](https://joaquincuevas.github.io/openuhi/maps/recife.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/recife.yaml) |
| Rio de Janeiro | 🇧🇷 Brazil | 8.12 °C | 51.84 km² | [open](https://joaquincuevas.github.io/openuhi/maps/rio_de_janeiro.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/rio_de_janeiro.yaml) |
| Rosario | 🇦🇷 Argentina | 1.23 °C | 18.09 km² | [open](https://joaquincuevas.github.io/openuhi/maps/rosario.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/rosario.yaml) |
| Santiago | 🇨🇱 Chile | 3.90 °C | 87.21 km² | [open](https://joaquincuevas.github.io/openuhi/maps/santiago.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/santiago.yaml) |
| São Paulo | 🇧🇷 Brazil | 6.14 °C | 131.10 km² | [open](https://joaquincuevas.github.io/openuhi/maps/sao_paulo.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/sao_paulo.yaml) |
| Valparaíso | 🇨🇱 Chile | 3.04 °C | 10.32 km² | [open](https://joaquincuevas.github.io/openuhi/maps/valparaiso.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/valparaiso.yaml) |
| **Your city** | 🌎 | | | [add it](#add-your-city-in-5-minutes) | |

</details>

<sub>Latest completed season of each city (dates in `docs/results.json`), Landsat 8/9. About half of Concepción is
[estimated](https://joaquincuevas.github.io/openuhi/methodology/#1-land-surface-temperature-lst): the satellite product has a gap there. Reference temperature and grid settings differ per city, so
cross-city comparisons are indicative only. Source:
[`docs/results.json`](https://github.com/Joaquincuevas/openuhi/blob/main/docs/results.json).</sub>

## Quickstart

```bash
pip install openuhi
openuhi cities                      # included cities: slug, country, name
openuhi run valparaiso -o output    # → output/valparaiso/map.html
```

Needs Python 3.11+. Imagery comes from
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/); add `--no-osm` for a faster
first run without OpenStreetMap.

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                    # mean, p95 and max SUHI, hotspot count and area
res.cells.query("hotspot").head()   # hot cells with NDVI, green and built fractions
res.save("output")                  # map.html, map.png, cells.geojson, uhi.tif, summary.json
```

In the browser, map your own city:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)

Or follow the Valparaíso example:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/quickstart.ipynb)

Colab needs a free Google account.

### Examples

- [Compare cities](https://github.com/Joaquincuevas/openuhi/blob/main/examples/compare_cities.ipynb) using the published OpenUHI results offline.

## Contributing

Your city is not on the map? **Adding it takes one YAML file.** The tests run offline, with no
accounts or API keys.

| You want to | Start here |
|---|---|
| **Put your city on the map**, with nothing to install | [Add it from the browser](https://joaquincuevas.github.io/openuhi/first-contribution/): one YAML file, and the pull request draws your map |
| **Make a first code or docs change** | [Free `good first issue` tasks](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee): comment `/take` and a bot assigns it to you |
| **Connect local weather stations** | [Station connector issues](https://github.com/Joaquincuevas/openuhi/labels/conector) |
| **Ask a question or share an idea** | [Discussions](https://github.com/Joaquincuevas/openuhi/discussions) |

### Take an issue in three steps

1. **Pick an issue.** Comment *"I'd like to work on this"* (or `/take`) on a free
   [`good first issue`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee) and a bot
   assigns it to you (claim-first). First open source PR? Start with
   [`first-timers-only`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3Afirst-timers-only%20no%3Aassignee).
2. **Set up.** Fork and clone, then run the three commands in
   [CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.en.md#set-up-the-environment),
   or open a ready-made [Codespace](https://codespaces.new/Joaquincuevas/openuhi).
3. **Send it.** Run `python -m pytest -q` and open a pull request with `Closes #N`.

More detail in the [contributing guide](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.en.md).

### Add your city in 5 minutes

No Python required: a city is one YAML file.

**1.** Create `src/openuhi/cities/<your_city>.yaml`:

```yaml
name: Lima
slug: lima                               # same as the file name
country: PE
bbox: [-77.15, -12.20, -76.90, -11.95]   # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32718                          # local UTM zone
period: {start: 2025-01-01, end: 2025-03-31}   # local summer
max_cloud: 20
analysis:
  grid_size: 250
  reference: {method: percentile, percentile: 10}   # arid cities
```

**2.** Try it (optional, needs a local clone): `openuhi run src/openuhi/cities/lima.yaml --no-osm`

**3.** Open a pull request. Full guide: [Add your city](https://joaquincuevas.github.io/openuhi/add-city/).
Cities waiting for someone: [`ciudad` issues](https://github.com/Joaquincuevas/openuhi/labels/ciudad).

If OpenUHI is useful to you, a ⭐ helps more cities find it.

## How it works

```mermaid
flowchart LR
  Y[city.yaml] --> L[Landsat 8/9 LST]
  Y --> S[Sentinel-2 NDVI]
  Y --> O[OpenStreetMap]
  Y --> W[ESA WorldCover]
  Y --> E[Station connectors]
  L & S & W --> U[SUHI = LST − T_ref]
  U --> G[Grid + Gi*]
  O --> G
  G --> M[folium map / PNG / GeoJSON / GeoTIFF]
  E --> M
```

1. **Land surface temperature** from Landsat 8/9 Collection 2 L2, clouds masked, period median.
2. **Vegetation (NDVI)** from Sentinel-2 L2A on the same grid.
3. **Land cover** from ESA WorldCover removes water and defines the urban fabric.
4. **Intensity**: `SUHI = LST − T_ref`, with `T_ref` from dense vegetation or a percentile.
5. **Micro-islands**: ~250 m cells with significant hot clusters (Getis-Ord Gi\*), urban cells only.
6. **Urban context** from OpenStreetMap: building and green fractions, road density.

Details in [Methodology](https://joaquincuevas.github.io/openuhi/methodology/) and
[Architecture](https://github.com/Joaquincuevas/openuhi/blob/main/docs/ARCHITECTURE.md).

### Local weather stations

Connectors add air temperature from local networks. Included: `csv` and `dmc` (Chile). Write your
own as a plugin:

```python
from openuhi.connectors import StationConnector, register

@register("my_network")
class MyNetwork(StationConnector):
    def fetch(self, bbox, start, end):
        df = ...  # columns: station_id, lat, lon, time, air_temp_c
        return self.to_standard(df)
```

## Limitations

- Surface temperature is **not** air temperature: it measures roofs and pavement.
- Landsat passes in the late morning, so the default map shows daytime heat only. An optional MODIS 1 km
  night-time layer (Aqua by default, Terra optional; off by default) shows a neighbourhood-scale night-time
  surface heat island.
- Results have not yet been validated against station measurements
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Roadmap

| Milestone | Status | Scope |
|---|---|---|
| Phase 1, Chile | Done | Santiago, Valparaíso, Concepción |
| [v0.2.0](https://github.com/Joaquincuevas/openuhi/milestone/3) | In progress | Friendlier CLI, more tests |
| [Phase 2, Latin America](https://github.com/Joaquincuevas/openuhi/milestone/1) | In progress | More cities; SINCA, SMN, SENAMHI, INMET and other station connectors |
| [Phase 3, global](https://github.com/Joaquincuevas/openuhi/milestone/2) | Planned | Periodic monitoring, automatic gallery, new data sources |

Issues by pillar: [ROADMAP.md](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md).

## Contributors

<!-- ALL-CONTRIBUTORS-LIST:START - Do not remove or modify this section -->
<!-- prettier-ignore-start -->
<!-- markdownlint-disable -->
<table>
  <tbody>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Joaquincuevas"><img src="https://avatars.githubusercontent.com/u/104908303?v=4?s=80" width="80px;" alt="Joaquin Cuevas M."/><br /><sub><b>Joaquin Cuevas M.</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Joaquincuevas" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Joaquincuevas" title="Documentation">📖</a> <a href="#maintenance-Joaquincuevas" title="Maintenance">🚧</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Alberto7131"><img src="https://avatars.githubusercontent.com/u/175469031?v=4?s=80" width="80px;" alt="Alberto7131"/><br /><sub><b>Alberto7131</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Alberto7131" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/SamDevlab"><img src="https://avatars.githubusercontent.com/u/186682077?v=4?s=80" width="80px;" alt="SamDevlab"/><br /><sub><b>SamDevlab</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=SamDevlab" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/h55n"><img src="https://avatars.githubusercontent.com/u/144530465?v=4?s=80" width="80px;" alt="h55n"/><br /><sub><b>h55n</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=h55n" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/SUP-18"><img src="https://avatars.githubusercontent.com/u/276301088?v=4?s=80" width="80px;" alt="SUP-18"/><br /><sub><b>SUP-18</b></sub></a><br /><a href="#infra-SUP-18" title="Infrastructure (Hosting, Build-Tools, etc)">🚇</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/bhumika-231206"><img src="https://avatars.githubusercontent.com/u/351443745?v=4?s=80" width="80px;" alt="bhumika-231206"/><br /><sub><b>bhumika-231206</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=bhumika-231206" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=bhumika-231206" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Terru03"><img src="https://avatars.githubusercontent.com/u/40764258?v=4?s=80" width="80px;" alt="Terru03"/><br /><sub><b>Terru03</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Terru03" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Terru03" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/exitliqllm"><img src="https://avatars.githubusercontent.com/u/350709677?v=4?s=80" width="80px;" alt="exitliqllm"/><br /><sub><b>exitliqllm</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=exitliqllm" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/viswasdumpala98-sketch"><img src="https://avatars.githubusercontent.com/u/227645599?v=4?s=80" width="80px;" alt="viswasdumpala98-sketch"/><br /><sub><b>viswasdumpala98-sketch</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=viswasdumpala98-sketch" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=viswasdumpala98-sketch" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/rajvveer"><img src="https://avatars.githubusercontent.com/u/121601167?v=4?s=80" width="80px;" alt="rajvveer"/><br /><sub><b>rajvveer</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=rajvveer" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/gardemia-desing"><img src="https://avatars.githubusercontent.com/u/73251899?v=4?s=80" width="80px;" alt="gardemia-desing"/><br /><sub><b>gardemia-desing</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=gardemia-desing" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/ismoilovmuhammadaziz59-dotcom"><img src="https://avatars.githubusercontent.com/u/368949063?v=4?s=80" width="80px;" alt="ismoilovmuhammadaziz59-dotcom"/><br /><sub><b>ismoilovmuhammadaziz59-dotcom</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=ismoilovmuhammadaziz59-dotcom" title="Documentation">📖</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Kartikey22196"><img src="https://avatars.githubusercontent.com/u/266803699?v=4?s=80" width="80px;" alt="Kartikey22196"/><br /><sub><b>Kartikey22196</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Kartikey22196" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Kartikey22196" title="Documentation">📖</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Kartikey22196" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Mahdere2"><img src="https://avatars.githubusercontent.com/u/120842516?v=4?s=80" width="80px;" alt="Mahdere2"/><br /><sub><b>Mahdere2</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Mahdere2" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Mahdere2" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/leofratu"><img src="https://avatars.githubusercontent.com/u/181772404?v=4?s=80" width="80px;" alt="leofratu"/><br /><sub><b>leofratu</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=leofratu" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=leofratu" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Shreshtha-ai"><img src="https://avatars.githubusercontent.com/u/228975801?v=4?s=80" width="80px;" alt="Shreshtha-ai"/><br /><sub><b>Shreshtha-ai</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Shreshtha-ai" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Shreshtha-ai" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/CODEwthJit"><img src="https://avatars.githubusercontent.com/u/199438642?v=4?s=80" width="80px;" alt="CODEwthJit"/><br /><sub><b>CODEwthJit</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=CODEwthJit" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=CODEwthJit" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/xingyueweiwei"><img src="https://avatars.githubusercontent.com/u/329614481?v=4?s=80" width="80px;" alt="xingyueweiwei"/><br /><sub><b>xingyueweiwei</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=xingyueweiwei" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=xingyueweiwei" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/flaviomartil"><img src="https://avatars.githubusercontent.com/u/60192455?v=4?s=80" width="80px;" alt="flaviomartil"/><br /><sub><b>flaviomartil</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=flaviomartil" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=flaviomartil" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Sunny77711"><img src="https://avatars.githubusercontent.com/u/182663603?v=4?s=80" width="80px;" alt="Sunny77711"/><br /><sub><b>Sunny77711</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Sunny77711" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/guirbmuller"><img src="https://avatars.githubusercontent.com/u/72175592?v=4?s=80" width="80px;" alt="guirbmuller"/><br /><sub><b>guirbmuller</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=guirbmuller" title="Data">🔣</a> <a href="https://github.com/Joaquincuevas/openuhi/issues?q=author%3Aguirbmuller" title="Bug reports">🐛</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/diosmentiras"><img src="https://avatars.githubusercontent.com/u/98366599?v=4?s=80" width="80px;" alt="diosmentiras"/><br /><sub><b>diosmentiras</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=diosmentiras" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=diosmentiras" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/CandiceLuo123"><img src="https://avatars.githubusercontent.com/u/275019566?v=4?s=80" width="80px;" alt="CandiceLuo123"/><br /><sub><b>CandiceLuo123</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=CandiceLuo123" title="Code">💻</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/naullukose"><img src="https://avatars.githubusercontent.com/u/13185704?v=4?s=80" width="80px;" alt="naullukose"/><br /><sub><b>naullukose</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=naullukose" title="Documentation">📖</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?v=4?s=80" width="80px;" alt="techkayacodes"/><br /><sub><b>techkayacodes</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=techkayacodes" title="Code">💻</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/pranjalkandwal"><img src="https://avatars.githubusercontent.com/u/220154576?v=4?s=80" width="80px;" alt="pranjalkandwal"/><br /><sub><b>pranjalkandwal</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=pranjalkandwal" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=pranjalkandwal" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Wareeday"><img src="https://avatars.githubusercontent.com/u/174584195?v=4?s=80" width="80px;" alt="Wareeday"/><br /><sub><b>Wareeday</b></sub></a><br /><a href="#infra-Wareeday" title="Infrastructure (Hosting, Build-Tools, etc)">🚇</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/SHOOP111"><img src="https://avatars.githubusercontent.com/u/223342281?v=4?s=80" width="80px;" alt="SHOOP111"/><br /><sub><b>SHOOP111</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=SHOOP111" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=SHOOP111" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/nentopro-eng"><img src="https://avatars.githubusercontent.com/u/238826850?v=4?s=80" width="80px;" alt="nentopro-eng"/><br /><sub><b>nentopro-eng</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=nentopro-eng" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/wuqi296441342"><img src="https://avatars.githubusercontent.com/u/275721244?v=4?s=80" width="80px;" alt="wuqi296441342"/><br /><sub><b>wuqi296441342</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=wuqi296441342" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=wuqi296441342" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/4onv"><img src="https://avatars.githubusercontent.com/u/191935524?v=4?s=80" width="80px;" alt="4onv"/><br /><sub><b>4onv</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=4onv" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=4onv" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/77sorryz"><img src="https://avatars.githubusercontent.com/u/166657404?v=4?s=80" width="80px;" alt="77sorryz"/><br /><sub><b>77sorryz</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=77sorryz" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=77sorryz" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/lewis-hue"><img src="https://avatars.githubusercontent.com/u/177884159?v=4?s=80" width="80px;" alt="lewis-hue"/><br /><sub><b>lewis-hue</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=lewis-hue" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=lewis-hue" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/mydraa"><img src="https://avatars.githubusercontent.com/u/111710068?v=4?s=80" width="80px;" alt="mydraa"/><br /><sub><b>mydraa</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=mydraa" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=mydraa" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Piyushambhore"><img src="https://avatars.githubusercontent.com/u/212102830?v=4?s=80" width="80px;" alt="Piyushambhore"/><br /><sub><b>Piyushambhore</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Piyushambhore" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Piyushambhore" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Alabsgold"><img src="https://avatars.githubusercontent.com/u/155645248?v=4?s=80" width="80px;" alt="Alabsgold"/><br /><sub><b>Alabsgold</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Alabsgold" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Alabsgold" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/DushsK"><img src="https://avatars.githubusercontent.com/u/166026583?v=4?s=80" width="80px;" alt="DushsK"/><br /><sub><b>DushsK</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=DushsK" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=DushsK" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/haseemajaz"><img src="https://avatars.githubusercontent.com/u/41672065?v=4?s=80" width="80px;" alt="haseemajaz"/><br /><sub><b>haseemajaz</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=haseemajaz" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=haseemajaz" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/pxlxn"><img src="https://avatars.githubusercontent.com/u/155485943?v=4?s=80" width="80px;" alt="pxlxn"/><br /><sub><b>pxlxn</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=pxlxn" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=pxlxn" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Hardik-droid"><img src="https://avatars.githubusercontent.com/u/222851260?v=4?s=80" width="80px;" alt="Hardik-droid"/><br /><sub><b>Hardik-droid</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Hardik-droid" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Hardik-droid" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Imraanabdalla"><img src="https://avatars.githubusercontent.com/u/216783954?v=4?s=80" width="80px;" alt="Imraanabdalla"/><br /><sub><b>Imraanabdalla</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Imraanabdalla" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Imraanabdalla" title="Tests">⚠️</a></td>
    </tr>
  </tbody>
</table>

<!-- markdownlint-restore -->
<!-- prettier-ignore-end -->
<!-- ALL-CONTRIBUTORS-LIST:END -->

## Citation

Use *Cite this repository* on GitHub, or see
[`CITATION.cff`](https://github.com/Joaquincuevas/openuhi/blob/main/CITATION.cff).

## License

MIT. Data: USGS/NASA Landsat, NASA MODIS LST v6.1, ESA Copernicus Sentinel-2 and WorldCover, © OpenStreetMap contributors
(ODbL).
