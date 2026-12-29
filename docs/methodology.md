---
description: "How OpenUHI measures the surface urban heat island: Landsat surface temperature, NDVI, land cover, cool reference and Getis-Ord Gi* hotspots, with limits."
---

# Methodology

## 1. Land surface temperature (LST)

Landsat 8/9 Collection 2 Level-2, band `ST_B10`. Clouds, cirrus, cloud shadow and snow are masked with
`QA_PIXEL`. The result is the temporal median over the period (see
[Land surface temperature from Landsat 8/9 in Python](landsat-surface-temperature.md) for a standalone
example):

\[ T_{°C} = DN \times 0.00341802 + 149.0 - 273.15 \]

**Gaps.** The USGS product has no temperature where its emissivity source, ASTER GED, has none
([known issue](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature-data-gaps-due-missing-aster-ged)).
The gap is the same in every scene. In Concepción it covers 60% of the built-up area, downtown included. Those pixels
are estimated from the radiance and the atmospheric terms that Landsat does publish:

\[ L_s = \frac{(L_{TRAD} - L_{\uparrow}) / \tau - (1 - \varepsilon) L_{\downarrow}}{\varepsilon}, \qquad
T = \frac{K_2}{\ln(K_1 / L_s + 1)} \]

The missing emissivity \(\varepsilon\) is the median of the pixels of the same city with similar NDVI. Applying the method
where the temperature is known gives its error, reported in `summary.json` as `estimated_rmse_c`. Those pixels also
supply the median emissivities, so it is not an independent test. Estimating each quarter of the Concepción scene from
the other three gives a similar error, 0.76 to 0.95 °C, and up to 1.28 °C on built-up land. The map says
"Estimated" on those cells, and `estimated_frac` gives their share.

## 2. Vegetation (NDVI)

Sentinel-2 L2A on the same grid, masked with the scene classification layer (`SCL`) and corrected for
the +1000 offset of processing baseline 04.00:

\[ NDVI = \frac{NIR - Red}{NIR + Red} \]

## 3. Land cover

ESA WorldCover removes water and defines the urban fabric: a cell is *urban* when its built-up
fraction reaches `urban_min` (0.25 by default). If WorldCover is unavailable, the whole scene is
analysed, and pixels with NDVI below 0 are taken as water.

## 4. Surface urban heat island intensity (SUHI)

\[ SUHI = LST - T_{ref} \]

- `green`: \(T_{ref}\) is the median LST of pixels with NDVI ≥ `ndvi_min`. With fewer than 50 such
  pixels it falls back to the percentile method. The run logs a warning and `reference_method` in `summary.json`
  says which one was used.
- `percentile`: \(T_{ref}\) is the given percentile of LST over the scene.

## 5. Micro-islands: Getis-Ord Gi\*

Rasters are averaged into cells of a whole number of pixels, the closest to `grid_size` (250 m by default, which gives
8 × 8 pixels of 30 m, so 240 m). Gi\* is computed with a 3×3 queen
neighbourhood (binary weights, including the cell itself) **over urban cells only**. A cell is a
hotspot when `Gi* ≥ hotspot_z` (2.58, about p < 0.01). Restricting the test to urban cells keeps dry
hills and bare soil around the city from counting as urban heat.

WorldCover counts pavement as built, so runways, cargo yards and empty lots pass the urban mask. With
OpenStreetMap data, a hot area with few buildings (`building_frac < building_min`, 0.05) **and** few streets
(`road_density_km_km2 < road_min`, 10) is drawn apart as open land, with a dashed outline. When population
data is enabled, a cell with at least `pop_min` (100) modelled residents is never classified as open land,
even if neither buildings nor streets are mapped in OpenStreetMap. Few buildings alone
are not enough: in many neighbourhoods nobody has mapped the houses yet, but the streets are there. When in
doubt a cell stays a micro-island. `summary.json` reports the total and how many are open land.

The threshold is applied cell by cell, with no correction for multiple comparisons.

## 6. Urban context

From OpenStreetMap, per cell: building fraction, green fraction and road density (km/km²).

## 7. Population exposure

Population per cell is estimated from
[WorldPop Global 2 (R2025A v1, constrained, 100 m)](https://hub.worldpop.org/geodata/listing?id=135)
for the year of the city's period (available yearly for 2015–2030;
[DOI 10.5258/SOTON/WP00839](https://doi.org/10.5258/SOTON/WP00839), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). WorldPop labels R2025A an alpha release
([release statement](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/doc/Global2_Release_Statement_R2025A_v1.pdf)).

To preserve total population when moving from 100 m pixels to the city grid (240 m by default), each valid
pixel count is split across the grid cells it intersects in proportion to the shared area — counts are never
interpolated as a continuous surface. Cells with no valid population pixels remain missing (`NaN`), not zero.
`summary.json` reports `pop_total` and `pop_exposed` (the sum of `pop` over hotspot cells that are not open
land) only when the population layer is enabled. Hotspot cells with at least 100 estimated residents
(`pop_min`, above the <60-resident spillover seen on Santiago airport runways and well below residential
blocks) are never classified as open land, even when OpenStreetMap lacks buildings or roads. Checked
against Chile's [INE 2024 census](https://censo2024.ine.gob.cl/resultados/) by block, WorldPop 2025 is
11.5 % higher across the Santiago bounding box and 18.6 % higher in Cerro Navia. In
human-facing tables the figure is labelled "residents, modelled estimate" and rounded to the nearest hundred.

## Limitations

- LST is the temperature of roofs and pavement, **not** of the air people breathe.
- Landsat passes in the late morning (descending sun-synchronous orbit; about 09:50 mean solar time at
  33–37° S, while civil clock time depends on time zone and daylight saving — in the published Chilean summer
  scenes, 14:33 UTC / 11:33 local over Santiago, 14:33–14:39 UTC over Valparaíso and 14:40–14:41 UTC over
  Concepción), so the night-time heat island is not observed.
- Bare peri-urban soil can be hotter than the city in summer; hence the urban mask.
- OpenStreetMap coverage varies between cities, which affects the context metrics.
- Population counts are modelled estimates of where people sleep, not a direct count and not where people are
  at 11 in the morning; surface heat alone does not measure health impact.
- Settings differ per city (reference, grid, period), so cross-city comparisons are indicative only.
- The maps are not validated against air temperature: a [first check](validation.md) with four airport stations was too
  small to conclude whether places with a hotter surface also have hotter air.

## Data sources

USGS/NASA Landsat, ESA Copernicus Sentinel-2 and ESA WorldCover via
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/); © OpenStreetMap
contributors (ODbL); [WorldPop Global 2 R2025A](https://hub.worldpop.org/geodata/listing?id=135)
(University of Southampton, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
