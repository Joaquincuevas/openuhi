import datetime as dt
import io
import json
import logging
import zipfile
from importlib.metadata import entry_points

import geopandas as gpd
import pandas as pd
import pytest
import requests

from openuhi import connectors
from openuhi.connectors.base import COLUMNS, StationConnector, clip_bbox, register
from openuhi.connectors.dmc import BASE, _months, parse_payload, parse_temp
from openuhi.connectors.inamhi import (
    CONVENTIONAL_URL,
    DRY_BULB_TABLE,
    STATIONS_URL,
    parse_conventional_json,
    parse_inamhi_csv,
    parse_stations_json,
)
from openuhi.connectors.inmet import (
    BASE_URL,
    HEADERS,
    filter_observations,
    parse_annual_zip,
    parse_station_csv,
    parse_station_metadata,
    parse_temperature,
    select_latest_members,
)
from openuhi.connectors.senamhi import parse_senamhi_csv
from openuhi.connectors.sinca import parse_sinca_csv
from openuhi.connectors.smn import BASE as SMN_BASE
from openuhi.connectors.smn import COLLECTIONS as SMN_COLLECTIONS
from openuhi.connectors.smn import PAGE_SIZE as SMN_PAGE_SIZE
from openuhi.connectors.smn import STATIONS_URL as SMN_STATIONS_URL
from openuhi.connectors.smn import parse_observations as parse_smn_observations
from openuhi.connectors.smn_mx import CATALOG_URL as SMN_MX_CATALOG_URL
from openuhi.connectors.smn_mx import HEADERS as SMN_MX_HEADERS
from openuhi.connectors.smn_mx import REPORT_URL as SMN_MX_REPORT_URL
from openuhi.connectors.smn_mx import clear_cache as clear_smn_mx_cache
from openuhi.connectors.smn_mx import (
    filter_catalog_bbox,
    parse_catalog,
)
from openuhi.connectors.smn_mx import parse_station_csv as parse_smn_mx_csv
from openuhi.connectors.smn_mx import parse_station_metadata as parse_smn_mx_metadata
from openuhi.connectors.smn_mx import parse_temperature as parse_smn_mx_temperature
from openuhi.connectors.smn_mx import report_params as smn_mx_report_params

BBOX = (-71.0, -34.0, -70.0, -33.0)
QUITO_BBOX = (-78.6, -0.3, -78.3, 0.0)

INAMHI_CATALOGUE = [
    {
        "id_estacion": 63771,
        "codigo": "M0024",
        "latitud": "-0.178300",
        "longitud": "-78.487730",
        "captor": "MANUAL",
        "punto_obs": "IÑAQUITO",
        "canton": "QUITO",
    },
    {
        "id_estacion": 64001,
        "codigo": "M0500",
        "latitud": "-2.157000",
        "longitud": "-79.900000",
        "captor": "MANUAL",
        "punto_obs": "GUAYAQUIL AEROPUERTO",
        "canton": "GUAYAQUIL",
    },
]

INAMHI_CONVENTIONAL = {
    "series": [
        {
            "code": DRY_BULB_TABLE,
            "name": "Temperatura barómetro",
            "units": "°C",
            "data": [
                {"date": "2026-12-21T18:04:52.776178Z", "value": 20.0},
                {"date": "2026-12-21T13:14:12.045423Z", "value": 17.5},
            ],
        },
        {
            "code": DRY_BULB_TABLE,
            "name": "Termómetro seco",
            "units": "°C",
            "data": [
                {"date": "2026-12-21T18:04:52.776178Z", "value": 23.5},
                {"date": "2026-12-21T13:14:12.045423Z", "value": 16.8},
                {"date": "2026-12-18T21:09:51.579991Z", "value": 19.2},
            ],
        },
        {
            "code": DRY_BULB_TABLE,
            "name": "Termómetro húmedo",
            "units": "°C",
            "data": [{"date": "2026-12-21T18:04:52.776178Z", "value": 15.6}],
        },
        {
            "code": DRY_BULB_TABLE,
            "name": "Termógrafo",
            "units": "°C",
            "data": [{"date": "2026-12-21T18:04:52.776178Z", "value": 23.7}],
        },
    ],
    "errores": [],
}


def test_builtin_registered():
    assert {"csv", "dmc", "inamhi", "inmet", "smn", "smn_mx"} <= set(connectors.available())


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


def test_broken_connector_plugin(monkeypatch, caplog):
    class BrokenEntryPoint:
        name = "broken"
        def load(self):
            raise ImportError("No module named 'missing_package'")

    monkeypatch.setattr("openuhi.connectors.base.entry_points", lambda group: [BrokenEntryPoint()])
    conns = connectors.available()
    assert "csv" in conns
    assert "dmc" in conns
    assert "broken" not in conns
    assert any("broken" in record.message for record in caplog.records)


def test_csv(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("station_id,lat,lon,time,air_temp_c\n"
                 "x,-33.4,-70.6,2025-01-10T15:00:00Z,32.1\n"
                 "y,-20.0,-70.1,2025-01-10T15:00:00Z,25.0\n"
                 "x,-33.4,-70.6,2024-06-10T15:00:00Z,10.0\n")
    g = connectors.get("csv", path=str(f)).fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31))
    assert g.station_id.tolist() == ["x"] and g.air_temp_c.iloc[0] == 32.1


def test_csv_fills_empty_station_names(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text(
        "station_id,name,lat,lon,time,air_temp_c\n"
        "101,,-33.4,-70.6,2025-01-10T15:00:00Z,32.1\n"
        "102,   ,-33.4,-70.6,2025-01-10T15:00:00Z,25.0\n"
        "103,Named,-33.4,-70.6,2025-01-10T15:00:00Z,10.0\n"
    )
    g = connectors.get("csv", path=str(f)).fetch(BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31))
    assert g.set_index("station_id")["name"].to_dict() == {101: 101, 102: 102, 103: "Named"}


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


@pytest.mark.parametrize(
    ("value", "expected"),
    [(",5", 0.5), ("-,5", -0.5), ("-.5", -0.5), ("+.5 °C", 0.5), ("22,5", 22.5)],
)
def test_station_temperature_decimal_separators(value, expected):
    assert parse_temp(value) == expected
    assert parse_temperature(value) == expected
    assert parse_smn_mx_temperature(value) == expected


def test_dmc_parse():
    payload = {"datosEstaciones": {
        "estacion": {"codigoNacional": "330020", "nombreEstacion": "Quinta Normal",
                     "latitud": "-33.445", "longitud": "-70.683"},
        "datos": [{"momento": "2025-01-10 19:00:00", "temperatura": "31.4 °C"},
                  {"momento": "2025-01-10 20:00:00", "temperatura": None}]}}
    df = parse_payload(payload)
    assert df.air_temp_c.iloc[0] == 31.4 and pd.isna(df.air_temp_c.iloc[1])
    assert parse_temp("-2.5 °C") == -2.5
    assert pd.isna(parse_temp(","))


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


def test_dmc_fetch_clips_stations_to_bbox(monkeypatch, dmc_credentials):
    latitudes = {"330020": "-33.445", "200001": "-20.0"}

    def fake_get(url, params, timeout):
        code = url.removeprefix(f"{BASE}/").split("/", 1)[0]
        return FakeResponse({"datosEstaciones": {
            "estacion": {"codigoNacional": code, "nombreEstacion": code,
                         "latitud": latitudes[code], "longitud": "-70.683"},
            "datos": [{"momento": "2025-01-01 12:00:00", "temperatura": "31.4 °C"}]}})

    monkeypatch.setattr("requests.get", fake_get)
    day = dt.date(2025, 1, 1)
    g = connectors.get("dmc", codes=list(latitudes)).fetch(BBOX, day, day)
    assert g.station_id.tolist() == ["330020"]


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


SENAMHI_CSV = (
    b"ID,ESTACION,FECHA,HORA,LONGITUD,LATITUD,TEMP,HR,RED,FECHA_CORTE\n"
    b"1,TEST_A,20240131,185959,-76.5,-12,20,65,RBON,20240630\n"
    b"2,TEST_A,20240131,190000,-76.5,-12,18.5,68,RBON,20240630\n"
    b"3,TEST_A,20240201,00000,-76.5,-12,0,75,RBON,20240630\n"
    b"4,TEST_A,20240201,10000,-76.5,-12,,66,RBON,20240630\n"
    b"5,TEST_B,20240201,020000,-70,-17,8.5,80,GBON,20240630\n"
    b"6,TEST_A,20240201,190000,-76.5,-12,15,60,RBON,20240630\n"
)


def test_senamhi_registered():
    registered = {ep.name: ep.value for ep in entry_points(group="openuhi.connectors")}
    assert registered["senamhi"] == "openuhi.connectors.senamhi:SENAMHIConnector"
    assert connectors.get("senamhi").description


def test_senamhi_utc_day_and_bbox(tmp_path):
    path = tmp_path / "stations.csv"
    path.write_bytes(SENAMHI_CSV)
    day = dt.date(2024, 2, 1)
    connector = connectors.get("senamhi", path=path, source_tz="America/Lima")
    g = connector.fetch((-77, -13, -76, -11), day, day)
    assert list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert list(g.station_id) == ["RBON:TEST_A", "RBON:TEST_A"]
    assert list(g.air_temp_c) == [18.5, 0.0]
    assert list(g.time) == [pd.Timestamp("2024-02-01T00:00Z"), pd.Timestamp("2024-02-01T05:00Z")]
    assert list(g.geometry.x) == [-76.5, -76.5]
    assert list(g.geometry.y) == [-12, -12]


def test_senamhi_download(monkeypatch):
    def download(url, *, timeout):
        assert url.startswith("https://catalogo.datosabiertos.gob.pe/")
        assert timeout > 0
        response = requests.Response()
        response.status_code = 200
        response._content = SENAMHI_CSV
        return response

    monkeypatch.setattr(requests, "get", download)
    day = dt.date(2024, 2, 1)
    g = connectors.get("senamhi", source_tz="UTC").fetch((-71, -18, -69, -16), day, day)
    assert list(g.name) == ["TEST_B"]
    assert g.time.iloc[0] == pd.Timestamp("2024-02-01T02:00Z")


