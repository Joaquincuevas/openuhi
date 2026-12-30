---
title: FAQ
description: Answers to common questions about OpenUHI, its methodology, data sources, heat hotspots, and population exposure.
---

# Frequently Asked Questions (FAQ)

## 1. What does OpenUHI measure?

OpenUHI estimates the Surface Urban Heat Island (SUHI) using Landsat land surface temperature (LST). It compares urban surface temperatures with a cooler reference temperature. It measures the temperature of surfaces, not the air.

See [Land surface temperature](methodology.md#1-land-surface-temperature-lst) and [SUHI intensity](methodology.md#4-surface-urban-heat-island-intensity-suhi).

## 2. Why summer?

Summer conditions are useful for examining strong surface heating. The methodology also notes that bare peri-urban soil can become hotter than urban areas during summer, which is why OpenUHI uses an urban mask to distinguish urban areas from their surroundings.

See [Land cover](methodology.md#3-land-cover) and [Limitations](methodology.md#limitations).

## 3. Why 250 m cells?

The default grid size is 250 m. OpenUHI uses whole numbers of 30 m pixels, so the closest matching grid is 8 x 8 pixels, or approximately 240 m. This grid is used for identifying local heat patterns.

See [Micro-islands: Getis-Ord Gi*](methodology.md#5-micro-islands-getis-ord-gi).

## 4. Which data sources does OpenUHI use?

OpenUHI uses Landsat 8/9 for land surface temperature, Sentinel-2 for vegetation information, ESA WorldCover for land cover, OpenStreetMap for urban features, and optionally WorldPop for population estimates.

See [Land surface temperature](methodology.md#1-land-surface-temperature-lst), [Vegetation](methodology.md#2-vegetation-ndvi), [Land cover](methodology.md#3-land-cover), and [Data sources](methodology.md#data-sources).

## 5. How does OpenUHI identify heat hotspots?

OpenUHI uses the Getis-Ord Gi* statistic over urban grid cells. Cells meeting the configured hotspot threshold are identified as hotspots. OpenStreetMap and optional population data help distinguish built-up areas from open land.

See [Micro-islands: Getis-Ord Gi*](methodology.md#5-micro-islands-getis-ord-gi) and [Urban context](methodology.md#6-urban-context).

## 6. Does OpenUHI measure air temperature or nighttime heat?

No. OpenUHI measures land surface temperature from late-morning Landsat observations. It does not directly measure the air temperature people breathe or capture nighttime heat patterns.

See [Validation against station air temperature](methodology.md#8-validation-against-station-air-temperature) and [Limitations](methodology.md#limitations).

## 7. Can OpenUHI estimate population exposure?

Yes. When population data is enabled, OpenUHI uses WorldPop estimates to calculate population per grid cell and report estimated residents in hotspot areas.

See [Population exposure](methodology.md#7-population-exposure).

## 8. Are all temperature values directly observed?

No. Some Landsat pixels may have missing temperature values because of gaps in the underlying emissivity data. OpenUHI estimates temperatures for some of these pixels and marks them as estimated in the map and summary output.

See [Land surface temperature](methodology.md#1-land-surface-temperature-lst) and [Limitations](methodology.md#limitations).
