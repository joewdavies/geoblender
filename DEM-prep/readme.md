# DEM preparation for Blender

This script prepares a country's elevation data and optional Sentinel-2 imagery for the
[Blender tutorial](../README.md). It uses the included Eurostat country boundaries
and DEM tiles that you download separately.

## Setup

The direct dependencies in [requirements.txt](requirements.txt) are pinned to
versions tested with Python 3.13 on Windows. Sentinel imagery requires a
connection to the Copernicus Data Space Ecosystem.

From the repository root, create a virtual environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r DEM-prep\requirements.txt
```

On macOS or Linux, use `.venv/bin/python` in place of
`.\.venv\Scripts\python.exe` for the setup commands. Activate the environment
if preferred.

1. Download the DEM tiles covering your area, for example from
   [Eurostat's Copernicus DEM page](https://ec.europa.eu/eurostat/web/gisco/geodata/digital-elevation-model/copernicus#Elevation),
   and place the ZIP files in `DEM-prep/input/tiles/`.
2. Choose a country ISO alpha-2 code and an appropriate projected EPSG code
   for that region. A projected CRS avoids using degrees for the plane's aspect
   ratio.
3. If downloading Sentinel imagery, create `DEM-prep/.env` with your
   Copernicus Data Space Sentinel Hub OAuth client credentials:

   ```text
   SH_CLIENT_ID=your_client_id
   SH_CLIENT_SECRET=your_client_secret
   ```

   The `.env` file is ignored by Git. Never commit credentials.

Run from the `DEM-prep` directory, because the script's paths are relative to
the current working directory:

```powershell
cd DEM-prep
..\.venv\Scripts\python.exe -X utf8 DEM_prep.py --country CH --epsg 2056 --skip-sentinel
```

If your virtual environment is activated, run `python -X utf8 DEM_prep.py`
instead. On macOS or Linux, use `../.venv/bin/python -X utf8 DEM_prep.py`
with the same options.
The `-X utf8` option ensures the script's status messages work in Windows
terminals.

Omit `--skip-sentinel` to download imagery. Set `--sentinel-start` and
`--sentinel-end` to dates in `YYYY-MM-DD` format and optionally set
`--sentinel-max-cloud` to a percentage from 0 to 100. If omitted, the dates
remain 2023-07-01 through 2023-09-15 and the cloud limit is 5%.
Skipping Sentinel does not remove imagery from an earlier run.

Use `--tiles-dir`, `--countries`, `--aoi-output`, and `--output-dir` to change
paths. All relative paths are resolved from the current working directory.
`--output-dir` also controls the Sentinel output location. Run
`python -X utf8 DEM_prep.py --help` for all options. Without CLI options the
script uses the settings in [DEM_prep.py](DEM_prep.py), including downloading
Sentinel imagery.

The script replaces the `aoi` layer in `input/aoi/aoi.gpkg` by default, and
output files can be overwritten. DEM ZIPs are extracted into a temporary
directory inside the output directory and removed after merging.

## Outputs

- `input/aoi/aoi.gpkg`: country boundary.
- `output/dem_merged.tif`, `output/dem_epsg<code>.tif`, and
  `output/dem_clipped.tif`: merged, reprojected, and clipped elevation rasters.
- `output/dem_rendered.tif`: a 16-bit grayscale elevation raster scaled over
  the valid elevation range for displacement. A raster validity mask preserves
  NoData separately from valid zero-valued pixels.
- `output/aoi_mask.png`: AOI alpha mask.
- `output/sentinel/sentinel_rgb.tif` and `sentinel_draped.tif`: Sentinel-2 RGB
  imagery and a version resampled to the DEM grid. The request size is limited
  before resampling, so the draped image is not necessarily native DEM resolution.

Water-mask helpers and Natural Earth inputs are included, but water-mask
generation is currently disabled in the main script.

The normal pipeline merges in chunks, clips and exports in 512-by-512-pixel
windows, and resamples Sentinel directly to disk. It still needs disk space for
the extracted tiles and intermediate rasters, and GDAL and vector data consume
additional memory. Calling `export_rendered_dem_uint16` with a percentile
range loads the raster into memory to calculate exact percentiles; the default
pipeline uses the full valid range instead.

Use the outputs with [automated.blend](automated.blend) or follow the
[Blender tutorial](../README.md). The script prints the raster dimensions and
suggested plane scale.

## Data sources and attribution

Check the source licence and required credit for each dataset before
publishing or redistributing a map:

- The included country boundaries are from
  [Eurostat/GISCO](https://ec.europa.eu/eurostat/web/gisco/geodata/administrative-units/countries).
  Its [administrative-data terms](https://ec.europa.eu/eurostat/web/gisco/geodata/administrative-units)
  require the notice **© EuroGeographics for the administrative boundaries**
  and restrict commercial use without a separate licence.
- The [Copernicus DEM](https://ec.europa.eu/eurostat/web/gisco/geodata/digital-elevation-model/copernicus)
  download includes its metadata and licence conditions; follow those terms.
- For Sentinel imagery, follow the
  [Copernicus Data Space citation guidance](https://documentation.dataspace.copernicus.eu/FAQ.html),
  including the relevant year and whether the data was modified.
- The bundled lakes and rivers are from
  [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/),
  which describes its data as public domain.

These are dataset terms, not a licence for the repository's code or other
assets.

## Tests

From `DEM-prep`, run the synthetic raster tests without downloading data:

```powershell
..\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

On macOS or Linux, use
`../.venv/bin/python -X utf8 -m unittest discover -s tests -v`.
