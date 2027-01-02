"""Tests sin red para el historial CSV de series temporales (openuhi.timeseries)."""

from __future__ import annotations

import copy
import math

import pytest

from openuhi.timeseries import (
    COLUMNS,
    _normalize_decimal,
    read_timeseries,
    record_result,
    upsert_row,
    write_timeseries,
)


def _stats(period: str = "2024-12-01/2025-03-15", **overrides) -> dict:
    stats = {
        "period": period,
        "uhi_urban_mean_c": 4.2,
        "uhi_p95_c": 8.14,
        "n_hotspots": 10,
        "hotspot_area_km2": 1.5,
        "n_landsat_scenes": 8,
        "reference_method": "green",
    }
    stats.update(overrides)
    return stats


def test_columns_exact_order():
    assert COLUMNS == (
        "period",
        "uhi_urban_mean_c",
        "uhi_p95_c",
        "n_hotspots",
        "hotspot_area_km2",
        "n_landsat_scenes",
        "reference_method",
    )


def test_create_new_csv_header_formatting_and_trailing_newline(tmp_path):
    path = tmp_path / "timeseries" / "santiago.csv"
    assert write_timeseries(path, [_stats()]) is True

    raw = path.read_bytes().decode("utf-8")
    assert raw == (
        "period,uhi_urban_mean_c,uhi_p95_c,n_hotspots,hotspot_area_km2,"
        "n_landsat_scenes,reference_method\n"
        "2024-12-01/2025-03-15,4.20,8.14,10,1.50,8,green\n"
    )
    assert raw.endswith("\n")
    assert read_timeseries(path) == [
        {
            "period": "2024-12-01/2025-03-15",
            "uhi_urban_mean_c": "4.20",
            "uhi_p95_c": "8.14",
            "n_hotspots": "10",
            "hotspot_area_km2": "1.50",
            "n_landsat_scenes": "8",
            "reference_method": "green",
        }
    ]


def test_append_new_period_and_chronological_backfill(tmp_path):
    path = tmp_path / "city.csv"
    later = _stats("2025-12-01/2026-03-15", uhi_urban_mean_c=5.5)
    earlier = _stats("2024-12-01/2025-03-15", uhi_urban_mean_c=3.25)
    middle = _stats("2025-01-01/2025-02-28", uhi_urban_mean_c=4.0)

    assert write_timeseries(path, [later]) is True
    rows = upsert_row(read_timeseries(path), earlier)
    rows = upsert_row(rows, middle)
    assert write_timeseries(path, rows) is True

    periods = [row["period"] for row in read_timeseries(path)]
    assert periods == [
        "2024-12-01/2025-03-15",
        "2025-01-01/2025-02-28",
        "2025-12-01/2026-03-15",
    ]
    assert read_timeseries(path)[0]["uhi_urban_mean_c"] == "3.25"


def test_upsert_idempotent_and_replaces_whole_row_without_duplicates(tmp_path):
    path = tmp_path / "concepcion.csv"
    stats = _stats()
    assert write_timeseries(path, upsert_row([], stats)) is True
    first_bytes = path.read_bytes()
    first_mtime = path.stat().st_mtime_ns

    # Idéntica re-ejecución: mismos bytes y no reescribe.
    assert write_timeseries(path, read_timeseries(path)) is False
    assert path.read_bytes() == first_bytes
    assert path.stat().st_mtime_ns == first_mtime

    # Cambian valores del mismo período: reemplaza toda la fila, sin duplicar.
    updated = _stats(uhi_urban_mean_c=9.99, n_hotspots=99)
    updated.pop("hotspot_area_km2")  # campo opcional ausente -> celda vacía
    rows = upsert_row(read_timeseries(path), updated)
    assert len(rows) == 1
    assert write_timeseries(path, rows) is True
    result = read_timeseries(path)
    assert len(result) == 1
    assert result[0]["period"] == "2024-12-01/2025-03-15"
    assert result[0]["uhi_urban_mean_c"] == "9.99"
    assert result[0]["n_hotspots"] == "99"
    assert result[0]["hotspot_area_km2"] == ""
    assert result[0]["n_landsat_scenes"] == "8"


def test_missing_none_nan_inf_and_empty_become_empty_cells(tmp_path):
    path = tmp_path / "city.csv"
    stats = {
        "period": "2024-12-01/2025-03-15",
        "uhi_urban_mean_c": None,
        "uhi_p95_c": math.nan,
        "n_hotspots": math.inf,
        "hotspot_area_km2": "",
        "n_landsat_scenes": float("nan"),
        "reference_method": None,
    }
    write_timeseries(path, [stats])
    raw = path.read_text(encoding="utf-8").splitlines()
    assert raw[1] == "2024-12-01/2025-03-15,,,,,,"
    row = read_timeseries(path)[0]
    for column in COLUMNS[1:]:
        assert row[column] == ""


