"""Read the published BORIS Hessen 2024 zonal dataset as WFS 2.0 GML."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import math
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
import xml.etree.ElementTree as ET

ENDPOINT = 'https://www.gds.hessen.de/wfs2/boris/cgi-bin/brw/2024/wfs'
LAYER = 'boris:BR_BodenrichtwertZonal'
GML = '{http://www.opengis.net/gml/3.2}'
WFS = '{http://www.opengis.net/wfs/2.0}'
ADV = '{http://www.adv-online.de/namespaces/adv/gid/7.1}'
BRM = '{http://www.adv-online.de/namespaces/adv/brm/2.1}'
MAX_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class Zone:
    feature_id: str
    zone_number: str
    reference_date: date
    land_value_eur_m2: Decimal
    source_crs: str
    geometry: dict
    source_properties: dict


def _request(**parameters):
    query = urlencode(dict(service='WFS', version='2.0.0', request='GetFeature',
                           typeNames=LAYER, **parameters))
    for attempt in range(3):
        try:
            with urlopen(f'{ENDPOINT}?{query}', timeout=40) as response:
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError('WFS response exceeds 64 MiB. Reduce the page size.')
            return data
        except (URLError, TimeoutError) as error:
            retryable = not isinstance(error, HTTPError) or error.code in {429, 500, 502, 503, 504}
            if not retryable or attempt == 2:
                raise RuntimeError(f'BORIS GetFeature failed ({parameters}): {error}') from error
            time.sleep(2 ** attempt)


def _collection(data):
    # This service returns UTF-8 GML. Reject DTDs/entities before parsing.
    text = data.decode('utf-8-sig')
    if re.search(r'<!DOCTYPE|<!ENTITY', text, flags=re.IGNORECASE):
        raise ValueError('Unexpected DTD/entity declaration in WFS response')
    root = ET.fromstring(text)
    if root.tag != WFS + 'FeatureCollection':
        detail = ' '.join(' '.join(root.itertext()).split())[:250]
        raise ValueError(f'Expected WFS FeatureCollection, got {root.tag}: {detail}')
    return root


def _polygon(element):
    exterior = element.findall(GML + 'exterior')
    if len(exterior) != 1:
        raise ValueError('Polygon requires exactly one exterior ring')
    rings = []
    for boundary in exterior + element.findall(GML + 'interior'):
        ring = boundary.find(GML + 'LinearRing')
        if ring is None or len(ring) != 1 or ring[0].tag != GML + 'posList':
            raise ValueError('Expected one GML posList per LinearRing')
        positions = ring[0]
        if positions.get('srsDimension', '2') != '2':
            raise ValueError('Only 2D coordinate lists are supported')
        numbers = [float(token) for token in (positions.text or '').split()]
        if len(numbers) < 8 or len(numbers) % 2 or not all(map(math.isfinite, numbers)):
            raise ValueError('Malformed 2D ring coordinate list')
        pairs = list(zip(numbers[::2], numbers[1::2]))
        if pairs[0] != pairs[-1]:
            raise ValueError('Unclosed GML ring')
        rings.append(pairs)
    return rings


def _geometry(position):
    if position is None or len(position) != 1:
        raise ValueError('Expected one geometry in adv:position')
    parent = position[0]
    crs_names = {el.get('srsName') for el in parent.iter() if el.get('srsName')}
    if len(crs_names) != 1:
        raise ValueError('Expected exactly one declared geometry CRS')
    if any(el.get('srsDimension', '2') != '2' for el in parent.iter()):
        raise ValueError('Only 2D geometry is supported')
    crs = crs_names.pop()
    if parent.tag == GML + 'Polygon':
        return crs, dict(type='Polygon', coordinates=_polygon(parent))
    if parent.tag == GML + 'MultiSurface':
        polygons = []
        for child in parent:
            if child.tag == GML + 'surfaceMember' and len(child) == 1:
                polygons.append(child[0])
            elif child.tag == GML + 'surfaceMembers' and len(child):
                polygons.extend(child)
            else:
                raise ValueError('Unsupported MultiSurface member encoding')
        if polygons and all(p.tag == GML + 'Polygon' for p in polygons):
            return crs, dict(type='MultiPolygon', coordinates=[_polygon(p) for p in polygons])
    raise ValueError(f'Unsupported GML geometry encoding: {parent.tag}')


def _feature(member):
    if len(member) != 1 or member[0].tag != BRM + 'BR_BodenrichtwertZonal':
        raise ValueError('Unexpected feature type in BORIS zonal response')
    feature = member[0]
    feature_id = feature.get(GML + 'id', '').strip()
    if not feature_id:
        raise ValueError('Missing gml:id')
    try:
        number = feature.findtext(BRM + 'bodenrichtwertNummer', '').strip()
        if not re.fullmatch(r'[0-9]{8}', number):
            raise ValueError('Expected an eight-digit zone number')
        reference = date.fromisoformat(feature.findtext(BRM + 'stichtag', '').strip())
        value = Decimal(feature.findtext(BRM + 'bodenrichtwert', '').strip())
        if not value.is_finite() or value < 0:
            raise ValueError('Expected a finite nonnegative land value')
        crs, geometry = _geometry(feature.find(ADV + 'position'))
    except (ValueError, ArithmeticError) as error:
        raise ValueError(f'{feature_id}: {error}') from error
    mapped = {ADV + 'position', BRM + 'bodenrichtwertNummer', BRM + 'stichtag',
              BRM + 'bodenrichtwert'}
    # Preserve nested, repeated and linked attributes as XML fragments in JSON.
    properties = {'gml_attributes': [ET.tostring(el, encoding='unicode').strip()
                                      for el in feature if el.tag not in mapped]}
    return Zone(feature_id, number, reference, value, crs, geometry, properties)


def parse_page(data):
    root = _collection(data)
    if any(child.tag not in {WFS + 'member', WFS + 'boundedBy', GML + 'boundedBy'} for child in root):
        raise ValueError('Unexpected child in WFS FeatureCollection')
    records = [_feature(member) for member in root.findall(WFS + 'member')]
    if len(records) != int(root.get('numberReturned', '-1')):
        raise ValueError('WFS numberReturned disagrees with parsed feature count')
    return records


def fixture(path):
    yield from parse_page(Path(path).read_bytes())


def live(*, page_size=250, max_pages=None, observer=None):
    if not 1 <= page_size <= 1000 or (max_pages is not None and max_pages < 1):
        raise ValueError('Expected page_size in 1..1000 and a positive max_pages')
    expected = int(_collection(_request(resultType='hits')).get('numberMatched', '-1'))
    if expected < 1:
        raise ValueError('WFS returned no usable total for the assigned 2024 layer')
    if observer:
        observer("source", total=expected)
    seen = set()
    offset = pages = 0
    while offset < expected:
        records = parse_page(_request(count=page_size, startIndex=offset))
        if not records or len(records) > min(page_size, expected - offset):
            raise ValueError(f'Unexpected WFS page length at offset {offset}, expected total {expected}')
        for record in records:
            if record.feature_id in seen:
                raise ValueError(f'Repeated gml:id {record.feature_id} at offset {offset}')
            seen.add(record.feature_id)
        if observer:
            observer("extract", read=offset + len(records))
        yield from records
        offset += len(records)
        pages += 1
        if max_pages is not None and pages == max_pages:
            return
    final_total = int(_collection(_request(resultType='hits')).get('numberMatched', '-1'))
    if final_total != expected:
        raise ValueError(f'WFS total changed during extraction ({expected} to {final_total})')