def test_senamhi_discard_invalid_observations():
    header = b"ESTACION,FECHA,HORA,LONGITUD,LATITUD,TEMP,RED\n"
    text = (
        header
        + b"A,20240230,10000,-76,-12,15,RBON\n"
        + b"A,20240101,246000,-76,-12,15,RBON\n"
        + b"A,20240101,110000,-76,-12,-999,RBON\n"
        + b"A,20240101,120000,-76,,14,RBON\n"
        + b"A,20240101,130000,-76,-12,,RBON\n"
    )
    assert parse_senamhi_csv(text, source_tz=dt.UTC).empty


def test_senamhi_requires_a_clock_before_downloading():
    day = dt.date(2024, 2, 1)
    with pytest.raises(ValueError, match="source_tz"):
        connectors.get("senamhi").fetch(BBOX, day, day)


def test_sinca_registered():
    registered = {ep.name: ep.value for ep in entry_points(group="openuhi.connectors")}
    assert registered["sinca"] == "openuhi.connectors.sinca:SINCAConnector"
    assert connectors.get("sinca").description


def test_sinca_hourly_temperature():
    text = (
        "FECHA (YYMMDD);HORA (HHMM);\n"
        "250110;0000;-2,5\n"
        "250110;0700;0,0\n"
        "250110;0900;\n"
        "250110;1000;sin dato\n"
        "250231;1200;28,0\n"
        "250110;2460;9,0\n"
    )
    df = parse_sinca_csv(text, station_id="007", lat=-33.5, lon=-70.5)
    assert df.station_id.tolist() == ["007", "007"]
    assert df.name.tolist() == ["007", "007"]
    assert df.air_temp_c.tolist() == [-2.5, 0.0]
    assert df.time.tolist() == [pd.Timestamp("2025-01-10T04:00Z"), pd.Timestamp("2025-01-10T11:00Z")]


def test_sinca_fetch_filters_utc_dates_and_bbox(tmp_path):
    path = tmp_path / "sinca.csv"
    path.write_text(
        "FECHA;HORA;Temperatura (°C);station_id;name;lat;lon\n"
        "250109;1959;10,0;01;Parque;-33,5;-70,5\n"
        "250109;2000;11,5;01;Parque;-33,5;-70,5\n"
        "250110;1200;20,0;02;Plaza;-30,0;-70,5\n"
        "250110;1959;18,0;01;Parque;-33,5;-70,5\n"
        "250110;2000;17,0;01;Parque;-33,5;-70,5\n",
        encoding="latin-1",
    )
    day = dt.date(2025, 1, 10)
    connector = connectors.get("sinca", path=str(path))
    g = connector.fetch(BBOX, day, day)
    assert list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert g.station_id.tolist() == ["01", "01"]
    assert g.name.tolist() == ["Parque", "Parque"]
    assert g.air_temp_c.tolist() == [11.5, 18.0]
    assert g.time.tolist() == [pd.Timestamp("2025-01-10T00:00Z"), pd.Timestamp("2025-01-10T23:59Z")]
    assert g.geometry.x.tolist() == [-70.5, -70.5]
    assert g.geometry.y.tolist() == [-33.5, -33.5]

    empty = connector.fetch(QUITO_BBOX, day, day)
    assert empty.empty and list(empty.columns) == COLUMNS
    assert empty.crs.to_epsg() == 4326


def test_sinca_manual_download_options(tmp_path):
    path = tmp_path / "sinca.csv"
    path.write_text("FECHA;HORA;Lectura\n250710;1200;13,2\n", encoding="utf-8-sig")
    day = dt.date(2025, 7, 10)
    options = {"path": path, "temperature_column": "Lectura"}
    with pytest.raises(ValueError, match="path"):
        connectors.get("sinca").fetch(BBOX, day, day)
    with pytest.raises(ValueError, match="station_id.*lat.*lon"):
        connectors.get("sinca", **options).fetch(BBOX, day, day)
    options.update(station_id="S1", lat=-33.5, lon=-70.5)
    g = connectors.get("sinca", **options).fetch(BBOX, day, day)
    assert g.air_temp_c.tolist() == [13.2]
    assert g.time.iloc[0] == pd.Timestamp("2025-07-10T16:00Z")


def test_sinca_does_not_guess_an_unrelated_measurement():
    with pytest.raises(ValueError, match="temperature_column"):
        parse_sinca_csv("FECHA;HORA;Humedad\n250110;1200;55\n", station_id="S1", lat=-33, lon=-70)


def test_sinca_does_not_assign_one_location_to_multiple_stations():
    text = "FECHA;HORA;TEMP;station_id\n250110;1200;22,1;A\n250110;1200;23,5;B\n"
    with pytest.raises(ValueError, match="station_id"):
        parse_sinca_csv(text, station_id="A", lat=-33.5, lon=-70.5)


def test_sinca_missing_readings_keep_the_standard_schema(tmp_path):
    path = tmp_path / "sinca.csv"
    path.write_text("FECHA;HORA;TEMP\n250110;1200;-9999\n250110;1300;\n", encoding="utf-8")
    connector = connectors.get("sinca", path=path, station_id="007", lat=-33.5, lon=-70.5)
    day = dt.date(2025, 1, 10)
    g = connector.fetch(BBOX, day, day)
    assert g.empty and list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326


def test_inamhi_registered():
    assert "inamhi" in connectors.available()
    assert connectors.get("inamhi").description


def test_inamhi_parse_stations_json():
    df = parse_stations_json(INAMHI_CATALOGUE)

    assert list(df.columns) == ["id_estacion", "station_id", "name", "lat", "lon", "captor"]
    assert df.id_estacion.tolist() == [63771, 64001]
    assert df.station_id.tolist() == ["M0024", "M0500"]
    assert df.name.tolist() == ["IÑAQUITO", "GUAYAQUIL AEROPUERTO"]
    assert df.lat.iloc[0] == pytest.approx(-0.1783)
    assert df.lon.iloc[0] == pytest.approx(-78.48773)
    assert df.captor.tolist() == ["MANUAL", "MANUAL"]


def test_inamhi_parse_conventional_json_keeps_only_dry_bulb():
    station = parse_stations_json(INAMHI_CATALOGUE).iloc[0]
    df = parse_conventional_json(INAMHI_CONVENTIONAL, station)

    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.station_id.tolist() == ["M0024"] * 3
    assert df.name.tolist() == ["IÑAQUITO"] * 3
    assert df.air_temp_c.tolist() == [23.5, 16.8, 19.2]
    assert df.time.tolist() == [
        pd.Timestamp("2026-12-21 18:04:52.776178", tz="UTC"),
        pd.Timestamp("2026-12-21 13:14:12.045423", tz="UTC"),
        pd.Timestamp("2026-12-18 21:09:51.579991", tz="UTC"),
    ]
    assert str(df.time.dt.tz) == "UTC"


def test_inamhi_parse_conventional_json_ignores_other_series():
    payload = {
        "series": [
            s for s in INAMHI_CONVENTIONAL["series"] if s["name"] != "Termómetro seco"
        ]
    }
    station = parse_stations_json(INAMHI_CATALOGUE).iloc[0]
    df = parse_conventional_json(payload, station)

    assert df.empty
    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]


def test_inamhi_csv_spanish_headers_and_csv_stations_tz(tmp_path):
    observations = tmp_path / "M0024.csv"
    observations.write_text(
        "Código;Fecha_Hora;Termómetro seco\n"
        "M0024;2025-01-10 15:00:00;23,5 °C\n"
        "M0024;2025-01-10 16:00:00;24,0 °C\n"
        "M0024;2025-01-11 15:00:00;25.5\n"
        "M0024;2025-01-10 17:00:00;N/A\n",
        encoding="utf-8",
    )
    stations = tmp_path / "stations.csv"
    stations.write_text(
        "codigo,id_estacion,nombre,latitud,longitud\n"
        "M0024,63771,IÑAQUITO,-0.1783,-78.48773\n",
        encoding="utf-8",
    )

    df = parse_inamhi_csv(
        observations,
        stations=stations,
        sep=";",
        encoding="utf-8",
        tz="America/Guayaquil",
    )

    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.station_id.tolist() == ["M0024"] * 3
    assert df.name.tolist() == ["IÑAQUITO"] * 3
    assert df.lat.tolist() == pytest.approx([-0.1783] * 3)
    assert df.lon.tolist() == pytest.approx([-78.48773] * 3)
    assert df.air_temp_c.tolist() == [23.5, 24.0, 25.5]
    assert df.time.tolist() == [
        pd.Timestamp("2025-01-10 20:00", tz="UTC"),
        pd.Timestamp("2025-01-10 21:00", tz="UTC"),
        pd.Timestamp("2025-01-11 20:00", tz="UTC"),
    ]


def test_inamhi_csv_dataframe_with_json_stations_metadata(tmp_path):
    stations = tmp_path / "stations.json"
    stations.write_text(json.dumps(INAMHI_CATALOGUE), encoding="utf-8")
    observations = pd.DataFrame(
        {
            "id_estacion": [63771, 63771, 99999],
            "fecha": [
                "2025-01-10T15:00:00Z",
                "2025-01-10 15:00:00",
                "2025-01-10 15:00:00",
            ],
            "valor": ["22.1 °C", 23.0, 25.0],
        }
    )

    df = parse_inamhi_csv(observations, stations=stations)

    assert df.station_id.tolist() == ["63771", "63771"]
    assert df.name.tolist() == ["IÑAQUITO", "IÑAQUITO"]
    assert df.lat.tolist() == pytest.approx([-0.1783, -0.1783])
    assert df.lon.tolist() == pytest.approx([-78.48773, -78.48773])
    assert df.air_temp_c.tolist() == [22.1, 23.0]
    assert df.time.tolist() == [
        pd.Timestamp("2025-01-10 15:00", tz="UTC"),
        pd.Timestamp("2025-01-10 15:00", tz="UTC"),
    ]


def test_inamhi_csv_reads_day_first_and_iso_dates():
    observations = pd.DataFrame(
        {
            "station_id": ["M0024"] * 4,
            "fecha_hora": [
                "10/01/2025 15:00",
                "13/01/2025 15:00",
                "2025-02-03T15:00:00Z",
                "2025-03-04 15:00:00",
            ],
            "air_temp_c": [20.0, 21.0, 22.0, 23.0],
            "lat": [-0.1783] * 4,
            "lon": [-78.48773] * 4,
        }
    )

    df = parse_inamhi_csv(observations)

    assert df["time"].tolist() == [
        pd.Timestamp("2025-01-10 15:00", tz="UTC"),
        pd.Timestamp("2025-01-13 15:00", tz="UTC"),
        pd.Timestamp("2025-02-03 15:00", tz="UTC"),
        pd.Timestamp("2025-03-04 15:00", tz="UTC"),
    ]


