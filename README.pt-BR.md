<div align="center">

# 🌡️ OpenUHI

**Encontre as micro-ilhas de calor urbanas da sua cidade.**
Satélites abertos + OpenStreetMap → mapas de onde sua cidade esquenta mais e do que há ao redor.

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openuhi)](https://pypi.org/project/openuhi/)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Joaquincuevas/openuhi/blob/main/LICENSE)
[![Stars](https://img.shields.io/github/stars/Joaquincuevas/openuhi?style=flat)](https://github.com/Joaquincuevas/openuhi/stargazers)
[![Docs](https://img.shields.io/badge/docs-online-orange)](https://joaquincuevas.github.io/openuhi/)
[![good first issues](https://img.shields.io/github/issues/Joaquincuevas/openuhi/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/quickstart.ipynb)
[![Launch Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/Joaquincuevas/openuhi/main?labpath=examples%2Fquickstart.ipynb)

[English](https://github.com/Joaquincuevas/openuhi/blob/main/README.md) · [Español](https://github.com/Joaquincuevas/openuhi/blob/main/README.es.md) · **Português**

<a href="https://joaquincuevas.github.io/openuhi/gallery/"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/hero.gif" width="620" alt="Mapas de ilha de calor de superfície de Santiago, Valparaíso e Concepción"/></a>

**[Explore os mapas interativos →](https://joaquincuevas.github.io/openuhi/gallery/)**

</div>

## Sua primeira contribuição em 3 passos

1. **Escolha uma issue.** Pegue uma
   [issue `first-timers-only`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3Afirst-timers-only%20no%3Aassignee) sem responsável, comente *"I'd like to work on this"* e espere
   ser atribuído.
2. **Prepare o ambiente.** Faça fork e clone o repositório, e rode os três comandos do
   [CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md#preparar-el-entorno) (em espanhol), ou abra um
   [Codespace](https://codespaces.new/Joaquincuevas/openuhi) já configurado. Sem contas nem chaves de API.
3. **Envie.** Faça a mudança, rode `python -m pytest -q` (os testes rodam sem rede) e abra um pull
   request com `Closes #N`.

Não conhece o código? [Arquitetura](https://github.com/Joaquincuevas/openuhi/blob/main/docs/ARCHITECTURE.md) (em inglês) mostra os módulos e o fluxo de dados em uma
página.

## Por que importa

Entre 2000 e 2019, o calor causou cerca de 489 mil mortes por ano no mundo, e seus efeitos são piores
nas cidades por causa da ilha de calor urbana ([OMS](https://www.who.int/health-topics/heatwaves)). De dia, as áreas urbanas ficam cerca de
1 a 7 °F (aprox. 0,5–4 °C) mais quentes que o entorno ([EPA dos EUA](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). O OpenUHI mostra
*quais quarteirões* esquentam mais, para que árvores, sombra e telhados frios vão onde mais ajudam.

## Início rápido

```bash
pip install git+https://github.com/Joaquincuevas/openuhi
openuhi cities                      # concepcion, santiago, valparaiso
openuhi run valparaiso -o output    # → output/valparaiso/map.html
```

O OpenUHI ainda não está no PyPI: instale pelo GitHub (requer Python 3.11+ e git).

Sem contas nem chaves de API: as imagens vêm do
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/). Use `--no-osm` para um
primeiro teste mais rápido, sem OpenStreetMap.

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                    # mean, p95 and max SUHI, hotspot count and area
res.cells.query("hotspot").head()   # hot cells with NDVI, green and built fractions
res.save("output")                  # map.html, map.png, cells.geojson, uhi.tif, summary.json
```

## Cidades

| Cidade | País | SUHI urbano médio | Área de hotspots | Mapa | Config |
|---|---|---:|---:|---|---|
| Concepción | 🇨🇱 | 7.95 °C | 3.97 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/concepcion.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/concepcion.yaml) |
| Santiago | 🇨🇱 | 5.06 °C | 81.68 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/santiago.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/santiago.yaml) |
| Valparaíso | 🇨🇱 | 3.32 °C | 9.04 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/valparaiso.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/valparaiso.yaml) |
| **Sua cidade** | 🌎 | | | [adicione](#adicione-sua-cidade-em-5-minutos) | |

<sub>Verão 2024–25, Landsat 8/9. A temperatura de referência e a grade variam por cidade, então as
comparações entre cidades são apenas indicativas. Fonte:
[`docs/results.json`](https://github.com/Joaquincuevas/openuhi/blob/main/docs/results.json).</sub>

## Adicione sua cidade em 5 minutos

Não precisa de Python: uma cidade é um arquivo YAML.

**1.** Crie `src/openuhi/cities/<sua_cidade>.yaml`:

```yaml
name: São Paulo
slug: sao_paulo                          # igual ao nome do arquivo
country: BR
bbox: [-46.83, -23.72, -46.45, -23.45]   # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32723                          # zona UTM local
period: {start: 2024-12-15, end: 2025-03-15}   # verão local
max_cloud: 20
analysis:
  grid_size: 250
  reference: {method: green}
```

**2.** Teste (opcional, precisa de um clone local): `openuhi run src/openuhi/cities/sao_paulo.yaml --no-osm`

**3.** Abra um pull request. Guia completo:
[Add your city](https://joaquincuevas.github.io/openuhi/add-city/). Issues de cidades abertas:
[cidades](https://github.com/Joaquincuevas/openuhi/labels/ciudad).

## Como funciona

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

1. **Temperatura de superfície** do Landsat 8/9 Collection 2 L2, sem nuvens, mediana do período.
2. **Vegetação (NDVI)** do Sentinel-2 L2A na mesma grade.
3. **Cobertura do solo** do ESA WorldCover remove a água e define a malha urbana.
4. **Intensidade**: `SUHI = LST − T_ref`, com `T_ref` da vegetação densa ou de um percentil.
5. **Micro-ilhas**: células de ~250 m com aglomerados quentes significativos (Getis-Ord Gi\*), só urbanas.
6. **Contexto urbano** do OpenStreetMap: frações de edificação e de verde, densidade viária.

Detalhes em [Methodology](https://joaquincuevas.github.io/openuhi/methodology/).

## Estações meteorológicas locais

Os conectores adicionam temperatura do ar de redes locais. Incluídos: `csv` e `dmc` (Chile). Escreva o
seu como plugin:

```python
from openuhi.connectors import StationConnector, register

@register("my_network")
class MyNetwork(StationConnector):
    def fetch(self, bbox, start, end):
        df = ...  # columns: station_id, lat, lon, time, air_temp_c
        return self.to_standard(df)
```

## Limitações

- A temperatura de superfície **não** é a temperatura do ar: mede telhados e pavimento.
- O Landsat passa por volta das 10:30 hora local, então a ilha de calor noturna não é observada.
- Os resultados ainda não foram validados com estações
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Roteiro

Issues por pilar e marco: [ROADMAP.md](https://github.com/Joaquincuevas/openuhi/blob/main/ROADMAP.md).

## Contribua

Sua cidade não está no mapa? **Adicioná-la é um arquivo YAML.** Issues e PRs em português são bem-vindos.

- 🐣 [First-timers-only](https://github.com/Joaquincuevas/openuhi/labels/first-timers-only): seu primeiro PR open source.
- 🟢 [Good first issues](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue): cidades, traduções, testes.
- 📡 [Conectores de estações](https://github.com/Joaquincuevas/openuhi/labels/conector) · 🇧🇷 [INMET](https://github.com/Joaquincuevas/openuhi/issues/15)
- 📖 [Guia de contribuição](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md) · 💬 [Discussions](https://github.com/Joaquincuevas/openuhi/discussions)

Comente em uma issue e espere ser atribuído antes de começar (claim-first).

Se o OpenUHI for útil para você, uma ⭐ ajuda mais cidades a encontrá-lo.

Contribuidores: veja a [tabela no README](https://github.com/Joaquincuevas/openuhi/blob/main/README.md#contributors).

## Licença

MIT. Dados: USGS/NASA Landsat, ESA Copernicus Sentinel-2 e WorldCover, © colaboradores do OpenStreetMap
(ODbL).
