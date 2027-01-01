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

**Optional Google Earth Engine backend.** Imagery can also be loaded from Google Earth Engine by adding
`backend: gee` to the city YAML. Omitting the field uses the default `backend: planetary`, which reads from
Microsoft Planetary Computer; the backend is always explicit and never switches providers on error. Install
the optional dependency with `pip install -e ".[gee]"` (or `pip install "openuhi[gee]"` in an installation
without the repository). Credentials are read only from environment variables, never from YAML or logs:
`OPENUHI_GEE_PROJECT` is required, plus either `OPENUHI_GEE_CREDENTIALS_FILE` (path to a service-account
JSON key, to a user Application Default Credentials JSON file created with
`gcloud auth application-default login`, or to the user credentials file written by
`earthengine authenticate`, usually `~/.config/earthengine/credentials`) or `OPENUHI_GEE_SERVICE_ACCOUNT` and `OPENUHI_GEE_PRIVATE_KEY`.
There is no fallback to default Earth Engine credentials or other environment variables.

The GEE backend queries Landsat 8/9 Collection 2 Level-2 and includes both Tier 1 and Tier 2 scenes, merged
so both backends use the same scenes, with the same bounding-box, date, and cloud filters. `ST_B10` is
converted with the same scale and offset and masked with `QA_PIXEL` using nearest-neighbour sampling on the
target grid. Scenes from the same solar day (UTC shifted by whole hours from the grid's central longitude)
are mosaicked keeping the first valid pixel in deterministic order, then the temporal median is taken over
the daily mosaics. Gap filling uses the intermediate bands `ST_TRAD`, `ST_ATRAN`, `ST_URAD`, `ST_DRAD`,
`ST_EMIS`, and `QA_PIXEL` from the same backend, with missing intermediate values restored to `-9999`.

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

The GEE backend uses `COPERNICUS/S2_SR_HARMONIZED`, which already removes the +1000 offset of processing
baseline 04.00 and later, so the offset is not subtracted a second time. Valid `SCL` classes are 4–7 and
missing pixels and pixels with `B4 <= 0` are masked. To match the city grid, `B4` and `B8` are averaged with
`reduceResolution(ee.Reducer.mean())` while `SCL` is sampled as nearest neighbour; the NDVI is then computed
and clipped to [-1, 1]. Solar-day mosaicking is done separately per processing-baseline offset group, keeping
the first valid pixel, before the temporal median.

## 3. Land cover

ESA WorldCover removes water and defines the urban fabric: a cell is *urban* when its built-up
fraction reaches `urban_min` (0.25 by default). If WorldCover is unavailable, the whole scene is
analysed, and pixels with NDVI below 0 are taken as water.

The GEE backend uses the `Map` band of `ESA/WorldCover/v200` (2021) and falls back to `ESA/WorldCover/v100`
(2020) only if v200 has no data over the city. The 10 m classes are aggregated to the `like` grid by mode
with `reduceResolution(ee.Reducer.mode())`; missing pixels become 0, and the original WorldCover class codes
are returned as `uint8`.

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

## 8. Validation against station air temperature

When a run has station data, OpenUHI can compare the water-masked composite LST with the period-mean
air temperature at each station (`summary.json` field `validation`). The comparison samples the LST
pixel that contains the station, without interpolating and without moving to a neighbouring pixel if
that value is missing. Stations outside the raster, with missing air temperature, or on NaN, nodata
or water-masked pixels are dropped. With fewer than 3 valid pairs the result is `null`.

This comparison is **not** a check that the map is air temperature, and it is **not** a validation of
the SUHI intensity against a reference area. It only asks how the mapped surface relates to nearby
station air readings.

What is compared, and what is not:

- Landsat LST is a **radiative skin temperature** of roofs, pavement and vegetation. Station
  `air_temp_c` is **near-surface air temperature**, nominally at 2 m. They are different quantities.
- A **positive surface–air difference** (LST hotter than the air) is physically expected in the late
  morning, especially over dry built surfaces. A large bias is not by itself an error of either
  measurement.
- Landsat captures **late-morning, mostly clear-sky** conditions. `station_data()` averages every
  hour in the city period, including nights, so a period-mean comparison is distorted relative to
  the overpass. A closer check pairs each Landsat pass with the nearest observed reading within
  30 minutes ([validation](validation.md)).
- A **30 m pixel**, resampled from the 100 m Landsat thermal band, represents an area around a
  point measurement. The station is not a 30 m average of the same surface.
- Pixels whose LST was **gap-filled / estimated** are identified in `validation.estimated_stations`
  so those matches are not treated as USGS observations.
- Matching LST to air temperature at stations does **not** validate the SUHI intensity itself: SUHI
  is LST minus a cool reference over the scene, not a station air-temperature anomaly.

Published checks and their limits are on the [validation](validation.md) page.

## 9. Night-time surface heat island (optional)

The night-time layer is opt-in and off by default. It uses the MODIS Land Surface Temperature/Emissivity
Daily Collection 6.1 product (`modis-11A1-061` on Microsoft Planetary Computer), band `LST_Night_1km`,
which is daily at 1 km on the MODIS sinusoidal grid (~926.6 m pixels; 1200 × 1200 pixels per 10° tile):

```yaml
analysis:
  night:
    enabled: true
    platforms: [aqua]      # Aqua MYD11A1 (~01:30 local solar time)
    # platforms: [terra]   # optional Terra MOD11A1 (~22:30 local solar time)
```

Aqua (`MYD11A1`) is the default; Terra (`MOD11A1`) is optional. Terra and Aqua passes are 4–5 hours apart
(early night versus after midnight), so OpenUHI never mixes them in one median and rejects a configuration
that selects both platforms. Product details and the QC bit definitions are in the
[LP DAAC MOD11A1 v6.1](https://lpdaac.usgs.gov/products/mod11a1v061/) and
[LP DAAC MYD11A1 v6.1](https://lpdaac.usgs.gov/products/myd11a1v061/) product pages,
the [NASA LAADS MOD11A1](https://ladsweb.modaps.eosdis.nasa.gov/missions-and-measurements/products/MOD11A1/)
and [NASA LAADS MYD11A1](https://ladsweb.modaps.eosdis.nasa.gov/missions-and-measurements/products/MYD11A1/)
product pages, and the
[MODIS Land Surface Temperature Products User's Guide](https://lpdaac.usgs.gov/documents/715/MOD11_User_Guide_V61.pdf).
Nominal local overpass times come from the NASA
[MODIS design](https://modis.gsfc.nasa.gov/about/design.php),
[NASA Terra](https://science.nasa.gov/mission/terra/) and
[NASA Aqua](https://science.nasa.gov/mission/aqua/) mission pages.

\[ T_{°C} = DN \times 0.02 - 273.15 \]

with `DN = 0` treated as fill/nodata. `QC_Night` is applied as follows:

| `QC_Night` bits | Meaning | Decision |
|---|---|---|
| 0–1 | Mandatory QA | Keep 0 (good quality) and 1 (other quality); drop 2 (no LST due to clouds) and 3 (no LST for other reasons). |
| 6–7 | LST error flag | Keep 0 (≤ 1 K), 1 (≤ 2 K) and 2 (≤ 3 K); drop 3 (> 3 K). |

Fill/nodata pixels are also dropped. The remaining valid night pixels are combined as a temporal median
over the city period and loaded onto the 30 m city grid like Landsat (water masked with WorldCover). The
native MODIS pixels are still ~1 km, however: resampling them to 30 m does **not** add detail. Landsat's
~100 m thermal band (resampled to a 30 m working grid) and MODIS 1 km answer different questions: the night
layer describes a neighbourhood-scale pattern, not block-level detail.

For the `green` reference, NDVI (Sentinel-2, 30 m) and the night LST are both averaged onto the **actual
native 1 km MODIS sinusoidal pixels**. A MODIS cell is green only when its averaged NDVI reaches `ndvi_min`;
a single green 30 m pixel inside a mostly built 1 km MODIS cell does not qualify. With fewer than 50 green
MODIS pixels the reference falls back to the configured percentile, as in the daytime method. The config
option `analysis.night.platforms` accepts one platform only (`aqua` or `terra`); selecting both raises an
error. When disabled, no MODIS request is made and the outputs are unchanged.

## Limitations

- LST is the temperature of roofs and pavement, **not** of the air people breathe.
- Landsat passes in the late morning (descending sun-synchronous orbit; about 09:50 mean solar time at
  33–37° S, while civil clock time depends on time zone and daylight saving — in the published Chilean summer
  scenes, 14:33 UTC / 11:33 local over Santiago, 14:33–14:39 UTC over Valparaíso and 14:40–14:41 UTC over
  Concepción), so the default daytime map does not observe the night-time heat island. The optional night
  layer uses MODIS night LST (Aqua ~01:30 by default, Terra ~22:30 optionally) at ~1 km native resolution;
  it is a neighbourhood-scale pattern, not 30 m detail, and is off by default.
- Bare peri-urban soil can be hotter than the city in summer; hence the urban mask.
- OpenStreetMap coverage varies between cities, which affects the context metrics.
- Population counts are modelled estimates of where people sleep, not a direct count and not where people are
  at 11 in the morning; surface heat alone does not measure health impact.
- Settings differ per city (reference, grid, period), so cross-city comparisons are indicative only.
- The maps are not validated against air temperature. Station comparisons are described in
  [section 8](#8-validation-against-station-air-temperature) and on the [validation](validation.md) page.

## Data sources

USGS/NASA Landsat, NASA LP DAAC MODIS LST v6.1 (MOD11A1/MYD11A1, optional night layer), ESA Copernicus
Sentinel-2 and ESA WorldCover via
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/); © OpenStreetMap
contributors (ODbL); [WorldPop Global 2 R2025A](https://hub.worldpop.org/geodata/listing?id=135)
(University of Southampton, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

An optional backend reads the same three datasets from
[Google Earth Engine](https://earthengine.google.com/) when a city YAML sets `backend: gee`; it requires
the `[gee]` extra, an Earth Engine-enabled Cloud project, and the `OPENUHI_GEE_*` environment variables
described in sections 1–3.
