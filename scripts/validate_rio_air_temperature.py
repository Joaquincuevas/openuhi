"""Compara la LST de Rio de Janeiro con la temperatura del aire (docs/validation.md).

Uso: ``python scripts/validate_rio_air_temperature.py [--meteostat-dir DIR]``

Reproduce las cifras de Rio en docs/validation.md. INMET no pide credenciales. Los archivos
horarios anuales de Meteostat se bajan de data.meteostat.net; si ese endpoint no responde, se
leen copias locales en ``--meteostat-dir`` (``{year}/{station}.csv.gz`` o
``ms_{year}_{station}.csv*.gz``). No modifica el YAML publicado de ``rio_de_janeiro``. Deja los
pares en output/validation_rio_pairs.csv (no se publica).
"""

from __future__ import annotations

import argparse
import gzip
import io
from dataclasses import replace
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from openuhi.analysis.uhi import mask_water
from openuhi.analysis.validation import (
    agreement,
    nearest_reading,
    sample_cell,
    sample_pixel,
    sample_radius,
    validate_stations,
)
from openuhi.config import StationSource, load_city
from openuhi.connectors.inmet import INMETConnector
from openuhi.data import satellite as S
from openuhi.pipeline import station_data

METEOSTAT = "https://data.meteostat.net/hourly/{year}/{station}.csv.gz"
OBSERVED = {"isd_lite", "metar"}
OUTPUT = Path(__file__).resolve().parents[1] / "output" / "validation_rio_pairs.csv"
INMET_IDS = ["A621", "A636", "A652"]
# Meteostat id -> (nombre, lat, lon); posición: OurAirports (dominio público)
METEOSTAT_STATIONS = {
    "83111": ("Jacarepaguá Airport", -22.986773, -43.372194),
    "83746": ("Galeão Airport", -22.809999, -43.250557),
    "83755": ("Santos Dumont Airport", -22.910397, -43.16282),
}
GOOD, PARTIAL = 0.7, 0.4
MIN_OVERPASSES_A, MIN_STATIONS_B, MIN_OVERPASSES_B = 10, 5, 5
SAMPLES = {"lst_pixel": "pixel", "lst_100m": "100 m", "lst_250m": "250 m cell"}


def _local_meteostat(directory: Path, year: int, station: str) -> Path | None:
    candidates = [
        directory / str(year) / f"{station}.csv.gz",
        directory / f"{year}" / f"{station}.csv.gz",
        directory / f"ms_{year}_{station}.csv.gz",
    ]
    for path in candidates:
        if path.is_file():
            return path
    matches = sorted(directory.glob(f"ms_{year}_{station}.csv*.gz"))
    return matches[0] if matches else None


def hourly_meteostat(station: str, start, end, directory: Path | None = None) -> pd.DataFrame:
    parts = []
    for year in range(start.year, end.year + 1):
        raw = None
        local = _local_meteostat(directory, year, station) if directory else None
        if local is not None:
            raw = local.read_bytes()
        else:
            response = requests.get(METEOSTAT.format(year=year, station=station), timeout=60)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            raw = response.content
        parts.append(pd.read_csv(io.BytesIO(gzip.decompress(raw))))
    if not parts:
        return pd.DataFrame(columns=["temp", "temp_source"])
    df = pd.concat(parts)
    df.index = pd.to_datetime(df[["year", "month", "day", "hour"]], utc=True)
    df = df.loc[str(start) : str(end), ["temp", "temp_source"]]
    return df.dropna(subset=["temp"])


def write_meteostat_csv(city, path: Path, directory: Path | None = None) -> Path:
    rows = []
    for station, (name, lat, lon) in METEOSTAT_STATIONS.items():
        table = hourly_meteostat(station, city.period.start, city.period.end, directory)
        observed = table.loc[table["temp_source"].isin(OBSERVED)]
        print(
            f"Meteostat {station} {name}: {len(observed)} observed readings, "
            f"{len(table) - len(observed)} model values dropped"
        )
        for when, rec in observed.iterrows():
            rows.append({
                "station_id": station, "name": name, "lat": lat, "lon": lon,
                "time": when.isoformat(), "air_temp_c": float(rec["temp"]),
            })
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def overpasses(city) -> list[tuple[pd.Timestamp, object, int]]:
    from odc.stac import load

    by_day: dict[str, list] = {}
    for item in sorted(S.search_landsat(city), key=lambda i: i.datetime):
        by_day.setdefault(item.datetime.strftime("%Y-%m-%d"), []).append(item)
    out = []
    for items in by_day.values():
        ds = load(
            items, bands=["lwir11", "qa_pixel"], bbox=city.bbox, crs=city.crs,
            resolution=city.analysis.resolution, groupby="solar_day", chunks={},
        )
        lst = S.dn_to_celsius(ds["lwir11"]).where(S.landsat_qa_mask(ds["qa_pixel"]))
        when = pd.DatetimeIndex([i.datetime for i in items]).mean()
        out.append((when, lst.isel(time=0).compute(), len(items)))
    return out


def show(value: float | None) -> str:
    return "none" if value is None else f"{value:.2f}"


