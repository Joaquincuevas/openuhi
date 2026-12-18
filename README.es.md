<div align="center">

# 🌡️ OpenUHI

**Encuentra las micro-islas de calor de tu ciudad.**
Satélites abiertos + OpenStreetMap → mapas de dónde tu ciudad se calienta más y qué hay alrededor.

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openuhi)](https://pypi.org/project/openuhi/)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Joaquincuevas/openuhi/blob/main/LICENSE)
[![Stars](https://img.shields.io/github/stars/Joaquincuevas/openuhi?style=flat)](https://github.com/Joaquincuevas/openuhi/stargazers)
[![Docs](https://img.shields.io/badge/docs-online-orange)](https://joaquincuevas.github.io/openuhi/)
[![good first issues](https://img.shields.io/github/issues/Joaquincuevas/openuhi/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/quickstart.ipynb)
[![Launch Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/Joaquincuevas/openuhi/main?labpath=examples%2Fquickstart.ipynb)

[English](https://github.com/Joaquincuevas/openuhi/blob/main/README.md) · **Español** · [Português](https://github.com/Joaquincuevas/openuhi/blob/main/README.pt-BR.md)

<a href="https://joaquincuevas.github.io/openuhi/gallery/"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/hero.gif" width="620" alt="Mapas de isla de calor superficial de Santiago, Valparaíso y Concepción"/></a>

**[Explora los mapas interactivos →](https://joaquincuevas.github.io/openuhi/gallery/)**

</div>

## Tu primera contribución en 3 pasos

1. **Elige un issue.** Toma un
   [issue `first-timers-only`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3Afirst-timers-only%20no%3Aassignee) sin asignar, comenta *"I'd like to work on this"* y espera a que
   te lo asignemos.
2. **Prepara el entorno.** Haz fork y clona el repo, y corre los tres comandos de
   [CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md#preparar-el-entorno), o abre un
   [Codespace](https://codespaces.new/Joaquincuevas/openuhi) ya configurado. Sin cuentas ni claves de API.
3. **Envíalo.** Haz el cambio, corre `python -m pytest -q` (los tests corren sin red) y abre un pull
   request con `Closes #N`.

¿No conoces el código? [Arquitectura](https://github.com/Joaquincuevas/openuhi/blob/main/docs/ARCHITECTURE.md) (en inglés) muestra los módulos y el flujo de datos en
una página.

## Por qué importa

Entre 2000 y 2019 el calor causó cerca de 489.000 muertes al año en el mundo, y sus efectos son peores
en las ciudades por la isla de calor urbana ([OMS](https://www.who.int/health-topics/heatwaves)). De día, las zonas urbanas están entre
1 y 7 °F (aprox. 0,5–4 °C) más calientes que su entorno ([EPA de EE. UU.](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). OpenUHI muestra
*qué manzanas* se calientan más, para que árboles, sombra y techos fríos vayan donde más ayudan.

## Inicio rápido

```bash
pip install git+https://github.com/Joaquincuevas/openuhi
openuhi cities                      # concepcion, santiago, valparaiso
openuhi run valparaiso -o output    # → output/valparaiso/map.html
```

OpenUHI aún no está en PyPI: se instala desde GitHub (requiere Python 3.11+ y git).

Sin cuentas ni claves: las imágenes vienen de
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/). Con `--no-osm` la primera
prueba es más rápida, sin OpenStreetMap.

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                    # SUHI medio, p95 y máx., n° y área de micro-islas
res.cells.query("hotspot").head()   # celdas calientes con NDVI, % verde y % construido
res.save("output")                  # map.html, map.png, cells.geojson, uhi.tif, summary.json
```

## Ciudades

| Ciudad | País | SUHI urbano medio | Área de micro-islas | Mapa | Config |
|---|---|---:|---:|---|---|
| Concepción | 🇨🇱 | 7.95 °C | 3.97 km² | [ver](https://joaquincuevas.github.io/openuhi/maps/concepcion.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/concepcion.yaml) |
| Santiago | 🇨🇱 | 5.06 °C | 81.68 km² | [ver](https://joaquincuevas.github.io/openuhi/maps/santiago.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/santiago.yaml) |
| Valparaíso | 🇨🇱 | 3.32 °C | 9.04 km² | [ver](https://joaquincuevas.github.io/openuhi/maps/valparaiso.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/valparaiso.yaml) |
| **Tu ciudad** | 🌎 | | | [agrégala](#agrega-tu-ciudad-en-5-minutos) | |

<sub>Verano 2024–25, Landsat 8/9. La referencia y la grilla cambian según la ciudad, así que las
comparaciones entre ciudades son solo indicativas. Fuente:
[`docs/results.json`](https://github.com/Joaquincuevas/openuhi/blob/main/docs/results.json).</sub>

## Agrega tu ciudad en 5 minutos

Sin escribir Python: una ciudad es un archivo YAML.

**1.** Crea `src/openuhi/cities/<tu_ciudad>.yaml`:

```yaml
name: Lima
slug: lima                               # igual al nombre del archivo
country: PE
bbox: [-77.15, -12.20, -76.90, -11.95]   # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32718                          # UTM local
period: {start: 2025-01-01, end: 2025-03-31}   # verano local
max_cloud: 20
analysis:
  grid_size: 250
  reference: {method: percentile, percentile: 10}   # ciudades áridas
```

**2.** Pruébalo (opcional, requiere clonar): `openuhi run src/openuhi/cities/lima.yaml --no-osm`

**3.** Abre un Pull Request. Guía completa:
[CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md). Ciudades pendientes:
[good first issues](https://github.com/Joaquincuevas/openuhi/labels/ciudad).

## Cómo funciona

```mermaid
flowchart LR
  Y[ciudad.yaml] --> L[Landsat 8/9 LST]
  Y --> S[Sentinel-2 NDVI]
  Y --> O[OpenStreetMap]
  Y --> W[ESA WorldCover]
  Y --> E[Conectores estaciones]
  L & S & W --> U[SUHI = LST − T_ref]
  U --> G[Grilla + Gi*]
  O --> G
  G --> M[Mapa folium / PNG / GeoJSON / GeoTIFF]
  E --> M
```

1. **Temperatura de superficie** de Landsat 8/9 Collection 2 L2, sin nubes, mediana del período.
2. **Vegetación (NDVI)** de Sentinel-2 L2A en la misma grilla.
3. **Cobertura** ESA WorldCover: quita el agua y define el tejido urbano.
4. **Intensidad**: `SUHI = LST − T_ref`, con `T_ref` desde vegetación densa o un percentil.
5. **Micro-islas**: celdas de ~250 m con clusters calientes significativos (Getis-Ord Gi\*), solo urbanas.
6. **Contexto urbano** de OpenStreetMap: fracción construida y verde, densidad vial.

Detalle en [Metodología](https://joaquincuevas.github.io/openuhi/methodology/) (en inglés).

## Estaciones locales

Los conectores suman temperatura del aire de redes locales. Incluidos: `csv` y `dmc` (Chile). Escribe
el tuyo como plugin:

```python
from openuhi.connectors import StationConnector, register

@register("mi_red")
class MiRed(StationConnector):
    def fetch(self, bbox, start, end):
        df = ...  # columnas: station_id, lat, lon, time, air_temp_c
        return self.to_standard(df)
```

## Limitaciones

- La temperatura de superficie **no** es la del aire: mide techos y pavimento.
- Landsat pasa cerca de las 10:30 hora local: no observa la isla de calor nocturna.
- Los resultados aún no se validan contra estaciones
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Hoja de ruta

- [x] **Fase 1, Chile:** Santiago, Valparaíso, Concepción
- [ ] **Fase 2, Latinoamérica:** más ciudades; conectores SINCA, SMN, SENAMHI e INMET
- [ ] **Fase 3, global:** monitoreo periódico

Issues por pilar y hito: [ROADMAP.md](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md).

## Contribuye

¿Tu ciudad no está en el mapa? **Agregarla es un archivo YAML.**

- 🐣 [First-timers-only](https://github.com/Joaquincuevas/openuhi/labels/first-timers-only): tu primer PR open source.
- 🟢 [Good first issues](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue): ciudades, traducciones, tests.
- 📡 [Conectores de estaciones](https://github.com/Joaquincuevas/openuhi/labels/conector).
- 🗺️ [Hoja de ruta](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md) · 💬 [Discussions](https://github.com/Joaquincuevas/openuhi/discussions) · 📖 [Guía de contribución](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md)

Comenta en un issue (`/take` basta) y un bot te lo asigna al instante si está libre (claim-first).

Si OpenUHI te sirve, ⭐ ayuda a que más ciudades lo encuentren.

## Contribuidores

<!-- ALL-CONTRIBUTORS-LIST:START - Do not remove or modify this section -->
<!-- prettier-ignore-start -->
<!-- markdownlint-disable -->
<table>
  <tbody>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Joaquincuevas"><img src="https://avatars.githubusercontent.com/u/104908303?v=4?s=80" width="80px;" alt="Joaquin Cuevas M."/><br /><sub><b>Joaquin Cuevas M.</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Joaquincuevas" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Joaquincuevas" title="Documentation">📖</a> <a href="#maintenance-Joaquincuevas" title="Maintenance">🚧</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Alberto7131"><img src="https://avatars.githubusercontent.com/u/175469031?v=4?s=80" width="80px;" alt="Alberto7131"/><br /><sub><b>Alberto7131</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Alberto7131" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/SamDevlab"><img src="https://avatars.githubusercontent.com/u/186682077?v=4?s=80" width="80px;" alt="SamDevlab"/><br /><sub><b>SamDevlab</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=SamDevlab" title="Tests">⚠️</a></td>
    </tr>
  </tbody>
</table>

<!-- markdownlint-restore -->
<!-- prettier-ignore-end -->
<!-- ALL-CONTRIBUTORS-LIST:END -->

## Cómo citar

Usa *Cite this repository* en GitHub, o revisa
[`CITATION.cff`](https://github.com/Joaquincuevas/openuhi/blob/main/CITATION.cff).

## Licencia

MIT. Datos: USGS/NASA Landsat, ESA Copernicus Sentinel-2 y WorldCover, © colaboradores de OpenStreetMap
(ODbL).
