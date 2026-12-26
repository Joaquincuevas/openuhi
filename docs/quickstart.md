---
description: "Install OpenUHI and map the surface urban heat island of a city with Python and Landsat, on your computer or in the browser with Colab."
---

# Quickstart

## In the browser

Type your city's name, check the box on a map and get its surface heat map and YAML file:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)

Colab needs a free Google account.

## On your computer

Requires Python 3.11 or newer. Install it from [PyPI](https://pypi.org/project/openuhi/):

```bash
pip install openuhi
openuhi cities                 # list bundled cities
openuhi run valparaiso         # writes output/valparaiso/
```

A full run downloads imagery from Microsoft Planetary Computer and building and road data from
OpenStreetMap. How long it takes depends on the city size and your connection. Add `--no-osm` to skip
OpenStreetMap, which is usually the slowest step. If you only need the data files, `--no-html` and
`--no-png` leave out the two maps. Maps from an earlier run stay in the folder.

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
