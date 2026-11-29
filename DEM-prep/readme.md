# DEM preparation for Blender

This script prepares a country's elevation data and Sentinel-2 imagery for the
[Blender tutorial](../README.md). It uses the included Eurostat country boundaries
and DEM tiles that you download separately.

## Setup

The direct dependencies in [requirements.txt](requirements.txt) are pinned to
versions tested with Python 3.13 on Windows. The script requires a connection to
the Copernicus Data Space Ecosystem for Sentinel imagery.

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
2. In [DEM_prep.py](DEM_prep.py), set `COUNTRY_CODE` to the desired ISO
   alpha-2 code and `DESIRED_EPSG` to an appropriate output CRS. Also adjust
   `SENTINEL_TIME_RANGE` and `SENTINEL_MAX_CLOUD` if necessary; the default
   dates are in 2023.
3. Create `DEM-prep/.env` with your Copernicus Data Space Sentinel Hub OAuth
   client credentials:

   ```text
   SH_CLIENT_ID=your_client_id
   SH_CLIENT_SECRET=your_client_secret
   ```

   The `.env` file is ignored by Git. Never commit credentials.

Run from the `DEM-prep` directory, because the script's paths are relative to
the current working directory:

```powershell
cd DEM-prep
..\.venv\Scripts\python.exe -X utf8 DEM_prep.py
```

If your virtual environment is activated, run `python -X utf8 DEM_prep.py`
instead. On macOS or Linux, use `../.venv/bin/python -X utf8 DEM_prep.py`.
The `-X utf8` option ensures the script's status messages work in Windows
terminals.

The script replaces `input/aoi/aoi.gpkg` and clears `input/tiles_tmp/` on each
run. Output files in `output/` can also be overwritten.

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
generation is currently disabled in the main script. Sentinel credentials and
the imagery download are currently required, not optional.

Use the outputs with [automated.blend](automated.blend) or follow the
[Blender tutorial](../README.md). The script prints the raster dimensions and
suggested plane scale.

## Tests

From `DEM-prep`, run the synthetic raster tests without downloading data:

```powershell
..\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

On macOS or Linux, use
`../.venv/bin/python -X utf8 -m unittest discover -s tests -v`.
