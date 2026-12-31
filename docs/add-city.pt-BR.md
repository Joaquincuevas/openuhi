---
description: "Adicione uma cidade aos mapas de ilhas de calor do OpenUHI com um arquivo YAML que indica a área, a zona UTM, o verão local e a referência de temperatura."
---

# Adicione sua cidade

[English](add-city.md) · [Español](add-city.es.md) · **Português**

Cada cidade é definida em um arquivo YAML. Você pode adicioná-la sem alterar o código.

**Opção para gerar o YAML no navegador.** Informe o nome da cidade neste notebook.
Ele identifica os limites da área e a zona UTM, gera o mapa e grava o arquivo.
Depois, vá para o [passo 4](#4-abra-o-pull-request).

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)

Para usar o Colab, você precisa de uma conta gratuita do Google.

## 1. Crie o arquivo

`src/openuhi/cities/<slug>.yaml`

```yaml
name: Lima
slug: lima                               # must match the file name
country: PE                              # ISO 3166-1 alpha-2
bbox: [-77.15, -12.20, -76.90, -11.95]   # lon_min, lat_min, lon_max, lat_max (WGS84)
crs: EPSG:32718                          # local UTM zone
period:                                  # local summer
  start: 2025-01-01
  end: 2025-03-31
max_cloud: 20
analysis:
  grid_size: 250
  reference:
    method: percentile                   # arid city: little dense vegetation
    percentile: 10
```

## 2. Escolha os valores

**Área de estudo.** Desenhe um retângulo em [boundingbox.klokantech.com](https://boundingbox.klokantech.com)
e copie as coordenadas no formato CSV. Uma área de 0,2° × 0,2° é suficiente para começar.

**Zona UTM.** Calcule `zone = floor((longitude + 180) / 6) + 1`. Use `EPSG:326<zone>` ao norte
da linha do Equador e `EPSG:327<zone>` ao sul.

**Período.** Use o verão local, de dezembro a março no hemisfério sul e de junho a agosto
em grande parte do hemisfério norte. Nos trópicos, use a estação seca. O fluxo de trabalho Gallery
mantém essa janela sazonal, desloca-a em anos completos e analisa sua ocorrência concluída mais
recente (espera sete dias após o término pelos dados); o YAML não é alterado.

**Referência.** A opção padrão, `green`, usa áreas de vegetação densa para a comparação
(o valor padrão de `ndvi_min` é 0,5). Para cidades desérticas, prefira `percentile`,
que usa um percentil baixo das temperaturas da cena inteira como referência.

## 3. Execute a análise

```bash
git clone https://github.com/<your-user>/openuhi && cd openuhi
pip install -e ".[dev]"
openuhi run src/openuhi/cities/lima.yaml
```

## 4. Abra o pull request

Anexe `output/<slug>/map.png`. O fluxo de trabalho Gallery gera novamente os mapas públicos
depois que o projeto incorpora o pull request.

## Solução de problemas

| Sintoma | O que tentar |
|---|---|
| `Sin escenas Landsat` / `Sin escenas Sentinel-2` | Aumente `max_cloud` ou amplie o intervalo de `period` |
| O tempo de espera do OpenStreetMap se esgotou | Use `--no-osm` ou reduza a área de `bbox` |
| Quase nenhum ponto quente | Confira `urban_min` e `bbox` |
