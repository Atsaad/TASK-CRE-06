\set ON_ERROR_STOP on
SELECT current_setting('server_version') AS postgres_version,
       PostGIS_Lib_Version() AS postgis_version;
SELECT count(*) AS stored,
       count(DISTINCT (source_url, layer, feature_id)) AS unique_keys,
       count(*) FILTER (WHERE ST_IsValid(geom)) AS valid,
       count(*) FILTER (WHERE ST_SRID(geom) = 25832) AS correct_srid,
       count(*) FILTER (WHERE geometry_repaired) AS repaired
FROM iris_staging.land_value_zones;
SELECT feature_id, zone_number, reference_date, land_value_eur_m2, geometry_repaired,
       GeometryType(geom) AS geometry_type, ST_SRID(geom) AS srid,
       round(ST_Area(geom)::numeric, 2) AS area_m2
FROM iris_staging.land_value_zones
ORDER BY geometry_repaired DESC, feature_id
LIMIT 5;