def test_inamhi_csv_joins_separate_fecha_and_hora_columns():
    observations = pd.DataFrame(
        {
            "codigo": ["M0024"] * 4,
            "fecha": ["10/01/2025", "13/01/2025", "2025-02-03", "2025-02-04"],
            "hora": ["15:00", "08:30:00", "23:45", ""],
            "termometro_seco": [20.0, 21.0, 22.0, 23.0],
            "latitud": [-0.1783] * 4,
            "longitud": [-78.48773] * 4,
        }
    )

    df = parse_inamhi_csv(observations, tz="America/Guayaquil")

    assert df["time"].tolist() == [
        pd.Timestamp("2025-01-10 20:00", tz="UTC"),
        pd.Timestamp("2025-01-13 13:30", tz="UTC"),
        pd.Timestamp("2025-02-04 04:45", tz="UTC"),
    ]


def test_inamhi_fetch_csv_filters_date_bbox_and_empty(tmp_path):
    data = tmp_path / "inamhi.csv"
    data.write_text(
        "station_id,lat,lon,time,air_temp_c\n"
        "M0024,-0.1783,-78.48773,2026-12-21T13:00:00Z,23.5\n"
        "M0024,-0.1783,-78.48773,2026-12-18T13:00:00Z,19.2\n"
        "M0500,-2.157,-79.9,2026-12-21T13:00:00Z,30.0\n",
        encoding="utf-8",
    )
    connector = connectors.get("inamhi", path=str(data))

    g = connector.fetch(QUITO_BBOX, dt.date(2026, 12, 21), dt.date(2026, 12, 21))

    assert list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert g.station_id.tolist() == ["M0024"]
    assert g.air_temp_c.tolist() == [23.5]

    empty = connector.fetch(QUITO_BBOX, dt.date(2025, 1, 1), dt.date(2025, 1, 31))
    assert isinstance(empty, gpd.GeoDataFrame)
    assert empty.empty
    assert list(empty.columns) == COLUMNS
    assert empty.crs.to_epsg() == 4326


@pytest.mark.parametrize(
    "options",
    [{"codes": ["M0024"]}, {"station_ids": [63771]}],
)
def test_inamhi_fetch_conventional_json(monkeypatch, options):
    calls = []
    payloads = []

    def fake_get(url, timeout):
        calls.append(("GET", url, timeout))
        return FakeResponse(INAMHI_CATALOGUE)

    def fake_post(url, json, timeout):
        calls.append(("POST", url, timeout))
        payloads.append(json)
        return FakeResponse(INAMHI_CONVENTIONAL)

    monkeypatch.setattr("requests.get", fake_get)
    monkeypatch.setattr("requests.post", fake_post)

    g = connectors.get("inamhi", **options).fetch(
        QUITO_BBOX, dt.date(2026, 12, 21), dt.date(2026, 12, 21)
    )

    assert calls == [("GET", STATIONS_URL, 60), ("POST", CONVENTIONAL_URL, 60)]
    assert payloads == [
        {
            "id_estacion": 63771,
            "table_names": [DRY_BULB_TABLE],
            "fecha_desde": "2026-12-21",
            "fecha_hasta": "2026-12-21",
        }
    ]
    assert list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert g.station_id.tolist() == ["M0024", "M0024"]
    assert g.name.tolist() == ["IÑAQUITO", "IÑAQUITO"]
    assert g.air_temp_c.tolist() == [23.5, 16.8]
    assert g.time.tolist() == [
        pd.Timestamp("2026-12-21 18:04:52.776178", tz="UTC"),
        pd.Timestamp("2026-12-21 13:14:12.045423", tz="UTC"),
    ]
    assert str(g.time.dt.tz) == "UTC"


def test_inamhi_fetch_empty_codes_no_network(monkeypatch):
    calls = []

    def fake_request(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("network should not be called")

    monkeypatch.setattr("requests.get", fake_request)
    monkeypatch.setattr("requests.post", fake_request)

    g = connectors.get("inamhi", codes=[]).fetch(
        QUITO_BBOX, dt.date(2026, 12, 21), dt.date(2026, 12, 21)
    )

    assert isinstance(g, gpd.GeoDataFrame)
    assert g.empty and list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert calls == []


def test_inamhi_fetch_requires_path_or_codes():
    with pytest.raises(ValueError, match="path"):
        connectors.get("inamhi").fetch(
            QUITO_BBOX, dt.date(2026, 12, 21), dt.date(2026, 12, 21)
        )


def test_inamhi_fetch_http_error(monkeypatch):
    error = requests.HTTPError("403 origin_not_allowed")
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: FakeResponse(error=error))

    with pytest.raises(requests.HTTPError) as exc:
        connectors.get("inamhi", codes=["M0024"]).fetch(
            QUITO_BBOX, dt.date(2026, 12, 21), dt.date(2026, 12, 21)
        )
    assert exc.value is error

SP_BBOX = (-46.83, -23.65, -46.36, -23.35)
RIO_BBOX = (-43.80, -23.08, -43.10, -22.75)

INMET_HEADER = (
    "Data;Hora UTC;PRECIPITAÇÃO TOTAL, HORÁRIO (mm);"
    "PRESSAO ATMOSFERICA AO NIVEL DA ESTACAO, HORARIA (mB);"
    "PRESSÃO ATMOSFERICA MAX.NA HORA ANT. (AUT) (mB);"
    "PRESSÃO ATMOSFERICA MIN. NA HORA ANT. (AUT) (mB);"
    "RADIACAO GLOBAL (Kj/m²);"
    "TEMPERATURA DO AR - BULBO SECO, HORARIA (°C);"
    "TEMPERATURA DO PONTO DE ORVALHO (°C);"
    "TEMPERATURA MÁXIMA NA HORA ANT. (AUT) (°C);"
    "TEMPERATURA MÍNIMA NA HORA ANT. (AUT) (°C);"
    "TEMPERATURA ORVALHO MAX. NA HORA ANT. (AUT) (°C);"
    "TEMPERATURA ORVALHO MIN. NA HORA ANT. (AUT) (°C);"
    "UMIDADE REL. MAX. NA HORA ANT. (AUT) (%);"
    "UMIDADE REL. MIN. NA HORA ANT. (AUT) (%);"
    "UMIDADE RELATIVA DO AR, HORARIA (%);"
    "VENTO, DIREÇÃO HORARIA (gr) (° (gr));"
    "VENTO, RAJADA MAXIMA (m/s);"
    "VENTO, VELOCIDADE HORARIA (m/s);"
)


def _inmet_csv(code, name, lat, lon, rows):
    header = [
        "REGIAO:;SE",
        "UF:;SP",
        f"ESTACAO:;{name}",
        f"CODIGO (WMO):;{code}",
        f"LATITUDE:;{lat}",
        f"LONGITUDE:;{lon}",
        "ALTITUDE:;785,64",
        "DATA DE FUNDACAO:;25/07/06",
    ]
    return "\n".join([*header, INMET_HEADER, *rows]) + "\n"


def _inmet_row(date, hour, temp):
    return (
        f"{date};{hour};0;926,9;926,9;926,4;;{temp};15;19,9;19,4;15,2;14,5;"
        "76;71;75;161;8,8;3,4;"
    )


INMET_ROWS_2024 = [
    _inmet_row("2023/12/30", "2300 UTC", "18,0"),   # outside requested date window
    _inmet_row("2024/01/01", "0000 UTC", "19,5"),
    _inmet_row("2024/01/01", "0100 UTC", "19,3"),
    _inmet_row("2024/01/01", "0200 UTC", ""),       # blank = missing
    _inmet_row("2024/01/01", "0300 UTC", "-9999"),  # sentinel = missing
    _inmet_row("2024/01/02", "2300 UTC", "21,6"),
    _inmet_row("2024/02/01", "0000 UTC", "22,4"),   # outside requested date window
]
INMET_CSV_2024 = _inmet_csv(
    "A701", "SAO PAULO - MIRANTE", "-23,49638888", "-46,61999999", INMET_ROWS_2024
)
INMET_CSV_RIO = _inmet_csv(
    "A601",
    "SEROPEDICA-ECOLOGIA AGRICOLA",
    "-22,75777777",
    "-43,68472221",
    [_inmet_row("2024/01/01", "0000 UTC", "25,5")],
)
INMET_HEADER_2000 = "DATA (YYYY-MM-DD);HORA (UTC);" + INMET_HEADER.split(";", 2)[2]
INMET_CSV_2000 = (
    "\n".join(
        [
            "REGIÃO:;SE",
            "UF:;RJ",
            "ESTAÇÃO:;ECOLOGIA AGRICOLA",
            "CODIGO (WMO):;A601",
            "LATITUDE:;-22,8",
            "LONGITUDE:;-43,68333333",
            "ALTITUDE:;33",
            "DATA DE FUNDAÇÃO (YYYY-MM-DD):;2000-05-07",
            INMET_HEADER_2000,
            "2000-05-07;00:00;" + ";".join(["-9999"] * 17) + ";",
            (
                "2000-05-07;12:00;0;926,9;926,9;926,4;;22,4;15;19,9;19,4;15,2;14,5;"
                "76;71;75;161;8,8;3,4;"
            ),
            (
                "2000-05-07;13:00;0;926,9;926,9;926,4;;22,6;15;19,9;19,4;15,2;14,5;"
                "76;71;75;161;8,8;3,4;"
            ),
        ]
    )
    + "\n"
)


def _inmet_zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text.encode("latin-1"))
    return buffer.getvalue()


INMET_ZIP_2024 = _inmet_zip(
    {
        "INMET_SE_SP_A701_SAO PAULO - MIRANTE_01-01-2024_A_31-01-2024.CSV": _inmet_csv(
            "A701",
            "SAO PAULO - MIRANTE",
            "-23,49638888",
            "-46,61999999",
            [_inmet_row("2024/01/01", "0000 UTC", "11,1")],
        ),
        "2024/INMET_SE_SP_A701_SAO PAULO - MIRANTE_01-01-2024_A_31-12-2024.CSV": (
            INMET_CSV_2024
        ),
        "2024/INMET_SE_RJ_A601_SEROPEDICA-ECOLOGIA AGRICOLA_01-01-2024_A_31-12-2024.CSV": (
            INMET_CSV_RIO
        ),
    }
)
INMET_ZIP_2023 = _inmet_zip(
    {
        "2023/INMET_SE_SP_A701_SAO PAULO - MIRANTE_01-01-2023_A_31-12-2023.CSV": _inmet_csv(
            "A701",
            "SAO PAULO - MIRANTE",
            "-23,49638888",
            "-46,61999999",
            [_inmet_row("2023/12/31", "2300 UTC", "17,7")],
        ),
    }
)


