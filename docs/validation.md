---
description: "Checks of OpenUHI surface temperature against station air temperature in Chile and Rio de Janeiro, and why they cannot validate the maps yet."
---

# Validation against air temperature

**The map is not validated against air temperature.** Whether places with a hotter surface also have hotter air cannot be
concluded: Santiago has two usable stations, Valparaíso and Concepción have one each, and all four are airports.

At the same station, days with a hotter surface did not reliably have hotter air. By the limits fixed in advance, there
is no agreement at Pudahuel. At Rodelillo there is none with the 100 m sample and partial agreement with the 250 m cell.
The other two stations have too few days to conclude.

The surface was on average 16 to 19 °C hotter than the air. Do not read the maps as air temperature.

A later check in Rio de Janeiro, with three INMET stations and three airport stations, still cannot conclude
whether places with a hotter surface also have hotter air: no overpass series reaches the limits below.
Those figures are in [Rio de Janeiro](#rio-de-janeiro).

## Results

One value per overpass and station, from 1 December 2024 to 15 March 2025. *Difference* is surface minus air. How each
figure is obtained is in the [plan](#plan).

### (b) Across stations on the same day: what a heat map claims

| City | Usable stations | Overpasses with both values | Overpasses with a correlation | Agreement |
|---|---|---|---|---|
| Santiago | 2 | 10 | 0 | Cannot be concluded |
| Valparaíso | 1 | 13 | 0 | Cannot be concluded |
| Concepción | 1 | 7 | 0 | Cannot be concluded |

The plan asks for at least 5 stations on the same overpass. The 100 m and 250 m samples give the same table.

In Santiago both stations had values on 9 overpasses (n = 9). The station with the hotter surface also had the hotter air
on 4 of them, and on 1 the two air readings were equal. On average La Reina was hotter than Pudahuel by 0.26 °C at the
surface (100 m; 0.23 °C with the 250 m cell) and by 0.29 °C in the air. This describes one pair of places and
validates nothing.

### (a) Across days at the same station: mostly weather

This table does **not** validate the map.

| Station | Sample | n | Mean difference (°C) | RMSE (°C) | Pearson | Spearman | Agreement |
|---|---|---|---|---|---|---|---|
| Santiago, Pudahuel (airport) | 100 m | 10 | 17.64 | 17.84 | 0.50 | 0.36 | None |
| | 250 m cell | 10 | 17.20 | 17.39 | 0.52 | 0.36 | None |
| Santiago, La Reina (airport) | 100 m | 9 | 18.21 | 18.42 | 0.30 | 0.18 | Cannot be concluded |
| | 250 m cell | 9 | 17.72 | 17.92 | 0.32 | 0.18 | Cannot be concluded |
| Valparaíso, Rodelillo (airport) | 100 m | 13 | 18.51 | 18.67 | 0.37 | 0.33 | None |
| | 250 m cell | 13 | 15.98 | 16.14 | 0.44 | 0.41 | Partial |
| Concepción, Carriel Sur (airport) | 100 m | 7 | 17.12 | 17.35 | 0.37 | 0.61 | Cannot be concluded |
| | 250 m cell | 7 | 17.74 | 18.02 | 0.33 | 0.61 | Cannot be concluded |

Missing pairs: La Reina had no observed air reading on 1 of 10 overpasses. Rodelillo had no observed reading on 1 of 15
and no valid surface temperature on another.

### Limits of this check

- With 7 to 13 days per station, one unusual day can change a correlation a lot.
- All four stations are at airports. They say little about streets and homes.
- The position used is the airport's reference point. The exact position of each thermometer is not in these sources, so
  the 100 m sample may cover a different surface.
- The closest readings are 19 to 27 minutes from the overpass by the hour that Meteostat gives. The exact minute of each
  reading is not published there.
- It covers one summer, in the late morning, under mostly clear skies. It says nothing about the night.

### Reproduce it

```bash
python scripts/validate_air_temperature.py
```

It prints every figure on this page. It needs internet, but no account or key. Meteostat can revise its files, so a later
run may differ.

Air temperature: [Meteostat](https://meteostat.net) and its data providers (NOAA),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes made: model values were removed and only derived
figures are published.

### Changes to the plan

None.

## Rio de Janeiro

**The Rio check cannot validate the maps either.** Combined, at most 6 stations had both values on one
overpass, but only 2 overpasses had 5 or more stations with a containing-pixel pair (3 with the 100 m
sample, 4 with the 250 m cell). The plan asks for 5 such overpasses. INMET alone never has more than 3
stations on the same overpass.

On the hours that every station in the comparison has, the composite surface was on average 14.13 °C
hotter than the air at the three INMET stations, and 15.45 °C hotter across all six stations. Those
means still include night hours where every station reported, so the comparison is not the same as a
late-morning overpass. Do not read the maps as air temperature.

This run used the published `rio_de_janeiro` settings (`bbox: [-43.45, -23.02, -43.15, -22.80]`,
`EPSG:32723`, 1 December 2024 to 15 March 2025, `max_cloud: 40`). `search_landsat()` returned 7 scenes,
one per overpass, all around 12:52 UTC (09:52 local time). No station fell on a gap-filled LST pixel.

### Stations

| Source | Station | Position |
|---|---|---|
| INMET | A621 Vila Militar | INMET metadata |
| INMET | A636 Jacarepaguá | INMET metadata |
| INMET | A652 Forte de Copacabana | INMET metadata |
| Meteostat | 83111 Jacarepaguá Airport | OurAirports SBJR |
| Meteostat | 83746 Galeão Airport | OurAirports SBGL |
| Meteostat | 83755 Santos Dumont Airport | OurAirports SBRJ |

INMET readings came through the `inmet` connector. Meteostat readings were filtered to observed
`isd_lite` and `metar` values, as in the Chile check, and loaded through `csv`. Only derived figures
are published.

### Composite LST and period-mean air temperature

Water-masked composite LST at the containing pixel, against air temperature averaged over the
timestamps that every station in that table has. *Difference* is surface minus air.

A plain period mean is not comparable across these stations. Jacarepaguá Airport (83111) has 1,568
observed readings and none from 01 to 09 UTC, so its unrestricted mean (29.71 °C) leaves out the
night. Jacarepaguá INMET (A636) has 1,787 readings: 14 days with none and 24 days with only some
hours, all from 7 January to 13 February 2025. The other four stations have all 2,520 hours. The
tables below therefore use 1,787 common timestamps for INMET alone, and 1,174 for the six stations
together. On those 1,174 hours, 83111 is 1.42 °C warmer than A636, not the 3.07 °C of the unrestricted
means.

| Stations | Common hours | n | Mean difference (°C) | RMSE (°C) | Pearson | Spearman |
|---|---|---|---|---|---|---|
| INMET only | 1,787 | 3 | 14.13 | 14.79 | 0.99 | 1.00 |
| INMET + Meteostat | 1,174 | 6 | 15.45 | 15.97 | 0.85 | 0.89 |

INMET only, on the 1,787 timestamps that all three INMET stations have:

| Station | Air mean (°C) | Composite LST (°C) | Difference (°C) |
|---|---|---|---|
| A621 Vila Militar | 27.97 | 47.98 | 20.01 |
| A636 Jacarepaguá | 26.63 | 39.53 | 12.90 |
| A652 Forte de Copacabana | 25.24 | 34.71 | 9.47 |

INMET + Meteostat, on the 1,174 timestamps that all six stations have:

| Station | Air mean (°C) | Composite LST (°C) | Difference (°C) |
|---|---|---|---|
| A621 Vila Militar | 29.80 | 47.98 | 18.18 |
| A636 Jacarepaguá | 28.37 | 39.53 | 11.16 |
| A652 Forte de Copacabana | 26.00 | 34.71 | 8.71 |
| 83111 Jacarepaguá Airport | 29.79 | 49.54 | 19.75 |
| 83746 Galeão Airport | 29.12 | 46.12 | 17.00 |
| 83755 Santos Dumont Airport | 27.31 | 45.18 | 17.87 |

INMET alone has only 3 stations, below the 5-station minimum. The combined composite correlation is a
spatial snapshot, not the same-day test in the [plan](#plan).

### (b) Across stations on the same day: what a heat map claims

| Stations | Sample | Usable stations | Overpasses with both values | Overpasses with ≥ 5 stations | Agreement |
|---|---|---|---|---|---|
| INMET only | pixel | 3 | 4 | 0 | Cannot be concluded |
| | 100 m | 3 | 5 | 0 | Cannot be concluded |
| | 250 m cell | 3 | 5 | 0 | Cannot be concluded |
| INMET + Meteostat | pixel | 6 | 7 | 2 | Cannot be concluded |
| | 100 m | 6 | 7 | 3 | Cannot be concluded |
| | 250 m cell | 6 | 7 | 4 | Cannot be concluded |

On the two combined overpasses with 6 containing-pixel pairs (16 and 24 February 2025), Spearman was
0.83 and 0.77. That is a description of two days, not a validation.

### (a) Across days at the same station: mostly weather

This table does **not** validate the map. Every station has fewer than 10 overpasses.

| Station | Sample | n | Mean difference (°C) | RMSE (°C) | Pearson | Spearman | Agreement |
|---|---|---|---|---|---|---|---|
| A621 Vila Militar | pixel | 3 | 13.79 | 14.27 | 0.71 | 1.00 | Cannot be concluded |
| | 100 m | 4 | 12.24 | 12.76 | 0.78 | 1.00 | Cannot be concluded |
| | 250 m cell | 5 | 10.97 | 11.42 | 0.87 | 0.90 | Cannot be concluded |
| A636 Jacarepaguá | pixel | 2 | — | — | — | — | Cannot be concluded |
| | 100 m | 3 | 6.89 | 6.89 | 0.99 | 1.00 | Cannot be concluded |
| | 250 m cell | 3 | 6.97 | 6.97 | 1.00 | 1.00 | Cannot be concluded |
| A652 Forte de Copacabana | pixel | 3 | 6.93 | 6.95 | 0.14 | -0.50 | Cannot be concluded |
| | 100 m | 3 | 6.97 | 6.99 | 0.72 | 0.50 | Cannot be concluded |
| | 250 m cell | 3 | 2.48 | 2.61 | 0.02 | -0.50 | Cannot be concluded |
| 83111 Jacarepaguá Airport | pixel | 5 | 15.06 | 15.15 | 0.64 | 0.22 | Cannot be concluded |
| | 100 m | 5 | 14.91 | 15.00 | 0.58 | 0.22 | Cannot be concluded |
| | 250 m cell | 5 | 14.07 | 14.17 | 0.58 | 0.22 | Cannot be concluded |
| 83746 Galeão Airport | pixel | 5 | 14.62 | 14.72 | 0.97 | 0.89 | Cannot be concluded |
| | 100 m | 5 | 14.39 | 14.48 | 0.95 | 0.89 | Cannot be concluded |
| | 250 m cell | 5 | 13.11 | 13.20 | 0.93 | 0.89 | Cannot be concluded |
| 83755 Santos Dumont Airport | pixel | 6 | 16.78 | 16.88 | 0.71 | 0.79 | Cannot be concluded |
| | 100 m | 6 | 16.84 | 16.95 | 0.72 | 0.79 | Cannot be concluded |
| | 250 m cell | 6 | 14.18 | 14.29 | 0.75 | 0.79 | Cannot be concluded |

A636 had no INMET reading on 23 January and 8 February 2025. Several station pixels were cloudy on
individual overpasses even when the scene cloud cover was below 40%. The closest readings were 8
minutes from the overpass.

### Limits of the Rio check

- Seven overpasses are below the 10-overpass minimum for question (a).
- Cloud at the station pixel often left fewer than 5 stations on the same overpass.
- Three of the six stations are airports. A652 is on the coast; its surface–air difference is smaller
  than at the inland and airport sites.
- The composite comparison uses only timestamps shared by the stations in that table, because 83111
  has no night readings and A636 is missing many days. Landsat still sees only the late morning.
- INMET automatic-station data are raw and not quality-controlled.

### Reproduce the Rio figures

```bash
python scripts/validate_rio_air_temperature.py
```

It prints every Rio figure on this page. It needs internet, but no account or key. If Meteostat's
yearly files cannot be downloaded, pass `--meteostat-dir` with local copies of those files. INMET and
Meteostat can revise their files, so a later run may differ. The figures above were computed from
INMET through the `inmet` connector and from the Meteostat hourly files for 2024 and 2025.

Air temperature: INMET (Fonte: INMET) and [Meteostat](https://meteostat.net) with its data providers
(NOAA), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Station positions for the airports:
[OurAirports](https://ourairports.com/data/) (public domain). Changes made: Meteostat model values
were removed and only derived figures are published.

## Plan

This plan was written and committed before any comparison was computed. Changes made after seeing the results are
listed under "Changes to the plan".

### Question

How well does the Landsat surface temperature used by OpenUHI agree with the air temperature measured at weather
stations at about the same time? There are two different questions, and they are reported separately:

- **(a) Across days at the same station.** Does a day with a hotter surface also have hotter air? This mostly shows the
  weather: a warm day warms both. It does **not** validate the map.
- **(b) Across stations on the same day.** Do places with a hotter surface also have hotter air? This is what a heat map
  claims.

Surface temperature and air temperature are different quantities. A difference between them is expected, and is not
by itself an error of either one.

### Data

**Surface temperature.** Landsat 8/9 Collection 2 Level-2, band `ST_B10`, through
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2). The scenes are the ones
`search_landsat()` returns for the published settings of Santiago, Valparaíso and Concepción (1 December 2024 to
15 March 2025), with the same cloud mask as the maps. Pixels where USGS publishes no surface temperature stay missing:
they are not estimated here.

- One value per overpass and station, never the summer median. Two scenes of the same day are consecutive frames of one
  overpass, so they are joined and counted once.
- **100 m**: median of the valid pixels whose centre is within 100 m of the station.
- **250 m cell**: mean of the valid pixels in the grid cell that contains the station, built as the map builds its
  cells (8 × 8 pixels of 30 m, so 240 m). The published Valparaíso map uses a 200 m setting; here all cities use 250 m.

**Air temperature.** Hourly files of [Meteostat](https://meteostat.net/docs/data/timeseries/hourly).

- Licence: "This data is published under the terms of the Creative Commons Attribution 4.0 International (CC BY 4.0)
  license", which allows to "remix, transform, and build upon the material for any purpose, even commercially"
  ([Meteostat licence](https://meteostat.net/docs/license)).
- NOAA's own ISD files are not used. Their readme says "The non-U.S. data in ISD are subject to WMO Resolution 40
  restrictions, and cannot be redistributed to other users or customers"
  ([ISD readme](https://www.ncei.noaa.gov/pub/data/noaa/readme.txt)). Part of what Meteostat publishes comes from
  NOAA's ISD Lite. This page relies on Meteostat's licence and publishes derived figures, not the readings.
- Meteostat fills gaps with weather models and names the source of every value. Only `isd_lite` and `metar` values are
  kept. `dwd_mosmix` and `metno_forecast` are models and are dropped
  ([list of providers](https://meteostat.net/docs/providers)).
- The reading closest to the overpass is used, at most 30 minutes away. If there is none, the pair is missing.

**Station position.** The airport reference point in [OurAirports](https://ourairports.com/data/) (public domain),
because Meteostat rounds some positions by more than the 100 m used here.

### Stations

Every station inside each city's bounding box in the
[Meteostat list](https://meteostat.net/docs/data/weather-stations) or in
[NOAA's station history](https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv). Only the availability and the source
of the readings were checked before writing this plan, not their relation with the surface temperature.

| City | Station | Used | Reason |
|---|---|---|---|
| Santiago | 85574 Pudahuel, Arturo Merino Benítez (airport) | Yes | |
| Santiago | 85580 La Reina, Eulogio Sánchez (airport) | Yes | |
| Santiago | 85577 Quinta Normal | No | Every hourly value in Meteostat for the period is a model value |
| Santiago | 85579 Los Cerrillos (closed airport) | No | No hourly reading in the period |
| Santiago | 85581 El Bosque (air base) | No | No hourly file for the period |
| Valparaíso | SCRD0 Viña del Mar, Rodelillo (airport; 855610 in NOAA) | Yes | |
| Valparaíso | 85558 Punta Ángeles | No | Only in NOAA's list; no hourly file in Meteostat |
| Concepción | 85682 Carriel Sur (airport) | Yes | |
| Concepción | 85680 El Álamo | No | No hourly file for the period |
| Concepción | 85683 Concepción | No | Only in NOAA's list; its record ends in 1968 |

### Metrics

For each group of pairs: number of pairs (n), mean difference (surface minus air), root mean square error (RMSE),
Pearson correlation and Spearman correlation. With fewer than 3 pairs there is no result. Stations and cities are never
pooled into one figure, because that would mix (a) and (b).

### What would count as agreement

These limits are a choice of this project, made before seeing the results. They do not come from a standard.

| | Needs at least | Good | Partial | None |
|---|---|---|---|---|
| (a) one station, across days | 10 overpasses | Pearson and Spearman ≥ 0.7 | both ≥ 0.4 | either < 0.4 |
| (b) one city, across stations | 5 stations on the same overpass, on 5 overpasses | median Spearman ≥ 0.7 | ≥ 0.4 | < 0.4 |

Below the minimum the answer is "cannot be concluded", whatever the figures say. The mean difference and the RMSE are
reported but do not decide, because the two quantities are different.

If a city has exactly two stations, a correlation across stations does not exist. In that case the script only counts on
how many overpasses the station with the hotter surface also had the hotter air. That is a description of one pair of
places, not a validation.