def test_upsert_row_does_not_mutate_inputs_and_validates_period():
    rows = [
        {
            "period": "2025-12-01/2026-03-15",
            "uhi_urban_mean_c": "5.50",
            "uhi_p95_c": "",
            "n_hotspots": "5",
            "hotspot_area_km2": "2.00",
            "n_landsat_scenes": "4",
            "reference_method": "green",
        }
    ]
    stats = _stats("2024-12-01/2025-03-15")
    rows_before = copy.deepcopy(rows)
    stats_before = copy.deepcopy(stats)

    result = upsert_row(rows, stats)

    assert rows == rows_before
    assert stats == stats_before
    assert result is not rows
    assert [row["period"] for row in result] == [
        "2024-12-01/2025-03-15",
        "2025-12-01/2026-03-15",
    ]

    with pytest.raises(ValueError):
        upsert_row(rows, {"uhi_urban_mean_c": 1.0})
    with pytest.raises(ValueError):
        upsert_row([], {"period": "2025-03-15/2024-12-01"})
    with pytest.raises(ValueError):
        upsert_row([], {"period": "no-es-periodo"})


def test_read_missing_file_returns_empty(tmp_path):
    assert read_timeseries(tmp_path / "no-existe.csv") == []


@pytest.mark.parametrize(
    "content",
    [
        "",
        "period,foo\n2024-12-01/2025-03-15,x\n",
        "period,uhi_urban_mean_c\n",
        (
            "period,uhi_urban_mean_c,uhi_p95_c,n_hotspots,hotspot_area_km2,"
            "n_landsat_scenes,reference_method\n"
            "2024-12-01/2025-03-15,4.20\n"
        ),
        (
            "period,uhi_urban_mean_c,uhi_p95_c,n_hotspots,hotspot_area_km2,"
            "n_landsat_scenes,reference_method\n"
            "fecha-mala,4.20,8.14,10,1.50,8,green\n"
        ),
        (
            "period,uhi_urban_mean_c,uhi_p95_c,n_hotspots,hotspot_area_km2,"
            "n_landsat_scenes,reference_method\n"
            "2024-12-01/2025-03-15,4.20,8.14,10,1.50,8,green\n"
            "2024-12-01/2025-03-15,5.00,8.14,10,1.50,8,green\n"
        ),
        (
            "period,uhi_urban_mean_c,uhi_p95_c,n_hotspots,hotspot_area_km2,"
            "n_landsat_scenes,reference_method\n"
            "2024-12-01/2025-03-15,no-numero,8.14,10,1.50,8,green\n"
        ),
    ],
)
def test_malformed_csv_raises_value_error(tmp_path, content):
    path = tmp_path / "malformed.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        read_timeseries(path)


def test_error_messages_are_in_english(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("period,uhi_urban_mean_c\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid time series header"):
        read_timeseries(path)


def test_write_timeseries_rejects_duplicate_periods(tmp_path):
    path = tmp_path / "dup.csv"
    row = {column: "" for column in COLUMNS}
    row["period"] = "2024-12-01/2025-03-15"
    with pytest.raises(ValueError):
        write_timeseries(path, [row, dict(row)])
    assert not path.exists()


def test_record_result_seeds_previous_period_when_file_is_missing(tmp_path):
    docs_dir = tmp_path / "docs"
    previous = {
        "city": "Santiago",
        "period": "2024-12-01/2025-03-15",
        "uhi_urban_mean_c": 5.05,
        "uhi_p95_c": 11.52,
        "n_hotspots": 1400,
        "hotspot_area_km2": 80.64,
        "n_landsat_scenes": 10,
        "reference_method": "green",
        "osm": True,
        "updated_utc": "2025-03-20",
    }
    new_stats = _stats(
        "2025-12-01/2026-03-15",
        uhi_urban_mean_c=6.1,
        hotspot_area_km2=90.0,
    )

    assert record_result(docs_dir, "santiago", new_stats, previous) is True
    rows = read_timeseries(docs_dir / "timeseries" / "santiago.csv")
    assert [row["period"] for row in rows] == [
        "2024-12-01/2025-03-15",
        "2025-12-01/2026-03-15",
    ]
    assert rows[0]["uhi_urban_mean_c"] == "5.05"
    assert rows[0]["hotspot_area_km2"] == "80.64"
    assert rows[1]["uhi_urban_mean_c"] == "6.10"
    assert rows[1]["hotspot_area_km2"] == "90.00"

    # Re-ejecución idempotente: no reescribe.
    assert record_result(docs_dir, "santiago", new_stats, previous) is False


def test_record_result_skips_malformed_previous(tmp_path):
    docs_dir = tmp_path / "docs"
    new_stats = _stats("2025-12-01/2026-03-15")
    assert record_result(docs_dir, "recife", new_stats, {"period": "mala"}) is True
    rows = read_timeseries(docs_dir / "timeseries" / "recife.csv")
    assert [row["period"] for row in rows] == ["2025-12-01/2026-03-15"]

    # Si el CSV ya existe, previous se ignora por completo.
    another = _stats("2026-12-01/2027-03-15")
    previous = _stats("2020-12-01/2021-03-15")
    assert record_result(docs_dir, "recife", another, previous) is True
    periods = [row["period"] for row in read_timeseries(docs_dir / "timeseries" / "recife.csv")]
    assert periods == ["2025-12-01/2026-03-15", "2026-12-01/2027-03-15"]


@pytest.mark.parametrize(
    ("value", "expected"), [(-0.001, "0.00"), (0.001, "0.00"), (-0.01, "-0.01")]
)
def test_normalize_decimal_removes_negative_zero_after_rounding(value, expected):
    assert _normalize_decimal(value) == expected
