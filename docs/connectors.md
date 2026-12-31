---
description: "Show weather station air temperature next to the satellite surface temperature map: use the CSV and DMC connectors, or write your own in Python."
---

# Station connectors

Connectors bring local air-temperature observations onto the map, next to the satellite surface
temperature.

| Connector | Source | Credentials |
|---|---|---|
| `csv` | Local file or URL with `station_id, lat, lon, time, air_temp_c` | None |
| `dmc` | Dirección Meteorológica de Chile | `OPENUHI_DMC_USER`, `OPENUHI_DMC_TOKEN` |
| `ideam` | [IDEAM](https://www.datos.gov.co/d/sbwg-7ju4) (Colombia, provisional hourly air temperatures from 10 August 2026, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)) | None |
| `inamhi` | Instituto Nacional de Meteorología e Hidrología (Ecuador) | None |
| `inmet` | Instituto Nacional de Meteorologia (Brazil) | None |
| `senamhi` | [SENAMHI](https://catalogo.datosabiertos.gob.pe/dataset/variables-meteorologicas-de-las-estaciones-automaticas-de-intercambio-internacional-servic) (Peru), hourly GBON/RBON air temperature, Open Data Commons Attribution License | None |
| `sinca` | SINCA/MMA (Chile), local hourly air temperature CSV | None |
| `smn` | Servicio Meteorológico Nacional (Argentina; recent data only, since July 2026) | None |
| `smn_mx` | Servicio Meteorológico Nacional / CONAGUA (Mexico; ~90-day rolling window) | None |

`openuhi connectors` lists the installed ones.

```yaml
stations:
  - connector: csv
    options: {path: data/my_stations.csv}
```

**IDEAM coverage.** Earlier records may use Bogotá time or UTC depending on the station.
The connector warns and skips records before 10 August 2026 at midnight in
Bogotá (05:00 UTC). A request entirely before that point returns no observations.
For a period crossing that date, station averages cover only the available later readings.

## Peruvian air temperatures from SENAMHI

The connector downloads the hourly CSV from Peru's open data portal (about 50 MB).
To reuse a saved copy, add `path` to the options. Credit SENAMHI when using the data.

The file checked in December 2026 covers five stations from January 2015 through
June 2024. The two stations in the Lima region, Carania and Matucana, are outside
the city. A box around central Lima returns no observations from this file.

Set `source_tz` to the time zone of the readings. The data dictionary gives the
clock format but leaves the time zone unspecified. This example assumes Peru
local time. Dates are filtered after conversion to UTC.

```yaml
stations:
  - connector: senamhi
    options: {source_tz: America/Lima}
```

## Chilean air temperatures from SINCA

Download an hourly air temperature series in °C from [SINCA, Chile's Ministry of the
Environment (MMA)](https://sinca.mma.gob.cl/). Keep the CSV on your computer. The connector
reads it locally and needs no credentials.

For a file without coordinates, supply the station code and location in `options`.
This example uses a fictional station.

```yaml
stations:
  - connector: sinca
    options:
      path: data/sinca.csv
      station_id: "007"
      lat: -33.5
      lon: -70.5
```

If the CSV already contains `station_id`, `lat` and `lon`, only `path` is required.
The optional `name` column supplies the map label.

Use a semicolon-separated file with decimal commas, `FECHA (YYMMDD)` and `HORA (HHMM)`.
The connector recognizes `Temperatura`, `Temperatura (°C)` or an unnamed third column
after the date and time. If your file uses another heading, set `temperature_column`
to that heading in `options`. Check that it contains air temperature before importing it.

The connector assumes a fixed UTC−04:00 clock year-round. It converts observations to UTC
before filtering by date, so a reading at 20:00 falls on the next UTC day.

## Write a connector

```python
from openuhi.connectors import StationConnector, register


@register("my_network")
class MyNetwork(StationConnector):
    description = "Municipal sensor network"

    def fetch(self, bbox, start, end):
        df = ...  # columns: station_id, lat, lon, time (UTC), air_temp_c
        return self.to_standard(df)
```

Ship it inside OpenUHI or as your own package with an entry point:

```toml
[project.entry-points."openuhi.connectors"]
my_network = "my_package.module:MyNetwork"
```

Credentials always come from `OPENUHI_<NETWORK>_*` environment variables, never from the YAML. Tests
must run without network access: parse a sample payload.
