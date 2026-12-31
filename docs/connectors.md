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
| `ideam` | [IDEAM](https://www.datos.gov.co/d/sbwg-7ju4) (Colombia, provisional hourly air temperatures, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)) | None |
| `inamhi` | Instituto Nacional de Meteorología e Hidrología (Ecuador) | None |
| `inmet` | Instituto Nacional de Meteorologia (Brazil) | None |
| `smn` | Servicio Meteorológico Nacional (Argentina; recent data only, since July 2026) | None |
| `smn_mx` | Servicio Meteorológico Nacional / CONAGUA (Mexico; ~90-day rolling window) | None |

`openuhi connectors` lists the installed ones.

```yaml
stations:
  - connector: csv
    options: {path: data/my_stations.csv}
```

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
