# TASK-CRE-06 — Staging schema

The source is the [published BORIS Hessen 2024 WFS](https://www.geoportal.hessen.de/spatial-objects/864), layer `boris:BR_BodenrichtwertZonal`. The assignment URL returned HTTP 404. The fixture in `tests/fixtures` contains 25 original features from the 2024 service.

| WFS input | Staging column | Rule |
| --- | --- | --- |
| Endpoint and qualified layer name | `source_url`, `layer` | Preserve provenance and scope identifiers. |
| Feature's `gml:id` | `feature_id` | Preserve as text. Combined with endpoint and layer, it is the proposed upsert key. |
| `bodenrichtwertNummer` | `zone_number` | Preserve eight digits, including leading zeroes. |
| `stichtag` | `reference_date` | Store the source valuation date. |
| `bodenrichtwert` | `land_value_eur_m2` | Store a finite, nonnegative decimal. |
| `position` | `geom` | Store a valid, nonempty 2D MultiPolygon in EPSG:25832. A GiST index supports spatial queries. |
| Remaining feature attributes | `source_properties` | Reserve JSONB for the extractor's attribute mapping. |
| Loader metadata | `geometry_repaired`, `loaded_at` | Track geometry repairs and when a row was written. |

The WFS profile found 50 distinct GML identifiers in two pages. Confirm uniqueness across all 34,125 reported features during extraction. The zone number has a lookup index with the reference date. It has no uniqueness constraint.

The database administrator bootstraps the PostGIS extension and table. The ingestion role can read, insert and update rows in the staging table. It has no table creation or deletion privileges. The schema smoke check uses an original feature, tests that PostGIS rejects a different SRID, checks write permissions and rolls back its transaction. The smoke check covers the schema independently of the Python extraction and repair pipeline.

From the project directory, with Docker running and Python 3 installed, run:

```sh
bash sql/check.sh tests/fixtures/boris-hessen-2024-zonal.gml
```
