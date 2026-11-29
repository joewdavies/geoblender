import contextlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.mask import mask as mask_raster
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
from shapely.geometry import box

import DEM_prep
from sentinel import fit_to_sentinel_limit


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.directory = Path(self.temp_dir.name)

    def make_inputs(self):
        countries = self.directory / "countries.gpkg"
        gpd.GeoDataFrame(
            {"CNTR_ID": ["ZZ"]}, geometry=[box(0, 0, 2, 2)], crs="EPSG:4326"
        ).to_file(countries, driver="GPKG")
        tile = self.directory / "tile.tif"
        with rasterio.open(
            tile, "w", driver="GTiff", height=2, width=2, count=1,
            dtype="int16", crs="EPSG:4326", transform=from_origin(0, 2, 1, 1),
            nodata=-9999
        ) as dst:
            dst.write(np.array([[0, 10], [20, 30]], dtype=np.int16), 1)
        tiles = self.directory / "tiles"
        tiles.mkdir()
        with zipfile.ZipFile(tiles / "tile.zip", "w") as archive:
            archive.write(tile, "tile.tif")
        return countries, tiles

    def pipeline_args(self):
        countries, tiles = self.make_inputs()
        return [
            "DEM_prep.py", "--country", "zz", "--epsg", "4326",
            "--countries", str(countries),
            "--aoi-output", str(self.directory / "boundary.gpkg"),
            "--tiles-dir", str(tiles),
            "--output-dir", str(self.directory / "out"),
        ]

    def test_cli_pipeline_without_sentinel(self):
        args = self.pipeline_args() + ["--skip-sentinel"]
        with patch.object(sys, "argv", args), patch.object(DEM_prep, "download_sentinel_rgb") as download:
            DEM_prep.main()
        download.assert_not_called()
        output = self.directory / "out"
        with rasterio.open(output / "dem_rendered.tif") as dem:
            np.testing.assert_array_equal(dem.read(1), [[0, 21845], [43690, 65535]])
            np.testing.assert_array_equal(dem.read_masks(1), np.full((2, 2), 255))
        with rasterio.open(output / "aoi_mask.png") as mask:
            np.testing.assert_array_equal(mask.read(4), np.full((2, 2), 255))
        self.assertFalse((output / "sentinel").exists())
        self.assertFalse(any(output.glob("tiles_*")))

    def test_cli_passes_sentinel_settings_and_output_path(self):
        args = self.pipeline_args() + [
            "--sentinel-start", "2024-01-02", "--sentinel-end", "2024-02-03",
            "--sentinel-max-cloud", "25",
        ]
        with patch.object(sys, "argv", args), \
             patch.object(DEM_prep, "download_sentinel_rgb") as download, \
             patch.object(DEM_prep, "resample_raster_to_dem") as resample:
            DEM_prep.main()
        download.assert_called_once_with(
            aoi_gpkg=str(self.directory / "boundary.gpkg"),
            out_tif=str(self.directory / "out" / "sentinel" / "sentinel_rgb.tif"),
            max_cloud=25, time_range=("2024-01-02", "2024-02-03"), width=2, height=2,
        )
        self.assertEqual(resample.call_args.args[2], self.directory / "out" / "sentinel" / "sentinel_draped.tif")

    def test_cli_rejects_bad_options_before_processing(self):
        invalid = (
            ["--country", "USA"],
            ["--epsg", "99999999"],
            ["--sentinel-start", "2024-02-30"],
            ["--sentinel-start", "2024-02-03", "--sentinel-end", "2024-02-02"],
            ["--sentinel-max-cloud", "101"],
            ["--countries", "same.gpkg", "--aoi-output", "same.gpkg"],
        )
        for args in invalid:
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    DEM_prep.parse_args(args)
                self.assertEqual(exc.exception.code, 2)

    def test_sentinel_size_respects_dimension_and_pixel_limits(self):
        self.assertEqual(fit_to_sentinel_limit(10000, 5000), (2500, 1250))
        self.assertEqual(
            fit_to_sentinel_limit(2000, 2000, max_pixels=1_000_000), (1000, 1000)
        )
        self.assertEqual(fit_to_sentinel_limit(10000, 1), (2500, 1))

    def test_extraction_never_clears_an_existing_nonempty_directory(self):
        sentinel = self.directory / "keep.txt"
        sentinel.write_text("keep")
        with self.assertRaisesRegex(RuntimeError, "not empty"):
            DEM_prep.extract_dem_zips(self.directory, self.directory)
        self.assertEqual(sentinel.read_text(), "keep")

    def test_merge_writes_to_file_and_matches_in_memory_merge(self):
        _, tiles = self.make_inputs()
        with zipfile.ZipFile(tiles / "tile.zip") as archive:
            archive.extractall(self.directory / "extracted")
        tile = self.directory / "extracted" / "tile.tif"
        second = self.directory / "second.tif"
        with rasterio.open(
            second, "w", driver="GTiff", height=2, width=2, count=1,
            dtype="int16", crs="EPSG:4326", transform=from_origin(2, 2, 1, 1),
            nodata=-9999
        ) as dst:
            dst.write(np.array([[40, 50], [60, 70]], dtype=np.int16), 1)
        expected, transform = merge([tile, second])
        output = self.directory / "merged.tif"
        with patch.object(DEM_prep, "merge", wraps=merge) as merge_call:
            DEM_prep.merge_dem_tiles([tile, second], output)
        self.assertEqual(merge_call.call_args.kwargs["dst_path"], output)
        with rasterio.open(output) as result:
            np.testing.assert_array_equal(result.read(), expected)
            self.assertEqual(result.transform, transform)

    def test_export_and_clip_read_in_bounded_windows(self):
        source = self.directory / "large.tif"
        values = np.arange(1025 * 513, dtype=np.int32).reshape(1025, 513)
        with rasterio.open(
            source, "w", driver="GTiff", height=1025, width=513, count=1,
            dtype="int32", crs="EPSG:4326", transform=from_origin(0, 1025, 1, 1)
        ) as dst:
            dst.write(values, 1)
        aoi = self.directory / "boundary.gpkg"
        geometry = box(0, 0, 513, 1025).difference(box(100, 300, 400, 800))
        gpd.GeoDataFrame(geometry=[geometry], crs="EPSG:4326").to_file(
            aoi, layer="aoi", driver="GPKG"
        )
        original_open = rasterio.open
        with original_open(source) as src:
            expected_clip, _ = mask_raster(src, [geometry], crop=True, filled=False)
        reads = []

        class CheckedReader:
            def __init__(self, dataset):
                self.dataset = dataset

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.dataset.__exit__(*args)

            def __getattr__(self, name):
                return getattr(self.dataset, name)

            def read(self, *args, **kwargs):
                window = kwargs.get("window")
                if window is None or window.width > 512 or window.height > 512:
                    raise AssertionError("source read exceeded the 512x512 window limit")
                reads.append(window)
                return self.dataset.read(*args, **kwargs)

        def checked_open(path, *args, **kwargs):
            dataset = original_open(path, *args, **kwargs)
            if Path(path) == source and dataset.mode == "r":
                return CheckedReader(dataset)
            return dataset

        with patch.object(DEM_prep.rasterio, "open", side_effect=checked_open):
            DEM_prep.export_rendered_dem_uint16(source, self.directory / "rendered.tif")
            DEM_prep.clip_dem_by_aoi(source, aoi, "aoi", self.directory / "clipped.tif")
            DEM_prep.create_vector_mask(source, aoi, self.directory / "mask.png")
        self.assertGreater(len(reads), 2)
        with original_open(self.directory / "rendered.tif") as result:
            expected = (values.astype(np.float32) / np.float32(values.max()) * 65535).astype(np.uint16)
            np.testing.assert_array_equal(result.read(1), expected)
        with original_open(self.directory / "clipped.tif") as result:
            np.testing.assert_array_equal(result.read(1), expected_clip[0].filled(0))
            np.testing.assert_array_equal(result.read_masks(1) > 0, ~expected_clip.mask[0])
        with original_open(self.directory / "mask.png") as result:
            np.testing.assert_array_equal(result.read(4) > 0, ~expected_clip.mask[0])

    def test_resample_uses_source_nodata_and_dem_grid(self):
        source = self.directory / "image.tif"
        dem = self.directory / "dem.tif"
        output = self.directory / "draped.tif"
        with rasterio.open(
            source, "w", driver="GTiff", height=2, width=2, count=3, dtype="uint8",
            crs="EPSG:4326", transform=from_origin(0, 2, 1, 1), nodata=255
        ) as dst:
            for band in range(1, 4):
                dst.write(np.array([[10 * band, 20 * band], [30 * band, 255]], dtype=np.uint8), band)
        with rasterio.open(
            dem, "w", driver="GTiff", height=4, width=4, count=1, dtype="int16",
            crs="EPSG:4326", transform=from_origin(0, 2, 0.5, 0.5), nodata=-9999
        ) as dst:
            dst.write(np.zeros((4, 4), dtype=np.int16), 1)
        with rasterio.open(source) as src, rasterio.open(dem) as grid:
            expected = np.full((3, 4, 4), 255, dtype=np.uint8)
            for band in range(1, 4):
                reproject(
                    rasterio.band(src, band), expected[band - 1], dst_transform=grid.transform,
                    dst_crs=grid.crs, dst_nodata=255, resampling=Resampling.bilinear
                )
        DEM_prep.resample_raster_to_dem(source, dem, output)
        with rasterio.open(output) as result:
            self.assertEqual(result.nodata, 255)
            self.assertEqual(result.transform, from_origin(0, 2, 0.5, 0.5))
            np.testing.assert_array_equal(result.read(), expected)


if __name__ == "__main__":
    unittest.main()
