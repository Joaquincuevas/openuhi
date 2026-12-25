# OpenUHI

**An open monitor for urban heat micro-islands.** Open satellite data plus OpenStreetMap, turned into
maps of where (and why) your city runs hotter. No credentials needed.

[![Santiago surface urban heat island](img/santiago.png){ width="480" }](gallery.md#santiago)

- [Quickstart](quickstart.md): install and map your first city.
- [City maps](gallery.md): explore the interactive maps.
- [Add your city](add-city.md): one YAML file, no code.
- [Methodology](methodology.md): what is measured, and what is not.

## Why it matters

Heat killed about 489,000 people a year worldwide between 2000 and 2019, and its effects are worse in
cities because of the urban heat island effect ([WHO](https://www.who.int/health-topics/heatwaves)).
Daytime temperatures in urban areas run about 1–7 °F (roughly 0.5–4 °C) above those of surrounding
areas ([US EPA](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). OpenUHI shows
*which blocks* run hottest, so trees, shade and cool roofs can go where they help most.

!!! warning "Surface temperature is not air temperature"
    OpenUHI maps *land surface* temperature in the late morning (~10:00–10:15 mean solar time;
    civil clock time varies by time zone and daylight saving). Read the
    [limitations](methodology.md#limitations) before drawing conclusions.

```mermaid
flowchart LR
  Y[city.yaml] --> L[Landsat 8/9 LST]
  Y --> S[Sentinel-2 NDVI]
  Y --> O[OpenStreetMap]
  Y --> W[ESA WorldCover]
  Y --> E[Station connectors]
  L & S & W --> U[SUHI = LST − T_ref]
  U --> G[Grid + Gi*]
  O --> G
  G --> M[folium map / PNG / GeoJSON / GeoTIFF]
  E --> M
```
