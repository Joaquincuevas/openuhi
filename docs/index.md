# OpenUHI

**An open monitor for urban heat micro-islands.** Open satellite data plus OpenStreetMap, turned into
maps of where (and why) your city runs hotter. No credentials needed.

[![Santiago surface urban heat island](img/santiago.png){ width="480" }](gallery.md#santiago)

- [Quickstart](quickstart.md): install and map your first city.
- [City maps](gallery.md): explore the interactive maps.
- [Add your city](add-city.md): one YAML file, no code.
- [Methodology](methodology.md): what is measured, and what is not.

!!! warning "Surface temperature is not air temperature"
    OpenUHI maps *land surface* temperature around 10:30 local time. Read the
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
