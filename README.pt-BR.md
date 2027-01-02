<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/brand/banner-dark.svg"/>
  <img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/brand/banner-light.svg" width="100%" alt="OpenUHI"/>
</picture>

**Encontre as micro-ilhas de calor urbanas da sua cidade.**

Satélites abertos + OpenStreetMap → mapas de quais quarteirões esquentam mais e do que há ao redor.

[English](https://github.com/Joaquincuevas/openuhi/blob/main/README.md) · [Español](https://github.com/Joaquincuevas/openuhi/blob/main/README.es.md) · **Português**

[![CI](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml/badge.svg)](https://github.com/Joaquincuevas/openuhi/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openuhi?label=PyPI&color=3775a9)](https://pypi.org/project/openuhi/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3775a9)](https://pypi.org/project/openuhi/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Joaquincuevas/openuhi/blob/main/LICENSE)
[![good first issues](https://img.shields.io/github/issues/Joaquincuevas/openuhi/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee)

<a href="https://joaquincuevas.github.io/openuhi/gallery/"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/hero.gif" width="620" alt="Mapas de ilha de calor de superfície de Santiago, Cidade do México, Rio de Janeiro, Montevideo e Rosario"/></a>

**[Explore os mapas interativos](https://joaquincuevas.github.io/openuhi/gallery/)**

[Mapas](#cidades) · [Início rápido](#início-rápido) · [Contribua](#contribua) · [Como funciona](#como-funciona) · [Roteiro](#roteiro) · [Documentação](https://joaquincuevas.github.io/openuhi/)

</div>

## O que é o OpenUHI?

O OpenUHI é uma biblioteca e CLI em Python que transforma uma cidade, descrita em um arquivo YAML, em
um mapa da sua ilha de calor urbana de superfície. Combina temperatura de superfície do Landsat 8/9,
vegetação do Sentinel-2, cobertura do solo do ESA WorldCover e OpenStreetMap, e marca as células de
~250 m que formam aglomerados quentes estatisticamente significativos. Todos os dados são abertos: sem
contas nem chaves de API.

Para cada cidade você recebe:

| Arquivo | O que contém |
|---|---|
| `map.html` | Mapa interativo de intensidade de calor e hotspots |
| `map.png` | Mapa estático para relatórios |
| `cells.geojson` | Células com intensidade de calor, marcação de hotspot, NDVI e frações de verde e edificação |
| `uhi.tif` | Raster de intensidade de calor |
| `summary.json` | Intensidade média, p95 e máxima, número e área de hotspots |
| `uhi_night.tif` | Raster opcional de intensidade de calor noturna (MODIS 1 km, com `analysis.night.enabled: true`) |

## Por que importa

Entre 2000 e 2019, o calor causou cerca de 489 mil mortes por ano no mundo, e seus efeitos são piores
nas cidades por causa da ilha de calor urbana ([OMS](https://www.who.int/health-topics/heatwaves)). De dia, as áreas urbanas ficam cerca de
1 a 7 °F (aprox. 0,5–4 °C) mais quentes que o entorno ([EPA dos EUA](https://www.epa.gov/heatislands/learn-about-heat-island-effects)). O OpenUHI mostra
*quais quarteirões* esquentam mais, para que árvores, sombra e telhados frios vão onde mais ajudam.

## Cidades

As bordas pretas marcam os hotspots: grupos de células significativamente mais quentes que o resto da cidade.
Clique em um mapa para abrir a versão interativa.

<table>
  <tr>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/bogota.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/bogota.png" width="260" alt="Mapa de ilha de calor de superfície de Bogotá"/></a><br/><b>Bogotá</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/porto-alegre.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/porto-alegre.png" width="260" alt="Mapa de ilha de calor de superfície de Porto Alegre"/></a><br/><b>Porto Alegre</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/buenos_aires.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/buenos_aires.png" width="260" alt="Mapa de ilha de calor de superfície de Buenos Aires"/></a><br/><b>Buenos Aires</b></td>
  </tr>
  <tr>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/belo_horizonte.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/belo_horizonte.png" width="260" alt="Mapa de ilha de calor de superfície de Belo Horizonte"/></a><br/><b>Belo Horizonte</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/recife.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/recife.png" width="260" alt="Mapa de ilha de calor de superfície de Recife"/></a><br/><b>Recife</b></td>
    <td align="center" width="33%"><a href="https://joaquincuevas.github.io/openuhi/maps/valparaiso.html"><img src="https://raw.githubusercontent.com/Joaquincuevas/openuhi/main/docs/img/valparaiso.png" width="260" alt="Mapa de ilha de calor de superfície de Valparaíso"/></a><br/><b>Valparaíso</b></td>
  </tr>
</table>

<details>
<summary><b>Resultados das 15 cidades</b></summary>

| Cidade | País | SUHI urbano médio | Área de hotspots | Mapa | Config |
|---|---|---:|---:|---|---|
| Belo Horizonte | 🇧🇷 Brasil | 4,75 °C | 45,39 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/belo_horizonte.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/belo_horizonte.yaml) |
| Bogotá | 🇨🇴 Colômbia | 6,71 °C | 58,35 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/bogota.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/bogota.yaml) |
| Buenos Aires | 🇦🇷 Argentina | 1,11 °C | 46,54 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/buenos_aires.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/buenos_aires.yaml) |
| Ciudad de México | 🇲🇽 México | 6,39 °C | 132,25 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/cdmx.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/cdmx.yaml) |
| Concepción | 🇨🇱 Chile | 7,92 °C | 9,73 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/concepcion.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/concepcion.yaml) |
| Córdoba | 🇦🇷 Argentina | 1,28 °C | 27,30 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/cordoba.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/cordoba.yaml) |
| Montevideo | 🇺🇾 Uruguai | 2,60 °C | 35,19 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/montevideo.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/montevideo.yaml) |
| Porto Alegre | 🇧🇷 Brasil | 6,96 °C | 29,43 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/porto-alegre.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/porto-alegre.yaml) |
| Quito | 🇪🇨 Equador | 6,93 °C | 55,07 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/quito.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/quito.yaml) |
| Recife | 🇧🇷 Brasil | 7,74 °C | 18,55 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/recife.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/recife.yaml) |
| Rio de Janeiro | 🇧🇷 Brasil | 8,12 °C | 51,84 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/rio_de_janeiro.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/rio_de_janeiro.yaml) |
| Rosario | 🇦🇷 Argentina | 1,23 °C | 18,09 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/rosario.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/rosario.yaml) |
| Santiago | 🇨🇱 Chile | 3,90 °C | 87,21 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/santiago.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/santiago.yaml) |
| São Paulo | 🇧🇷 Brasil | 6,14 °C | 131,10 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/sao_paulo.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/sao_paulo.yaml) |
| Valparaíso | 🇨🇱 Chile | 3,04 °C | 10,32 km² | [abrir](https://joaquincuevas.github.io/openuhi/maps/valparaiso.html) | [YAML](https://github.com/Joaquincuevas/openuhi/blob/main/src/openuhi/cities/valparaiso.yaml) |
| **Sua cidade** | 🌎 | | | [adicione](#adicione-sua-cidade-em-5-minutos) | |

</details>

<sub>Última temporada concluída de cada cidade (datas em `docs/results.json`), Landsat 8/9. Cerca de metade de Concepción é
[estimada](https://joaquincuevas.github.io/openuhi/methodology/#1-land-surface-temperature-lst) (em inglês): o produto do satélite tem uma lacuna ali. A temperatura de referência e a grade variam por cidade, então as
comparações entre cidades são apenas indicativas. Fonte:
[`docs/results.json`](https://github.com/Joaquincuevas/openuhi/blob/main/docs/results.json).</sub>

## Início rápido

```bash
pip install openuhi
openuhi cities                      # cidades incluídas: slug, país, nome
openuhi run valparaiso -o output    # → output/valparaiso/map.html
```

Requer Python 3.11+. As imagens vêm do
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/); use `--no-osm` para um
primeiro teste mais rápido, sem OpenStreetMap.

```python
from openuhi import load_city
from openuhi.pipeline import run

res = run(load_city("valparaiso"))
print(res.stats)                    # SUHI média, p95 e máxima, número e área de hotspots
res.cells.query("hotspot").head()   # células quentes com NDVI e frações de verde e edificação
res.save("output")                  # map.html, map.png, cells.geojson, uhi.tif, summary.json
```

No navegador, faça o mapa da sua cidade:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)

Ou siga o exemplo de Valparaíso:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/quickstart.ipynb)

O Colab pede uma conta gratuita do Google.

## Contribua

Sua cidade não está no mapa? **Adicioná-la é um arquivo YAML.** Os testes rodam sem rede, sem contas
nem chaves de API. Issues e PRs em português são bem-vindos.

| Você quer | Comece aqui |
|---|---|
| **Colocar sua cidade no mapa**, sem instalar nada | [Adicione pelo navegador](https://joaquincuevas.github.io/openuhi/first-contribution/) (guia em inglês): um arquivo YAML, e o pull request desenha o seu mapa |
| **Fazer sua primeira mudança de código ou documentação** | [Issues `good first issue` livres](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee): comente `/take` e um bot a atribui a você |
| **Conectar estações meteorológicas locais** | [Issues de conectores](https://github.com/Joaquincuevas/openuhi/labels/conector), como o [INMET](https://github.com/Joaquincuevas/openuhi/issues/15) |
| **Perguntar ou propor uma ideia** | [Discussions](https://github.com/Joaquincuevas/openuhi/discussions) |

### Pegue uma issue em três passos

1. **Escolha uma issue.** Comente *"I'd like to work on this"* (ou `/take`) em uma
   [`good first issue`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee) livre e um
   bot a atribui a você (claim-first). Primeiro PR open source? Comece por
   [`first-timers-only`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3Afirst-timers-only%20no%3Aassignee).
2. **Prepare o ambiente.** Faça fork e clone, e rode os três comandos do
   [CONTRIBUTING](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.pt-BR.md#preparar-o-ambiente),
   ou abra um [Codespace](https://codespaces.new/Joaquincuevas/openuhi) já configurado.
3. **Envie.** Rode `python -m pytest -q` e abra um pull request com `Closes #N`.

Mais detalhes no [guia de contribuição](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.pt-BR.md).

### Adicione sua cidade em 5 minutos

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

**3.** Abra um pull request. Guia completo: [Adicione sua cidade](https://joaquincuevas.github.io/openuhi/add-city.pt-BR/).
Cidades esperando alguém: [issues `ciudad`](https://github.com/Joaquincuevas/openuhi/labels/ciudad).

Se o OpenUHI for útil para você, uma ⭐ ajuda mais cidades a encontrá-lo.

## Como funciona

```mermaid
flowchart LR
  Y[city.yaml] --> L[Landsat 8/9 LST]
  Y --> S[Sentinel-2 NDVI]
  Y --> O[OpenStreetMap]
  Y --> W[ESA WorldCover]
  Y --> E[Conectores de estações]
  L & S & W --> U[SUHI = LST − T_ref]
  U --> G[Grade + Gi*]
  O --> G
  G --> M[mapa folium / PNG / GeoJSON / GeoTIFF]
  E --> M
```

1. **Temperatura de superfície** do Landsat 8/9 Collection 2 L2, sem nuvens, mediana do período.
2. **Vegetação (NDVI)** do Sentinel-2 L2A na mesma grade.
3. **Cobertura do solo** do ESA WorldCover remove a água e define a malha urbana.
4. **Intensidade**: `SUHI = LST − T_ref`, com `T_ref` da vegetação densa ou de um percentil.
5. **Micro-ilhas**: células de ~250 m com aglomerados quentes significativos (Getis-Ord Gi\*), só urbanas.
6. **Contexto urbano** do OpenStreetMap: frações de edificação e de verde, densidade viária.

Detalhes em [Methodology](https://joaquincuevas.github.io/openuhi/methodology/) e
[Arquitetura](https://github.com/Joaquincuevas/openuhi/blob/main/docs/ARCHITECTURE.md) (em inglês).

### Estações meteorológicas locais

Os conectores adicionam temperatura do ar de redes locais. Incluídos: `csv` e `dmc` (Chile). Escreva o
seu como plugin:

```python
from openuhi.connectors import StationConnector, register

@register("minha_rede")
class MinhaRede(StationConnector):
    def fetch(self, bbox, start, end):
        df = ...  # colunas: station_id, lat, lon, time, air_temp_c
        return self.to_standard(df)
```

## Limitações

- A temperatura de superfície **não** é a temperatura do ar: mede telhados e pavimento.
- O Landsat passa no meio da manhã, então o mapa padrão mostra apenas o calor diurno. Uma camada noturna
  opcional de MODIS a 1 km (Aqua por padrão, Terra opcional; desativada por padrão) mostra um padrão noturno
  em escala de bairro.
- Os resultados ainda não foram validados com estações
  ([#29](https://github.com/Joaquincuevas/openuhi/issues/29)).

## Roteiro

| Marco | Status | O que inclui |
|---|---|---|
| Fase 1, Chile | Concluída | Santiago, Valparaíso, Concepción |
| [v0.2.0](https://github.com/Joaquincuevas/openuhi/milestone/3) | Em andamento | CLI mais amigável, mais testes |
| [Fase 2, América Latina](https://github.com/Joaquincuevas/openuhi/milestone/1) | Em andamento | Mais cidades; conectores SINCA, SMN, SENAMHI, INMET e outros |
| [Fase 3, global](https://github.com/Joaquincuevas/openuhi/milestone/2) | Planejada | Monitoramento periódico, galeria automática, novas fontes |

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

## Como citar

Use *Cite this repository* no GitHub, ou veja
[`CITATION.cff`](https://github.com/Joaquincuevas/openuhi/blob/main/CITATION.cff).

## Licença

MIT. Dados: USGS/NASA Landsat, NASA MODIS LST v6.1, ESA Copernicus Sentinel-2 e WorldCover, © colaboradores do OpenStreetMap
(ODbL).
