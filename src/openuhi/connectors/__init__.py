# Importar los módulos registra los conectores incluidos.
from openuhi.connectors import (  # noqa: F401
    csv_stations,
    dmc,
    ideam,
    inamhi,
    inmet,
    senamhi,
    sinca,
    smn,
    smn_mx,
)
from openuhi.connectors.base import StationConnector, available, get, register

__all__ = ["StationConnector", "available", "get", "register"]
