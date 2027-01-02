import datetime as dt

import pytest
import yaml

from openuhi import cli
from openuhi.config import (
    CityConfig,
    NightConfig,
    Period,
    ReferenceConfig,
    list_cities,
    load_city,
    suggested_period,
    utm_epsg,
)


def test_bundled_cities():
    assert {"santiago", "valparaiso", "concepcion"} <= set(list_cities())


@pytest.mark.parametrize("slug", ["santiago", "valparaiso", "concepcion"])
def test_load(slug):
    c = load_city(slug)
    assert c.slug == slug and c.crs.startswith("EPSG:327")
    lat, lon = c.center
    assert -40 < lat < -30 and -75 < lon < -70


def test_yaml_path(tmp_path):
    f = tmp_path / "x.yaml"
    f.write_text("name: X\nslug: x\ncountry: AR\nbbox: [-58.5, -34.7, -58.3, -34.5]\n"
                 "crs: EPSG:32721\nperiod: {start: 2025-01-01, end: 2025-02-01}\n")
    assert load_city(f).analysis.reference.method == "green"


@pytest.mark.parametrize(("content", "message"), [
    ("", "empty"),
    ("# Only a comment\n", "empty"),
    ("null\n", "empty"),
    ("- name: X\n", "mapping"),
    ("name only\n", "mapping"),
    ("42\n", "mapping"),
    ("name: X\nbbox: [1, 2}", "line 2"),
    ("name: X\nslug: x\nbbox: [1, 2", "line 3"),
    ("name: X\nslug: \x00", "line 2"),
])
def test_invalid_yaml_path(content, message, tmp_path, capsys):
    path = tmp_path / "city.yaml"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError) as exc:
        load_city(path)
    error = str(exc.value)
    assert path.name in error
    assert message in error
    assert len(error.splitlines()) == 1

    assert cli.main(["info", str(path)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.splitlines() == [error]


@pytest.mark.parametrize("missing,unknown", [
    ([], ["max_clouds"]),
    (["crs"], []),
    (["period"], []),
    (["crs", "period"], ["max_clouds", "projection"]),
])
def test_invalid_city_fields(missing, unknown):
    data = {"name": "X", "slug": "x", "country": "AR", "bbox": [-58.5, -34.7, -58.3, -34.5],
            "crs": "EPSG:32721", "period": {"start": "2025-01-01", "end": "2025-02-01"}}
    for key in missing:
        del data[key]
    data.update(dict.fromkeys(unknown, 20))

    with pytest.raises(ValueError) as exc:
        CityConfig.from_dict(data)
    message = str(exc.value)
    assert len(message.splitlines()) == 1
    for key in missing + unknown:
        assert key in message


@pytest.mark.parametrize("changes,section,field", [
    ({"analysis": {"grid_sise": 250}}, "analysis", "grid_sise"),
    ({"period": {"start": "2025-01-01"}}, "period", "end"),
    ({"period": {"start": "2025-01-01", "end": "2025-02-01", "typo": 1}}, "period", "typo"),
    ({"analysis": {"reference": {"ndvi_mim": 0.4}}}, "analysis.reference", "ndvi_mim"),
    ({"stations": [{"connector": "x", "options": {"custom": 1}}, {}]}, "stations[1]", "connector"),
])
def test_invalid_nested_fields(changes, section, field, tmp_path, capsys):
    data = {"name": "X", "slug": "x", "country": "AR", "bbox": [-58.5, -34.7, -58.3, -34.5],
            "crs": "EPSG:32721", "period": {"start": "2025-01-01", "end": "2025-02-01"}}
    data.update(changes)
    with pytest.raises(ValueError) as exc:
        CityConfig.from_dict(data)
    message = str(exc.value)
    assert section in message and field in message
    assert len(message.splitlines()) == 1

    path = tmp_path / "city.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert cli.main(["info", str(path)]) == 1
    assert capsys.readouterr().err.splitlines() == [message]


def test_invalid_bbox():
    with pytest.raises(ValueError):
        CityConfig.from_dict({"name": "x", "slug": "x", "country": "x", "bbox": [1, 1, 0, 0],
                              "crs": "EPSG:4326", "period": {"start": "2025-01-01", "end": "2025-01-02"}})


@pytest.mark.parametrize("percentile", [-1, 400])
def test_invalid_reference_percentile(percentile):
    with pytest.raises(ValueError, match=rf"reference\.percentile.*{percentile}"):
        ReferenceConfig(percentile=percentile)


@pytest.mark.parametrize("percentile", [0, 100])
def test_reference_percentile_bounds(percentile):
    assert ReferenceConfig(percentile=percentile).percentile == percentile


def test_unknown_city():
    with pytest.raises(FileNotFoundError):
        load_city("atlantis")


@pytest.mark.parametrize("crs,valid", [("EPSG:4326", False), ("EPSG:32719", True)])
def test_crs_requires_projected_metres(crs, valid):
    d = {"name": "x", "slug": "x", "country": "x", "bbox": [-70.82, -33.62, -70.50, -33.33],
         "crs": crs, "period": {"start": "2025-01-01", "end": "2025-01-02"}}
    if valid:
        assert CityConfig.from_dict(d).crs == crs
    else:
        with pytest.raises(ValueError, match="projected"):
            CityConfig.from_dict(d)


def test_utm_epsg_examples():
    assert utm_epsg(-12.05, -77.03) == "EPSG:32718"
    assert utm_epsg(19.4, -99.1) == "EPSG:32614"


@pytest.mark.parametrize(("lat", "lon", "expected"), [
    (-33.45, -70.66, "EPSG:32719"),
    (40.7, -74.0, "EPSG:32618"),
    (51.5, -0.12, "EPSG:32630"),
    (0.0, -78.5, "EPSG:32617"),
    (-10.0, -180.0, "EPSG:32701"),
    (0.0, 180.0, "EPSG:32660"),
])
def test_utm_epsg(lat, lon, expected):
    assert utm_epsg(lat, lon) == expected


@pytest.mark.parametrize(("lat", "lon"), [(90.1, 0), (-90.1, 0), (0, 180.1), (0, -180.1)])
def test_utm_epsg_rejects_out_of_range(lat, lon):
    with pytest.raises(ValueError):
        utm_epsg(lat, lon)


@pytest.mark.parametrize(("lat", "today", "start", "end"), [
    (-12.05, dt.date(2026, 12, 29), dt.date(2025, 12, 1), dt.date(2026, 3, 15)),
    (-12.05, dt.date(2026, 3, 15), dt.date(2024, 12, 1), dt.date(2025, 3, 15)),
    (-12.05, dt.date(2026, 3, 16), dt.date(2025, 12, 1), dt.date(2026, 3, 15)),
    (19.4, dt.date(2026, 12, 29), dt.date(2026, 6, 1), dt.date(2026, 8, 31)),
    (19.4, dt.date(2026, 8, 31), dt.date(2025, 6, 1), dt.date(2025, 8, 31)),
    (19.4, dt.date(2026, 9, 1), dt.date(2026, 6, 1), dt.date(2026, 8, 31)),
])
def test_suggested_period(lat, today, start, end):
    assert suggested_period(lat, today) == Period(start, end)

def test_night_defaults_off_and_aqua():
    c = load_city("santiago")
    assert c.analysis.night.enabled is False
    assert c.analysis.night.platforms == ("aqua",)
    assert c.analysis.night.platform == "aqua"


def test_night_config_from_yaml_can_select_terra():
    data = {
        "name": "X", "slug": "x", "country": "AR",
        "bbox": [-58.5, -34.7, -58.3, -34.5], "crs": "EPSG:32721",
        "period": {"start": "2025-01-01", "end": "2025-02-01"},
        "analysis": {"night": {"enabled": True, "platforms": ["terra"]}},
    }
    night = CityConfig.from_dict(data).analysis.night
    assert night.enabled is True
    assert night.platform == "terra"


def test_night_config_rejects_mixing_terra_and_aqua():
    with pytest.raises(ValueError, match="Cannot combine"):
        NightConfig(enabled=True, platforms=("aqua", "terra"))
    with pytest.raises(ValueError, match="Cannot combine"):
        NightConfig(enabled=True, platforms=["terra", "aqua"])


@pytest.mark.parametrize("platforms", [[], ["mars"]])
def test_night_config_rejects_empty_or_unknown_platform(platforms):
    with pytest.raises(ValueError, match="platforms"):
        NightConfig(enabled=True, platforms=platforms)


def _city(slug):
    return {"name": "X", "slug": slug, "country": "AR",
            "bbox": [-58.5, -34.7, -58.3, -34.5], "crs": "EPSG:32721",
            "period": {"start": "2025-01-01", "end": "2025-02-01"}}


@pytest.mark.parametrize("slug", ["../../evil", "a/b", "", "Bad Slug", "-x", "_x", "a.b"])
def test_invalid_slug(slug):
    with pytest.raises(ValueError, match="slug"):
        CityConfig.from_dict(_city(slug))


@pytest.mark.parametrize("slug", ["santiago", "porto-alegre", "rio_de_janeiro", "city2"])
def test_valid_slug(slug):
    assert CityConfig.from_dict(_city(slug)).slug == slug
