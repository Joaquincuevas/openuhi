"""Compara la temperatura superficial de Landsat con la del aire de estaciones (docs/validation.md).

Uso: ``python scripts/validate_air_temperature.py``

Reproduce todas las cifras de docs/validation.md. Necesita internet, sin cuentas ni credenciales.
Deja los pares en output/validation_pairs.csv (no se publica).
"""

from __future__ import annotations

import gzip
import io
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from openuhi.analysis.validation import agreement, nearest_reading, sample_cell, sample_radius
from openuhi.config import load_city
from openuhi.data.satellite import dn_to_celsius, landsat_qa_mask, search_landsat

METEOSTAT = "https://data.meteostat.net/hourly/{year}/{station}.csv.gz"
OBSERVED = {"isd_lite", "metar"}  # el resto son modelos (dwd_mosmix, metno_forecast)
OUTPUT = Path(__file__).resolve().parents[1] / "output" / "validation_pairs.csv"

# ciudad -> (id Meteostat, nombre, lat, lon); posición: OurAirports (dominio público)
STATIONS = {
    "santiago": [
        ("85574", "Pudahuel (airport)", -33.390252, -70.794697),
        ("85580", "La Reina (airport)", -33.456299, -70.5467),
    ],
    "valparaiso": [("SCRD0", "Rodelillo (airport)", -33.0681, -71.557503)],
    "concepcion": [("85682", "Carriel Sur (airport)", -36.77235, -73.062828)],
}
# Sin lecturas observadas utilizables; se comprueba en cada corrida
DROPPED = {
    "santiago": [("85577", "Quinta Normal"), ("85579", "Los Cerrillos"), ("85581", "El Bosque")],
    "valparaiso": [("85558", "Punta Ángeles")],
    "concepcion": [("85680", "El Álamo"), ("85683", "Concepción")],
}
# Límites fijados en docs/validation.md antes de ver los resultados
GOOD, PARTIAL = 0.7, 0.4
MIN_OVERPASSES_A, MIN_STATIONS_B, MIN_OVERPASSES_B = 10, 5, 5
SAMPLES = {"lst_100m": "100 m", "lst_250m": "250 m cell"}


def hourly(station: str, start, end) -> pd.DataFrame:
    """Temperatura horaria (UTC) y su fuente dentro del período; vacío si no hay archivo."""
    parts = []
    for year in range(start.year, end.year + 1):
        r = requests.get(METEOSTAT.format(year=year, station=station), timeout=60)
        if r.status_code == 404:
            continue
        r.raise_for_status()
        parts.append(pd.read_csv(io.BytesIO(gzip.decompress(r.content))))
    if not parts:
        return pd.DataFrame(columns=["temp", "temp_source"])
    df = pd.concat(parts)
    df.index = pd.to_datetime(df[["year", "month", "day", "hour"]], utc=True)
    df = df.loc[str(start) : str(end), ["temp", "temp_source"]]
    return df.dropna(subset=["temp"])


def overpasses(city) -> list[tuple[pd.Timestamp, object, int]]:
    """Hora media, LST (°C) y número de escenas de cada pasada; las escenas de un mismo día se unen."""
    from odc.stac import load

    by_day: dict[str, list] = {}
    for item in sorted(search_landsat(city), key=lambda i: i.datetime):
        by_day.setdefault(item.datetime.strftime("%Y-%m-%d"), []).append(item)
    out = []
    for items in by_day.values():
        ds = load(
            items, bands=["lwir11", "qa_pixel"], bbox=city.bbox, crs=city.crs,
            resolution=city.analysis.resolution, groupby="solar_day", chunks={},
        )
        lst = dn_to_celsius(ds["lwir11"]).where(landsat_qa_mask(ds["qa_pixel"]))
        when = pd.DatetimeIndex([i.datetime for i in items]).mean()
        out.append((when, lst.isel(time=0).compute(), len(items)))
    return out


