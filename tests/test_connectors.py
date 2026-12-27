import datetime as dt

import geopandas as gpd
import pandas as pd
import pytest
import requests

from openuhi import connectors
from openuhi.connectors.base import COLUMNS, StationConnector, clip_bbox, register
from openuhi.connectors.dmc import BASE, _months, parse_payload, parse_temp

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


class FakeResponse:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


@pytest.fixture
def dmc_credentials(monkeypatch):
    monkeypatch.setenv("OPENUHI_DMC_USER", "u")
    monkeypatch.setenv("OPENUHI_DMC_TOKEN", "t")


def test_dmc_fetch(monkeypatch, dmc_credentials):
    # One response per month, as the DMC sends them: whole months, not only the requested days.
    months = {
        "2024/12": ["2024-12-30 23:00:00", "2024-12-31 00:00:00"],
        "2025/01": ["2025-01-02 23:00:00", "2025-01-03 00:00:00"],
    }
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params))
        code, month = url.removeprefix(f"{BASE}/").split("/", 1)
        return FakeResponse({"datosEstaciones": {
            "estacion": {"codigoNacional": code, "nombreEstacion": "Quinta Normal",
                         "latitud": "-33.445", "longitud": "-70.683"},
            "datos": [{"momento": t, "temperatura": "31.4 °C"} for t in months[month]]}})

    monkeypatch.setattr("requests.get", fake_get)

    g = connectors.get("dmc", codes=["330020"]).fetch(
        BBOX, dt.date(2024, 12, 31), dt.date(2025, 1, 2))

    credentials = {"usuario": "u", "token": "t"}
    assert calls == [(f"{BASE}/330020/2024/12", credentials), (f"{BASE}/330020/2025/01", credentials)]
    assert list(g.columns) == COLUMNS and g.crs.to_epsg() == 4326
    assert g.time.tolist() == [pd.Timestamp("2024-12-31 00:00", tz="UTC"),
                               pd.Timestamp("2025-01-02 23:00", tz="UTC")]
    assert g.station_id.tolist() == ["330020"] * 2 and g.air_temp_c.tolist() == [31.4] * 2


def test_dmc_fetch_without_codes(monkeypatch, dmc_credentials):
    calls = []
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: calls.append(args))

    g = connectors.get("dmc", codes=[]).fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 2))

    assert isinstance(g, gpd.GeoDataFrame)
    assert g.empty and list(g.columns) == COLUMNS
    assert calls == []


def test_dmc_fetch_http_error(monkeypatch, dmc_credentials):
    error = requests.HTTPError("500 Server Error")
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: FakeResponse(error=error))

    with pytest.raises(requests.HTTPError) as exc:
        connectors.get("dmc", codes=["330020"]).fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 2))
    assert exc.value is error
