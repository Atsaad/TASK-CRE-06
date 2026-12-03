# TASK-CRE-06 — WFS extraction

The reader uses the published 2024 zonal layer described in the source investigation. It reads WFS 2.0 GML directly. The database and geometry repair are separate steps. The archived WFS response in the fixture is unmodified.

Run the fixture and error-path tests from the project directory:

```sh
python3 -m unittest discover -s tests -p test_extract.py -v
```

Read a batch directly from the service:

```sh
python3 - <<'PY'
from iris.extract import live
for zone in live(page_size=25, max_pages=1):
    print(zone.feature_id, zone.zone_number, zone.reference_date, zone.land_value_eur_m2)
PY
```

Removing `max_pages` reads the entire source. Run `python3 -m iris.audit_wfs` to reproduce the full validation without writing rows. The extractor reads the count first, requests pages using `count` and `startIndex`, and compares the total again at the end. It checks every GML feature identifier for duplicates and fails if a page ends the run prematurely. The 2024 reader uses the service's default order. WFS requests do not provide transactional snapshot isolation, so a caller should exhaust the iterator and commit only after the final check.

The reader accepts 2D GML polygons, including interior rings, and polygon members of GML MultiSurface. It preserves the declared CRS for the transformation step. Geometry repair and reprojection belong to that next step. Unexpected encodings fail with the record identifier. Unmapped nested and repeated attributes, including linked attributes, are retained as XML fragments in the JSON properties payload.