def city_pairs(slug: str) -> pd.DataFrame:
    city = load_city(slug)
    passes = overpasses(city)
    print(f"\n## {city.name}: {sum(n for *_, n in passes)} scenes, {len(passes)} overpasses")
    rows = []
    for station, name, lat, lon in STATIONS[slug]:
        table = hourly(station, city.period.start, city.period.end)
        air = table.loc[table["temp_source"].isin(OBSERVED), "temp"]
        print(f"{station} {name}: {len(air)} observed readings, {len(table) - len(air)} model values dropped")
        point = gpd.GeoSeries.from_xy([lon], [lat], crs="EPSG:4326").to_crs(city.crs).iloc[0]
        for when, lst, _ in passes:
            reading = nearest_reading(air, when)
            rows.append({
                "city": slug, "station": station, "name": name, "overpass": when,
                "lst_100m": sample_radius(lst, point.x, point.y),
                "lst_250m": sample_cell(lst, point.x, point.y, 250, city.analysis.resolution),
                "air": reading[1] if reading else None,
                "minutes": abs((reading[0] - when).total_seconds()) / 60 if reading else None,
            })
    for station, name in DROPPED[slug]:
        table = hourly(station, city.period.start, city.period.end)
        observed = int(table["temp_source"].isin(OBSERVED).sum())
        print(f"{station} {name}: dropped, {observed} observed readings, {len(table) - observed} model values")
    return pd.DataFrame(rows)


def show(value: float | None) -> str:
    return "none" if value is None else f"{value:.2f}"


def level(correlation: float) -> str:
    return "good" if correlation >= GOOD else "partial" if correlation >= PARTIAL else "none"


def verdict_a(m: dict) -> str:
    if m["n"] < MIN_OVERPASSES_A or m["pearson"] is None:
        return "cannot be concluded"
    return level(min(m["pearson"], m["spearman"]))


def verdict_b(days: list[pd.DataFrame], col: str) -> str:
    results = [agreement(d[col], d["air"])["spearman"] for d in days if len(d) >= MIN_STATIONS_B]
    results = [r for r in results if r is not None]
    if len(results) < MIN_OVERPASSES_B:
        return "cannot be concluded"
    return level(float(pd.Series(results).median()))


def main() -> None:
    pairs = pd.concat([city_pairs(slug) for slug in STATIONS], ignore_index=True)
    OUTPUT.parent.mkdir(exist_ok=True)
    pairs.to_csv(OUTPUT, index=False)

    print("\n## Missing values, per station")
    for (city, station), g in pairs.groupby(["city", "station"], sort=False):
        print(
            f"{city} {station}: {len(g)} overpasses, no air reading {g['air'].isna().sum()}, "
            f"no surface temperature 100 m {g['lst_100m'].isna().sum()}, "
            f"250 m cell {g['lst_250m'].isna().sum()}, "
            f"reading {g['minutes'].min():.0f} to {g['minutes'].max():.0f} min from the overpass"
        )

    print("\n## (a) Across days at the same station (mostly weather; does not validate the map)")
    print("city | station | sample | n | mean difference °C | RMSE °C | Pearson | Spearman | agreement")
    for (city, station), g in pairs.groupby(["city", "station"], sort=False):
        for col, label in SAMPLES.items():
            m = agreement(g[col], g["air"])
            values = " | ".join(show(m[k]) for k in ("mean_diff", "rmse", "pearson", "spearman"))
            print(f"{city} | {station} | {label} | {m['n']} | {values} | {verdict_a(m)}")

    print("\n## (b) Across stations on the same day (what a heat map claims)")
    for city, g in pairs.groupby("city", sort=False):
        for col, label in SAMPLES.items():
            complete = g.dropna(subset=[col, "air"])
            days = [d for _, d in complete.groupby("overpass")]
            most = max((len(d) for d in days), default=0)
            defined = sum(agreement(d[col], d["air"])["spearman"] is not None for d in days)
            print(
                f"{city} | {label}: stations per overpass at most {most}, correlation defined on "
                f"{defined} of {len(days)} overpasses, agreement: {verdict_b(days, col)}"
            )
            two = [d for d in days if len(d) == 2]
            if two and g["station"].nunique() == 2:
                gaps = pd.DataFrame([
                    d.set_index("station")[[col, "air"]].diff().iloc[1].rename({col: "surface"})
                    for d in two
                ])
                first, second = g["station"].unique()
                same = int((gaps["surface"] * gaps["air"] > 0).sum())
                print(
                    f"  {second} minus {first}, n = {len(two)} overpasses: mean surface difference "
                    f"{gaps['surface'].mean():.2f} °C, mean air difference {gaps['air'].mean():.2f} °C, "
                    f"same station hotter in both on {same} of {len(two)}, "
                    f"equal air reading on {int((gaps['air'] == 0).sum())}"
                )


if __name__ == "__main__":
    main()
