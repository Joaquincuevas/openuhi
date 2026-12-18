<div align="center">

# 🌡️ OpenUHI

**Find your city's urban heat micro-islands.**
Open satellite data + OpenStreetMap → maps of where your city runs hotter, and what is around it.

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openuhi)](https://pypi.org/project/openuhi/)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Joaquincuevas/openuhi/blob/main/LICENSE)
[![Stars](https://img.shields.io/github/stars/Joaquincuevas/openuhi?style=flat)](https://github.com/Joaquincuevas/openuhi/stargazers)
[![Docs](https://img.shields.io/badge/docs-online-orange)](https://joaquincuevas.github.io/openuhi/)
[![good first issues](https://img.shields.io/github/issues/Joaquincuevas/openuhi/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/quickstart.ipynb)
[![Launch Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/Joaquincuevas/openuhi/main?labpath=examples%2Fquickstart.ipynb)

**English** · [Español](https://github.com/Joaquincuevas/openuhi/blob/main/README.es.md) · [Português](https://github.com/Joaquincuevas/openuhi/blob/main/README.pt-BR.md)

<a href="https://joaquincuevas.github.io/openuhi/gallery/"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/hero.gif" width="620" alt="Surface urban heat island maps of Santiago, Valparaíso and Concepción"/></a>

**[Explore the interactive maps →](https://joaquincuevas.github.io/openuhi/gallery/)**

</div>

## Your first contribution in 3 steps

1. **Pick an issue.** Choose an unassigned
   [`first-timers-only` issue](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3Afirst-timers-only%20no%3Aassignee), comment *"I'd like to work on this"* (or `/take`) and a bot assigns it to you right away.
2. **Set up.** Fork and clone the repo, then run the three commands in
   [CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md#preparar-el-entorno), or open a ready-made
   [Codespace](https://codespaces.new/Joaquincuevas/openuhi). No accounts or API keys.
3. **Send it.** Make the change, run `python -m pytest -q` (the tests run offline) and open a pull
   request with `Closes #N`.

New to the code? [Architecture](https://github.com/Joaquincuevas/openuhi/blob/main/docs/ARCHITECTURE.md) maps the modules and the data flow on one page.

## Why it matters

Heat killed about 489,000 people a year worldwide between 2000 and 2019, and its effects are worse in
cities because of the urban heat island effect ([WHO](https://www.who.int/health-topics/heatwaves)). Daytime temperatures in urban areas run
about 1–7 °F (roughly 0.5–4 °C) above those of surrounding areas ([US EPA](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). OpenUHI shows
*which blocks* run hottest, so trees, shade and cool roofs can go where they help most.

## Quickstart

```bash
pip install git+https://github.com/Joaquincuevas/openuhi
openuhi cities                      # concepcion, santiago, valparaiso
openuhi run valparaiso -o output    # → output/valparaiso/map.html
```

OpenUHI is not on PyPI yet, so install it from GitHub (needs Python 3.11+ and git).

No accounts or API keys: imagery comes from
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/). Add `--no-osm` for a faster
first run without OpenStreetMap.

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                    # mean, p95 and max SUHI, hotspot count and area
res.cells.query("hotspot").head()   # hot cells with NDVI, green and built fractions
res.save("output")                  # map.html, map.png, cells.geojson, uhi.tif, summary.json
```

## Cities

| City | Country | Mean urban SUHI | Hotspot area | Map | Config |
|---|---|---:|---:|---|---|
| Concepción | 🇨🇱 | 7.95 °C | 3.97 km² | [open](https://joaquincuevas.github.io/openuhi/maps/concepcion.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/concepcion.yaml) |
| Santiago | 🇨🇱 | 5.06 °C | 81.68 km² | [open](https://joaquincuevas.github.io/openuhi/maps/santiago.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/santiago.yaml) |
| Valparaíso | 🇨🇱 | 3.32 °C | 9.04 km² | [open](https://joaquincuevas.github.io/openuhi/maps/valparaiso.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/valparaiso.yaml) |
| **Your city** | 🌎 | | | [add it](#add-your-city-in-5-minutes) | |

<sub>Summer 2024–25, Landsat 8/9. Reference temperature and grid settings differ per city, so
cross-city comparisons are indicative only. Source:
[`docs/results.json`](https://github.com/Joaquincuevas/openuhi/blob/main/docs/results.json).</sub>

## Add your city in 5 minutes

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

**3.** Open a pull request. Full guide:
[Add your city](https://joaquincuevas.github.io/openuhi/add-city/). Open city issues:
[good first issues](https://github.com/Joaquincuevas/openuhi/labels/ciudad).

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

Details in [Methodology](https://joaquincuevas.github.io/openuhi/methodology/).

## Local weather stations

Connectors add air temperature from local networks. Included: `csv` and `dmc` (Chile). Write your own
as a plugin:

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
- Landsat passes around 10:30 local time, so the night-time heat island is not observed.
- Results have not yet been validated against station measurements
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Roadmap

- [x] **Phase 1, Chile:** Santiago, Valparaíso, Concepción
- [ ] **Phase 2, Latin America:** more cities; SINCA, SMN, SENAMHI and INMET connectors
- [ ] **Phase 3, global:** periodic monitoring

Issues by pillar and milestone: [ROADMAP.md](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md).

## Contributing

Your city is not on the map? **Adding it takes one YAML file.**

- 🐣 [First-timers-only](https://github.com/Joaquincuevas/openuhi/labels/first-timers-only): your very first open source PR.
- 🟢 [Good first issues](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue): cities, translations, tests.
- 📡 [Station connectors](https://github.com/Joaquincuevas/openuhi/labels/conector).
- 🗺️ [Roadmap](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md) · 💬 [Discussions](https://github.com/Joaquincuevas/openuhi/discussions) · 📖 [Contributing guide](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md)

Comment on an issue (`/take` works) and a bot assigns it to you right away if it's free (claim-first).

If OpenUHI is useful to you, a ⭐ helps more cities find it.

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

MIT. Data: USGS/NASA Landsat, ESA Copernicus Sentinel-2 and WorldCover, © OpenStreetMap contributors
(ODbL).