class FakeBinaryResponse(FakeResponse):
    def __init__(self, content, error=None):
        super().__init__(error=error)
        self.content = content


def test_inmet_registered():
    assert "inmet" in connectors.available()
    assert connectors.get("inmet").description


def test_inmet_parse_metadata_and_temperature():
    meta = parse_station_metadata(INMET_CSV_2024.encode("latin-1"))
    assert meta["station_id"] == "A701"
    assert meta["name"] == "SAO PAULO - MIRANTE"
    assert meta["region"] == "SE" and meta["state"] == "SP"
    assert meta["lat"] == pytest.approx(-23.49638888)
    assert meta["lon"] == pytest.approx(-46.61999999)
    assert parse_temperature("19,5") == 19.5
    for missing in ("", "  ", "Null", "-9999", "9999"):
        assert pd.isna(parse_temperature(missing))


def test_inmet_csv_keeps_fractional_temperatures():
    rows = [
        _inmet_row("2024/01/01", f"{hour:02d}00 UTC", value)
        for hour, value in enumerate([",5", "-,5", "-.5", "22,5", "", "-9999"])
    ]
    csv = _inmet_csv("A701", "MIRANTE", "-23,49", "-46,62", rows)
    df = parse_station_csv(csv.encode("latin-1"))
    assert df.air_temp_c.tolist() == [0.5, -0.5, -0.5, 22.5]


def test_inmet_parse_station_csv():
    df = parse_station_csv(INMET_CSV_2024.encode("latin-1"))

    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.station_id.tolist() == ["A701"] * 5
    assert df.name.tolist() == ["SAO PAULO - MIRANTE"] * 5
    assert df.lat.tolist() == pytest.approx([-23.49638888] * 5)
    assert df.lon.tolist() == pytest.approx([-46.61999999] * 5)
    assert df.air_temp_c.tolist() == [18.0, 19.5, 19.3, 21.6, 22.4]
    assert df.time.tolist() == [
        pd.Timestamp("2023-12-30 23:00", tz="UTC"),
        pd.Timestamp("2024-01-01 00:00", tz="UTC"),
        pd.Timestamp("2024-01-01 01:00", tz="UTC"),
        pd.Timestamp("2024-01-02 23:00", tz="UTC"),
        pd.Timestamp("2024-02-01 00:00", tz="UTC"),
    ]
    assert str(df.time.dt.tz) == "UTC"


def test_inmet_parse_station_csv_old_layout():
    df = parse_station_csv(INMET_CSV_2000.encode("latin-1"))

    assert df.station_id.tolist() == ["A601"] * 2
    assert df.name.tolist() == ["ECOLOGIA AGRICOLA"] * 2
    assert df.lat.tolist() == pytest.approx([-22.8] * 2)
    assert df.lon.tolist() == pytest.approx([-43.68333333] * 2)
    assert df.air_temp_c.tolist() == [22.4, 22.6]
    assert df.time.tolist() == [
        pd.Timestamp("2000-05-07 12:00", tz="UTC"),
        pd.Timestamp("2000-05-07 13:00", tz="UTC"),
    ]


def test_inmet_filter_observations():
    df = parse_station_csv(INMET_CSV_2024.encode("latin-1"))
    filtered = filter_observations(df, SP_BBOX, dt.date(2024, 1, 1), dt.date(2024, 1, 2))

    assert filtered.air_temp_c.tolist() == [19.5, 19.3, 21.6]
    assert filtered.time.tolist() == [
        pd.Timestamp("2024-01-01 00:00", tz="UTC"),
        pd.Timestamp("2024-01-01 01:00", tz="UTC"),
        pd.Timestamp("2024-01-02 23:00", tz="UTC"),
    ]
    assert filter_observations(df, RIO_BBOX).empty


def test_inmet_select_latest_members():
    names = [
        "INMET_SE_SP_A701_X_01-01-2026_A_31-08-2026.CSV",
        "2026/INMET_SE_SP_A701_X_01-01-2026_A_30-09-2026.CSV",
        "2026/INMET_SE_RJ_A602_Y_01-01-2026_A_30-09-2026.CSV",
        "2026/README.txt",
    ]

    assert select_latest_members(names) == [
        "2026/INMET_SE_RJ_A602_Y_01-01-2026_A_30-09-2026.CSV",
        "2026/INMET_SE_SP_A701_X_01-01-2026_A_30-09-2026.CSV",
    ]


def test_inmet_parse_annual_zip_latest_members_and_bbox():
    df = parse_annual_zip(
        INMET_ZIP_2024, bbox=SP_BBOX, start=dt.date(2024, 1, 1), end=dt.date(2024, 1, 2)
    )

    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.station_id.tolist() == ["A701"] * 3
    assert df.air_temp_c.tolist() == [19.5, 19.3, 21.6]

    rio = parse_annual_zip(
        INMET_ZIP_2024,
        bbox=RIO_BBOX,
        start=dt.date(2024, 1, 1),
        end=dt.date(2024, 1, 2),
        station_ids=["a601"],
    )
    assert rio.station_id.tolist() == ["A601"]
    assert rio.air_temp_c.tolist() == [25.5]

    none = parse_annual_zip(INMET_ZIP_2024, bbox=(0.0, 0.0, 0.1, 0.1))
    assert none.empty
    assert list(none.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]


def test_inmet_fetch_downloads_zip_and_filters(monkeypatch):
    calls = []

    def fake_get(url, headers, timeout):
        calls.append((url, headers, timeout))
        return FakeBinaryResponse(INMET_ZIP_2024)

    monkeypatch.setattr("requests.get", fake_get)

    g = connectors.get("inmet").fetch(SP_BBOX, dt.date(2024, 1, 1), dt.date(2024, 1, 2))

    assert calls == [(f"{BASE_URL}/2024.zip", HEADERS, 120)]
    assert calls[0][1]["User-Agent"] == "openuhi (+https://github.com/Joaquincuevas/openuhi)"
    assert list(g.columns) == COLUMNS and g.crs.to_epsg() == 4326
    assert g.station_id.tolist() == ["A701"] * 3
    assert g.name.tolist() == ["SAO PAULO - MIRANTE"] * 3
    assert g.air_temp_c.tolist() == [19.5, 19.3, 21.6]
    assert g.time.tolist() == [
        pd.Timestamp("2024-01-01 00:00", tz="UTC"),
        pd.Timestamp("2024-01-01 01:00", tz="UTC"),
        pd.Timestamp("2024-01-02 23:00", tz="UTC"),
    ]
    assert str(g.time.dt.tz) == "UTC"
    assert g.geometry.geom_type.tolist() == ["Point"] * 3
    assert g.geometry.iloc[0].x == pytest.approx(-46.61999999)
    assert g.geometry.iloc[0].y == pytest.approx(-23.49638888)


def test_inmet_fetch_spans_years(monkeypatch):
    payloads = {"2023": INMET_ZIP_2023, "2024": INMET_ZIP_2024}
    urls = []

    def fake_get(url, headers, timeout):
        urls.append(url)
        return FakeBinaryResponse(payloads[url.rsplit("/", 1)[-1].split(".")[0]])

    monkeypatch.setattr("requests.get", fake_get)

    g = connectors.get("inmet").fetch(SP_BBOX, dt.date(2023, 12, 31), dt.date(2024, 1, 1))

    assert urls == [f"{BASE_URL}/2023.zip", f"{BASE_URL}/2024.zip"]
    assert g.air_temp_c.tolist() == [17.7, 19.5, 19.3]
    assert g.time.tolist() == [
        pd.Timestamp("2023-12-31 23:00", tz="UTC"),
        pd.Timestamp("2024-01-01 00:00", tz="UTC"),
        pd.Timestamp("2024-01-01 01:00", tz="UTC"),
    ]


