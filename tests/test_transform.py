from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import patch

from pyproj import Transformer
from shapely import from_wkb, make_valid
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_coordinates

from iris.extract import fixture
from iris.transform import TARGET_SRID, prepare

FIXTURE = Path(__file__).parent / 'fixtures' / 'boris-hessen-2024-zonal.gml'


class TransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(fixture(FIXTURE))

    def test_repairs_are_attempted_for_every_real_fixture_shape(self):
        with patch('iris.transform.make_valid', wraps=make_valid) as checked:
            prepared = [prepare(row) for row in self.rows]
        self.assertEqual(checked.call_count, 25)
        self.assertEqual(TARGET_SRID, 25832)
        for row, output in zip(self.rows, prepared):
            geometry = from_wkb(output.wkb)
            self.assertEqual(geometry.geom_type, 'MultiPolygon')
            self.assertTrue(geometry.is_valid)
            self.assertTrue(geometry.equals(shape(row.geometry)))
            self.assertFalse(output.geometry_repaired)
            self.assertEqual(output.discarded_components, 0)
        self.assertEqual(len(from_wkb(prepared[0].wkb).geoms[0].interiors), 2)

    def test_same_real_shape_reencoded_in_epsg_4326_is_projected_back(self):
        row = self.rows[0]
        original = shape(row.geometry)
        to_latitude_longitude = Transformer.from_crs(25832, 4326, always_xy=False)
        alternate_encoding = transform_coordinates(to_latitude_longitude.transform, original)
        output = prepare(replace(row, source_crs='EPSG:4326', geometry=mapping(alternate_encoding)))
        roundtripped = from_wkb(output.wkb)
        self.assertTrue(roundtripped.is_valid)
        self.assertLess(roundtripped.hausdorff_distance(original), 0.002)
        self.assertAlmostEqual(roundtripped.area / original.area, 1, places=7)

    def test_unknown_crs_reports_real_feature_identifier(self):
        row = self.rows[0]
        with self.assertRaisesRegex(ValueError, row.feature_id):
            prepare(replace(row, source_crs='EPSG:999999'))


if __name__ == '__main__':
    unittest.main()
