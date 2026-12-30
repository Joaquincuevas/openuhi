# Frequently Asked Questions (FAQ)

This page answers common questions about OpenUHI, including installation, usage, data sources, results, and contributions.

## General

### 1. What is OpenUHI?

OpenUHI is an open-source Python library and command-line tool that identifies urban heat islands using open satellite data and OpenStreetMap.

It helps users understand which areas of a city experience higher surface temperatures.

### 2. What is an Urban Heat Island (UHI)?

An Urban Heat Island is an urban area that experiences higher temperatures than its surrounding areas, often due to buildings, roads, and limited vegetation.

### 3. Is OpenUHI free to use?

Yes. OpenUHI is an open-source project released under the MIT License.

## Installation and Setup

### 4. How do I install OpenUHI?

You can install OpenUHI using pip:

```bash
pip install openuhi
```

### 5. Which Python version is required?

OpenUHI requires Python 3.11 or later.

### 6. Do I need an API key to use OpenUHI?

No. OpenUHI uses open data sources and does not require accounts or API keys.

## Usage

### 7. How do I list the available cities?

Run the following command:

```bash
openuhi cities
```

It displays the included cities, their country, and their names.

### 8. How do I generate a heat island map?

Use the following command:

```bash
openuhi run valparaiso -o output
```

This generates the analysis results in the specified output directory.

### 9. Can I analyze my own city?

Yes. You can add a new city by creating a YAML configuration file containing its name, country, geographical boundaries, coordinate reference system, and analysis settings.

Refer to the [Add Your City](add-city.md) guide for detailed instructions.

### 10. Can I run OpenUHI without OpenStreetMap data?

Yes. You can use the `--no-osm` option to skip OpenStreetMap data retrieval for a faster initial run.

## Data and Results

### 11. Which data sources does OpenUHI use?

OpenUHI uses:

- Landsat 8/9 for land surface temperature.
- Sentinel-2 for vegetation information.
- ESA WorldCover for land-cover information.
- OpenStreetMap for urban features.

### 12. What output files are generated?

OpenUHI generates:

- `map.html` â€“ Interactive heat map.
- `map.png` â€“ Static map image.
- `cells.geojson` â€“ Grid cells and related information.
- `uhi.tif` â€“ Heat intensity raster.
- `summary.json` â€“ Summary statistics.

### 13. Does OpenUHI measure air temperature?

No. OpenUHI primarily measures land surface temperature, which represents the temperature of surfaces such as roofs and roads rather than the air temperature.

### 14. Can OpenUHI detect nighttime urban heat islands?

Not currently. Landsat observations used by OpenUHI are collected during late-morning satellite passes, so nighttime heat patterns are not captured.

## Contributing

### 15. Can beginners contribute to OpenUHI?

Yes! OpenUHI welcomes open-source contributions, including documentation improvements, bug fixes, and new features.

Check the [Contributing Guide](https://github.com/Joaquincuevas/openuhi/blob/main/CONTRIBUTING.md) to get started.

### 16. How can I report a bug or request a feature?

You can open an issue in the OpenUHI GitHub repository with a clear description of the problem or proposed improvement.

### 17. Where can I get more help?

You can explore the project documentation, open a GitHub issue, or participate in project discussions.
