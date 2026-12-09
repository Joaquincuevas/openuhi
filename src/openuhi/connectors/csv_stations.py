"""Conector genérico CSV: la forma más simple de sumar estaciones propias."""

from __future__ import annotations

import datetime as dt

import geopandas as gpd
import pandas as pd

from openuhi.connectors.base import StationConnector, clip_bbox, register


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
        df = pd.read_csv(self.options["path"])
        gdf = self.to_standard(df)
        t = gdf["time"].dt.date
        return clip_bbox(gdf[(t >= start) & (t <= end)], bbox).reset_index(drop=True)
