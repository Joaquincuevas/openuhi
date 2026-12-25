# Quickstart

## In the browser

Type your city's name, check the box on a map and get its surface heat map and YAML file:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)
[![Launch Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/Joaquincuevas/openuhi/main?labpath=examples%2Fyour_city.ipynb)

Colab needs a Google account and takes about a minute on the first cell. Binder needs no account and
takes 3–4 minutes to start, but mybinder.org's temporary outbound proxy currently blocks
`planetarycomputer.microsoft.com`, so use Colab or a local install for now.

## On your computer

Requires Python 3.11 or newer and git. OpenUHI is not on PyPI yet, so install it from GitHub:

```bash
pip install git+https://github.com/Joaquincuevas/openuhi
openuhi cities                 # list bundled cities
openuhi run valparaiso         # writes output/valparaiso/
```

A full run downloads imagery from Microsoft Planetary Computer and building and road data from
OpenStreetMap. How long it takes depends on the city size and your connection. Add `--no-osm` to skip
OpenStreetMap, which is usually the slowest step.

## Outputs

| File | Content |
|---|---|
| `map.html` | Interactive folium map |
| `map.png` | Static map |
| `cells.geojson` | Grid cells with LST, SUHI, NDVI, Gi* and hotspot flag |
| `uhi.tif` | SUHI raster (°C) |
| `summary.json` | City-level metrics |

## From Python

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)
res.cells.query("hotspot").head()
res.save("output")
```

If you already have your own rasters, `openuhi.pipeline.analyze` runs the analysis without
downloading anything.
