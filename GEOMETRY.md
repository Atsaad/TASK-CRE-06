# TASK-CRE-06 — Geometry preparation

Each BORIS zone is converted from GML coordinates to a Shapely geometry and passed through `make_valid()`, including shapes already considered valid. The loader will receive normalized two-dimensional MultiPolygon WKB. It must assign SRID 25832 when creating the PostGIS geometry from WKB.

WFS coordinates are interpreted in the axis order declared by their CRS. The published 2024 features already use EPSG:25832, so they retain their east/north coordinates. An input in a different declared CRS is transformed with PyProj and checked again. The original, unchanged GML fixture remains in the project.

If a repair leaves positive-area polygons alongside lines or points, the output retains the polygons and the audit counts the remaining lower-dimensional components. A feature with no polygonal area, an unknown CRS, or a failed repair causes the run to fail with its feature identifier. The audit reports processed and repaired counts, plus the number of zones and components affected by discarding collapsed pieces.

With Python 3.11 or newer, run from the project directory:

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 -m iris.audit_geometry --fixture tests/fixtures/boris-hessen-2024-zonal.gml
python3 -m iris.audit_geometry --live
```