def test_inmet_fetch_local_path_without_network(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("network should not be called")

    monkeypatch.setattr("requests.get", forbidden)
    archive = tmp_path / "2024.zip"
    archive.write_bytes(INMET_ZIP_2024)

    g = connectors.get("inmet", path=str(archive)).fetch(
        SP_BBOX, dt.date(2024, 1, 1), dt.date(2024, 1, 2)
    )
    assert g.air_temp_c.tolist() == [19.5, 19.3, 21.6]

    station = tmp_path / "A701.CSV"
    station.write_bytes(INMET_CSV_2024.encode("latin-1"))
    g = connectors.get("inmet", path=str(station)).fetch(
        SP_BBOX, dt.date(2024, 1, 1), dt.date(2024, 1, 2)
    )
    assert g.station_id.tolist() == ["A701"] * 3
    assert g.air_temp_c.tolist() == [19.5, 19.3, 21.6]

    empty = connectors.get("inmet", path=str(archive)).fetch(
        (-74.0, -10.0, -73.0, -9.0), dt.date(2024, 1, 1), dt.date(2024, 1, 2)
    )
    assert isinstance(empty, gpd.GeoDataFrame)
    assert empty.empty and list(empty.columns) == COLUMNS
    assert empty.crs.to_epsg() == 4326


def test_inmet_fetch_http_error(monkeypatch):
    error = requests.HTTPError("503 Server Error")
    monkeypatch.setattr(
        "requests.get", lambda *args, **kwargs: FakeBinaryResponse(b"", error=error)
    )

    with pytest.raises(requests.HTTPError) as exc:
        connectors.get("inmet").fetch(SP_BBOX, dt.date(2024, 1, 1), dt.date(2024, 1, 1))
    assert exc.value is error


def _inmet_http_response(url, status, content=b""):
    response = requests.Response()
    response.status_code = status
    response._content = content
    response.url = url
    return response


def test_inmet_fetch_skips_missing_year_with_warning(monkeypatch, caplog):
    archive = _inmet_zip(
        {
            "2024/INMET_SE_SP_A701_SAO PAULO - MIRANTE_01-01-2024_A_31-12-2024.CSV": _inmet_csv(
                "A701",
                "SAO PAULO - MIRANTE",
                "-23,49638888",
                "-46,61999999",
                [_inmet_row("2024/12/31", "2300 UTC", "23,1")],
            )
        }
    )
    calls = []

    def fake_get(url, headers, timeout):
        calls.append(url)
        if url == f"{BASE_URL}/2024.zip":
            return _inmet_http_response(url, 200, archive)
        return _inmet_http_response(url, 404)

    monkeypatch.setattr("requests.get", fake_get)
    with caplog.at_level(logging.WARNING, logger="openuhi"):
        g = connectors.get("inmet").fetch(
            SP_BBOX, dt.date(2024, 12, 31), dt.date(2025, 1, 1)
        )

    assert calls == [f"{BASE_URL}/2024.zip", f"{BASE_URL}/2025.zip"]
    assert g.station_id.tolist() == ["A701"]
    assert g.air_temp_c.tolist() == [23.1]
    assert g.time.tolist() == [pd.Timestamp("2024-12-31 23:00", tz="UTC")]
    records = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(records) == 1
    assert "2025" in records[0].getMessage() and "404" in records[0].getMessage()


def test_inmet_fetch_all_years_missing_returns_empty(monkeypatch, caplog):
    monkeypatch.setattr(
        "requests.get",
        lambda url, headers, timeout: _inmet_http_response(url, 404),
    )

    with caplog.at_level(logging.WARNING, logger="openuhi"):
        g = connectors.get("inmet").fetch(
            SP_BBOX, dt.date(2027, 12, 31), dt.date(2028, 1, 1)
        )

    assert isinstance(g, gpd.GeoDataFrame)
    assert g.empty and list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 2
    assert "2027" in messages[0] and "2028" in messages[1]


@pytest.mark.parametrize("status", [403, 500])
def test_inmet_fetch_other_http_errors_still_raise(monkeypatch, status):
    monkeypatch.setattr(
        "requests.get",
        lambda url, headers, timeout: _inmet_http_response(url, status),
    )

    with pytest.raises(requests.HTTPError):
        connectors.get("inmet").fetch(SP_BBOX, dt.date(2024, 1, 1), dt.date(2024, 1, 1))


SMN_BBOX = (-59.0, -35.0, -58.0, -34.0)

SMN_STATIONS = {
    "type": "FeatureCollection",
    "features": [
        {
            "id": "0-20000-0-87585",
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-58.48397, -34.59022, 25.0]},
            "properties": {
                "name": "BUENOS AIRES OBSERVATORIO",
                "wigos_station_identifier": "0-20000-0-87585",
            },
        },
        {
            "id": "0-32-0-0087587AUTO",
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-58.48385, -34.59017]},
            "properties": {
                "name": "BUENOS AIRES OBSERVATORIO AUTO",
                "wigos_station_identifier": "0-32-0-0087587AUTO",
            },
        },
        {
            "id": "0-32-0-0018346AUTO",
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-59.79034, -37.70179, 210.0]},
            "properties": {
                "name": "BENITO JUAREZ AUTO",
                "wigos_station_identifier": "0-32-0-0018346AUTO",
            },
        },
    ],
}


def smn_feature(station, value, time, name="air_temperature", units="Celsius",
                lon=-58.48, lat=-34.59):
    return {
        "type": "Feature",
        "id": f"{station}-{time}-{name}",
        "geometry": {"type": "Point", "coordinates": [lon, lat, 25.0]},
        "properties": {
            "description": None,
            "name": name,
            "phenomenonTime": time,
            "reportTime": time,
            "units": units,
            "value": value,
            "wigos_station_identifier": station,
        },
    }


def test_smn_registered():
    assert "smn" in connectors.available()
    assert connectors.get("smn").description


def test_smn_parse_observations():
    payload = {
        "type": "FeatureCollection",
        "features": [
            smn_feature("0-20000-0-87585", 27.2, "2026-12-20T12:00:00Z"),
            smn_feature("0-32-0-0018346AUTO", 300.15, "2026-12-20T13:00:00Z",
                        units="Kelvin", lon=-59.79, lat=-37.70),
            smn_feature("0-20000-0-87585", 1012.0, "2026-12-20T12:00:00Z",
                        name="non_coordinate_pressure", units="hPa"),
            smn_feature("0-20000-0-99999", 21.5, "2026-12-20T14:00:00Z"),
            smn_feature("0-20000-0-87585", None, "2026-12-20T15:00:00Z"),
        ],
    }

    df = parse_smn_observations(payload, SMN_STATIONS)

    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.station_id.tolist() == [
        "0-20000-0-87585",
        "0-32-0-0018346AUTO",
        "0-20000-0-99999",
    ]
    assert df.name.tolist() == [
        "BUENOS AIRES OBSERVATORIO",
        "BENITO JUAREZ AUTO",
        "0-20000-0-99999",
    ]
    assert df.lat.tolist() == pytest.approx([-34.59, -37.70, -34.59])
    assert df.lon.tolist() == pytest.approx([-58.48, -59.79, -58.48])
    assert df.time.tolist() == [
        pd.Timestamp("2026-12-20 12:00", tz="UTC"),
        pd.Timestamp("2026-12-20 13:00", tz="UTC"),
        pd.Timestamp("2026-12-20 14:00", tz="UTC"),
    ]
    assert df.air_temp_c.tolist() == pytest.approx([27.2, 27.0, 21.5])
    assert str(df.time.dt.tz) == "UTC"


def test_smn_parse_observations_empty_payload():
    df = parse_smn_observations({"type": "FeatureCollection", "features": []})

    assert df.empty
    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]


def test_smn_fetch(monkeypatch):
    calls = []
    next_page = (
        "http://w2b.smn.gov.ar/oapi/collections/urn:wmo:md:ar-smn:slt0ci/items"
        "?offset=2&limit=2&name=air_temperature"
    )
    pages = {
        "urn:wmo:md:ar-smn:slt0ci": [
            {
                "type": "FeatureCollection",
                "features": [
                    smn_feature("0-20000-0-87585", 27.2, "2026-12-20T12:00:00Z"),
                    smn_feature("0-20000-0-87585", 5.0, "2026-12-18T12:00:00Z"),
                    smn_feature("0-20000-0-87585", 1012.0, "2026-12-20T12:00:00Z",
                                name="non_coordinate_pressure", units="hPa"),
                ],
                "links": [{"rel": "next", "href": next_page}],
            },
            {
                "type": "FeatureCollection",
                "features": [
                    smn_feature("0-20000-0-87585", 29.4, "2026-12-21T12:00:00Z"),
                    smn_feature("0-20000-0-87453", 24.0, "2026-12-20T12:00:00Z",
                                lon=-69.58, lat=-35.48),
                ],
                "links": [],
            },
        ],
        "urn:wmo:md:ar-smn:autosmn": [
            {
                "type": "FeatureCollection",
                "features": [
                    smn_feature("0-32-0-0087587AUTO", 27.44, "2026-12-20T17:00:00Z"),
                ],
                "links": [],
            },
        ],
    }

    def fake_get(url, params=None, timeout=60):
        calls.append((url, params, timeout))
        if url == SMN_STATIONS_URL:
            return FakeResponse(SMN_STATIONS)
        for key, collection_pages in pages.items():
            if f"/{key}/items" in url:
                if params is None:
                    return FakeResponse(collection_pages[1])
                return FakeResponse(collection_pages[0])
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr("requests.get", fake_get)

    g = connectors.get("smn").fetch(
        SMN_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )

    expected_params = {
        "f": "json",
        "name": "air_temperature",
        "datetime": "2026-12-20T00:00:00Z/2026-12-22T00:00:00Z",
        "bbox": "-59,-35,-58,-34",
        "limit": SMN_PAGE_SIZE,
    }
    assert calls[0] == (
        f"{SMN_BASE}/collections/{SMN_COLLECTIONS[0]}/items",
        expected_params,
        60,
    )
    assert calls[1] == (next_page.replace("http://", "https://"), None, 60)
    assert calls[2] == (
        f"{SMN_BASE}/collections/{SMN_COLLECTIONS[1]}/items",
        expected_params,
        60,
    )
    assert calls[3] == (SMN_STATIONS_URL, {"f": "json", "limit": SMN_PAGE_SIZE}, 60)
    assert len(calls) == 4
    assert list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert g.station_id.tolist() == [
        "0-20000-0-87585",
        "0-20000-0-87585",
        "0-32-0-0087587AUTO",
    ]
    assert g.name.tolist() == [
        "BUENOS AIRES OBSERVATORIO",
        "BUENOS AIRES OBSERVATORIO",
        "BUENOS AIRES OBSERVATORIO AUTO",
    ]
    assert g.air_temp_c.tolist() == pytest.approx([27.2, 29.4, 27.44])
    assert g.time.tolist() == [
        pd.Timestamp("2026-12-20 12:00", tz="UTC"),
        pd.Timestamp("2026-12-21 12:00", tz="UTC"),
        pd.Timestamp("2026-12-20 17:00", tz="UTC"),
    ]
    assert str(g.time.dt.tz) == "UTC"


def test_smn_fetch_empty(monkeypatch):
    calls = []

    def fake_get(url, params=None, timeout=60):
        calls.append((url, params))
        return FakeResponse({"type": "FeatureCollection", "features": []})

    monkeypatch.setattr("requests.get", fake_get)

    g = connectors.get("smn").fetch(
        SMN_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 20)
    )

    assert isinstance(g, gpd.GeoDataFrame)
    assert g.empty and list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert len(calls) == 2
    assert calls[0][0].endswith(f"/{SMN_COLLECTIONS[0]}/items")
    assert calls[1][0].endswith(f"/{SMN_COLLECTIONS[1]}/items")


def test_smn_fetch_http_error(monkeypatch):
    error = requests.HTTPError("503 Service Unavailable")
    monkeypatch.setattr(
        "requests.get", lambda url, params=None, timeout=60: FakeResponse(error=error)
    )

    with pytest.raises(requests.HTTPError) as exc:
        connectors.get("smn").fetch(
            SMN_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 20)
        )
    assert exc.value is error