def verdict_a(metrics: dict) -> str:
    if metrics["n"] < MIN_OVERPASSES_A or metrics["pearson"] is None:
        return "cannot be concluded"
    score = min(metrics["pearson"], metrics["spearman"])
    return "good" if score >= GOOD else "partial" if score >= PARTIAL else "none"


def verdict_b(days: list[pd.DataFrame], col: str) -> str:
    results = [agreement(d[col], d["air"])["spearman"] for d in days if len(d) >= MIN_STATIONS_B]
    results = [r for r in results if r is not None]
    if len(results) < MIN_OVERPASSES_B:
        return "cannot be concluded"
    median = float(pd.Series(results).median())
    return "good" if median >= GOOD else "partial" if median >= PARTIAL else "none"


def period_means(city, inmet: gpd.GeoDataFrame, csv_path: Path) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    inmet_mean = inmet.groupby(["station_id", "name"], as_index=False).agg(
        air_temp_c=("air_temp_c", "mean"), geometry=("geometry", "first")
    )
    inmet_mean = gpd.GeoDataFrame(inmet_mean, geometry="geometry", crs="EPSG:4326")
    ms_city = replace(city, stations=(StationSource(connector="csv", options={"path": str(csv_path)}),))
    return inmet_mean, station_data(ms_city)


def hourly_series(frame: gpd.GeoDataFrame) -> dict[str, pd.Series]:
    out = {}
    for station, group in frame.groupby("station_id"):
        series = group.set_index("time")["air_temp_c"].sort_index()
        out[str(station)] = series[~series.index.duplicated(keep="last")]
    return out


def common_timestamps(series_by_id: dict[str, pd.Series]) -> pd.DatetimeIndex:
    common = None
    for series in series_by_id.values():
        times = series.dropna().index
        common = times if common is None else common.intersection(times)
    return pd.DatetimeIndex([] if common is None else common)


def means_on_timestamps(stations: gpd.GeoDataFrame, series_by_id: dict[str, pd.Series], times) -> gpd.GeoDataFrame:
    """Period mean using only timestamps that every station in ``series_by_id`` has."""
    out = stations.copy()
    means = {
        str(station): float(series_by_id[str(station)].reindex(times).mean())
        for station in out["station_id"]
    }
    out["air_temp_c"] = out["station_id"].astype(str).map(means)
    return out


def report_composite(label: str, lst, stations, estimated, crs: str) -> None:
    result = validate_stations(lst, stations, crs=crs, estimated=estimated)
    print(f"\n## Composite LST vs air on common hours ({label})")
    if result is None:
        print("validation: null")
        return
    projected = stations.to_crs(crs)
    surface, air = [], []
    for _, row in projected.iterrows():
        pixel = sample_pixel(lst, row.geometry.x, row.geometry.y)
        air_c = round(float(row["air_temp_c"]), 2)
        lst_c = None if pixel is None else round(pixel, 2)
        print(
            f"{row['station_id']} air={air_c:.2f} lst={'none' if lst_c is None else f'{lst_c:.2f}'} "
            f"diff={'none' if lst_c is None else f'{lst_c - air_c:.2f}'}"
        )
        if lst_c is not None:
            surface.append(lst_c)
            air.append(air_c)
    published = agreement(surface, air)
    print(
        f"n={published['n']} mean_bias_c={show(published['mean_diff'])} "
        f"rmse_c={show(published['rmse'])} pearson={show(published['pearson'])} "
        f"spearman={show(published['spearman'])} estimated={result['estimated_stations']}"
    )


def pairs_for(city, passes, stations: list[tuple], hourly: dict[str, pd.Series]) -> pd.DataFrame:
    rows = []
    for station, name, lat, lon, source in stations:
        point = gpd.GeoSeries.from_xy([lon], [lat], crs="EPSG:4326").to_crs(city.crs).iloc[0]
        air = hourly[station]
        for when, lst, _ in passes:
            reading = nearest_reading(air, when)
            rows.append({
                "station": station, "name": name, "source": source, "overpass": when,
                "lst_pixel": sample_pixel(lst, point.x, point.y),
                "lst_100m": sample_radius(lst, point.x, point.y),
                "lst_250m": sample_cell(lst, point.x, point.y, 250, city.analysis.resolution),
                "air": reading[1] if reading else None,
                "minutes": abs((reading[0] - when).total_seconds()) / 60 if reading else None,
            })
    return pd.DataFrame(rows)


