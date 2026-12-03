# Limitations

- The assignment endpoint and named feature layer remain unverified. Its capabilities and schema requests returned HTTP 404. This implementation targets the documented 2024 service and its zonal GML schema. It does not automatically switch between services.
- The [Geoportal catalog](https://www.geoportal.hessen.de/spatial-objects/864) lists the 2024 data under [Datenlizenz Deutschland – Zero – Version 2.0](https://www.govdata.de/dl-de/zero-2-0). [HVBG](https://hvbg.hessen.de/node/2167) states that its 2026 values are not provided via WFS.
- The dataset represents land-value zones as of 1 January 2024. The reference values describe standardized land conditions within a zone. They cannot establish an individual parcel's current market value, allowable development, or achievable rent.
- The 2024 WFS uses its default page order. Duplicate identifiers and inconsistent counts abort the import, but separate WFS requests do not create a transactional snapshot on the server. An operator should rerun after service outages or inconsistent pages.
- The GML reader supports 2D polygons and polygon-only MultiSurfaces encoded with linear rings and position lists. Unexpected geometry encodings or a missing declared CRS abort the run. PostGIS requires positive-area valid MultiPolygons. Repair can drop collapsed lines or points and reports that count.
- An upsert does not infer dataset deletions. A snapshot with fewer rows leaves existing rows present. The advisory lock serializes loads for this endpoint and layer within this database.
