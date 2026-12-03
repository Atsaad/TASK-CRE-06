"""Validate polygon repair for the fixture or the full live 2024 layer."""
import argparse
from collections import Counter
import json

import pyproj
import shapely

from .extract import fixture, live
from .transform import TARGET_SRID, prepare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--fixture')
    source.add_argument('--live', action='store_true')
    args = parser.parse_args()
    counts = Counter(processed=0, repaired=0, zones_with_discarded_components=0, discarded_components=0)
    print(f'Shapely {shapely.__version__}, GEOS {shapely.geos_version_string}, pyproj {pyproj.__version__}',
          flush=True)
    records = live(page_size=500) if args.live else fixture(args.fixture)
    for record in records:
        prepared = prepare(record)
        counts['processed'] += 1
        counts['repaired'] += prepared.geometry_repaired
        counts['zones_with_discarded_components'] += bool(prepared.discarded_components)
        counts['discarded_components'] += prepared.discarded_components
        if counts['processed'] % 2500 == 0:
            print(f"processed {counts['processed']} records", flush=True)
    print(json.dumps(dict(counts, target_srid=TARGET_SRID, output_geometry='MultiPolygon'), sort_keys=True))


if __name__ == '__main__':
    main()
