import argparse
from dataclasses import asdict
import json
import os
import sys
import xml.etree.ElementTree as ET

import psycopg

from .extract import ENDPOINT, LAYER, fixture, live
from .load import ingest


def main():
    parser = argparse.ArgumentParser(description='Load BORIS Hessen 2024 zones into iris_staging.')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--live', action='store_true', help='Read all rows from the 2024 WFS')
    source.add_argument('--fixture', metavar='GML', help='Read a saved raw WFS response')
    parser.add_argument('--page-size', type=int, default=500, help='WFS page size for --live')
    args = parser.parse_args()
    dsn = os.environ.get('DATABASE_URL')
    if not dsn:
        parser.error('DATABASE_URL is required')
    records = live(page_size=args.page_size) if args.live else fixture(args.fixture)
    print(f'BORIS endpoint={ENDPOINT} layer={LAYER} mode={"live" if args.live else "fixture"}',
          file=sys.stderr)
    try:
        stats = ingest(records, dsn)
    except (OSError, ValueError, RuntimeError, ET.ParseError, psycopg.Error) as error:
        print(f'Ingestion failed: {error}', file=sys.stderr)
        return 1
    print(json.dumps(asdict(stats), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
