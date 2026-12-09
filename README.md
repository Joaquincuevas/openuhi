<div align="center">

# 🌡️ OpenUHI

**Monitor abierto de micro-islas de calor urbanas.**
Satélites abiertos + OpenStreetMap → mapas de dónde (y por qué) tu ciudad se calienta más.

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![Gallery](https://github.com/Joaquincuevas/openuhi/actions/workflows/gallery.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/gallery.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Ciudades](https://img.shields.io/badge/ciudades-3-orange)

</div>

<table>
<tr>
<td align="center"><a href="docs/maps/santiago.html"><img src="docs/img/santiago.png" width="280"/></a><br/><b>Santiago</b></td>
<td align="center"><a href="docs/maps/valparaiso.html"><img src="docs/img/valparaiso.png" width="280"/></a><br/><b>Valparaíso</b></td>
<td align="center"><a href="docs/maps/concepcion.html"><img src="docs/img/concepcion.png" width="280"/></a><br/><b>Concepción</b></td>
</tr>
</table>

<sub>Mapas generados automáticamente por GitHub Actions (verano austral, Landsat 8/9). Rojo = más caliente que la referencia vegetada; contornos = micro-islas estadísticamente significativas (Getis-Ord Gi*). Métricas en <a href="docs/results.json"><code>docs/results.json</code></a>.</sub>

---

## ¿Qué hace?

1. **Temperatura de superficie (LST)** — Landsat 8/9 Collection 2 L2, banda térmica, nubes enmascaradas con `QA_PIXEL`, mediana del período.
2. **Vegetación (NDVI)** — Sentinel-2 L2A en la misma grilla, enmascarado con `SCL`.
3. **Intensidad de isla de calor (SUHI)** — `LST − T_ref`, donde `T_ref` es la LST mediana de la vegetación densa (o un percentil, configurable).
4. **Micro-islas** — agregación a celdas de ~250 m y detección de clusters calientes con **Getis-Ord Gi\***.
5. **Contexto urbano (OSM)** — fracción construida, fracción verde y densidad vial por celda.
6. **Estaciones locales** — plugins para comparar con temperatura del aire (DMC, CSV, …).
7. **Mapas** — `folium` interactivo + PNG + GeoJSON + GeoTIFF.

```mermaid
flowchart LR
  Y[ciudad.yaml] --> L[Landsat 8/9 LST]
  Y --> S[Sentinel-2 NDVI]
  Y --> O[OpenStreetMap]
  Y --> E[Conectores estaciones]
  L & S --> U[SUHI = LST − T_ref]
  U --> G[Grilla 250 m + Gi*]
  O --> G
  G --> M[Mapa folium / PNG / GeoJSON]
  E --> M
```

Sin credenciales: los datos satelitales vienen de [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/) (STAC abierto).

## Inicio rápido

```bash
pip install git+https://github.com/Joaquincuevas/openuhi
openuhi cities                 # santiago, valparaiso, concepcion
openuhi run santiago -o output # → output/santiago/{map.html,map.png,cells.geojson,uhi.tif,summary.json}
```

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                       # SUHI medio, p95, máx., n° de micro-islas, área km²
res.cells.query("hotspot").head()      # celdas calientes con NDVI, % verde, % construido
res.save("output")
```

## Agrega tu ciudad (sin tocar código)

Crea `src/openuhi/cities/<tu_ciudad>.yaml` y abre un Pull Request:

```yaml
name: Lima
slug: lima
country: PE
bbox: [-77.15, -12.20, -76.90, -11.95]  # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32718                          # UTM local
period: {start: 2025-01-01, end: 2025-03-31}  # verano local
max_cloud: 20
analysis:
  grid_size: 250
  reference: {method: percentile, percentile: 10}  # ciudades áridas
```

Prueba local: `openuhi run ruta/a/lima.yaml`. Detalles en [CONTRIBUTING.md](CONTRIBUTING.md).

## Conecta estaciones locales (plugins)

```python
from openuhi.connectors import StationConnector, register

@register("mi_red")
class MiRed(StationConnector):
    description = "Red municipal de sensores"
    def fetch(self, bbox, start, end):
        df = ...  # columnas: station_id, lat, lon, time, air_temp_c
        return self.to_standard(df)
```

O publícalo como paquete independiente con un entry point `openuhi.connectors`. Incluidos: `csv`, `dmc` (Dirección Meteorológica de Chile; requiere `OPENUHI_DMC_USER` y `OPENUHI_DMC_TOKEN`).

## Hoja de ruta

- [x] **Fase 1 — Chile:** Santiago, Valparaíso, Concepción
- [ ] **Fase 2 — Latinoamérica:** ciudades vía PR de `.yaml`; conectores SINCA, SMN (AR), SENAMHI (PE)
- [ ] **Fase 3 — Global:** monitoreo periódico con GitHub Actions y GitHub Pages

## Método y limitaciones

- LST ≠ temperatura del aire: mide la superficie (techos, pavimento). Por eso los conectores de estaciones.
- Landsat pasa ~10:30 hora local; captura el calor diurno, no la isla nocturna.
- `T_ref` por vegetación densa es robusto en ciudades verdes; en ciudades áridas usar `percentile`.

## Licencia

MIT. Datos: USGS/NASA Landsat, ESA Copernicus Sentinel-2, © colaboradores de OpenStreetMap (ODbL).
