"""Supply one original WFS feature as psql variables for the schema check."""
import sys
import xml.etree.ElementTree as ET

GML = '{http://www.opengis.net/gml/3.2}'
feature = next(e for e in ET.parse(sys.argv[1]).iter() if e.tag.endswith('}BR_BodenrichtwertZonal'))
ns = feature.tag.partition('}')[0] + '}'
polygon = next(feature.iter(GML + 'Polygon'))
assert polygon.get('srsName') == 'urn:ogc:def:crs:EPSG::25832'
rings = []
for positions in polygon.iter(GML + 'posList'):
    xy = positions.text.split()
    assert len(xy) % 2 == 0 and positions.get('srsDimension', '2') == '2'
    rings.append('(' + ','.join(' '.join(xy[i:i+2]) for i in range(0, len(xy), 2)) + ')')
args = dict(feature_id=feature.get(GML + 'id'), zone_number=feature.findtext(ns+'bodenrichtwertNummer'),
            reference_date=feature.findtext(ns+'stichtag'), land_value=feature.findtext(ns+'bodenrichtwert'),
            wkt='POLYGON(' + ','.join(rings) + ')')
for key, value in args.items():
    print(key + '=' + value)
