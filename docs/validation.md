# Validation against air temperature

This plan was written and committed before any comparison was computed. Changes made after seeing the results are
listed under "Changes to the plan".

## Plan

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
