# Contribuir a OpenUHI

¡Gracias! 🌡️ Toda ayuda suma: una ciudad, una traducción, un test o una idea.

1. Elige un issue: [good first issue](https://github.com/Joaquincuevas/openuhi/labels/good%20first%20issue) · [help wanted](https://github.com/Joaquincuevas/openuhi/labels/help%20wanted) · [hoja de ruta](https://github.com/Joaquincuevas/openuhi/issues/33).
2. Comenta en el issue para que te lo asignemos.
3. Fork → rama → PR con `Closes #N`.

Dudas → [Discussions](https://github.com/Joaquincuevas/openuhi/discussions).

## Nueva ciudad
1. Copia `src/openuhi/cities/santiago.yaml` → `<slug>.yaml`.
2. Ajusta `bbox` (lon/lat WGS84), `crs` (zona UTM: `EPSG:326xx` norte, `EPSG:327xx` sur) y `period` (verano local).
3. `pip install -e ".[dev]" && openuhi run src/openuhi/cities/<slug>.yaml`.
4. Adjunta `map.png` al PR.

## Nuevo conector de estaciones
1. Crea `src/openuhi/connectors/<red>.py` subclasificando `StationConnector` y decorando con `@register("<red>")`.
2. `fetch()` debe devolver `self.to_standard(df)` con `station_id, lat, lon, time (UTC), air_temp_c`.
3. Agrega el entry point en `pyproject.toml` e importa el módulo en `connectors/__init__.py`.
4. Tests sin red: parsea un payload de ejemplo (ver `tests/test_connectors.py`).
5. Credenciales siempre por variable de entorno `OPENUHI_<RED>_*`, nunca en el YAML.

## Calidad
```bash
ruff check src tests && pytest -q
```
