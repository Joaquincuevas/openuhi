import pytest

from openuhi.config import list_cities, load_city


@pytest.mark.parametrize("slug", list_cities())
def test_bundled_city_metadata(slug):
    city = load_city(slug)
    assert city.slug == slug
    west, south, east, north = city.bbox
    assert 0 < east - west < 3
    assert 0 < north - south < 3
    assert city.period.start < city.period.end

    lat, lon = city.center
    zone = int((lon + 180) // 6) + 1
    prefix = 326 if lat >= 0 else 327
    expected = f"EPSG:{prefix}{zone:02d}"
    assert city.crs == expected, (
        f"{slug}: expected {expected} for UTM zone {zone} at the bbox center, got {city.crs}"
    )
