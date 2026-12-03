-- Local bootstrap connected to database iris as its administrator.
CREATE EXTENSION IF NOT EXISTS postgis;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE, TEMPORARY ON DATABASE iris FROM PUBLIC;

CREATE ROLE iris_ingest LOGIN PASSWORD 'local-ingest-only'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE SCHEMA iris_staging;

CREATE TABLE iris_staging.land_value_zones (
    source_url text NOT NULL,
    layer text NOT NULL,
    feature_id text NOT NULL,
    zone_number text NOT NULL CHECK (zone_number ~ '^[0-9]{8}$'),
    reference_date date NOT NULL,
    land_value_eur_m2 numeric NOT NULL
        CHECK (land_value_eur_m2 >= 0 AND land_value_eur_m2 < 'Infinity'::numeric),
    geom geometry(MultiPolygon, 25832) NOT NULL,
    source_properties jsonb NOT NULL CHECK (jsonb_typeof(source_properties) = 'object'),
    geometry_repaired boolean NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source_url, layer, feature_id),
    CHECK (btrim(source_url) <> '' AND btrim(layer) <> '' AND btrim(feature_id) <> ''),
    CHECK (NOT ST_IsEmpty(geom) AND ST_IsValid(geom) AND ST_Area(geom) > 0)
);

CREATE INDEX land_value_zones_geom_gix
    ON iris_staging.land_value_zones USING gist (geom);
CREATE INDEX land_value_zones_zone_date_idx
    ON iris_staging.land_value_zones (zone_number, reference_date);

GRANT CONNECT ON DATABASE iris TO iris_ingest;
GRANT USAGE ON SCHEMA public, iris_staging TO iris_ingest;
GRANT SELECT, INSERT, UPDATE ON iris_staging.land_value_zones TO iris_ingest;
ALTER ROLE iris_ingest IN DATABASE iris SET search_path = pg_catalog, public;
