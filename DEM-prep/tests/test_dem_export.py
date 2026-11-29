import tempfile
import unittest
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from DEM_prep import clip_dem_by_aoi, export_rendered_dem_uint16


class DemExportTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.directory = Path(self.temp_dir.name)

    def write_dem(self, values, nodata=None, valid_mask=None):
        path = self.directory / "source.tif"
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            height=values.shape[0],
            width=values.shape[1],
            count=1,
            dtype=values.dtype,
            crs="EPSG:4326",
            transform=from_origin(0, values.shape[0], 1, 1),
            nodata=nodata,
        ) as dst:
            dst.write(values, 1)
            if valid_mask is not None:
                dst.write_mask(valid_mask)
        return path

    def test_export_preserves_minimum_and_nodata(self):
        source = self.write_dem(
            np.array([[10, 20, -9999]], dtype=np.int16), nodata=-9999
        )
        output = self.directory / "rendered.tif"
        export_rendered_dem_uint16(source, output)

        with rasterio.open(output) as result:
            self.assertIsNone(result.nodata)
            np.testing.assert_array_equal(result.read(1), [[0, 65535, 0]])
            np.testing.assert_array_equal(result.read_masks(1), [[255, 255, 0]])
        self.assertFalse(Path(f"{output}.msk").exists())

    def test_export_respects_source_mask_without_nodata(self):
        source = self.write_dem(
            np.array([[10, 20, 1000]], dtype=np.int16),
            valid_mask=np.array([[255, 255, 0]], dtype=np.uint8),
        )
        output = self.directory / "rendered.tif"
        export_rendered_dem_uint16(source, output)

        with rasterio.open(output) as result:
            np.testing.assert_array_equal(result.read(1), [[0, 65535, 0]])
            np.testing.assert_array_equal(result.read_masks(1), [[255, 255, 0]])

    def test_export_excludes_nonfinite_values_from_stretch(self):
        source = self.write_dem(np.array([[10, 20, np.nan, np.inf]], dtype=np.float32))
        output = self.directory / "rendered.tif"
        export_rendered_dem_uint16(source, output, percentile_clip=(0, 100))

        with rasterio.open(output) as result:
            np.testing.assert_array_equal(result.read(1), [[0, 65535, 0, 0]])
            np.testing.assert_array_equal(result.read_masks(1), [[255, 255, 0, 0]])

    def test_clip_preserves_mask_when_source_has_no_nodata(self):
        source = self.write_dem(np.array([[0, 10], [20, 30]], dtype=np.int16))
        aoi = self.directory / "aoi.gpkg"
        gpd.GeoDataFrame(
            geometry=[box(0, 0, 1, 2), box(1, 1, 2, 2)], crs="EPSG:4326"
        ).to_file(aoi, layer="aoi", driver="GPKG")
        clipped = self.directory / "clipped.tif"
        output = self.directory / "rendered.tif"

        clip_dem_by_aoi(source, aoi, "aoi", clipped)
        export_rendered_dem_uint16(clipped, output)

        with rasterio.open(output) as result:
            np.testing.assert_array_equal(result.read(1), [[0, 32767], [65535, 0]])
            np.testing.assert_array_equal(result.read_masks(1), [[255, 255], [255, 0]])

    def test_clip_retains_source_nodata_value(self):
        source = self.write_dem(
            np.array([[0, 10], [20, 30]], dtype=np.int16), nodata=-9999
        )
        aoi = self.directory / "aoi.gpkg"
        gpd.GeoDataFrame(
            geometry=[box(0, 0, 1, 2), box(1, 1, 2, 2)], crs="EPSG:4326"
        ).to_file(aoi, layer="aoi", driver="GPKG")
        clipped = self.directory / "clipped.tif"

        clip_dem_by_aoi(source, aoi, "aoi", clipped)

        with rasterio.open(clipped) as result:
            self.assertEqual(result.nodata, -9999)
            np.testing.assert_array_equal(result.read(1), [[0, 10], [20, -9999]])
            np.testing.assert_array_equal(result.read_masks(1), [[255, 255], [255, 0]])

    def test_export_rejects_empty_or_constant_dem(self):
        for values, nodata, message in (
            (np.array([[-9999, -9999]], dtype=np.int16), -9999, "no valid"),
            (np.array([[10, 10]], dtype=np.int16), None, "zero elevation range"),
        ):
            with self.subTest(message=message):
                source = self.write_dem(values, nodata=nodata)
                with self.assertRaisesRegex(RuntimeError, message):
                    export_rendered_dem_uint16(source, self.directory / "rendered.tif")


if __name__ == "__main__":
    unittest.main()