def report_pairs(pairs: pd.DataFrame, label: str) -> None:
    print(f"\n## {label}")
    print("Missing values, per station")
    for station, group in pairs.groupby("station", sort=False):
        minutes = group["minutes"].dropna()
        span = f"{minutes.min():.0f} to {minutes.max():.0f}" if len(minutes) else "none"
        print(
            f"{station}: {len(group)} overpasses, no air reading {group['air'].isna().sum()}, "
            f"no pixel {group['lst_pixel'].isna().sum()}, no 100 m {group['lst_100m'].isna().sum()}, "
            f"250 m cell {group['lst_250m'].isna().sum()}, reading {span} min from the overpass"
        )
    print("(a) Across days at the same station")
    print("station | sample | n | mean difference °C | RMSE °C | Pearson | Spearman | agreement")
    for station, group in pairs.groupby("station", sort=False):
        for col, sample in SAMPLES.items():
            metrics = agreement(group[col], group["air"])
            values = " | ".join(show(metrics[k]) for k in ("mean_diff", "rmse", "pearson", "spearman"))
            print(f"{station} | {sample} | {metrics['n']} | {values} | {verdict_a(metrics)}")
    print("(b) Across stations on the same day")
    for col, sample in SAMPLES.items():
        complete = pairs.dropna(subset=[col, "air"])
        days = [d for _, d in complete.groupby("overpass")]
        most = max((len(d) for d in days), default=0)
        defined = sum(agreement(d[col], d["air"])["spearman"] is not None for d in days)
        print(
            f"{sample}: stations per overpass at most {most}, correlation defined on "
            f"{defined} of {len(days)} overpasses, agreement: {verdict_b(days, col)}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--meteostat-dir",
        type=Path,
        default=None,
        help="Directorio con archivos horarios anuales de Meteostat, si no se pueden bajar",
    )
    args = parser.parse_args()
    city = load_city("rio_de_janeiro")
    print(f"{city.name}: {city.period.stac}, bbox {city.bbox}, {city.crs}")

    lst = S.load_lst(city)
    ndvi = S.align(lst, S.load_ndvi(city))
    try:
        lst, estimated = S.fill_lst_gaps(city, lst, ndvi)
    except Exception as exc:  # noqa: BLE001
        print(f"gap fill skipped: {exc}")
        estimated = None
    try:
        landcover = S.align(lst, S.load_landcover(city, like=lst))
    except Exception as exc:  # noqa: BLE001
        print(f"landcover skipped: {exc}")
        landcover = None
    lst = mask_water(lst, ndvi, landcover)

    inmet = INMETConnector(station_ids=INMET_IDS).fetch(city.bbox, city.period.start, city.period.end)
    csv_path = write_meteostat_csv(
        city, OUTPUT.parent / "rio_meteostat_observed.csv", args.meteostat_dir
    )
    inmet_mean, ms_mean = period_means(city, inmet, csv_path)
    combined = gpd.GeoDataFrame(
        pd.concat([inmet_mean, ms_mean], ignore_index=True), geometry="geometry", crs="EPSG:4326"
    )
    ms_obs = pd.read_csv(csv_path)
    ms_obs["time"] = pd.to_datetime(ms_obs["time"], utc=True)
    ms_frame = gpd.GeoDataFrame(
        ms_obs, geometry=gpd.points_from_xy(ms_obs["lon"], ms_obs["lat"]), crs="EPSG:4326"
    )
    inmet_hourly_all = hourly_series(inmet)
    ms_hourly_all = hourly_series(ms_frame)
    inmet_times = common_timestamps(inmet_hourly_all)
    combined_hourly = {**inmet_hourly_all, **ms_hourly_all}
    combined_times = common_timestamps(combined_hourly)
    print(
        f"composite hours: INMET common {len(inmet_times)}, "
        f"six-station common {len(combined_times)}"
    )
    inmet_mean = means_on_timestamps(inmet_mean, inmet_hourly_all, inmet_times)
    combined = means_on_timestamps(combined, combined_hourly, combined_times)
    report_composite("INMET", lst, inmet_mean, estimated, city.crs)
    report_composite("INMET + Meteostat", lst, combined, estimated, city.crs)

    passes = overpasses(city)
    print(f"\n{sum(n for *_, n in passes)} scenes, {len(passes)} overpasses")
    inmet_hourly = {
        str(station): group.set_index("time")["air_temp_c"].sort_index()
        for station, group in inmet.groupby("station_id")
    }
    ms_hourly = {}
    for station in METEOSTAT_STATIONS:
        table = hourly_meteostat(
            station, city.period.start, city.period.end, args.meteostat_dir
        )
        ms_hourly[station] = table.loc[table["temp_source"].isin(OBSERVED), "temp"]

    inmet_pos = inmet.drop_duplicates("station_id")
    inmet_stations = [
        (row.station_id, row.name, row.geometry.y, row.geometry.x, "INMET")
        for row in inmet_pos.itertuples()
    ]
    ms_stations = [
        (station, name, lat, lon, "Meteostat")
        for station, (name, lat, lon) in METEOSTAT_STATIONS.items()
    ]
    inmet_pairs = pairs_for(city, passes, inmet_stations, inmet_hourly)
    combined_pairs = pd.concat(
        [inmet_pairs, pairs_for(city, passes, ms_stations, ms_hourly)], ignore_index=True
    )
    OUTPUT.parent.mkdir(exist_ok=True)
    combined_pairs.to_csv(OUTPUT, index=False)
    report_pairs(inmet_pairs, "INMET-only per-pass comparison")
    report_pairs(combined_pairs, "Combined INMET + Meteostat per-pass comparison")


if __name__ == "__main__":
    main()
