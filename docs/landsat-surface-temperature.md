---
title: "Land surface temperature from Landsat 8/9 in Python"
description: "Compute Landsat 8/9 Collection 2 Level-2 land surface temperature in Celsius in Python with Planetary Computer, mask clouds, plot, and save GeoTIFF."
---

# Land surface temperature from Landsat 8/9 in Python

This guide computes a summer median **land surface temperature** raster in degrees Celsius from
[Landsat 8/9 Collection 2 Level-2](https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products)
data hosted on [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2).
It uses only free Python packages and needs no account or API key
([Planetary Computer SAS tokens](https://planetarycomputer.microsoft.com/docs/concepts/sas/)).

Landsat measures the radiative temperature of the **surface** (roofs, pavement, soil, canopy tops,
and water), not the temperature of the air people breathe
([US EPA](https://www.epa.gov/heatislands/measuring-heat-islands)).

## Install

Install [pystac-client](https://pystac-client.readthedocs.io/en/stable/),
[planetary-computer](https://github.com/microsoft/planetary-computer-sdk-for-python),
[odc-stac](https://odc-stac.readthedocs.io/en/latest/),
[rioxarray](https://vylor.github.io/rioxarray/stable/), and `matplotlib`:

```bash
pip install pystac-client planetary-computer odc-stac rioxarray matplotlib
```

## 1. Search scenes in Planetary Computer

Open the [Planetary Computer STAC API](https://planetarycomputer.microsoft.com/docs/quickstarts/reading-stac/)
with `planetary_computer.sign_inplace` to sign asset URLs automatically, and search the
`landsat-c2-l2` collection for a small area (Valparaíso, Chile) over one Southern Hemisphere
summer. Filter to scenes that include the thermal surface temperature asset `lwir11`
(USGS band `ST_B10`).

```python
import planetary_computer
import pystac_client

bbox = [-71.66, -33.08, -71.48, -32.94]  # Valparaíso and Viña del Mar, Chile
period = "2024-12-01/2025-03-15"         # Southern Hemisphere summer

catalog = pystac_client.Client.open(
    "https://planetarycomputer.microsoft.com/api/stac/v1",
    modifier=planetary_computer.sign_inplace,
)

items = list(
    catalog.search(
        collections=["landsat-c2-l2"],
        bbox=bbox,
        datetime=period,
        query={
            "eo:cloud_cover": {"lt": 20},
            "platform": {"in": ["landsat-8", "landsat-9"]},
        },
    ).items()
)
items = [item for item in items if "lwir11" in item.assets]
dates = sorted(item.datetime.strftime("%Y-%m-%d %H:%M UTC") for item in items)
print(f"Found {len(items)} scenes ({dates[0]} to {dates[-1]})")
```

Output:

```text
Found 15 scenes (2024-12-06 14:33 UTC to 2025-03-12 14:33 UTC)
```

## 2. Load thermal and quality bands

Load `lwir11` (`ST_B10`) and `qa_pixel` (`QA_PIXEL`) into an `xarray.Dataset` with
[odc-stac](https://odc-stac.readthedocs.io/en/latest/), projected to local UTM (`EPSG:32719`) at
30 m pixel spacing.

```python
from odc.stac import load

ds = load(
    items,
    bands=["lwir11", "qa_pixel"],
    bbox=bbox,
    crs="EPSG:32719",
    resolution=30,
    groupby="solar_day",
    chunks={},
)
print(f"Loaded grid: {dict(ds.sizes)}")
```

Output:

```text
Loaded grid: {'y': 532, 'x': 575, 'time': 15}
```

## 3. Scale to Celsius, mask clouds, and take the median

In [Landsat Collection 2 Level-2](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products),
surface temperature digital numbers (DN) are unsigned 16-bit integers with fill value `0`, scale
factor `0.00341802`, and additive offset `149.0` (giving Kelvin). Subtract `273.15` to convert to
degrees Celsius:

\[ T_{°C} = DN \times 0.00341802 + 149.0 - 273.15 \]

Mask clouds, cirrus, cloud shadows, and snow using the bit flags in
[QA_PIXEL](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands)
(bits 1 to 5), then compute the temporal median across the summer.

```python
import xarray as xr

LST_SCALE = 0.00341802
LST_OFFSET = 149.0
KELVIN = 273.15

dn = ds["lwir11"]
lst_c = dn.where(dn > 0) * LST_SCALE + LST_OFFSET - KELVIN

qa = ds["qa_pixel"].fillna(0).astype("uint16")
bad = xr.zeros_like(qa, dtype=bool)
for bit in (1, 2, 3, 4, 5):  # dilated cloud, cirrus, cloud, cloud shadow, snow
    bad = bad | ((qa >> bit) & 1).astype(bool)
valid = ~bad & (ds["qa_pixel"] > 0)

lst = lst_c.where(valid).median("time", skipna=True).compute()
lst.name = "lst_c"
lst.attrs["units"] = "degC"

print(
    f"Valid pixels: {int(lst.notnull().sum())}/{lst.size} "
    f"({100 * float(lst.notnull().mean()):.1f}%)"
)
print(
    f"Surface temperature (°C): min={float(lst.min()):.1f}, "
    f"median={float(lst.median()):.1f}, max={float(lst.max()):.1f}"
)
```

Output:

```text
Valid pixels: 305900/305900 (100.0%)
Surface temperature (°C): min=14.7, median=28.7, max=43.9
```

## 4. Plot and save a GeoTIFF

Plot the composite with `matplotlib` and write a compressed GeoTIFF with
[rioxarray](https://vylor.github.io/rioxarray/stable/).

```python
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator
import rasterio
import rioxarray  # noqa: F401

fig, ax = plt.subplots(figsize=(6.5, 5), dpi=100)
lst.plot(
    ax=ax,
    cmap="inferno",
    robust=True,
    cbar_kwargs={"label": "Land surface temperature (°C)"},
)
km = FuncFormatter(lambda v, _: f"{v / 1000:.0f}")
ax.xaxis.set_major_formatter(km)
ax.yaxis.set_major_formatter(km)
ax.xaxis.set_major_locator(MaxNLocator(5))
ax.set_title("Valparaíso median land surface temperature (Dec 2024 – Mar 2025)")
ax.set_xlabel("Easting (km, EPSG:32719)")
ax.set_ylabel("Northing (km, EPSG:32719)")
ax.set_aspect("equal")
fig.tight_layout()
fig.savefig("landsat-lst-example.png")
plt.close(fig)

lst.rio.to_raster("valparaiso_lst_c.tif", compress="deflate")
with rasterio.open("valparaiso_lst_c.tif") as src:
    print(f"Saved GeoTIFF: {src.width}x{src.height}, crs={src.crs}, dtype={src.dtypes[0]}")
```

Output:

```text
Saved GeoTIFF: 575x532, crs=EPSG:32719, dtype=float32
```

![Median land surface temperature in Valparaíso from December 2024 to March 2025](img/landsat-lst-example.png)

*Run on 2026-12-29 (UTC) with Python 3.12.16, `pystac-client` 0.9.1, `planetary-computer` 1.0.0,
`odc-stac` 0.5.3, `xarray` 2026.12.0, `rioxarray` 0.23.0, `rasterio` 1.5.2, and `matplotlib` 3.11.2.*

## Common mistakes

- **Treating it as air temperature.** Landsat measures radiative surface temperature of roofs,
  pavement, soil, vegetation tops, and water, not near-surface air temperature; surface
  temperatures vary more than air temperatures during the day
  ([US EPA — Measuring Heat Islands](https://www.epa.gov/heatislands/measuring-heat-islands),
  [USGS — Landsat Collection 2 Surface Temperature](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature)).
- **Forgetting the scale factor and offset.** Collection 2 `ST_B10` (`lwir11`) is stored as scaled
  unsigned 16-bit integers. Apply `DN * 0.00341802 + 149.0` to get Kelvin, then subtract `273.15`
  for Celsius
  ([USGS — Scale factor FAQ](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products)).
- **Leaving fill value `0` unmasked.** In Collection 2, `0` means no data. Scaling `0` before
  masking turns missing pixels into `149.0 - 273.15 = -124.15 °C` and biases statistics
  ([USGS — Scale factor FAQ](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products)).
- **Assuming 30 m means 30 m thermal detail.** Landsat 8/9 Band 10 (TIRS / TIRS-2) is acquired at
  100 m native ground resolution and resampled to 30 m during Level-1 processing
  ([USGS — Band designations](https://www.usgs.gov/faqs/what-are-band-designations-landsat-satellites)).
- **Using daytime passes to describe nighttime heat.** Landsat 8 and 9 follow a descending
  sun-synchronous orbit crossing the equator at about 10:12 a.m. (±5 minutes) mean local time, and
  Collection 2 surface temperature is only generated for day-lit scenes with both optical and
  thermal data, so it says nothing about nighttime heat
  ([USGS — Acquisition schedules](https://www.usgs.gov/faqs/what-are-acquisition-schedules-landsat-satellites),
  [USGS — Landsat Collection 2 Surface Temperature](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature)).
- **Assuming every scene has a surface temperature product or full coverage.** When required
  atmospheric auxiliary data are missing, USGS generates a surface-reflectance-only Level-2
  product without surface temperature bands
  ([USGS — Collection 2 Level-2 Science Products](https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products),
  [USGS — Quality Assessment Bands](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands)).
  Even when `lwir11` is present, pixels have permanent gaps where NASA's ASTER GED emissivity
  dataset is missing or screened
  ([USGS — Data gaps due to missing ASTER GED](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature-data-gaps-due-missing-aster-ged)).

## The same in one command with OpenUHI

OpenUHI runs this Landsat surface temperature pipeline together with Sentinel-2 NDVI, ESA
WorldCover, OpenStreetMap context, and Getis-Ord Gi\* hotspot detection in one command:
`pip install openuhi && openuhi run valparaiso`.
See [Quickstart](quickstart.md) to run a bundled city, [Methodology](methodology.md) for the full
pipeline and ASTER GED gap estimation, and [Add your city](add-city.md) to run your own area.
