import datetime as dt
import json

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
from openuhi.connectors.smn import BASE as SMN_BASE
from openuhi.connectors.smn import COLLECTIONS as SMN_COLLECTIONS
from openuhi.connectors.smn import PAGE_SIZE as SMN_PAGE_SIZE
from openuhi.connectors.smn import STATIONS_URL as SMN_STATIONS_URL
from openuhi.connectors.smn import parse_observations as parse_smn_observations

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
    assert {"csv", "dmc", "inamhi"} <= set(connectors.available())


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
