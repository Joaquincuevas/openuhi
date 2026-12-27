---
description: "Plain-language definitions of the acronyms used on OpenUHI maps: LST, SUHI, NDVI, WorldCover, Gi*, bbox and UTM."
---

# Glossary

Short definitions of the terms you will see on the maps and in the reports. For the full method, see [Methodology](methodology.md).

## LST — Land Surface Temperature

The temperature of roofs, pavement and bare ground measured by satellite thermal infrared sensors, not the air temperature people breathe. OpenUHI uses Landsat Collection 2 Level-2 `ST_B10` ([USGS Landsat surface temperature](https://www.usgs.gov/landsat-missions/landsat-surface-temperature)).

## SUHI — Surface Urban Heat Island intensity

How much hotter a city's surface is than a cool reference inside the same scene (`SUHI = LST - T_ref`). See [Methodology §4](methodology.md#4-surface-urban-heat-island-intensity-suhi).

## NDVI — Normalized Difference Vegetation Index

A satellite index of greenness computed from near-infrared and red reflectance; higher values mean more vegetation. OpenUHI uses it to pick cool, green reference pixels and to estimate missing emissivity ([NASA Earth Observatory](https://earthobservatory.nasa.gov/features/MeasuringVegetation)).

## WorldCover

A global land-cover map from ESA that OpenUHI uses to remove water and define the built-up urban area. Source: [ESA WorldCover](https://esa-worldcover.org/en).

## Gi* / hotspot — Getis-Ord Gi*

A spatial statistic that flags where high values cluster together. On OpenUHI maps, a cell with a high Gi* is a *micro-island* of heat (a hotspot); see [Methodology §5](methodology.md#5-micro-islands-getis-ord-gi) and [Getis & Ord (1992)](https://doi.org/10.1111/j.1538-4632.1992.tb00261.x).

## bbox — Bounding box

The rectangle that encloses a city, written as four coordinates in WGS84 longitude/latitude: west, south, east, north. See [RFC 7946 §5](https://www.rfc-editor.org/rfc/rfc7946#section-5).

## UTM — Universal Transverse Mercator

A projected coordinate system that measures positions in metres, used by OpenUHI because its grid is defined in metres rather than degrees. Each city uses the UTM zone covering its longitude; see [EPSG:32619 (WGS 84 / UTM zone 19N)](https://epsg.org/crs/32619/WGS-84-UTM-zone-19N/).
