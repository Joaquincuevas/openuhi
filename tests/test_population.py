"""Tests sin red para la capa de población (WorldPop) y su integración en análisis, CLI y mapa."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
import xarray as xr
from rasterio.transform import from_origin
from shapely.geometry import box

from openuhi import cli, pipeline
from openuhi.analysis.uhi import add_population, split_hotspots, summary
from openuhi.config import AnalysisConfig, Period
from openuhi.data import population as P
from openuhi.pipeline import analyze
from openuhi.viz.maps import interactive_map

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "scripts" / "mkdocs_hooks.py"


def _synthetic_pop_raster(
    cells: gpd.GeoDataFrame,
    crs: str = "EPSG:32719",
    res: float = 100.0,
    fill: float = 25.0,
    nodata_cols: slice | None = None,
) -> xr.DataArray:
    """Ráster sintético de conteos por píxel que cubre todas las celdas."""
    import rioxarray  # noqa: F401

    bounds = cells.to_crs(crs).total_bounds if str(cells.crs) != crs else cells.total_bounds
    minx, miny, maxx, maxy = bounds
    xs = np.arange(minx + res / 2, maxx, res)
    ys = np.arange(maxy - res / 2, miny, -res)
    data = np.full((ys.size, xs.size), fill, dtype="float64")
    if nodata_cols is not None:
        data[:, nodata_cols] = np.nan
    da = xr.DataArray(data, coords={"y": ys, "x": xs}, dims=("y", "x"), name="pop")
    return da.rio.write_crs(crs)


def test_add_population_conserves_total_within_1_percent():
    """Al repartir píxeles de 100 m (WGS84) en celdas de 250 m (UTM), el total se conserva (<1%)."""
    geoms = [
        box(345_000 + i * 250, 6_300_000 + j * 250, 345_000 + (i + 1) * 250, 6_300_000 + (j + 1) * 250)
        for i in range(6)
        for j in range(6)
    ]
    cells = gpd.GeoDataFrame(geometry=geoms, crs="EPSG:32719")
    # Ráster en WGS84 (3 arc-seg ≈ 0.000833°) totalmente contenido dentro de la grilla UTM
    inner = cells.union_all().buffer(-150)
    west, south, east, north = gpd.GeoSeries([inner], crs="EPSG:32719").to_crs("EPSG:4326").total_bounds
    step = 0.00083333333
    xs = np.arange(west + step / 2, east - step / 2, step)
    ys = np.arange(north - step / 2, south + step / 2, -step)
    rng = np.random.default_rng(7)
    counts = rng.uniform(5.0, 80.0, size=(ys.size, xs.size))
    import rioxarray  # noqa: F401

    pop = xr.DataArray(counts, coords={"y": ys, "x": xs}, dims=("y", "x"), name="pop").rio.write_crs("EPSG:4326")
    out = add_population(cells, pop)
    expected = float(counts.sum())
    actual = float(np.nansum(out["pop"].to_numpy()))
    assert abs(actual - expected) / expected < 0.01


def test_add_population_missing_pixels_do_not_become_zeros():
    """Las celdas cubiertas solo por píxeles NaN quedan en NaN; las de 0 válido quedan en 0."""
    cells = gpd.GeoDataFrame(
        geometry=[box(0, 0, 250, 250), box(250, 0, 500, 250), box(500, 0, 750, 250)],
        crs="EPSG:32719",
    )
    xs = np.array([50.0, 150.0, 300.0, 400.0, 550.0, 650.0])
    ys = np.array([200.0, 100.0])
    # Izquierda: positivo; centro: ceros válidos; derecha: NaN (sin dato)
    vals = np.array(
        [
            [10.0, 20.0, 0.0, 0.0, np.nan, np.nan],
            [30.0, 40.0, 0.0, 0.0, np.nan, np.nan],
        ]
    )
    pop = xr.DataArray(vals, coords={"y": ys, "x": xs}, dims=("y", "x"), name="pop")
    out = add_population(cells, pop)
    assert out["pop"].iloc[0] == pytest.approx(100.0)
    assert out["pop"].iloc[1] == 0.0
    assert np.isnan(out["pop"].iloc[2])


def test_summary_identical_without_population_layer(city, rasters, tmp_path):
    """Sin capa de población, summary.json no agrega claves nuevas."""
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi, with_population=False)
    assert "pop" not in res.cells.columns
    assert "pop_exposed" not in res.stats
    assert "pop_total" not in res.stats
    out = res.save(tmp_path, html=False, png=False)
    saved = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert saved == res.stats


def test_split_hotspots_populated_cell_without_osm_is_not_open_land():
    """Un barrio sin edificios ni calles en OSM pero con residentes no es terreno abierto; una pista sí."""
    cells = pd.DataFrame(
        {
            "hotspot": [True, True, True, True],
            "building_frac": [0.4, 0.0, 0.0, 0.0],
            "road_density_km_km2": [15.0, 0.0, 0.0, 0.0],
            "pop": [500.0, 250.0, 5.0, np.nan],  # urbano, barrio sin OSM, pista con derrame, pista sin dato
        }
    )
    urban, open_land = split_hotspots(cells, AnalysisConfig())
    assert urban.tolist() == [True, True, False, False]
    assert open_land.tolist() == [False, False, True, True]


def test_summary_pop_exposed_excludes_open_land(city, rasters):
    """pop_exposed suma solo las micro-islas que no son terreno abierto."""
    lst, ndvi = rasters
    res = analyze(city, lst, ndvi)
    cells = res.cells.copy()
    hot_idx = np.flatnonzero(cells["hotspot"].to_numpy())
    assert len(hot_idx) >= 2
    cells["building_frac"] = 0.3
    cells["road_density_km_km2"] = 15.0
    cells["pop"] = 200.0
    # Convertimos la primera micro-isla en pista vacía (terreno abierto)
    cells.loc[cells.index[hot_idx[0]], ["building_frac", "road_density_km_km2", "pop"]] = [0.0, 0.0, 5.0]
    s = summary(res.uhi, cells, city.analysis)
    assert s["n_hotspots_open_land"] == 1
    assert s["pop_exposed"] == round((len(hot_idx) - 1) * 200.0)
    assert s["pop_total"] == round((len(cells) - 1) * 200.0 + 5.0)


def test_country_iso3_and_worldpop_url(city):
    assert P.country_iso3("CL") == "CHL"
    assert P.country_iso3("cl") == "CHL"
    assert P.country_iso3("US") == "USA"
    assert P.worldpop_url("CL", 2025).endswith("/2025/CHL/v1/100m/constrained/chl_pop_2025_CN_100m_R2025A_v1.tif")
    assert P.population_year(city) == 2025
    old_city = replace(city, period=Period(dt.date(2010, 1, 1), dt.date(2010, 2, 1)))
    assert P.population_year(old_city) == P.WORLDPOP_MIN_YEAR
    with pytest.raises(ValueError, match="desconocido"):
        P.country_iso3("ZZ")


def _write_synthetic_tif(path: Path) -> bytes:
    transform = from_origin(-71.0, -33.0, 0.01, 0.01)
    arr = np.full((100, 100), 42.0, dtype="float32")
    arr[0:5, 0:5] = -99999.0
    with rasterio.open(
        path, "w", driver="GTiff", height=100, width=100, count=1,
        dtype="float32", crs="EPSG:4326", transform=transform, nodata=-99999.0,
    ) as dst:
        dst.write(arr, 1)
    return path.read_bytes()


class _FakeResp:
    def __init__(self, chunks: list[bytes], content_length: str | None = None):
        self._chunks = chunks
        self.headers = {"Content-Length": content_length} if content_length is not None else {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size: int = 1 << 20):
        yield from self._chunks


def test_load_population_downloads_to_cache_when_no_range(city, tmp_path, monkeypatch, caplog):
    """Si el servidor no soporta HTTP 206, anuncia el tamaño, descarga una vez a caché y lee la ventana."""
    payload = _write_synthetic_tif(tmp_path / "remote.tif")
    downloads = []
    monkeypatch.setattr(P, "_supports_range", lambda url: False)
    monkeypatch.setattr(P, "_remote_size", lambda url: 62_500_000)

    def fake_download(url, dest):
        downloads.append(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        return dest

    monkeypatch.setattr(P, "_download_once", fake_download)
    cache = tmp_path / "cache"
    with caplog.at_level("INFO", logger="openuhi"):
        da1 = P.load_population(city, cache_dir=cache)
        da2 = P.load_population(city, cache_dir=cache)
    assert len(downloads) == 1  # segunda lectura usa la caché local
    assert da1.shape == da2.shape
    assert da1.size < 100 * 100  # leyó solo la ventana, no todo el país
    assert np.nanmean(da1.values) == pytest.approx(42.0)
    assert any("62.5 MB" in rec.message for rec in caplog.records)


def test_load_population_skips_over_limit_by_default(city, tmp_path, monkeypatch, caplog):
    """Sobre el límite automático y sin forzar, no descarga y registra una línea con tamaño y opción."""
    monkeypatch.setattr(P, "_supports_range", lambda url: False)
    monkeypatch.setattr(P, "_remote_size", lambda url: P.AUTO_DOWNLOAD_MAX_BYTES + 50_000_000)
    called = []
    monkeypatch.setattr(P, "_download_once", lambda *a, **k: called.append(a))
    cache = tmp_path / "cache"
    with caplog.at_level("WARNING", logger="openuhi"):
        out = P.load_population(city, cache_dir=cache)
    assert out is None
    assert not called
    assert len(caplog.records) == 1
    msg = caplog.records[0].message
    assert "150.0 MB" in msg
    assert "--population" in msg


def test_load_population_downloads_over_limit_when_forced(city, tmp_path, monkeypatch):
    """Con max_bytes=None (--population / with_population=True), descarga aunque supere el límite."""
    payload = _write_synthetic_tif(tmp_path / "remote.tif")
    monkeypatch.setattr(P, "_supports_range", lambda url: False)
    monkeypatch.setattr(P, "_remote_size", lambda url: P.AUTO_DOWNLOAD_MAX_BYTES + 500_000_000)
    monkeypatch.setattr(P.requests, "get", lambda *a, **k: _FakeResp([payload], str(len(payload))))
    cache = tmp_path / "cache"
    da = P.load_population(city, cache_dir=cache, max_bytes=None)
    assert da is not None
    assert np.nanmean(da.values) == pytest.approx(42.0)


def test_load_population_unknown_content_length(city, tmp_path, monkeypatch, caplog):
    """Si el servidor omite Content-Length, no falla, avisa tamaño desconocido y guarda en caché."""
    payload = _write_synthetic_tif(tmp_path / "remote.tif")
    monkeypatch.setattr(P, "_supports_range", lambda url: False)
    monkeypatch.setattr(P, "_remote_size", lambda url: None)
    monkeypatch.setattr(P.requests, "get", lambda *a, **k: _FakeResp([payload], content_length=None))
    cache = tmp_path / "cache"
    with caplog.at_level("INFO", logger="openuhi"):
        da = P.load_population(city, cache_dir=cache)
    assert da is not None
    assert np.nanmean(da.values) == pytest.approx(42.0)
    assert any("tamaño desconocido" in rec.message for rec in caplog.records)


def test_download_once_rejects_truncated_download(tmp_path, monkeypatch):
    """Una descarga truncada falla y no deja ningún archivo en la caché."""
    payload = b"x" * 100
    monkeypatch.setattr(P.requests, "get", lambda *a, **k: _FakeResp([payload[:60]], content_length="100"))
    dest = tmp_path / "cache" / "chl.tif"
    with pytest.raises(OSError, match="incompleta"):
        P._download_once("https://example.invalid/chl.tif", dest)
    assert not dest.exists()
    assert not list(dest.parent.iterdir())


def test_concurrent_download_failure_keeps_other_download(tmp_path, monkeypatch):
    payload = b"complete raster"
    started = Event()
    resume = Event()

    class SlowResp(_FakeResp):
        def iter_content(self, chunk_size=1 << 20):
            yield from super().iter_content(chunk_size)
            started.set()
            assert resume.wait(timeout=10)

    responses = iter([
        SlowResp([payload], str(len(payload))),
        _FakeResp([payload[:1]], str(len(payload))),
    ])
    monkeypatch.setattr(P.requests, "get", lambda *a, **k: next(responses))
    dest = tmp_path / "cache" / "chl.tif"
    url = "https://example.invalid/chl.tif"

    with ThreadPoolExecutor(max_workers=1) as executor:
        good = executor.submit(P._download_once, url, dest)
        try:
            assert started.wait(timeout=10)
            with pytest.raises(OSError, match="incompleta"):
                P._download_once(url, dest)
        finally:
            resume.set()
        assert good.result(timeout=10) == dest

    assert dest.read_bytes() == payload
    assert list(dest.parent.iterdir()) == [dest]


def test_analyze_population_failure_warns_and_continues(city, rasters, monkeypatch, caplog):
    """Si falla WorldPop, se registra una advertencia y el análisis sigue sin población."""
    monkeypatch.setattr(P, "load_population", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    with caplog.at_level("WARNING", logger="openuhi"):
        res = analyze(city, *rasters, with_population=True)
    assert "pop" not in res.cells.columns
    assert "pop_exposed" not in res.stats
    assert any("Población no disponible" in rec.message for rec in caplog.records)


def test_tooltip_shows_residents_when_pop_present(city, rasters):
    res = analyze(city, *rasters)
    cells = res.cells.iloc[:1].assign(hotspot=True, pop=320.4)
    m = interactive_map(city, res.uhi, cells)
    hotspots = next(layer for layer in m._children.values() if isinstance(layer, folium.GeoJson))
    tooltip = next(child for child in hotspots._children.values() if isinstance(child, folium.GeoJsonTooltip))
    assert "pop" in tooltip.fields
    assert "Residents (est.)" in tooltip.aliases


@pytest.mark.parametrize(
    ("extra", "expected"),
    [([], "auto"), (["--population"], True), (["--no-population"], False)],
)
def test_cli_population_flags(monkeypatch, extra, expected):
    seen = {}

    class _Fake:
        def __init__(self):
            self.stats = {"city": "Santiago"}

        def save(self, out, **kwargs):
            return out

    def fake_run(city, **kwargs):
        seen.update(kwargs)
        return _Fake()

    monkeypatch.setattr(pipeline, "run", fake_run)
    assert cli.main(["run", "santiago", *extra]) == 0
    assert seen["with_population"] is expected


def test_city_page_shows_population_row_only_when_present(tmp_path):
    if not HOOKS.exists():  # la imagen Docker de CI solo copia src/ y tests/
        pytest.skip("requiere el repositorio completo (scripts/)")
    spec = importlib.util.spec_from_file_location("mkdocs_hooks", HOOKS)
    hooks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hooks)

    without = hooks.city_page("nueva", {"city": "Nueva", "n_hotspots": 5}, {}, "en", tmp_path, "https://example.org/")
    assert "worldpop" not in without.lower()

    with_pop = hooks.city_page(
        "nueva", {"city": "Nueva", "n_hotspots": 5, "pop_exposed": 123456}, {}, "en", tmp_path, "https://example.org/"
    )
    assert "| Residents in hotspots (modelled estimate) | 123,500 |" in with_pop and "WorldPop" in with_pop
    with_pop_es = hooks.city_page(
        "nueva", {"city": "Nueva", "n_hotspots": 5, "pop_exposed": 123456}, {}, "es", tmp_path, "https://example.org/"
    )
    assert "| Residentes en zonas calientes (estimación modelada) | 123.500 |" in with_pop_es and "WorldPop" in with_pop_es
