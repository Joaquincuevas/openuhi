# Importar los módulos registra los conectores incluidos.
from openuhi.connectors import csv_stations, dmc, ideam, inamhi, inmet, smn, smn_mx  # noqa: F401
from openuhi.connectors.base import StationConnector, available, get, register

__all__ = ["StationConnector", "available", "get", "register"]
