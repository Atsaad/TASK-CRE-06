from datetime import date
from decimal import Decimal
from pathlib import Path
import unittest
from unittest.mock import patch

from iris.extract import fixture, live, parse_page

FIXTURE = Path(__file__).parent / 'fixtures' / 'boris-hessen-2024-zonal.gml'
HITS = b'<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" numberMatched="50" numberReturned="0"/>'
EMPTY = b'<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" numberMatched="unknown" numberReturned="0"/>'


class ExtractTests(unittest.TestCase):
    def test_real_fixture_preserves_holes_and_attributes(self):
        rows = list(fixture(FIXTURE))
        self.assertEqual(len(rows), 25)
        self.assertEqual(len({row.feature_id for row in rows}), 25)
        first = rows[0]
        self.assertEqual(first.feature_id, 'DEHE06120002Ky3z')
        self.assertEqual(first.zone_number, '30190200')
        self.assertEqual(first.reference_date, date(2024, 1, 1))
        self.assertEqual(first.land_value_eur_m2, Decimal('4.7'))
        self.assertEqual(first.source_crs, 'urn:ogc:def:crs:EPSG::25832')
        self.assertEqual(first.geometry['type'], 'Polygon')
        self.assertEqual(len(first.geometry['coordinates']), 3)
        self.assertTrue(any('BR_Gemeinde' in f for f in first.source_properties['gml_attributes']))

    def test_duplicate_page_is_detected_before_its_rows_are_yielded(self):
        data = FIXTURE.read_bytes()
        with patch('iris.extract._request', side_effect=[HITS, data, data]) as request:
            zones = live(page_size=25)
            for _ in range(25):
                next(zones)
            with self.assertRaisesRegex(ValueError, 'Repeated gml:id.*offset 25'):
                next(zones)
        self.assertEqual(request.call_args.kwargs, {'count': 25, 'startIndex': 25})

    def test_early_empty_page_is_an_error(self):
        with patch('iris.extract._request', side_effect=[HITS, FIXTURE.read_bytes(), EMPTY]):
            with self.assertRaisesRegex(ValueError, 'Unexpected WFS page length at offset 25'):
                list(live(page_size=25))

    def test_ogc_exception_is_not_treated_as_an_empty_page(self):
        payload = b'<ExceptionReport><ExceptionText>Unknown layer</ExceptionText></ExceptionReport>'
        with self.assertRaisesRegex(ValueError, 'Unknown layer'):
            parse_page(payload)


if __name__ == '__main__':
    unittest.main()
