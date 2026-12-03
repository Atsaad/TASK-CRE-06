"""Write a complete WFS run into the isolated PostGIS staging table."""
from dataclasses import dataclass
from itertools import islice

import psycopg
from psycopg.types.json import Jsonb

from .extract import ENDPOINT, LAYER
from .transform import TARGET_SRID, prepare

UPSERT = """
INSERT INTO iris_staging.land_value_zones AS existing
    (source_url, layer, feature_id, zone_number, reference_date, land_value_eur_m2,
     geom, source_properties, geometry_repaired)
VALUES (%s, %s, %s, %s, %s, %s, ST_GeomFromWKB(%s, %s), %s, %s)
ON CONFLICT (source_url, layer, feature_id) DO UPDATE SET
    zone_number = excluded.zone_number,
    reference_date = excluded.reference_date,
    land_value_eur_m2 = excluded.land_value_eur_m2,
    geom = excluded.geom,
    source_properties = excluded.source_properties,
    geometry_repaired = excluded.geometry_repaired,
    loaded_at = clock_timestamp()
WHERE (existing.zone_number, existing.reference_date, existing.land_value_eur_m2,
       ST_AsEWKB(existing.geom), existing.source_properties, existing.geometry_repaired)
      IS DISTINCT FROM
      (excluded.zone_number, excluded.reference_date, excluded.land_value_eur_m2,
       ST_AsEWKB(excluded.geom), excluded.source_properties, excluded.geometry_repaired)
"""

VALIDATE = """
SELECT count(*),
       count(*) FILTER (WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom)),
       count(*) FILTER (WHERE ST_SRID(geom) <> 25832),
       count(*) FILTER (WHERE geometry_repaired)
FROM iris_staging.land_value_zones
WHERE source_url = %s AND layer = %s
"""


@dataclass
class LoadResult:
    processed: int = 0
    written: int = 0
    unchanged: int = 0
    input_repaired: int = 0
    discarded_components: int = 0
    staging_rows: int = 0
    invalid: int = 0
    wrong_srid: int = 0
    staging_repaired: int = 0


def _parameters(records, result):
    seen = set()
    for zone in records:
        if zone.feature_id in seen:
            raise ValueError(f'Duplicate input feature: {zone.feature_id}')
        seen.add(zone.feature_id)
        prepared = prepare(zone)
        result.processed += 1
        result.input_repaired += prepared.geometry_repaired
        result.discarded_components += prepared.discarded_components
        yield (
            ENDPOINT, LAYER, zone.feature_id, zone.zone_number, zone.reference_date,
            zone.land_value_eur_m2, prepared.wkb, TARGET_SRID,
            Jsonb(zone.source_properties), prepared.geometry_repaired,
        )


def ingest(records, dsn, observer=None):
    result = LoadResult()
    pending = _parameters(records, result)
    with psycopg.connect(dsn, connect_timeout=10) as connection:
        connection.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
            (ENDPOINT, LAYER),
        )
        with connection.cursor() as cursor:
            while batch := list(islice(pending, 250)):
                if observer:
                    observer("prepare", processed=result.processed, repaired=result.input_repaired)
                cursor.executemany(UPSERT, batch)
                result.written += cursor.rowcount
                if observer:
                    observer("load", written=result.written)
        if observer:
            observer("validate")
        if not result.processed:
            raise ValueError('Input contains no features')
        result.unchanged = result.processed - result.written
        (
            result.staging_rows, result.invalid, result.wrong_srid, result.staging_repaired,
        ) = connection.execute(VALIDATE, (ENDPOINT, LAYER)).fetchone()
        if result.invalid or result.wrong_srid:
            raise ValueError('PostGIS validation failed')
    return result