CDMX_BBOX = (-99.30, 19.20, -99.05, 19.55)
SMN_MX_CATALOG = [
    {
        "estacion_m": "TACUBAYA",
        "nombre_estacion": "TACUBAYA",
        "longitud": "-99.19664722",
        "latitud": "19.40375",
        "organismo": "SMN",
        "tipoestacion": "ESMA",
        "fecha_local": "2026-10-01 04:20:00",
    },
    {
        "estacion_m": "ACAPONETASMN",
        "nombre_estacion": "ACAPONETA",
        "longitud": "-105.38527778",
        "latitud": "22.46638889",
        "organismo": "SMN",
        "tipoestacion": "EMA",
        "fecha_local": "2026-12-30 09:50:00",
    },
    {
        "estacion_m": "PRESAMADINSMN",
        "nombre_estacion": "PRESA MADÍN",
        "longitud": "-99.26393056",
        "latitud": "19.5277",
        "organismo": "SMN",
        "tipoestacion": "EMA",
        "fecha_local": "2026-10-01 04:20:00",
    },
    {
        "estacion_m": "CABOS",
        "nombre_estacion": "LOS CABOS",
        "longitud": "-109.717405",
        "latitud": "23.078611",
        "organismo": "SMN",
        "tipoestacion": "ESMA",
        "fecha_local": "2026-10-01 04:20:05",
    },
    {
        "estacion_m": "CABOS",
        "nombre_estacion": "LOS CABOS",
        "longitud": "-109.717405",
        "latitud": "23.078611",
        "organismo": "SMN",
        "tipoestacion": "ESMA",
        "fecha_local": "2026-10-01 04:20:05",
    },
]


def _smn_mx_csv(
    name,
    lat,
    lon,
    rows,
    *,
    ema=False,
):
    if ema:
        header = (
            '"Fecha Local","Fecha UTC","Dirección del Viento","Dirección de ráfaga (grados)",'
            '"Rapidez de viento (km/h)","Rapidez de ráfaga (km/h)","Temperatura del Aire (°C)",'
            '"Humedad relativa (%)","Presión Atmosférica (hpa)","Precipitación (mm)",'
            '"Radiación Solar (W/m²)"'
        )
    else:
        header = (
            '"Fecha Local","Fecha UTC","Temperatura del Aire (°C)","Precipitación (mm)",'
            '"Humedad relativa (%)","Presión Atmosférica (hpa)","Radiación Solar (W/m²)",'
            '"Dirección del Viento (grados)","Rapidez de viento (km/h)",'
            '"Dirección de ráfaga (grados)","Rapidez de ráfaga (km/h)"'
        )
    body = "\n".join(rows)
    return (
        '\ufeff"Servicio Meteorológico Nacional"\n'
        "\n"
        f"Estación,{name}\n"
        'Estado,"Ciudad de México"\n'
        'Municipio,"Miguel Hidalgo"\n'
        f"Latitud,{lat}\n"
        f"Longitud,{lon}\n"
        "Altitud,2303\n"
        "\n"
        f"{header}\n"
        f"{body}\n"
    )


def _smn_mx_row(local, utc, temp, *, ema=False):
    if ema:
        return f'"{local}","{utc}",179.0,5.0,7.1,12.2,{temp},93,1010.5,0,'
    return f'"{local}","{utc}",{temp},0,56,773.2,0,277.6,5.4,206.0,12.6'


SMN_MX_CSV_TACUBAYA = _smn_mx_csv(
    "TACUBAYA",
    "19.40375",
    "-99.19664722",
    [
        _smn_mx_row("2026-12-19 17:50:00", "2026-12-19 23:50:00", "11.0"),  # previous UTC day
        _smn_mx_row("2026-12-19 18:00:00", "2026-12-20 00:00:00", "10.8"),
        _smn_mx_row("2026-12-20 12:00:00", "2026-12-20 18:00:00", ""),  # missing
        _smn_mx_row("2026-12-20 12:10:00", "2026-12-20 18:10:00", r"\N"),  # invalid
        _smn_mx_row("2026-12-20 12:20:00", "2026-12-20 18:20:00", "n/a"),
        _smn_mx_row("2026-12-20 13:00:00", "2026-12-20 19:00:00", "12.4"),
        _smn_mx_row("2026-12-21 17:50:00", "2026-12-21 23:50:00", "13.1"),
        _smn_mx_row("2026-12-21 18:00:00", "2026-12-22 00:00:00", "13.0"),  # next UTC day
    ],
)
SMN_MX_CSV_PRESA = _smn_mx_csv(
    "PRESA MADÍN",
    "19.5277",
    "-99.26393056",
    [_smn_mx_row("2026-12-20 12:00:00", "2026-12-20 18:00:00", "14.2", ema=True)],
    ema=True,
)
SMN_MX_NOT_FOUND = "Error al generar el reporte: No se encontró la estación."


class FakeSMNMXResponse:
    def __init__(self, content=b"", status_code=200):
        if isinstance(content, str):
            content = content.encode("utf-8")
        self.content = content
        self.status_code = status_code


@pytest.fixture(autouse=True)
def _clear_smn_mx_cache(monkeypatch):
    clear_smn_mx_cache()
    monkeypatch.setattr(
        "openuhi.connectors.smn_mx.utc_today", lambda: dt.date(2026, 12, 30)
    )
    yield
    clear_smn_mx_cache()


def test_smn_mx_registered():
    assert "smn_mx" in connectors.available()
    assert connectors.get("smn_mx").description
    registered = {
        ep.name: ep.value for ep in entry_points(group="openuhi.connectors")
    }
    assert registered["smn_mx"] == "openuhi.connectors.smn_mx:SMNMXConnector"


def test_smn_mx_parse_catalog_and_bbox_ignores_stale_timestamps():
    catalog = parse_catalog(SMN_MX_CATALOG)
    assert list(catalog.columns) == ["station_id", "name", "report_name", "lat", "lon"]
    assert catalog.station_id.tolist() == [
        "TACUBAYA",
        "ACAPONETASMN",
        "PRESAMADINSMN",
        "CABOS",
    ]
    assert catalog.loc[catalog.station_id == "ACAPONETASMN", "report_name"].iloc[0] == "ACAPONETA"
    assert catalog.loc[catalog.station_id == "PRESAMADINSMN", "name"].iloc[0] == "PRESA MADÍN"

    selected = filter_catalog_bbox(catalog, CDMX_BBOX)
    assert selected.station_id.tolist() == ["TACUBAYA", "PRESAMADINSMN"]
    # TACUBAYA and PRESA MADÍN keep stale October catalogue timestamps, but they
    # are still selected because their coordinates fall inside the bbox.
    stale_in_bbox = [
        row["estacion_m"]
        for row in SMN_MX_CATALOG
        if row["estacion_m"] in set(selected.station_id) and row["fecha_local"].startswith("2026-10")
    ]
    assert stale_in_bbox == ["TACUBAYA", "PRESAMADINSMN"]
    outside = filter_catalog_bbox(catalog, (-106.0, 22.0, -105.0, 23.0))
    assert outside.station_id.tolist() == ["ACAPONETASMN"]


def test_smn_mx_parse_station_csv_header_utc_and_invalid_temps():
    meta = parse_smn_mx_metadata(SMN_MX_CSV_TACUBAYA)
    assert meta["station_id"] == "TACUBAYA"
    assert meta["lat"] == pytest.approx(19.40375)
    assert meta["lon"] == pytest.approx(-99.19664722)
    assert parse_smn_mx_temperature("10.8") == 10.8
    for missing in ("", "  ", r"\N", "n/a", "Null"):
        assert pd.isna(parse_smn_mx_temperature(missing))

    df = parse_smn_mx_csv(SMN_MX_CSV_TACUBAYA)
    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.air_temp_c.tolist() == [11.0, 10.8, 12.4, 13.1, 13.0]
    assert df.time.tolist() == [
        pd.Timestamp("2026-12-19 23:50", tz="UTC"),
        pd.Timestamp("2026-12-20 00:00", tz="UTC"),
        pd.Timestamp("2026-12-20 19:00", tz="UTC"),
        pd.Timestamp("2026-12-21 23:50", tz="UTC"),
        pd.Timestamp("2026-12-22 00:00", tz="UTC"),
    ]
    assert str(df.time.dt.tz) == "UTC"

    ema = parse_smn_mx_csv(SMN_MX_CSV_PRESA)
    assert ema.station_id.tolist() == ["PRESA MADÍN"]
    assert ema.air_temp_c.tolist() == [14.2]
    assert ema.time.iloc[0] == pd.Timestamp("2026-12-20 18:00", tz="UTC")


def test_smn_mx_fetch_filters_bbox_dates_and_schema(monkeypatch):
    calls = []

    def fake_get(url, params=None, headers=None, timeout=60):
        calls.append((url, params, headers, timeout))
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(json.dumps(SMN_MX_CATALOG))
        name = (params or {}).get("nombre_estacion")
        if name == "TACUBAYA":
            return FakeSMNMXResponse(SMN_MX_CSV_TACUBAYA)
        if name == "PRESA MADÍN":
            return FakeSMNMXResponse(SMN_MX_CSV_PRESA)
        raise AssertionError(f"unexpected station request: {url} {params}")

    monkeypatch.setattr("requests.get", fake_get)
    g = connectors.get("smn_mx").fetch(
        CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )

    assert calls[0][0] == SMN_MX_CATALOG_URL
    assert calls[0][2] == SMN_MX_HEADERS
    assert calls[0][2]["User-Agent"] == "openuhi (+https://github.com/Joaquincuevas/openuhi)"
    requested = [call[1]["nombre_estacion"] for call in calls[1:]]
    assert requested == ["TACUBAYA", "PRESA MADÍN"]
    assert all(call[0] == SMN_MX_REPORT_URL for call in calls[1:])
    assert all(call[1] == smn_mx_report_params(call[1]["nombre_estacion"]) for call in calls[1:])
    assert all(call[2]["User-Agent"] == SMN_MX_HEADERS["User-Agent"] for call in calls)
    assert "Mozilla" not in calls[0][2]["User-Agent"]

    assert list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    assert g.station_id.tolist() == ["TACUBAYA", "TACUBAYA", "TACUBAYA", "PRESAMADINSMN"]
    assert g.name.tolist() == ["TACUBAYA", "TACUBAYA", "TACUBAYA", "PRESA MADÍN"]
    assert g.air_temp_c.tolist() == [10.8, 12.4, 13.1, 14.2]
    assert g.time.tolist() == [
        pd.Timestamp("2026-12-20 00:00", tz="UTC"),
        pd.Timestamp("2026-12-20 19:00", tz="UTC"),
        pd.Timestamp("2026-12-21 23:50", tz="UTC"),
        pd.Timestamp("2026-12-20 18:00", tz="UTC"),
    ]
    assert str(g.time.dt.tz) == "UTC"
    assert g.geometry.geom_type.tolist() == ["Point"] * 4
    assert g.geometry.iloc[0].x == pytest.approx(-99.19664722)
    assert g.geometry.iloc[0].y == pytest.approx(19.40375)


