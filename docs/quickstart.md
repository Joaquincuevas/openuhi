# Quickstart

Requires Python 3.11 or newer.

```bash
pip install openuhi
openuhi cities                 # list bundled cities
openuhi run valparaiso         # writes output/valparaiso/
```

!!! note
    Until the first release is on PyPI, or to get the development version:
    `pip install git+https://github.com/Joaquincuevas/openuhi`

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
