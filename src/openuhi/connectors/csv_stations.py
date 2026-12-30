"""Conector genérico CSV: la forma más simple de sumar estaciones propias."""

from __future__ import annotations

import datetime as dt

import geopandas as gpd
import pandas as pd

from openuhi.connectors.base import StationConnector, clip_bbox, register

REQUIRED_COLUMNS = ("station_id", "lat", "lon", "time", "air_temp_c")


@register("csv")
class CSVStationConnector(StationConnector):
    """CSV con columnas ``station_id, lat, lon, time, air_temp_c`` (``name`` opcional).

    YAML::

        stations:
          - connector: csv
            options: {path: datos/mis_estaciones.csv}
    """

    description = "Archivo CSV local o URL"

    def fetch(self, bbox, start: dt.date, end: dt.date) -> gpd.GeoDataFrame:
        path = self.options.get("path")
        if not path:
            raise ValueError(
                "CSV connector requires a 'path' option; set it in YAML as "
                "options: {path: datos/mis_estaciones.csv}"
            )
        df = pd.read_csv(path)
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            found = ", ".join(str(c) for c in df.columns)
            raise ValueError(
                f"CSV file '{path}' is missing required column(s): "
                f"{', '.join(missing)} (found: {found})"
            )
        gdf = self.to_standard(df)
        t = gdf["time"].dt.date
        return clip_bbox(gdf[(t >= start) & (t <= end)], bbox).reset_index(drop=True)