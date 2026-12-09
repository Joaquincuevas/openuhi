# Methodology

## 1. Land surface temperature (LST)

Landsat 8/9 Collection 2 Level-2, band `ST_B10`. Clouds, cirrus, cloud shadow and snow are masked with
`QA_PIXEL`. The result is the temporal median over the period:

\[ T_{°C} = DN \times 0.00341802 + 149.0 - 273.15 \]

## 2. Vegetation (NDVI)

Sentinel-2 L2A on the same grid, masked with the scene classification layer (`SCL`) and corrected for
the +1000 offset of processing baseline 04.00:

\[ NDVI = \frac{NIR - Red}{NIR + Red} \]

## 3. Land cover

ESA WorldCover removes water and defines the urban fabric: a cell is *urban* when its built-up
fraction reaches `urban_min` (0.25 by default). If WorldCover is unavailable, the whole scene is
analysed.

## 4. Surface urban heat island intensity (SUHI)

\[ SUHI = LST - T_{ref} \]

- `green`: \(T_{ref}\) is the median LST of pixels with NDVI ≥ `ndvi_min`. With fewer than 50 such
  pixels it falls back to the percentile method.
- `percentile`: \(T_{ref}\) is the given percentile of LST over the scene.

## 5. Micro-islands: Getis-Ord Gi\*

Rasters are averaged into cells (`grid_size`, 250 m by default). Gi\* is computed with a 3×3 queen
neighbourhood (binary weights, including the cell itself) **over urban cells only**. A cell is a
hotspot when `Gi* ≥ hotspot_z` (2.58, about p < 0.01). Restricting the test to urban cells keeps dry
hills and bare soil around the city from counting as urban heat.

The threshold is applied cell by cell, with no correction for multiple comparisons.

## 6. Urban context

From OpenStreetMap, per cell: building fraction, green fraction and road density (km/km²).

## Limitations

- LST is the temperature of roofs and pavement, **not** of the air people breathe.
- Landsat passes around 10:30 local time, so the night-time heat island is not observed.
- Bare peri-urban soil can be hotter than the city in summer; hence the urban mask.
- OpenStreetMap coverage varies between cities, which affects the context metrics.
- Settings differ per city (reference, grid, period), so cross-city comparisons are indicative only.
- Results have not yet been validated against station air temperature
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Data sources

USGS/NASA Landsat, ESA Copernicus Sentinel-2 and ESA WorldCover via
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/); © OpenStreetMap
contributors (ODbL).