def test_smn_mx_fetch_skips_404_empty_and_malformed(monkeypatch, caplog):
    catalog = [
        SMN_MX_CATALOG[0],
        {
            "estacion_m": "TEZONTLE",
            "nombre_estacion": "TEZONTLE",
            "longitud": "-99.09963889",
            "latitud": "19.38490278",
            "fecha_local": "2026-10-01 04:20:00",
        },
        {
            "estacion_m": "MOLINODELREY",
            "nombre_estacion": "MOLINO DEL REY",
            "longitud": "-99.19226389",
            "latitud": "19.41641667",
            "fecha_local": "2026-10-01 04:20:00",
        },
        {
            "estacion_m": "CCA",
            "nombre_estacion": "CCA",
            "longitud": "-99.175523",
            "latitud": "19.315222",
            "fecha_local": "2026-10-01 04:20:05",
        },
        SMN_MX_CATALOG[2],
    ]

    def fake_get(url, params=None, headers=None, timeout=60):
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(json.dumps(catalog))
        name = (params or {}).get("nombre_estacion")
        if name == "TACUBAYA":
            return FakeSMNMXResponse(SMN_MX_CSV_TACUBAYA)
        if name == "TEZONTLE":
            return FakeSMNMXResponse(b"", status_code=404)
        if name == "MOLINO DEL REY":
            return FakeSMNMXResponse(b"")
        if name == "CCA":
            return FakeSMNMXResponse("not,a,valid,sivea,report\n1,2,3\n")
        if name == "PRESA MADÍN":
            return FakeSMNMXResponse(SMN_MX_NOT_FOUND)
        raise AssertionError(f"unexpected station request: {name}")

    monkeypatch.setattr("requests.get", fake_get)
    with caplog.at_level(logging.WARNING, logger="openuhi"):
        g = connectors.get("smn_mx").fetch(
            CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
        )

    assert g.station_id.tolist() == ["TACUBAYA", "TACUBAYA", "TACUBAYA"]
    assert g.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 4
    assert any("404" in message and "TEZONTLE" in message for message in messages)
    assert any("empty" in message and "MOLINO" in message for message in messages)
    assert any("could not be parsed" in message and "CCA" in message for message in messages)
    assert any("not found" in message and "PRESA" in message for message in messages)


def test_smn_mx_non_utf8_report_is_skipped_and_not_cached(monkeypatch, tmp_path, caplog):
    catalog = [
        {"estacion_m": "BAD", "nombre_estacion": "BAD", "latitud": 1, "longitud": 2},
        {"estacion_m": "GOOD", "nombre_estacion": "GOOD", "latitud": 1, "longitud": 3},
    ]
    good_report = _smn_mx_csv(
        "GOOD", 1, 3, [_smn_mx_row("2026-12-20 12:00:00", "2026-12-20 18:00:00", "14.2")]
    )
    recovered_report = _smn_mx_csv(
        "BAD", 1, 2, [_smn_mx_row("2026-12-20 12:00:00", "2026-12-20 18:00:00", "15.0")]
    )
    unreadable = b"\xff"
    report_bodies = [unreadable, recovered_report]
    calls = []

    def fake_get(url, params=None, headers=None, timeout=60):
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(json.dumps(catalog))
        assert url == SMN_MX_REPORT_URL
        name = params["nombre_estacion"]
        calls.append(name)
        if name == "BAD":
            return FakeSMNMXResponse(report_bodies.pop(0))
        assert name == "GOOD"
        return FakeSMNMXResponse(good_report)

    monkeypatch.setattr("requests.get", fake_get)
    cache_dir = tmp_path / "cache"
    connector = connectors.get("smn_mx", cache_dir=str(cache_dir))
    args = ((0, 0, 4, 4), dt.date(2026, 12, 20), dt.date(2026, 12, 21))

    with caplog.at_level(logging.WARNING, logger="openuhi"):
        first = connector.fetch(*args)
    assert first.station_id.tolist() == ["GOOD"]
    assert first.air_temp_c.tolist() == [14.2]
    assert any("BAD" in msg and "skipping" in msg for msg in caplog.messages)
    assert sorted(path.read_bytes() for path in cache_dir.iterdir()) == sorted(
        [json.dumps(catalog).encode("utf-8"), good_report.encode("utf-8")]
    )

    second = connector.fetch(*args)
    assert second.station_id.tolist() == ["BAD", "GOOD"]
    assert second.air_temp_c.tolist() == [15.0, 14.2]
    assert calls == ["BAD", "GOOD", "BAD"]


def test_smn_mx_fetch_local_path_and_cache(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("network should not be called")

    station = tmp_path / "TACUBAYA_90_dias.csv"
    station.write_text(SMN_MX_CSV_TACUBAYA, encoding="utf-8")
    monkeypatch.setattr("requests.get", forbidden)
    g = connectors.get("smn_mx", path=str(station)).fetch(
        CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )
    assert g.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    assert list(g.columns) == COLUMNS and g.crs.to_epsg() == 4326

    folder = tmp_path / "reports"
    folder.mkdir()
    (folder / "TACUBAYA.csv").write_text(SMN_MX_CSV_TACUBAYA, encoding="utf-8")
    (folder / "PRESA.csv").write_text(SMN_MX_CSV_PRESA, encoding="utf-8")
    g = connectors.get("smn_mx", path=str(folder)).fetch(
        CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )
    assert sorted(g.station_id.unique()) == ["PRESA MADÍN", "TACUBAYA"]
    assert sorted(g.air_temp_c.tolist()) == [10.8, 12.4, 13.1, 14.2]

    empty = connectors.get("smn_mx", path=str(station)).fetch(
        (-106.0, 22.0, -105.0, 23.0), dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )
    assert isinstance(empty, gpd.GeoDataFrame)
    assert empty.empty and list(empty.columns) == COLUMNS
    assert empty.crs.to_epsg() == 4326

    calls = []

    def fake_get(url, params=None, headers=None, timeout=60):
        calls.append(url if params is None else (url, params["nombre_estacion"]))
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(json.dumps([SMN_MX_CATALOG[0]]))
        return FakeSMNMXResponse(SMN_MX_CSV_TACUBAYA)

    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("requests.get", fake_get)
    first = connectors.get("smn_mx", cache_dir=str(cache_dir)).fetch(
        CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )
    second = connectors.get("smn_mx", cache_dir=str(cache_dir)).fetch(
        CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )
    assert first.air_temp_c.tolist() == second.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    assert calls == [SMN_MX_CATALOG_URL, (SMN_MX_REPORT_URL, "TACUBAYA")]
    assert any(cache_dir.iterdir())


def test_smn_mx_fetch_catalog_http_error(monkeypatch):
    monkeypatch.setattr(
        "requests.get",
        lambda url, params=None, headers=None, timeout=60: FakeSMNMXResponse(
            b"nope", status_code=503
        ),
    )
    with pytest.raises(RuntimeError, match="HTTP 503"):
        connectors.get("smn_mx").fetch(
            CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
        )


SMN_MX_HTML_ERROR = "<html><body>This page can't be displayed</body></html>"


def test_smn_mx_html_catalogue_is_not_cached(monkeypatch, tmp_path):
    cache_dir = tmp_path / "cache"
    calls = []
    catalogue_bodies = [SMN_MX_HTML_ERROR, json.dumps([SMN_MX_CATALOG[0]])]

    def fake_get(url, params=None, headers=None, timeout=60):
        calls.append(url if params is None else (url, params["nombre_estacion"]))
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(catalogue_bodies.pop(0))
        return FakeSMNMXResponse(SMN_MX_CSV_TACUBAYA)

    monkeypatch.setattr("requests.get", fake_get)
    connector = connectors.get("smn_mx", cache_dir=str(cache_dir))

    with pytest.raises(ValueError, match="not valid JSON"):
        connector.fetch(CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21))
    assert calls == [SMN_MX_CATALOG_URL]
    cached = list(cache_dir.glob("*")) if cache_dir.exists() else []
    assert cached == []
    assert all(SMN_MX_HTML_ERROR.encode("utf-8") not in path.read_bytes() for path in cached)

    g = connector.fetch(CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21))
    assert g.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    assert calls == [
        SMN_MX_CATALOG_URL,
        SMN_MX_CATALOG_URL,
        (SMN_MX_REPORT_URL, "TACUBAYA"),
    ]
    cached_text = " ".join(path.read_text(encoding="utf-8") for path in cache_dir.iterdir())
    assert "TACUBAYA" in cached_text
    assert "This page can't be displayed" not in cached_text

    again = connector.fetch(CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21))
    assert again.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    assert calls == [
        SMN_MX_CATALOG_URL,
        SMN_MX_CATALOG_URL,
        (SMN_MX_REPORT_URL, "TACUBAYA"),
    ]


def test_smn_mx_invalid_report_is_not_cached(monkeypatch, tmp_path):
    cache_dir = tmp_path / "cache"
    report_bodies = [SMN_MX_HTML_ERROR, SMN_MX_CSV_TACUBAYA]
    calls = []

    def fake_get(url, params=None, headers=None, timeout=60):
        calls.append(url if params is None else (url, params["nombre_estacion"]))
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(json.dumps([SMN_MX_CATALOG[0]]))
        return FakeSMNMXResponse(report_bodies.pop(0))

    monkeypatch.setattr("requests.get", fake_get)
    connector = connectors.get("smn_mx", cache_dir=str(cache_dir))

    first = connector.fetch(CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21))
    assert first.empty and list(first.columns) == COLUMNS
    cached_text = " ".join(path.read_text(encoding="utf-8") for path in cache_dir.iterdir())
    assert "This page can't be displayed" not in cached_text

    second = connector.fetch(CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21))
    assert second.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    assert calls == [
        SMN_MX_CATALOG_URL,
        (SMN_MX_REPORT_URL, "TACUBAYA"),
        (SMN_MX_REPORT_URL, "TACUBAYA"),
    ]


def test_smn_mx_invalid_catalogue_cache_is_dropped(monkeypatch, tmp_path):
    from openuhi.connectors.smn_mx import _cache_filename

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    stale = cache_dir / _cache_filename(SMN_MX_CATALOG_URL)
    stale.write_text(SMN_MX_HTML_ERROR, encoding="utf-8")
    calls = []

    def fake_get(url, params=None, headers=None, timeout=60):
        calls.append(url if params is None else (url, params["nombre_estacion"]))
        if url == SMN_MX_CATALOG_URL:
            return FakeSMNMXResponse(json.dumps([SMN_MX_CATALOG[0]]))
        return FakeSMNMXResponse(SMN_MX_CSV_TACUBAYA)

    monkeypatch.setattr("requests.get", fake_get)
    g = connectors.get("smn_mx", cache_dir=str(cache_dir)).fetch(
        CDMX_BBOX, dt.date(2026, 12, 20), dt.date(2026, 12, 21)
    )
    assert g.air_temp_c.tolist() == [10.8, 12.4, 13.1]
    assert calls[0] == SMN_MX_CATALOG_URL
    assert "This page can't be displayed" not in stale.read_text(encoding="utf-8")


