\set ON_ERROR_STOP on
SELECT current_setting('server_version') AS postgres_version, PostGIS_Lib_Version() AS postgis_version;
SET ROLE iris_ingest;
BEGIN;

-- psql variables come from the original GML fixture, with no synthetic feature.
INSERT INTO iris_staging.land_value_zones (
    source_url, layer, feature_id, zone_number, reference_date, land_value_eur_m2,
    geom, source_properties, geometry_repaired
) VALUES (
    'https://www.gds.hessen.de/wfs2/boris/cgi-bin/brw/2024/wfs',
    'boris:BR_BodenrichtwertZonal', :'feature_id', :'zone_number', :'reference_date',
    :'land_value', ST_Multi(ST_GeomFromText(:'wkt', 25832)), '{}'::jsonb, false
);

SELECT count(*) AS rows_loaded,
       count(*) FILTER (WHERE ST_SRID(geom) = 25832 AND ST_IsValid(geom)) AS valid_epsg_25832
FROM iris_staging.land_value_zones;

DO $check$
BEGIN
    IF (SELECT count(*) FROM iris_staging.land_value_zones) <> 1 THEN
        RAISE EXCEPTION 'expected one fixture row';
    END IF;
    BEGIN
        UPDATE iris_staging.land_value_zones SET geom = ST_SetSRID(geom, 4326);
        RAISE EXCEPTION 'wrong SRID unexpectedly accepted';
    EXCEPTION WHEN invalid_parameter_value THEN
        RAISE NOTICE 'wrong SRID rejected';
    END;
    BEGIN
        UPDATE public.spatial_ref_sys SET srid = srid WHERE false;
        RAISE EXCEPTION 'public write unexpectedly accepted';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE 'public write rejected';
    END;
    BEGIN
        DELETE FROM iris_staging.land_value_zones;
        RAISE EXCEPTION 'delete unexpectedly accepted';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE 'staging delete rejected';
    END;
END
$check$;

ROLLBACK;
SELECT count(*) AS rows_after_rollback FROM iris_staging.land_value_zones;
