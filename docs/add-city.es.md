---
description: "Agrega una ciudad a los mapas de islas de calor de OpenUHI con un archivo YAML que indica el área, la zona UTM, el verano local y la referencia fresca."
---

# Agrega tu ciudad

[English](add-city.md) · **Español** · [Português](add-city.pt-BR.md)

Cada ciudad se define en un archivo YAML. No hace falta cambiar el código.

**Opción para generar el YAML desde el navegador.** Escribe el nombre de la ciudad en este cuaderno.
El cuaderno busca los límites del área y la zona UTM, genera el mapa y guarda el archivo.
Luego pasa al [paso 4](#4-abre-el-pull-request).

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)

Para usar Colab necesitas una cuenta gratuita de Google.

## 1. Crea el archivo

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

## 2. Elige los valores

**Área de estudio.** Dibuja un rectángulo en [boundingbox.klokantech.com](https://boundingbox.klokantech.com)
y copia las coordenadas en formato CSV. Para empezar basta un área de 0,2° × 0,2°.

**Zona UTM.** Calcula `zone = floor((longitude + 180) / 6) + 1`. Usa `EPSG:326<zone>` al norte
del ecuador y `EPSG:327<zone>` al sur.

**Período.** Usa el verano local, de diciembre a marzo en el hemisferio sur y de junio a agosto
en gran parte del hemisferio norte. En los trópicos, usa la estación seca. El flujo de trabajo
Gallery conserva esta ventana estacional, la desplaza por años completos y analiza su ocurrencia
terminada más reciente (espera siete días después del término para tener los datos); el YAML no se
modifica.

**Referencia.** La opción predeterminada, `green`, compara cada lugar con zonas de vegetación densa
(`ndvi_min` vale 0,5 por defecto). Para ciudades desérticas conviene `percentile`, que usa como
referencia un percentil bajo de las temperaturas de toda la escena.

## 3. Ejecuta el análisis

```bash
git clone https://github.com/<your-user>/openuhi && cd openuhi
pip install -e ".[dev]"
openuhi run src/openuhi/cities/lima.yaml
```

## 4. Abre el pull request

Adjunta `output/<slug>/map.png`. El flujo de trabajo Gallery vuelve a generar los mapas públicos
cuando se integra el pull request.

## Solución de problemas

| Síntoma | Qué probar |
|---|---|
| `Sin escenas Landsat` / `Sin escenas Sentinel-2` | Aumenta `max_cloud` o amplía `period` |
| Se agota el tiempo de espera de OpenStreetMap | Usa `--no-osm` o reduce el área de `bbox` |
| Casi no aparecen puntos calientes | Revisa `urban_min` y `bbox` |