def test_smn_mx_period_older_than_rolling_window_skips_downloads(monkeypatch, caplog):
    def forbidden(*args, **kwargs):
        raise AssertionError("network should not be called")

    monkeypatch.setattr("requests.get", forbidden)
    with caplog.at_level(logging.WARNING, logger="openuhi"):
        g = connectors.get("smn_mx").fetch(
            CDMX_BBOX, dt.date(2026, 1, 1), dt.date(2026, 1, 2)
        )

    assert isinstance(g, gpd.GeoDataFrame)
    assert g.empty and list(g.columns) == COLUMNS
    assert g.crs.to_epsg() == 4326
    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 1
    assert "90-day" in messages[0]
    assert "2026-01-01" in messages[0] and "2026-01-02" in messages[0]


# Synthetic IDEAM records. The API returns station codes and measurements as strings.
IDEAM_ROW = {
    "codigoestacion": "0000112233",
    "nombreestacion": "Estación de prueba",
    "latitud": "4.5",
    "longitud": "-74.1",
    "fechaobservacion": "2026-12-31T19:00:00.000",
    "codigosensor": "0068",
    "valorobservado": "0.0",
    "unidadmedida": "°C",
}
IDEAM_BBOX = (-74.1, 4.5, -74.0, 4.6)
IDEAM_DAY = dt.date(2027, 1, 1)


def test_ideam_parse_observations():
    from openuhi.connectors.ideam import parse_observations

    df = parse_observations(
        [
            IDEAM_ROW,
            dict(IDEAM_ROW, nombreestacion=None, fechaobservacion="2027-01-01T01:00:00Z"),
            dict(IDEAM_ROW, fechaobservacion="2026-08-10T04:59:59Z"),  # before local midnight
            dict(IDEAM_ROW, codigosensor="0071"),  # overlapping, higher-frequency sensor
            dict(IDEAM_ROW, unidadmedida="K"),
            dict(IDEAM_ROW, codigoestacion=""),
            dict(IDEAM_ROW, longitud="invalid"),
            dict(IDEAM_ROW, latitud="91"),
            dict(IDEAM_ROW, valorobservado="NaN"),
            dict(IDEAM_ROW, fechaobservacion="invalid"),
            {},
            None,
        ]
    )

    assert list(df.columns) == ["station_id", "name", "lat", "lon", "time", "air_temp_c"]
    assert df.station_id.tolist() == ["0000112233", "0000112233"]
    assert df.name.tolist() == ["Estación de prueba", "0000112233"]
    assert df.time.tolist() == [
        pd.Timestamp("2027-01-01T00:00:00Z"),
        pd.Timestamp("2027-01-01T01:00:00Z"),
    ]
    assert df.air_temp_c.tolist() == [0.0, 0.0]


def test_ideam_fetch(monkeypatch, caplog):
    # Include both corners, plus out-of-bounds rows to check the local filter.
    rows = [
        dict(IDEAM_ROW, fechaobservacion="2026-12-31T18:59:59.000"),
        IDEAM_ROW,
        dict(IDEAM_ROW, longitud="-74.2"),
        dict(
            IDEAM_ROW,
            fechaobservacion="2027-01-01T18:00:00.000",
            latitud="4.6",
            longitud="-74.0",
            valorobservado="20.5",
        ),
        dict(IDEAM_ROW, fechaobservacion="2027-01-01T19:00:00.000"),
    ]
    calls = []

    def fake_get(url, params, timeout):
        assert url == "https://www.datos.gov.co/resource/sbwg-7ju4.json"
        calls.append(params.copy())
        start = params["$offset"]
        return FakeResponse(rows[start : start + params["$limit"]])

    monkeypatch.setattr("requests.get", fake_get)
    monkeypatch.setattr("openuhi.connectors.ideam.PAGE_SIZE", 2)
    result = connectors.get("ideam").fetch(IDEAM_BBOX, IDEAM_DAY, IDEAM_DAY)
    assert "IDEAM" not in caplog.text
    assert [q["$offset"] for q in calls] == [0, 2, 4]
    assert all(q["$order"] == "fechaobservacion,codigoestacion,:id" for q in calls)
    where = calls[0]["$where"]
    assert "codigosensor = '0068'" in where
    assert "fechaobservacion >= '2026-12-31T19:00:00'" in where
    assert "fechaobservacion < '2027-01-01T19:00:00'" in where
    assert "latitud BETWEEN 4.5 AND 4.6" in where
    assert "longitud BETWEEN -74.1 AND -74.0" in where
    assert list(result.columns) == COLUMNS and result.crs.to_epsg() == 4326
    assert result.time.tolist() == [
        pd.Timestamp("2027-01-01T00:00:00Z"),
        pd.Timestamp("2027-01-01T23:00:00Z"),
    ]
    assert result.geometry.x.tolist() == [-74.1, -74.0]
    assert result.geometry.y.tolist() == [4.5, 4.6]
    assert result.air_temp_c.tolist() == [0.0, 20.5]


def test_ideam_fetch_empty(monkeypatch):
    monkeypatch.setattr("requests.get", lambda *a, **kw: FakeResponse([]))
    result = connectors.get("ideam").fetch(IDEAM_BBOX, IDEAM_DAY, IDEAM_DAY)
    assert result.empty and list(result.columns) == COLUMNS
    assert result.crs.to_epsg() == 4326


def test_ideam_unexpected_response(monkeypatch):
    monkeypatch.setattr("requests.get", lambda *a, **kw: FakeResponse({"error": "unavailable"}))
    with pytest.raises(TypeError, match="IDEAM"):
        connectors.get("ideam").fetch(IDEAM_BBOX, IDEAM_DAY, IDEAM_DAY)


def test_ideam_fetch_propagates_later_page_error(monkeypatch):
    responses = iter([FakeResponse([IDEAM_ROW]), FakeResponse(error=requests.HTTPError("429"))])
    monkeypatch.setattr("requests.get", lambda *a, **kw: next(responses))
    monkeypatch.setattr("openuhi.connectors.ideam.PAGE_SIZE", 1)
    with pytest.raises(requests.HTTPError, match="429"):
        connectors.get("ideam").fetch(IDEAM_BBOX, IDEAM_DAY, IDEAM_DAY)


def test_ideam_fetch_repeated_timestamps(monkeypatch):
    # The same station and instant can recur, even across a page boundary.
    later = dict(IDEAM_ROW, fechaobservacion="2027-01-01T01:00:00Z")
    other = dict(IDEAM_ROW, codigoestacion="0000112234")
    pages = iter(
        [
            [IDEAM_ROW, IDEAM_ROW, other, later],
            [
                later,
                dict(later, valorobservado="3"),
                dict(later, fechaobservacion="2027-01-01T01:10:00Z"),
            ],
        ]
    )
    monkeypatch.setattr("requests.get", lambda *a, **kw: FakeResponse(next(pages)))
    monkeypatch.setattr("openuhi.connectors.ideam.PAGE_SIZE", 4)
    result = connectors.get("ideam").fetch(IDEAM_BBOX, IDEAM_DAY, IDEAM_DAY)

    # Count exact repeats once. Omit the disputed reading, keeping distinct instants.
    assert result.station_id.tolist() == ["0000112233", "0000112234", "0000112233"]
    assert result.time.tolist() == [
        pd.Timestamp("2027-01-01T00:00:00Z"),
        pd.Timestamp("2027-01-01T00:00:00Z"),
        pd.Timestamp("2027-01-01T01:10:00Z"),
    ]


def test_ideam_older_dates_warn_without_request(monkeypatch, caplog):
    def unexpected_request(*args, **kwargs):
        pytest.fail("No reliable clock for this period")

    monkeypatch.setattr("requests.get", unexpected_request)
    result = connectors.get("ideam").fetch(IDEAM_BBOX, dt.date(2026, 1, 1), dt.date(2026, 8, 9))
    assert result.empty and list(result.columns) == COLUMNS
    assert result.crs.to_epsg() == 4326
    assert "IDEAM" in caplog.text and "2026-08-10" in caplog.text


@pytest.mark.parametrize("start", [dt.date(2026, 8, 1), dt.date(2026, 8, 10)])
def test_ideam_first_local_day(monkeypatch, caplog, start):
    def fake_get(url, params, timeout):
        assert "fechaobservacion >= '2026-08-10T00:00:00'" in params["$where"]
        assert "fechaobservacion < '2026-08-10T19:00:00'" in params["$where"]
        return FakeResponse(
            [
                dict(IDEAM_ROW, fechaobservacion="2026-08-09T23:59:59.000"),
                dict(IDEAM_ROW, fechaobservacion="2026-08-10T00:00:00.000"),
                dict(IDEAM_ROW, fechaobservacion="2026-08-10T19:00:00.000"),
            ]
        )

    monkeypatch.setattr("requests.get", fake_get)
    result = connectors.get("ideam").fetch(IDEAM_BBOX, start, dt.date(2026, 8, 10))
    assert result.time.tolist() == [pd.Timestamp("2026-08-10T05:00:00Z")]
    assert len([r for r in caplog.records if "IDEAM" in r.getMessage()]) == 1


def test_to_standard_accepts_mixed_iso8601_dates():
    g = StationConnector.to_standard(pd.DataFrame({
        "station_id": ["a", "b"],
        "lat": [-33.4, -20.0],
        "lon": [-70.6, -70.1],
        "time": ["2025-01-10T15:00", "2025-01-10 16:00:00"],
        "air_temp_c": [31.0, 25.0],
    }))
    assert g["time"].dt.tz is not None
    assert g["time"].tolist() == [
        pd.Timestamp("2025-01-10 15:00:00+0000"),
        pd.Timestamp("2025-01-10 16:00:00+0000"),
    ]


def test_to_standard_rejects_non_iso_dates():
    with pytest.raises(ValueError, match="ISO8601"):
        StationConnector.to_standard(pd.DataFrame({
            "station_id": ["a"],
            "lat": [-33.4],
            "lon": [-70.6],
            "time": ["10/01/2025"],
            "air_temp_c": [31.0],
        }))
