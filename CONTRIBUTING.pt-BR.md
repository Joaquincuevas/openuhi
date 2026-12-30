[Español](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md) · [Português (Brasil)](CONTRIBUTING.pt-BR.md)

# Contribua com o OpenUHI

Obrigado! 🌡️ Toda contribuição ajuda: uma cidade, uma tradução, um teste ou uma ideia.

Quem fala português ou inglês é bem-vindo. A [documentação](https://joaquincuevas.github.io/openuhi/) explica como [adicionar uma cidade](https://joaquincuevas.github.io/openuhi/add-city/) e [criar um conector](https://joaquincuevas.github.io/openuhi/connectors/).

Está começando? Veja [seu primeiro pull request](docs/first-contribution.md), feito pelo navegador.

1. Escolha uma issue: [first-timers-only](https://github.com/Joaquincuevas/openuhi/labels/first-timers-only) · [good first issue](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue) · [help wanted](https://github.com/Joaquincuevas/openuhi/labels/help%20wanted) · [roteiro](ROADMAP.md).
2. Comente na issue ("I'd like to work on this" ou `/take` basta): se ela estiver livre, um bot **atribui a issue a você na hora**.
3. Faça fork → crie um branch → abra um PR com `Closes #N`.

## Regras para assumir uma issue

- **Claim-first.** Comente e espere a atribuição antes de abrir um PR. Assim, duas pessoas não fazem o mesmo trabalho. Em `good first issue` e `help wanted` (exceto `dificultad: alta`), o bot atribui na hora; nas outras, respondemos em até 48 horas. Se não respondermos, mencione @Joaquincuevas.
- **Uma issue por vez** até seu primeiro PR ser integrado.
- **`first-timers-only`** é só para quem **nunca** contribuiu com o OpenUHI. Se você já teve um PR integrado aqui, escolha `good first issue` ou `help wanted`: deixe as mais fáceis para quem está chegando.
- Se não houver atividade por **7 dias** após a atribuição, a issue fica livre novamente (avisamos no dia 5). Conta como atividade um comentário seu na issue ou um PR aberto que a mencione.
- PRs sem issue atribuída podem ser fechados; correções de erros de digitação de uma linha não precisam de issue.

> **Español:** comenta en el issue (`/take` funciona) y un bot te asigna al instante si está libre (claim-first).
> Los issues `first-timers-only` son solo para quien nunca ha contribuido a OpenUHI.
> Un issue a la vez hasta que tu primer PR esté mergeado. Las asignaciones se liberan tras 7 días
> sin actividad.

Dúvidas? Participe das [Discussions](https://github.com/Joaquincuevas/openuhi/discussions). Ao participar, você concorda com o [Código de Conduta](CODE_OF_CONDUCT.md).

## Preparar o ambiente

**Sem instalar nada:** no GitHub, escolha *Code → Codespaces → Create codespace*. O contêiner já vem com as dependências e os hooks. Também funciona com *Dev Containers* no VS Code.

**Na sua máquina,** você precisa de Python 3.11 ou superior e git. Não precisa de contas, tokens nem credenciais (nem do Earth Engine ou de qualquer API). Faça fork, clone seu fork e entre na pasta:

```bash
git clone https://github.com/<tu-usuario>/openuhi
cd openuhi
```

Depois, são **três comandos**. Só o segundo muda conforme o sistema:

```bash
python -m venv .venv
```

| Sistema | Ativar o ambiente |
|---|---|
| Linux / macOS | `source .venv/bin/activate` |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd) | `.venv\Scripts\activate.bat` |

```bash
python -m pip install -e ".[dev]" pre-commit
```

Se `python` não existir no seu sistema, use `python3` (Linux/macOS) ou `py` (Windows) no primeiro comando. Com o ambiente ativado, `python` funciona.

Confira se tudo está certo (sem internet; leva alguns segundos):

```bash
python -m pytest -q
```

Opcional: `pre-commit install` faz as verificações automaticamente a cada commit.

## Executar com Docker

Com Docker instalado, execute na raiz do repositório:

```bash
docker build -t openuhi .
docker run --rm --network none openuhi cities
docker run --rm -v "$PWD/output:/output" openuhi run valparaiso --no-osm -o /output
```

O último comando precisa de internet para baixar as imagens de satélite e deixa `output/valparaiso/map.html` e os outros arquivos na sua máquina. Não precisa de contas nem credenciais. A imagem usa uma base Python slim com GDAL; o entrypoint é `openuhi`.

Por padrão, o Docker executa a imagem como root para poder gravar em um volume recém-criado. No Linux, para evitar arquivos de saída pertencentes ao root, crie o diretório e execute com seu UID/GID: adicione `--user "$(id -u):$(id -g)"` antes de `-v`.

A imagem de execução não inclui as dependências de desenvolvimento. O alvo opcional `test` estende essa mesma imagem e permite executar a suíte sem internet:

```bash
docker build --target test -t openuhi:test .
docker run --rm --network none --entrypoint pytest openuhi:test -q
```

O `.devcontainer` continua disponível e não muda.

## Testes sem internet

A suíte inteira roda **offline**: usa rasters e respostas sintéticas (`tests/conftest.py`), não baixa imagens e não lê credenciais.

```bash
python -m pytest -q                          # toda la suite
python -m pytest -q tests/test_config.py     # un solo archivo
python -m pytest -q -k dmc                   # los tests cuyo nombre contiene "dmc"
ruff check src tests                         # estilo, lo mismo que corre CI
```

Só `openuhi run <cidade>` precisa de internet (baixa imagens do Microsoft Planetary Computer, sem conta). `openuhi cities` e `openuhi connectors` funcionam offline.

Quer entender o código antes de alterá-lo? Leia [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): um mapa de uma página dos módulos e do fluxo de dados.

## Adicionar uma cidade (um arquivo YAML)

Crie `src/openuhi/cities/<slug>.yaml`. Não é preciso alterar código.

```yaml
name: Lima
slug: lima                               # igual al nombre del archivo
country: PE                              # ISO 3166-1 alpha-2
bbox: [-77.15, -12.20, -76.90, -11.95]   # lon_min, lat_min, lon_max, lat_max
crs: EPSG:32718                          # UTM local
period:                                  # verano local
  start: 2025-01-01
  end: 2025-03-31
max_cloud: 20                            # % de nubes máximo por escena
analysis:
  grid_size: 250                         # m
  reference:
    method: percentile                   # ciudad árida; si hay vegetación, usa green
    percentile: 10
```

| Campo | Como escolher |
|---|---|
| `bbox` | [boundingbox.klokantech.com](https://boundingbox.klokantech.com), formato CSV. Menor que 3° × 3°; para começar, prefira uma área menor. |
| `crs` | `zone = floor((lon + 180) / 6) + 1`. Norte: `EPSG:326<zone>`; sul: `EPSG:327<zone>`. |
| `period` | Verão local; nos trópicos, a estação seca. |
| `reference` | `green` (padrão, `ndvi_min: 0.5`) ou `percentile` para cidades desérticas. |
| `stations` | Opcional. `dmc` atende apenas o Chile; `csv` funciona com qualquer fonte. |

Confira offline se o arquivo carrega (troque `lima` pelo seu slug):

```bash
python -c "from openuhi import load_city; print(load_city('lima').name)"
```

Se tiver internet, gere o mapa (não precisa de contas nem chaves) e anexe `output/lima/map.png` ao PR:

```bash
openuhi run lima --no-osm
```

Se não conseguir executar, avise no PR e nós testaremos. Os mapas públicos são gerados novamente pelo workflow Gallery **depois** do merge.

## Adicionar um novo conector de estações

1. Crie `src/openuhi/connectors/<red>.py`, herdando de `StationConnector` e usando o decorador `@register("<red>")`.
2. `fetch()` deve retornar `self.to_standard(df)` com `station_id, lat, lon, time (UTC), air_temp_c`.
3. Adicione o entry point em `pyproject.toml` e importe o módulo em `connectors/__init__.py`.
4. Testes offline: interprete um payload de exemplo (veja `tests/test_connectors.py`).
5. Sempre forneça credenciais pela variável de ambiente `OPENUHI_<RED>_*`, nunca no YAML.

## Qualidade

Antes de abrir o PR, execute as mesmas verificações do CI:

```bash
ruff check src tests
python -m pytest -q
```

Os hooks de `pre-commit` executam `ruff` e verificações básicas a cada commit. Os testes não usam internet.

## Documentação

```bash
python -m pip install -r requirements-docs.txt
mkdocs serve
```

## Reconhecimento

Reconhecemos todo tipo de contribuição (código, cidades, dados, ideias, traduções) com [All Contributors](https://allcontributors.org/). Uma pessoa mantenedora comenta `@all-contributors please add @usuario for code`, e o bot atualiza o README.
