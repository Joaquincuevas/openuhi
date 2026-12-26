import datetime as dt

import pandas as pd
import pytest

from openuhi import connectors
from openuhi.connectors.base import COLUMNS, StationConnector, clip_bbox, register
from openuhi.connectors.dmc import _months, parse_payload, parse_temp

BBOX = (-71.0, -34.0, -70.0, -33.0)


def test_builtin_registered():
    assert {"csv", "dmc"} <= set(connectors.available())


def test_custom_plugin():
    @register("fake")
    class Fake(StationConnector):
        def fetch(self, bbox, start, end):
            return self.to_standard(pd.DataFrame(
                {"station_id": ["a"], "lat": [-33.4], "lon": [-70.6], "time": ["2025-01-05"], "air_temp_c": [31]}))

    g = connectors.get("fake").fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31))
    assert list(g.columns) == COLUMNS and g.crs.to_epsg() == 4326


def test_clip_bbox():
    g = StationConnector.to_standard(pd.DataFrame({
        "station_id": ["scl", "iqb"],
        "lat": [-33.4, -20.0],
        "lon": [-70.6, -70.1],
        "time": ["2025-01-05", "2025-01-05"],
        "air_temp_c": [31.0, 25.0]}))

    clipped = clip_bbox(g, BBOX)

    assert clipped.station_id.tolist() == ["scl"]


def test_unknown():
    with pytest.raises(KeyError):
        connectors.get("nope")


def test_csv(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("station_id,lat,lon,time,air_temp_c\n"
                 "x,-33.4,-70.6,2025-01-10T15:00:00Z,32.1\n"
                 "y,-20.0,-70.1,2025-01-10T15:00:00Z,25.0\n"
                 "x,-33.4,-70.6,2024-06-10T15:00:00Z,10.0\n")
    g = connectors.get("csv", path=str(f)).fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31))
    assert g.station_id.tolist() == ["x"] and g.air_temp_c.iloc[0] == 32.1

def test_csv_missing_columns(tmp_path):
    f = tmp_path / "bad.csv"
    f.write_text("station_id,lat,lon,time,temp\n"
                 "x,-33.4,-70.6,2025-01-10T15:00:00Z,32.1\n")
    with pytest.raises(ValueError) as exc:
        connectors.get("csv", path=str(f)).fetch(
            BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31)
        )
    msg = str(exc.value)
    assert str(f) in msg
    assert "air_temp_c" in msg
    assert "temp" in msg


def test_csv_missing_path():
    with pytest.raises(ValueError, match="options") as exc:
        connectors.get("csv").fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31))
    assert "path" in str(exc.value)


def test_dmc_parse():
    payload = {"datosEstaciones": {
        "estacion": {"codigoNacional": "330020", "nombreEstacion": "Quinta Normal",
                     "latitud": "-33.445", "longitud": "-70.683"},
        "datos": [{"momento": "2025-01-10 19:00:00", "temperatura": "31.4 °C"},
                  {"momento": "2025-01-10 20:00:00", "temperatura": None}]}}
    df = parse_payload(payload)
    assert df.air_temp_c.iloc[0] == 31.4 and pd.isna(df.air_temp_c.iloc[1])
    assert parse_temp("-2.5 °C") == -2.5


def test_dmc_months():
    assert list(_months(dt.date(2024, 12, 1), dt.date(2025, 2, 1))) == [(2024, 12), (2025, 1), (2025, 2)]


def test_dmc_requires_token(monkeypatch):
    monkeypatch.delenv("OPENUHI_DMC_USER", raising=False)
    monkeypatch.delenv("OPENUHI_DMC_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        connectors.get("dmc", codes=["330020"]).fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 2))
