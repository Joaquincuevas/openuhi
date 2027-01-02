<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/brand/banner-dark.svg"/>
  <img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/brand/banner-light.svg" width="100%" alt="OpenUHI"/>
</picture>

**Encuentra las micro-islas de calor de tu ciudad.**

Satélites abiertos + OpenStreetMap → mapas de qué manzanas se calientan más y qué hay alrededor.

[English](https://github.com/Joaquincuevas/openuhi/blob/main/README.md) · **Español** · [Português](https://github.com/Joaquincuevas/openuhi/blob/main/README.pt-BR.md)

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openuhi?label=PyPI&color=3775a9)](https://pypi.org/project/openuhi/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3775a9)](https://pypi.org/project/openuhi/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Joaquincuevas/openuhi/blob/main/LICENSE)
[![good first issues](https://img.shields.io/github/issues/Joaquincuevas/openuhi/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee)

<a href="https://joaquincuevas.github.io/openuhi/gallery/"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/hero.gif" width="620" alt="Mapas de isla de calor superficial de Santiago, Ciudad de México, Rio de Janeiro, Montevideo y Rosario"/></a>

**[Explora los mapas interactivos](https://joaquincuevas.github.io/openuhi/gallery/)**

[Mapas](#ciudades) · [Inicio rápido](#inicio-rápido) · [Contribuye](#contribuye) · [Cómo funciona](#cómo-funciona) · [Hoja de ruta](#hoja-de-ruta) · [Documentación](https://joaquincuevas.github.io/openuhi/)

</div>

## ¿Qué es OpenUHI?

OpenUHI es una librería y CLI de Python que convierte una ciudad, descrita en un archivo YAML, en un
mapa de su isla de calor urbana superficial. Combina temperatura superficial de Landsat 8/9,
vegetación de Sentinel-2, cobertura de suelo de ESA WorldCover y OpenStreetMap, y marca las celdas de
~250 m que forman clusters calientes estadísticamente significativos. Todos los datos son abiertos:
sin cuentas ni claves de API.

Por cada ciudad obtienes:

| Archivo | Qué contiene |
|---|---|
| `map.html` | Mapa interactivo de intensidad de calor y hotspots |
| `map.png` | Mapa estático para informes |
| `cells.geojson` | Celdas con intensidad de calor, marca de hotspot, NDVI y fracciones verde y construida |
| `uhi.tif` | Ráster de intensidad de calor |
| `summary.json` | Intensidad media, p95 y máxima, cantidad y área de hotspots |
| `uhi_night.tif` | Ráster opcional de intensidad de calor nocturna (MODIS 1 km, con `analysis.night.enabled: true`) |

## Por qué importa

Entre 2000 y 2019 el calor causó cerca de 489.000 muertes al año en el mundo, y sus efectos son peores
en las ciudades por la isla de calor urbana ([OMS](https://www.who.int/health-topics/heatwaves)). De día, las zonas urbanas están entre
1 y 7 °F (aprox. 0,5–4 °C) más calientes que su entorno ([EPA de EE. UU.](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). OpenUHI muestra
*qué manzanas* se calientan más, para que árboles, sombra y techos fríos vayan donde más ayudan.

## Ciudades

Los bordes negros marcan los hotspots: grupos de celdas significativamente más calientes que el resto de la ciudad.
Haz clic en un mapa para abrir la versión interactiva.

<table>
  <tr>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/bogota.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/bogota.png" width="260" alt="Mapa de isla de calor superficial de Bogotá"/></a><br/><b>Bogotá</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/porto-alegre.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/porto-alegre.png" width="260" alt="Mapa de isla de calor superficial de Porto Alegre"/></a><br/><b>Porto Alegre</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/buenos_aires.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/buenos_aires.png" width="260" alt="Mapa de isla de calor superficial de Buenos Aires"/></a><br/><b>Buenos Aires</b></td>
  </tr>
  <tr>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/belo_horizonte.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/belo_horizonte.png" width="260" alt="Mapa de isla de calor superficial de Belo Horizonte"/></a><br/><b>Belo Horizonte</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/recife.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/recife.png" width="260" alt="Mapa de isla de calor superficial de Recife"/></a><br/><b>Recife</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/valparaiso.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/valparaiso.png" width="260" alt="Mapa de isla de calor superficial de Valparaíso"/></a><br/><b>Valparaíso</b></td>
  </tr>
</table>

<details>
<summary><b>Resultados de las 15 ciudades</b></summary>

| Ciudad | País | SUHI urbana media | Área de hotspots | Mapa | Config |
|---|---|---:|---:|---|---|
| Belo Horizonte | 🇧🇷 Brasil | 4,75 °C | 45,39 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/belo_horizonte.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/belo_horizonte.yaml) |
| Bogotá | 🇨🇴 Colombia | 6,71 °C | 58,35 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/bogota.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/bogota.yaml) |
| Buenos Aires | 🇦🇷 Argentina | 1,11 °C | 46,54 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/buenos_aires.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/buenos_aires.yaml) |
| Ciudad de México | 🇲🇽 México | 6,39 °C | 132,25 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/cdmx.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/cdmx.yaml) |
| Concepción | 🇨🇱 Chile | 7,92 °C | 9,73 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/concepcion.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/concepcion.yaml) |
| Córdoba | 🇦🇷 Argentina | 1,28 °C | 27,30 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/cordoba.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/cordoba.yaml) |
| Montevideo | 🇺🇾 Uruguay | 2,60 °C | 35,19 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/montevideo.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/montevideo.yaml) |
| Porto Alegre | 🇧🇷 Brasil | 6,96 °C | 29,43 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/porto-alegre.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/porto-alegre.yaml) |
| Quito | 🇪🇨 Ecuador | 6,93 °C | 55,07 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/quito.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/quito.yaml) |
| Recife | 🇧🇷 Brasil | 7,74 °C | 18,55 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/recife.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/recife.yaml) |
| Rio de Janeiro | 🇧🇷 Brasil | 8,12 °C | 51,84 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/rio_de_janeiro.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/rio_de_janeiro.yaml) |
| Rosario | 🇦🇷 Argentina | 1,23 °C | 18,09 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/rosario.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/rosario.yaml) |
| Santiago | 🇨🇱 Chile | 3,90 °C | 87,21 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/santiago.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/santiago.yaml) |
| São Paulo | 🇧🇷 Brasil | 6,14 °C | 131,10 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/sao_paulo.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/sao_paulo.yaml) |
| Valparaíso | 🇨🇱 Chile | 3,04 °C | 10,32 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/valparaiso.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/valparaiso.yaml) |
| **Tu ciudad** | 🌎 | | | [agrégala](#agrega-tu-ciudad-en-5-minutos) | |

</details>

<sub>Última temporada terminada de cada ciudad (fechas en `docs/results.json`), Landsat 8/9. Cerca de la mitad de Concepción es
[estimada](https://joaquincuevas.github.io/openuhi/methodology/#1-land-surface-temperature-lst) (en inglés): el producto satelital tiene un vacío ahí. La temperatura de referencia y la grilla difieren por ciudad, así
que comparar ciudades es solo indicativo. Fuente:
[`docs/results.json`](https://github.com/Joaquincuevas/openuhi/blob/main/docs/results.json).</sub>

## Inicio rápido

```bash
pip install openuhi
openuhi cities                      # ciudades incluidas: slug, país, nombre
openuhi run valparaiso -o output    # → output/valparaiso/map.html
```

Necesita Python 3.11+. Las imágenes vienen de
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/); agrega `--no-osm` para una
primera corrida más rápida sin OpenStreetMap.

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                    # SUHI media, p95 y máxima, cantidad y área de hotspots
res.cells.query("hotspot").head()   # celdas calientes con NDVI y fracciones verde y construida
res.save("output")                  # map.html, map.png, cells.geojson, uhi.tif, summary.json
```

En el navegador, haz el mapa de tu ciudad:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)

O sigue el ejemplo de Valparaíso:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/quickstart.ipynb)

Colab pide una cuenta gratuita de Google.

### Ejemplos

- [Comparar ciudades](https://github.com/Joaquincuevas/openuhi/blob/main/examples/compare_cities.ipynb) con los resultados publicados de OpenUHI, sin conexión.

## Contribuye

¿Tu ciudad no está en el mapa? **Agregarla es un archivo YAML.** Los tests corren sin red, sin cuentas
ni claves de API.

| Quieres | Empieza aquí |
|---|---|
| **Poner tu ciudad en el mapa**, sin instalar nada | [Agrégala desde el navegador](https://joaquincuevas.github.io/openuhi/first-contribution/) (guía en inglés): un archivo YAML, y el pull request dibuja tu mapa |
| **Hacer tu primer cambio de código o documentación** | [Issues `good first issue` libres](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee): comenta `/take` y un bot te lo asigna |
| **Conectar estaciones meteorológicas locales** | [Issues de conectores](https://github.com/Joaquincuevas/openuhi/labels/conector) |
| **Preguntar o proponer una idea** | [Discussions](https://github.com/Joaquincuevas/openuhi/discussions) |

### Toma un issue en tres pasos

1. **Elige un issue.** Comenta *"I'd like to work on this"* (o `/take`) en un
   [`good first issue`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee) libre y un
   bot te lo asigna (claim-first). ¿Tu primer PR open source? Parte por
   [`first-timers-only`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3Afirst-timers-only%20no%3Aassignee).
2. **Prepara el entorno.** Haz fork y clona, y corre los tres comandos de
   [CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md#preparar-el-entorno),
   o abre un [Codespace](https://codespaces.new/Joaquincuevas/openuhi) ya configurado.
3. **Envíalo.** Corre `python -m pytest -q` y abre un pull request con `Closes #N`.

Más detalle en la [guía de contribución](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md).

### Agrega tu ciudad en 5 minutos

No necesitas saber Python: una ciudad es un archivo YAML.

**1.** Crea `src/openuhi/cities/<tu_ciudad>.yaml`:

```yaml
name: Lima
slug: lima                               # igual al nombre del archivo
country: PE
bbox: [-77.15, -12.20, -76.90, -11.95]   # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32718                          # zona UTM local
period: {start: 2025-01-01, end: 2025-03-31}   # verano local
max_cloud: 20
analysis:
  grid_size: 250
  reference: {method: percentile, percentile: 10}   # ciudades áridas
```

**2.** Pruébalo (opcional, necesita un clon local): `openuhi run src/openuhi/cities/lima.yaml --no-osm`

**3.** Abre un pull request. Guía completa: [Agrega tu ciudad](https://joaquincuevas.github.io/openuhi/add-city.es/).
Ciudades esperando a alguien: [issues `ciudad`](https://github.com/Joaquincuevas/openuhi/labels/ciudad).

Si OpenUHI te sirve, una ⭐ ayuda a que más ciudades lo encuentren.

## Cómo funciona

```mermaid
flowchart LR
  Y[city.yaml] --> L[Landsat 8/9 LST]
  Y --> S[Sentinel-2 NDVI]
  Y --> O[OpenStreetMap]
  Y --> W[ESA WorldCover]
  Y --> E[Conectores de estaciones]
  L & S & W --> U[SUHI = LST − T_ref]
  U --> G[Grilla + Gi*]
  O --> G
  G --> M[mapa folium / PNG / GeoJSON / GeoTIFF]
  E --> M
```

1. **Temperatura superficial** de Landsat 8/9 Collection 2 L2, sin nubes, mediana del período.
2. **Vegetación (NDVI)** de Sentinel-2 L2A en la misma grilla.
3. **Cobertura de suelo** de ESA WorldCover: quita el agua y define la trama urbana.
4. **Intensidad**: `SUHI = LST − T_ref`, con `T_ref` de vegetación densa o de un percentil.
5. **Micro-islas**: celdas de ~250 m con clusters calientes significativos (Getis-Ord Gi\*), solo celdas urbanas.
6. **Contexto urbano** de OpenStreetMap: fracción construida y verde, densidad de calles.

Detalles en [Metodología](https://joaquincuevas.github.io/openuhi/methodology/) y
[Arquitectura](https://github.com/Joaquincuevas/openuhi/blob/main/docs/ARCHITECTURE.md) (en inglés).

### Estaciones locales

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

- La temperatura superficial **no** es temperatura del aire: mide techos y pavimento.
- Landsat pasa a media mañana, así que el mapa por defecto muestra solo el calor diurno. Una capa nocturna
  opcional de MODIS a 1 km (Aqua por defecto, Terra opcional; desactivada por defecto) muestra un patrón
  nocturno de escala de barrio.
- Los resultados aún no se validan con estaciones
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Hoja de ruta

| Hito | Estado | Qué incluye |
|---|---|---|
| Fase 1, Chile | Lista | Santiago, Valparaíso, Concepción |
| [v0.2.0](https://github.com/Joaquincuevas/openuhi/milestone/3) | En curso | CLI más amable, más tests |
| [Fase 2, Latinoamérica](https://github.com/Joaquincuevas/openuhi/milestone/1) | En curso | Más ciudades; conectores SINCA, SMN, SENAMHI, INMET y otros |
| [Fase 3, global](https://github.com/Joaquincuevas/openuhi/milestone/2) | Planificada | Monitoreo periódico, galería automática, nuevas fuentes |

Issues por pilar: [ROADMAP.md](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md).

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
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/h55n"><img src="https://avatars.githubusercontent.com/u/144530465?v=4?s=80" width="80px;" alt="h55n"/><br /><sub><b>h55n</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=h55n" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/SUP-18"><img src="https://avatars.githubusercontent.com/u/276301088?v=4?s=80" width="80px;" alt="SUP-18"/><br /><sub><b>SUP-18</b></sub></a><br /><a href="#infra-SUP-18" title="Infrastructure (Hosting, Build-Tools, etc)">🚇</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/bhumika-231206"><img src="https://avatars.githubusercontent.com/u/351443745?v=4?s=80" width="80px;" alt="bhumika-231206"/><br /><sub><b>bhumika-231206</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=bhumika-231206" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=bhumika-231206" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Terru03"><img src="https://avatars.githubusercontent.com/u/40764258?v=4?s=80" width="80px;" alt="Terru03"/><br /><sub><b>Terru03</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Terru03" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Terru03" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/exitliqllm"><img src="https://avatars.githubusercontent.com/u/350709677?v=4?s=80" width="80px;" alt="exitliqllm"/><br /><sub><b>exitliqllm</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=exitliqllm" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/viswasdumpala98-sketch"><img src="https://avatars.githubusercontent.com/u/227645599?v=4?s=80" width="80px;" alt="viswasdumpala98-sketch"/><br /><sub><b>viswasdumpala98-sketch</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=viswasdumpala98-sketch" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=viswasdumpala98-sketch" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/rajvveer"><img src="https://avatars.githubusercontent.com/u/121601167?v=4?s=80" width="80px;" alt="rajvveer"/><br /><sub><b>rajvveer</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=rajvveer" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/gardemia-desing"><img src="https://avatars.githubusercontent.com/u/73251899?v=4?s=80" width="80px;" alt="gardemia-desing"/><br /><sub><b>gardemia-desing</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=gardemia-desing" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/ismoilovmuhammadaziz59-dotcom"><img src="https://avatars.githubusercontent.com/u/368949063?v=4?s=80" width="80px;" alt="ismoilovmuhammadaziz59-dotcom"/><br /><sub><b>ismoilovmuhammadaziz59-dotcom</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=ismoilovmuhammadaziz59-dotcom" title="Documentation">📖</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Kartikey22196"><img src="https://avatars.githubusercontent.com/u/266803699?v=4?s=80" width="80px;" alt="Kartikey22196"/><br /><sub><b>Kartikey22196</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Kartikey22196" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Kartikey22196" title="Documentation">📖</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Kartikey22196" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Mahdere2"><img src="https://avatars.githubusercontent.com/u/120842516?v=4?s=80" width="80px;" alt="Mahdere2"/><br /><sub><b>Mahdere2</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Mahdere2" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Mahdere2" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/leofratu"><img src="https://avatars.githubusercontent.com/u/181772404?v=4?s=80" width="80px;" alt="leofratu"/><br /><sub><b>leofratu</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=leofratu" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=leofratu" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Shreshtha-ai"><img src="https://avatars.githubusercontent.com/u/228975801?v=4?s=80" width="80px;" alt="Shreshtha-ai"/><br /><sub><b>Shreshtha-ai</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Shreshtha-ai" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Shreshtha-ai" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/CODEwthJit"><img src="https://avatars.githubusercontent.com/u/199438642?v=4?s=80" width="80px;" alt="CODEwthJit"/><br /><sub><b>CODEwthJit</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=CODEwthJit" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=CODEwthJit" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/xingyueweiwei"><img src="https://avatars.githubusercontent.com/u/329614481?v=4?s=80" width="80px;" alt="xingyueweiwei"/><br /><sub><b>xingyueweiwei</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=xingyueweiwei" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=xingyueweiwei" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/flaviomartil"><img src="https://avatars.githubusercontent.com/u/60192455?v=4?s=80" width="80px;" alt="flaviomartil"/><br /><sub><b>flaviomartil</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=flaviomartil" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=flaviomartil" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Sunny77711"><img src="https://avatars.githubusercontent.com/u/182663603?v=4?s=80" width="80px;" alt="Sunny77711"/><br /><sub><b>Sunny77711</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Sunny77711" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/guirbmuller"><img src="https://avatars.githubusercontent.com/u/72175592?v=4?s=80" width="80px;" alt="guirbmuller"/><br /><sub><b>guirbmuller</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=guirbmuller" title="Data">🔣</a> <a href="https://github.com/Joaquincuevas/openuhi/issues?q=author%3Aguirbmuller" title="Bug reports">🐛</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/diosmentiras"><img src="https://avatars.githubusercontent.com/u/98366599?v=4?s=80" width="80px;" alt="diosmentiras"/><br /><sub><b>diosmentiras</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=diosmentiras" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=diosmentiras" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/CandiceLuo123"><img src="https://avatars.githubusercontent.com/u/275019566?v=4?s=80" width="80px;" alt="CandiceLuo123"/><br /><sub><b>CandiceLuo123</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=CandiceLuo123" title="Code">💻</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/naullukose"><img src="https://avatars.githubusercontent.com/u/13185704?v=4?s=80" width="80px;" alt="naullukose"/><br /><sub><b>naullukose</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=naullukose" title="Documentation">📖</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?v=4?s=80" width="80px;" alt="techkayacodes"/><br /><sub><b>techkayacodes</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=techkayacodes" title="Code">💻</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/pranjalkandwal"><img src="https://avatars.githubusercontent.com/u/220154576?v=4?s=80" width="80px;" alt="pranjalkandwal"/><br /><sub><b>pranjalkandwal</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=pranjalkandwal" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=pranjalkandwal" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Wareeday"><img src="https://avatars.githubusercontent.com/u/174584195?v=4?s=80" width="80px;" alt="Wareeday"/><br /><sub><b>Wareeday</b></sub></a><br /><a href="#infra-Wareeday" title="Infrastructure (Hosting, Build-Tools, etc)">🚇</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/SHOOP111"><img src="https://avatars.githubusercontent.com/u/223342281?v=4?s=80" width="80px;" alt="SHOOP111"/><br /><sub><b>SHOOP111</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=SHOOP111" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=SHOOP111" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/nentopro-eng"><img src="https://avatars.githubusercontent.com/u/238826850?v=4?s=80" width="80px;" alt="nentopro-eng"/><br /><sub><b>nentopro-eng</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=nentopro-eng" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/wuqi296441342"><img src="https://avatars.githubusercontent.com/u/275721244?v=4?s=80" width="80px;" alt="wuqi296441342"/><br /><sub><b>wuqi296441342</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=wuqi296441342" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=wuqi296441342" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/4onv"><img src="https://avatars.githubusercontent.com/u/191935524?v=4?s=80" width="80px;" alt="4onv"/><br /><sub><b>4onv</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=4onv" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=4onv" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/77sorryz"><img src="https://avatars.githubusercontent.com/u/166657404?v=4?s=80" width="80px;" alt="77sorryz"/><br /><sub><b>77sorryz</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=77sorryz" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=77sorryz" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/lewis-hue"><img src="https://avatars.githubusercontent.com/u/177884159?v=4?s=80" width="80px;" alt="lewis-hue"/><br /><sub><b>lewis-hue</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=lewis-hue" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=lewis-hue" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/mydraa"><img src="https://avatars.githubusercontent.com/u/111710068?v=4?s=80" width="80px;" alt="mydraa"/><br /><sub><b>mydraa</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=mydraa" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=mydraa" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Piyushambhore"><img src="https://avatars.githubusercontent.com/u/212102830?v=4?s=80" width="80px;" alt="Piyushambhore"/><br /><sub><b>Piyushambhore</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Piyushambhore" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Piyushambhore" title="Tests">⚠️</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Alabsgold"><img src="https://avatars.githubusercontent.com/u/155645248?v=4?s=80" width="80px;" alt="Alabsgold"/><br /><sub><b>Alabsgold</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Alabsgold" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Alabsgold" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/DushsK"><img src="https://avatars.githubusercontent.com/u/166026583?v=4?s=80" width="80px;" alt="DushsK"/><br /><sub><b>DushsK</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=DushsK" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=DushsK" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/haseemajaz"><img src="https://avatars.githubusercontent.com/u/41672065?v=4?s=80" width="80px;" alt="haseemajaz"/><br /><sub><b>haseemajaz</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=haseemajaz" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=haseemajaz" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/pxlxn"><img src="https://avatars.githubusercontent.com/u/155485943?v=4?s=80" width="80px;" alt="pxlxn"/><br /><sub><b>pxlxn</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=pxlxn" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=pxlxn" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Hardik-droid"><img src="https://avatars.githubusercontent.com/u/222851260?v=4?s=80" width="80px;" alt="Hardik-droid"/><br /><sub><b>Hardik-droid</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Hardik-droid" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Hardik-droid" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Imraanabdalla"><img src="https://avatars.githubusercontent.com/u/216783954?v=4?s=80" width="80px;" alt="Imraanabdalla"/><br /><sub><b>Imraanabdalla</b></sub></a><br /><a href="https://github.com/Joaquincuevas/openuhi/commits?author=Imraanabdalla" title="Code">💻</a> <a href="https://github.com/Joaquincuevas/openuhi/commits?author=Imraanabdalla" title="Tests">⚠️</a></td>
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

MIT. Datos: USGS/NASA Landsat, NASA MODIS LST v6.1, ESA Copernicus Sentinel-2 y WorldCover, © colaboradores de OpenStreetMap
(ODbL).
