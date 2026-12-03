"""Repair and prepare two-dimensional zone geometry for PostGIS."""
from dataclasses import dataclass
from functools import lru_cache

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from shapely import make_valid, normalize, union_all
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, shape
from shapely.ops import transform as transform_coordinates

from .extract import Zone

TARGET_SRID = 25832


@dataclass(frozen=True)
class PreparedZone:
    source: Zone
    wkb: bytes
    geometry_repaired: bool
    discarded_components: int


@lru_cache(maxsize=32)
def _projector(source_crs):
    source = CRS.from_user_input(source_crs)
    target = CRS.from_epsg(TARGET_SRID)
    if source.equals(target):
        return None
    # GML ordinates follow the declared CRS axis order. 25832 is east/north.
    return Transformer.from_crs(source, target, always_xy=False)


def _split_components(geometry, polygons):
    if geometry.is_empty:
        return 0
    if geometry.geom_type == 'Polygon':
        polygons.append(geometry)
        return 0
    if geometry.geom_type in {'MultiPolygon', 'GeometryCollection', 'MultiLineString', 'MultiPoint'}:
        return sum(_split_components(part, polygons) for part in geometry.geoms)
    return 1


def _as_multipolygon(geometry):
    polygons = []
    discarded = _split_components(geometry, polygons)
    if not polygons:
        raise ValueError('Repair left no polygonal area')
    result = MultiPolygon(polygons)
    if not result.is_valid:
        dissolved = union_all(polygons)
        result = MultiPolygon([dissolved]) if dissolved.geom_type == 'Polygon' else dissolved
    if result.geom_type != 'MultiPolygon' or result.is_empty or not result.is_valid or result.area <= 0:
        raise ValueError('Could not construct a valid positive-area MultiPolygon')
    return result, discarded


def prepare(zone):
    try:
        geometry = shape(zone.geometry)
        if geometry.geom_type not in {'Polygon', 'MultiPolygon'} or geometry.is_empty or geometry.has_z:
            raise ValueError('Expected a nonempty 2D polygon or multipolygon')
        repaired = not geometry.is_valid
        geometry, discarded = _as_multipolygon(make_valid(geometry))

        projector = _projector(zone.source_crs)
        if projector is not None:
            geometry = transform_coordinates(
                lambda x, y: projector.transform(x, y, errcheck=True), geometry
            )
            repaired = repaired or not geometry.is_valid
            geometry, after_projection = _as_multipolygon(make_valid(geometry))
            discarded += after_projection

        return PreparedZone(zone, normalize(geometry).wkb, repaired, discarded)
    except (ValueError, GEOSException, ProjError) as error:
        raise ValueError(f'{zone.feature_id}: {error}') from error
