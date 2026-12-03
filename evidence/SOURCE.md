# TASK-CRE-06 — Data source investigation

Checked on 2 December 2026 (Europe/Berlin). The assignment PDF specifies `https://gds.hessen.de/wfs/boris` and `he_boris_bodenrichtwerte`.

| WFS 2.0 request | Result |
| --- | --- |
| [Specified endpoint — GetCapabilities](https://gds.hessen.de/wfs/boris?service=WFS&version=2.0.0&request=GetCapabilities) | HTTP 404. Layer membership, supported formats and source CRS could not be verified. |
| [Specified endpoint — DescribeFeatureType](https://gds.hessen.de/wfs/boris?service=WFS&version=2.0.0&request=DescribeFeatureType&typeNames=he_boris_bodenrichtwerte) | HTTP 404. Field names, field types, stable identifier and source-specific licensing remain unverified. |
| [Published 2024 service — GetCapabilities](https://www.gds.hessen.de/wfs2/boris/cgi-bin/brw/2024/wfs?service=WFS&version=2.0.0&request=GetCapabilities) | HTTP 200. It advertises `boris:BR_BodenrichtwertZonal` and `boris:BR_BodenrichtwertLagetypisch`, both with default CRS EPSG:25832. The assigned layer name does not appear in the response. |
| [2024 Zonal — DescribeFeatureType](https://www.gds.hessen.de/wfs2/boris/cgi-bin/brw/2024/wfs?service=WFS&version=2.0.0&request=DescribeFeatureType&typeNames=boris%3ABR_BodenrichtwertZonal) | HTTP 200. The XSD declares `bodenrichtwertNummer` (eight-digit string), `bodenrichtwert` (double) and `stichtag` (date). The zone number's uniqueness was not verified. |
| [2024 Zonal — GetFeature, count=1](https://www.gds.hessen.de/wfs2/boris/cgi-bin/brw/2024/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=boris%3ABR_BodenrichtwertZonal&count=1) | HTTP 200. Returned one GML polygon with `srsName=urn:ogc:def:crs:EPSG::25832` and the three fields above. The total count was unknown. |
| [2024 Lagetypisch — GetFeature, count=1](https://www.gds.hessen.de/wfs2/boris/cgi-bin/brw/2024/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=boris%3ABR_BodenrichtwertLagetypisch&count=1) | HTTP 200. Returned zero features in this request, with the total count unknown. Geometry type and dataset size were not verified. |

The [official Geoportal catalog for WFS HE BORIS 2024](https://www.geoportal.hessen.de/spatial-objects/864) identifies the reference date as 1 January 2024 and lists [Datenlizenz Deutschland – Zero – Version 2.0](https://www.govdata.de/dl-de/zero-2-0). [HVBG](https://hvbg.hessen.de/node/2167) states that the 2026 values are unavailable via WFS.

The published 2024 Zonal layer was explicitly selected for this project after the assigned URL returned HTTP 404. The project fixture is an original WFS response from that layer. The assigned layer remains inaccessible and its own schema, CRS and licensing remain unverified.
