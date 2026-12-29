# Importar los módulos registra los conectores incluidos.
from openuhi.connectors import csv_stations, dmc, inamhi, inmet, smn  # noqa: F401
from openuhi.connectors.base import StationConnector, available, get, register

__all__ = ["StationConnector", "available", "get", "register"]
