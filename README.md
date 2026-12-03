# TASK-CRE-06 — BORIS Hessen standard land value zones

A Python 3.11 pipeline reads real WFS 2.0 GML, repairs zone geometries with Shapely, and loads EPSG:25832 MultiPolygons into PostgreSQL 16 / PostGIS 3.4. The ingestion account has write access only to `iris_staging.land_value_zones`.

The URL specified in the assignment returned HTTP 404. This project uses the published **BORIS Hessen 2024 zonal layer**, `boris:BR_BodenrichtwertZonal`, as an explicit deviation. See [source investigation](evidence/SOURCE.md) and [limitations](LIMITATIONS.md). The bundled fixture is an unchanged 25-feature response from that same service.

## Run locally

Requires Docker with Compose. Run these commands from the project directory:

```sh
docker compose build ingest
docker compose up -d --wait db
docker compose run --rm -T ingest --fixture tests/fixtures/boris-hessen-2024-zonal.gml
docker compose run --rm -T ingest --live
docker compose exec -T db psql -X -U postgres -d iris < sql/inspect.sql
docker compose down
```

The fixture run is optional. It populates the same staging table with 25 real records. The live run then adds the remaining zones and skips those records if unchanged. Compose stores the database in a local named volume and exposes no host database port. The supplied passwords are local development defaults.

The output JSON reports processed, written and unchanged rows, repair counts and stored-row validation. The primary key is `(source_url, layer, feature_id)`. Updates compare the mapped attributes, canonical geometry, source payload and repair flag. A matching row keeps its original `loaded_at`. Each load commits only after the source has been exhausted and the stored data passes validation. Failed runs roll back. Loads for this dataset use a transaction-scoped advisory lock.

## Test

The verification script also uses Bash and Python 3 on the host.

```sh
docker compose run --rm -T --entrypoint python ingest -m unittest discover -s tests -v
docker compose -p task-cre-06-smoke up -d --wait db
docker compose -p task-cre-06-smoke build ingest
IRIS_VERIFY_PROJECT=task-cre-06-smoke bash scripts/verify_ingestion.sh
docker compose -p task-cre-06-smoke down -v
```

The separate verification project starts with an empty database. Its smoke test checks first insert, unchanged replay with identical load timestamps, selective update, and a missing input failure. The following references describe the [field mapping and SQL permissions](SCHEMA.md), [WFS pagination](EXTRACTION.md) and [geometry processing](GEOMETRY.md).

## Optional local explorer

Start Docker, then run this from the project directory:

```sh
docker compose --profile explorer up --build -d explorer
```

Open [http://127.0.0.1:48726](http://127.0.0.1:48726). Override the host port with
`IRIS_EXPLORER_PORT` when needed. **Overview** records the verified reference run,
**Workflow** launches the same ingestion pipeline with the real sample or live WFS,
and **Map Explorer** reads currently loaded staging data. On a new volume, start
with **Real sample** or explicitly run the full load. Search by an eight-digit
zone number to see its value, date, area and repair status.

The map uses locally bundled Leaflet, with a grouped overview at wide zooms and
viewport queries for individual polygons. Map reads run in read-only transactions.
The explorer runs only on localhost and does not use or mount the Docker socket.
Job progress is in memory. PostgreSQL data stays in the Compose volume across
restarts. Use `docker compose --profile explorer logs explorer` for run errors.

To reproduce the explorer smoke check on the running local app, use
`python3 scripts/verify_explorer.py`. It loads and replays the bundled sample
and verifies the search, regional grid and viewport results.

## Explorer screenshots

Captured on Linux against the full 34,125-zone load.

**Overview** — live row count, repair count and output CRS read from PostGIS.

![Explorer overview](docs/screenshots/01-overview.png)

**Workflow** — the ingestion pipeline step by step. This run is a sample replay
on an already-loaded database, so it reports `0 written · 25 unchanged`.

![Ingestion workflow](docs/screenshots/02-workflow.png)

**Map Explorer** — all 34,125 zones grouped into 1,254 grid cells at wide zoom,
coloured by reference land value.

![Map explorer](docs/screenshots/03-map-explorer.png)

**Zone lookup** — searching zone `03620027` returns its polygon and attributes
straight from `iris_staging.land_value_zones`.

![Zone detail](docs/screenshots/04-zone-detail.png)
