---
description: "How the OpenUHI Python code is organised: data flow from Landsat, Sentinel-2 and OpenStreetMap downloads to the surface heat map, module by module."
---

# Architecture

One page to find your way around the code. For the science behind each step, see
[Methodology](methodology.md).

## Data flow

A city is one YAML file. `openuhi run <city>` turns it into a map in four stages:
download → LST / NDVI → detection → map.

```mermaid
flowchart LR
  Y["cities/&lt;slug&gt;.yaml"] --> C["config.py<br/>CityConfig"]
  C --> D["data/satellite.py<br/>download"]
  D --> L["LST (°C)<br/>Landsat 8/9"]
  D --> N["NDVI<br/>Sentinel-2"]
  D --> W["Land cover<br/>ESA WorldCover"]
  L & N & W --> A["analysis/uhi.py<br/>SUHI, grid cells, Gi* hotspots"]
  O["data/osm.py<br/>OpenStreetMap"] -.optional.-> A
  S["connectors/<br/>station air temperature"] -.optional.-> R
  A --> R["pipeline.py<br/>CityResult"]
  R --> M["viz/maps.py<br/>map.html, map.png"]
  R --> F["cells.geojson, uhi.tif,<br/>summary.json"]
```

1. **Download.** `data/satellite.py` searches Microsoft Planetary Computer for the city's bounding box
   and period, and loads the scenes on the city's UTM grid.
2. **LST / NDVI.** `load_lst` converts Landsat thermal values to °C, masks clouds and takes the median
   of the period. `load_ndvi` does the same for Sentinel-2 vegetation. `load_landcover` reads ESA
   WorldCover.
3. **Detection.** `analysis/uhi.py` masks water, computes `SUHI = LST − T_ref`, aggregates pixels into
   grid cells and flags cells that belong to a significant hot cluster (Getis-Ord Gi\*).
4. **Map.** `pipeline.CityResult.save()` writes the interactive map, a static image and the data files.

## Module map

All paths are under `src/openuhi/`.

| Module | What it does | Main entry points | Network |
|---|---|---|---|
| `cli.py` | The `openuhi` command | `run`, `cities`, `connectors` | Only `run` |
| `config.py` | Reads and validates a city YAML | `load_city`, `list_cities`, `CityConfig` | No |
| `cities/*.yaml` | One file per city | | No |
| `pipeline.py` | Joins all the steps | `run`, `analyze`, `CityResult.save` | `run` yes, `analyze` no |
| `data/satellite.py` | Landsat LST, Sentinel-2 NDVI, WorldCover | `load_lst`, `load_ndvi`, `load_landcover`, `align` | Yes |
| `data/osm.py` | Buildings, green areas and roads | `load_urban_layers` | Yes |
| `analysis/uhi.py` | SUHI, grid cells, hotspots, summary | `uhi_intensity`, `grid_cells`, `getis_ord_gi_star`, `summary` | No |
| `connectors/` | Station air temperature plugins (`csv`, `dmc`) | `StationConnector`, `register`, `get` | Depends on the connector |
| `viz/maps.py` | Interactive and static maps | `interactive_map`, `static_map` | No |
| `viz/map_tools.js`, `.css` | Address search, share link and legend of `map.html` | `addMapTools` | Only when someone presses Search (Nominatim, `SEARCH_URL` in `maps.py`) |

Outside the package:

| Path | What it is |
|---|---|
| `tests/` | Offline tests. `tests/conftest.py` builds a synthetic city and rasters |
| `docs/` | This site (MkDocs). `docs/maps/` and `docs/results.json` are generated |
| `scripts/build_gallery.py` | Runs every city and refreshes the published maps (Gallery workflow) |
| `examples/quickstart.ipynb` | Notebook walk-through |

## Where to make a change

| I want to… | Touch |
|---|---|
| Add a city | A new `src/openuhi/cities/<slug>.yaml` ([guide](add-city.md)) |
| Add a station network | A new module in `src/openuhi/connectors/` ([guide](connectors.md)) |
| Change how hotspots are detected | `src/openuhi/analysis/uhi.py` |
| Change how the map looks | `src/openuhi/viz/maps.py` |
| Add a command-line option | `src/openuhi/cli.py` |

## Working offline

`pipeline.run()` downloads imagery and then calls `pipeline.analyze()`, which is pure: it takes rasters
that are already loaded. The tests call `analyze()` with the synthetic rasters from `tests/conftest.py`,
so the whole suite runs without network access or credentials:

```bash
python -m pytest -q
```
