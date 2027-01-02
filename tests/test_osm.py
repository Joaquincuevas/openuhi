"""Offline tests for OSM geometry filtering and coordinate transformations."""

from unittest.mock import Mock, call

import geopandas as gpd
import osmnx as ox
import pytest
import requests
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon
from shapely.testing import assert_geometries_equal

from openuhi import load_city
from openuhi.data.osm import (
    BUILDING_TAGS,
    FALLBACK_OVERPASS_URL,
    GREEN_TAGS,
    ROAD_TAGS,
    UrbanLayers,
    _features,
    load_urban_layers,
)


@pytest.fixture
def source():
    polygon = Polygon([(-70.7, -33.5), (-70.69, -33.5), (-70.69, -33.49)])
    line = LineString([(-70.7, -33.5), (-70.69, -33.49)])
    return gpd.GeoDataFrame(
        {"name": ["polygon", "line", "point", "multipolygon", "multiline"]},
        geometry=[
            polygon,
            line,
            Point(-70.7, -33.5),
            MultiPolygon([polygon]),
            MultiLineString([line]),
        ],
        index=[10, 20, 30, 40, 50],
        crs="EPSG:4326",
    )


def test_load_urban_layers_filters_and_projects(monkeypatch, source):
    city = load_city("santiago")
    original = source.copy(deep=True)
    fetch = Mock(return_value=source)
    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)

    layers = load_urban_layers(city)

    assert fetch.call_args_list == [
        call(bbox=city.bbox, tags=BUILDING_TAGS),
        call(bbox=city.bbox, tags=GREEN_TAGS),
        call(bbox=city.bbox, tags=ROAD_TAGS),
    ]
    for frame, positions in (
        (layers.buildings, [0, 3]),
        (layers.green, [0, 3]),
        (layers.roads, [1, 4]),
    ):
        assert list(frame.columns) == ["geometry"]
        assert list(frame.index) == [0, 1]
        assert frame.crs.to_string() == city.crs
        expected = original.iloc[positions].to_crs(city.crs)
        assert_geometries_equal(frame.geometry.array, expected.geometry.array)
    assert source.equals(original)


def test_load_urban_layers_uses_the_given_extent(monkeypatch, source):
    fetch = Mock(return_value=source)
    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)
    extent = (-70.83, -33.63, -70.49, -33.32)
    load_urban_layers(load_city("santiago"), extent)
    assert [c.kwargs["bbox"] for c in fetch.call_args_list] == [extent] * 3


def test_load_urban_layers_empty_response_and_filtered_empty(monkeypatch, source):
    city = load_city("santiago")
    fetch = Mock(
        side_effect=[
            ox._errors.InsufficientResponseError("no matching buildings"),
            source.iloc[[2]],
            source.iloc[[1]],
        ]
    )
    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)

    layers = load_urban_layers(city)

    for frame in (layers.buildings, layers.green):
        assert frame.empty
        assert list(frame.columns) == ["geometry"]
        assert frame.crs.to_string() == city.crs
    assert len(layers.roads) == 1
    assert layers.roads.crs.to_string() == city.crs
    assert fetch.call_count == 3


def test_load_urban_layers_propagates_unexpected_errors(monkeypatch):
    fetch = Mock(side_effect=RuntimeError("unexpected error"))
    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)
    with pytest.raises(RuntimeError, match="unexpected error"):
        load_urban_layers(load_city("santiago"))


@pytest.mark.parametrize("error", [requests.ConnectionError("refused"), requests.ReadTimeout("slow")])
def test_overpass_falls_back_to_a_second_server(monkeypatch, source, error):
    main = "https://overpass-api.de/api"
    monkeypatch.setattr(ox.settings, "overpass_url", main)
    monkeypatch.setattr(ox.settings, "overpass_rate_limit", True)
    servers = []

    def fetch(**_):
        servers.append(ox.settings.overpass_url)
        if ox.settings.overpass_url == main:
            raise error
        return source

    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)
    layers = load_urban_layers(load_city("santiago"))
    # Un solo intento contra el principal: las capas siguientes van directo al respaldo.
    assert servers == [main] + [FALLBACK_OVERPASS_URL] * 3
    assert len(layers.buildings) == 2
    assert ox.settings.overpass_rate_limit is False


