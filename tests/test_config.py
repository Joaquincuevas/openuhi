import pytest

from openuhi.config import CityConfig, ReferenceConfig, list_cities, load_city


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


def test_invalid_bbox():
    with pytest.raises(ValueError):
        CityConfig.from_dict({"name": "x", "slug": "x", "country": "x", "bbox": [1, 1, 0, 0],
                              "crs": "EPSG:4326", "period": {"start": "2025-01-01", "end": "2025-01-02"}})


def test_unknown_city():
    with pytest.raises(FileNotFoundError):
        load_city("atlantis")


@pytest.mark.parametrize("percentile", [-1, 101, 400])
def test_invalid_reference_percentile(percentile):
    with pytest.raises(ValueError, match="reference.percentile"):
        ReferenceConfig(percentile=percentile)


@pytest.mark.parametrize("percentile", [0, 100])
def test_valid_reference_percentile(percentile):
    assert ReferenceConfig(percentile=percentile).percentile == percentile


def test_invalid_reference_percentile_on_load(tmp_path):
    f = tmp_path / "bad.yaml"
    f.write_text(
        "name: X\nslug: x\ncountry: AR\nbbox: [-58.5, -34.7, -58.3, -34.5]\n"
        "crs: EPSG:32721\nperiod: {start: 2025-01-01, end: 2025-02-01}\n"
        "analysis: {reference: {method: percentile, percentile: 400}}\n"
    )
    with pytest.raises(ValueError, match="reference.percentile"):
        load_city(f)
