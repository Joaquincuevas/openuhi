---
title: Outputs
description: "Field reference, units, and optional conditions for OpenUHI summary.json and cells.geojson outputs."
---

# Outputs: `summary.json` and `cells.geojson`

> **Note:** All temperatures in these outputs are **land surface temperatures (LST)**—not near-surface air temperatures.

For definitions and methodology details, see the glossary:
- [LST](glossary.md#lst-land-surface-temperature)
- [SUHI](glossary.md#suhi-surface-urban-heat-island-intensity)
- [NDVI](glossary.md#ndvi-normalized-difference-vegetation-index)
- [Gi\*](glossary.md#gi-hotspot-getis-ord-gi)

## `summary.json`

Built in `openuhi.pipeline.analyze()` (merging `openuhi.analysis.uhi.summary()` with run metadata) and written by `CityResult.save()`.

| Field | Unit | Meaning |
|---|---|---|
| `city` | string | Display name of the city (`city.name`). |
| `period` | string | STAC date/period string for the analysis window (`city.period.stac`). |
| `reference_temperature_c` | °C | Cold reference temperature ($T_{\text{ref}}$) used to compute SUHI, rounded to 2 decimals. |
| `reference_method` | string | Reference method actually used: `"green"` or `"percentile"` fallback. |
| `uhi_mean_c` | °C | Mean pixel-level SUHI across valid LST pixels, rounded to 2 decimals. |
| `uhi_p95_c` | °C | 95th percentile of pixel-level SUHI across valid LST pixels, rounded to 2 decimals. |
| `uhi_max_c` | °C | Maximum pixel-level SUHI across valid LST pixels, rounded to 2 decimals. |
| `n_cells` | count | Number of grid cells in `cells.geojson` after filtering to finite `uhi`. |
| `n_urban_cells` | count | Number of cells with `urban == true`. |
| `uhi_urban_mean_c` | °C or `null` | Mean cell `uhi` over urban cells, rounded to 2 decimals (`null` if no urban cells). |
| `n_hotspots` | count | Number of cells with `hotspot == true`. |
| `hotspot_area_km2` | km² | Combined area of hotspot cells, rounded to 2 decimals. |
| `n_hotspots_open_land` | count | **OpenStreetMap only:** Hotspot cells classified as open land by `split_hotspots()` (low buildings & low roads, and below `pop_min` when population is present). |
| `hotspot_area_open_land_km2` | km² | **OpenStreetMap only:** Combined area of open-land hotspot cells, rounded to 2 decimals. |
| `green_frac_hotspots` | fraction (0–1) or `null` | **OpenStreetMap only:** Mean `green_frac` across hotspot cells (when `green_frac` is present and at least one hotspot exists; `null` if those cells have no finite `green_frac`). |
| `green_frac_rest_urban` | fraction (0–1) or `null` | **OpenStreetMap only:** Mean `green_frac` across urban non-hotspot cells (when `green_frac` is present and at least one hotspot exists; `null` when there are no such cells to average, e.g. every urban cell is a hotspot, or all their `green_frac` values are missing). |
| `pop_total` | people | **Population only:** Sum of `pop` across cells (when `pop` has finite values). |
| `pop_exposed` | people or `null` | **Population only:** Sum of `pop` across exposed hotspot cells (excluding open-land hotspots when `split_hotspots()` applies; `0` if none, `null` if all lack `pop`). |
| `n_landsat_scenes` | count or `null` | Number of Landsat scenes from `lst.attrs["n_scenes"]` (`null` if unset). |
| `estimated_frac` | fraction (0–1) | **Estimated pixels only:** Mean `estimated` fraction over non-null `lst` pixels, rounded to 3 decimals. |
| `estimated_rmse_c` | °C or `null` | **Estimated pixels only:** Gap-fill RMSE from `lst.attrs["gap_rmse_c"]` (not rounded in code). |
| `validation` | object or `null` | **Stations only:** Agreement between water-masked composite LST and period-mean station air temperature. Omitted when the run has no station data. `null` when stations exist but fewer than 3 valid pairs remain. |

When `validation` is an object it contains:

| Field | Unit | Meaning |
|---|---|---|
| `n` | count | Number of stations with a finite air temperature and a finite LST in the containing pixel. |
| `mean_bias_c` | °C | Mean of LST minus air temperature. A positive value is expected: the surface is usually hotter than the air. |
| `rmse_c` | °C | Root mean square of LST minus air temperature. |
| `correlation` | Pearson r, or `null` | Pearson correlation of LST and air temperature. `null` if either series is constant. |
| `spearman` | Spearman ρ, or `null` | Spearman correlation of the same pairs. `null` if either series is constant. |
| `estimated_stations` | list of station ids | Stations whose containing LST pixel was gap-filled / estimated. Empty if none, or if gap-fill did not run. |

Stations outside the raster, with missing air temperature, or on NaN / nodata / water-masked pixels are dropped. The containing pixel is used as-is: a missing pixel is not replaced by a neighbour. This comparison is not a validation of SUHI intensity. See [Methodology](methodology.md) and [Validation](validation.md).

## `cells.geojson`

Created by `grid_cells()`, optionally enriched by `add_urban_metrics()` and `add_population()`, reprojected to `EPSG:4326`, and written by `CityResult.save()`.

| Field | Unit | Meaning |
|---|---|---|
| `lst` | °C | Mean surface temperature in the cell after water masking (and optional gap-fill). |
| `uhi` | °C | Mean SUHI intensity in the cell (`LST - T_ref`). |
| `ndvi` | index (dimensionless) | Mean NDVI in the cell; present when an `ndvi` raster is provided. |
| `built_frac` | fraction (0–1) | Fraction of pixels in the cell with ESA WorldCover built-up class (50); present when `landcover` is provided. |
| `estimated_frac` | fraction (0–1) | **Estimated pixels only:** Fraction of valid `lst` pixels in the cell that were gap-filled (`satellite.fill_lst_gaps`). |
| `gi_star` | z-score | Local Getis-Ord $G_i^*$ statistic over a 3×3 queen neighborhood (restricted to urban cells when `built_frac` is present). |
| `urban` | boolean | `true` if the cell meets the urban threshold (`built_frac >= cfg.urban_min`, or all cells if no `landcover`). |
| `hotspot` | boolean | `true` if `gi_star >= cfg.hotspot_z`. |
| `coldspot` | boolean | `true` if `gi_star <= -cfg.hotspot_z`. |
| `building_frac` | fraction (0–1) | **OpenStreetMap only:** Area fraction of OSM buildings inside the cell (`add_urban_metrics()`). |
| `green_frac` | fraction (0–1) | **OpenStreetMap only:** Area fraction of OSM green spaces inside the cell (`add_urban_metrics()`). |
| `road_density_km_km2` | km/km² | **OpenStreetMap only:** Length of OSM roads per square kilometer inside the cell (`add_urban_metrics()`). |
| `pop` | people (or `NaN`/null) | **Population only:** Area-weighted population count summed into the cell (`add_population()`). |
| `geometry` | GeoJSON polygon | Cell polygon in `EPSG:4326`. |