def test_overpass_reports_the_error_when_both_servers_fail(monkeypatch):
    monkeypatch.setattr(ox.settings, "overpass_url", "https://overpass-api.de/api")
    monkeypatch.setattr(ox.settings, "overpass_rate_limit", True)
    fetch = Mock(side_effect=requests.ConnectionError("refused"))
    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)
    with pytest.raises(requests.ConnectionError, match="refused"):
        load_urban_layers(load_city("santiago"))
    assert fetch.call_count == 2


def test_urban_layers_to_crs_does_not_mutate_inputs(source):
    buildings = source.iloc[[0, 3]].copy()
    green = source.iloc[0:0].copy()
    roads = source.iloc[[1, 4]].copy()
    layers = UrbanLayers(buildings, green, roads)

    projected = layers.to_crs("EPSG:32719")

    assert projected is not layers
    for original, result in (
        (buildings, projected.buildings),
        (green, projected.green),
        (roads, projected.roads),
    ):
        assert result is not original
        assert original.crs.to_epsg() == 4326
        assert result.crs.to_epsg() == 32719
        assert list(result.index) == list(original.index)
        assert list(result["name"]) == list(original["name"])
        assert_geometries_equal(result.geometry.array, original.to_crs("EPSG:32719").geometry.array)


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
@pytest.mark.parametrize("backup_status", [200, 503])
def test_overpass_limits_attempts_per_server(monkeypatch, status, backup_status):
    main = "https://overpass-api.de/api"
    existing = Mock(return_value=None)
    options = {"hooks": {"response": existing}, "verify": True}
    monkeypatch.setattr(ox.settings, "requests_kwargs", options)
    monkeypatch.setattr(ox.settings, "overpass_url", main)
    monkeypatch.setattr(ox.settings, "overpass_rate_limit", False)
    monkeypatch.setattr(ox.settings, "use_cache", False)
    monkeypatch.setattr(ox._http, "_config_dns", lambda url: None)

    def no_wait(delay):
        assert delay == 0

    monkeypatch.setattr(ox._overpass, "time", Mock(sleep=no_wait))
    urls = []

    def post(url, *, hooks, verify, **kwargs):
        assert verify
        urls.append(url)
        assert len(urls) <= 2
        response = requests.Response()
        response.url = url
        response.request = requests.Request("POST", url).prepare()
        response.status_code = status if len(urls) == 1 else backup_status
        response._content = b'{"elements":[]}' if response.ok else b"busy"
        return requests.hooks.dispatch_hook("response", hooks, response)

    monkeypatch.setattr(requests, "post", post)

    bbox = (-70.7, -33.5, -70.69, -33.49)
    if backup_status == 200:
        assert _features(bbox, BUILDING_TAGS, {"Polygon"}).empty
    else:
        with pytest.raises(ox._errors.ResponseStatusCodeError, match=r"503.*private\.coffee"):
            _features(bbox, BUILDING_TAGS, {"Polygon"})
    assert urls == [main + "/interpreter", FALLBACK_OVERPASS_URL + "/interpreter"]
    assert existing.call_count == 2
    assert ox.settings.requests_kwargs is options


def test_overpass_does_not_retry_an_invalid_query(monkeypatch):
    error = ox._errors.ResponseStatusCodeError("400 Bad Request")
    fetch = Mock(side_effect=error)
    monkeypatch.setattr(ox.features, "features_from_bbox", fetch)
    with pytest.raises(ox._errors.ResponseStatusCodeError, match="400"):
        load_urban_layers(load_city("santiago"))
    fetch.assert_called_once()
