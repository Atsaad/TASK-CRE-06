"""Loopback-only project explorer. Run with the optional Compose profile."""
from dataclasses import asdict
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import mimetypes
import os
from pathlib import Path
import re
from threading import Lock, Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit

import psycopg
from psycopg.rows import dict_row

from .extract import ENDPOINT, LAYER, fixture, live
from .load import ingest

ROOT = Path(__file__).parent / 'web'
FIXTURE = Path('/app/tests/fixtures/boris-hessen-2024-zonal.gml')
SCOPE = (ENDPOINT, LAYER)
TABLE = 'iris_staging.land_value_zones'
SCOPE_SQL = 'source_url = %s AND layer = %s'
GUARD = Lock()
JOB = {'state': 'idle'}
GRID = None
MAX_DETAIL = 850
ATTRIBUTES = '''feature_id, zone_number, reference_date::text AS reference_date,
    land_value_eur_m2::float8 AS value, geometry_repaired, round(ST_Area(geom)::numeric, 2)::float8 AS area_m2'''


def db():
    connection = psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=3, row_factory=dict_row,
                                 options='-c statement_timeout=15000', autocommit=False)
    connection.read_only = True
    return connection


def status():
    with GUARD:
        job = dict(JOB)
    try:
        with db() as connection:
            row = connection.execute(
                f'SELECT count(*) AS stored, count(*) FILTER(WHERE geometry_repaired) AS repaired, '
                f'max(reference_date)::text AS reference_date FROM {TABLE} WHERE {SCOPE_SQL}', SCOPE
            ).fetchone()
        return dict(database='ready', **row, job=job)
    except psycopg.Error:
        return dict(database='unavailable', stored=None, repaired=None, job=job)


def _observe(stage, **progress):
    with GUARD:
        JOB.update(stage=stage, **progress)


def _worker(mode):
    global GRID
    try:
        _observe('connect')
        if mode == 'sample':
            _observe('source', total=25)
            records = list(fixture(FIXTURE))
            _observe('extract', read=len(records))
        else:
            records = live(page_size=500, observer=_observe)
        report = ingest(records, os.environ['DATABASE_URL'], observer=_observe)
        with GUARD:
            if report.written:
                GRID = None
            JOB.update(state='complete', stage='done', result=asdict(report))
    except Exception as error:
        # Full context stays in the local container log, never in the browser response.
        print(f'Explorer ingestion failed: {error}', flush=True)
        with GUARD:
            JOB.update(state='failed', error='The run failed and uncommitted changes were rolled back. '
                       'See the explorer container logs for details.')


def start(mode):
    with GUARD:
        if JOB['state'] == 'running':
            return False
        JOB.clear()
        JOB.update(state='running', stage='connect', mode=mode, read=0, processed=0, written=0,
                   started_at=datetime.now(timezone.utc).isoformat())
    Thread(target=_worker, args=(mode,), daemon=True).start()
    return True


def grid():
    global GRID
    with GUARD:
        if GRID is not None and monotonic() - GRID[0] < 300:
            return GRID[1]
    with db() as connection:
        rows = connection.execute(
            f'''WITH bounds AS MATERIALIZED (
                SELECT Box2D(geom)::box3d AS box, land_value_eur_m2 AS val
                FROM {TABLE} WHERE {SCOPE_SQL}
            ), cells AS (
                SELECT round((ST_XMin(box)+ST_XMax(box))/8400)*4200 AS x,
                       round((ST_YMin(box)+ST_YMax(box))/8400)*4200 AS y, val
                FROM bounds
            )
            SELECT ST_AsGeoJSON(ST_Transform(ST_SetSRID(ST_MakePoint(x,y),25832),4326),5) AS shape,
                   count(*) AS zones, round(avg(val),1)::float8 AS value
            FROM cells GROUP BY x,y''', SCOPE
        ).fetchall()
    result = collection(rows)
    with GUARD:
        if JOB['state'] != 'running':
            GRID = (monotonic(), result)
    return result


def collection(rows, truncated=False):
    return {'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'geometry': json.loads(row.pop('shape')), 'properties': row}
        for row in rows
    ], 'truncated': truncated}


def zones(bounds):
    try:
        west, south, east, north = map(float, bounds.split(','))
    except ValueError as error:
        raise ValueError('Expected west,south,east,north') from error
    if not all(map(math.isfinite, (west,south,east,north))) or not (
        -180 <= west < east <= 180 and -85 <= south < north <= 85
    ) or east-west > 4 or north-south > 4:
        raise ValueError('Invalid viewport. Zoom in to see individual zones.')
    with db() as connection:
        rows = connection.execute(
            f'''WITH view AS (SELECT ST_Transform(ST_MakeEnvelope(%s,%s,%s,%s,4326),25832) AS bounds)
            SELECT feature_id, zone_number, land_value_eur_m2::float8 AS value,
                   ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom, 2),4326),6) AS shape
            FROM {TABLE}, view WHERE {SCOPE_SQL} AND geom && view.bounds
                AND ST_Intersects(geom, view.bounds)
            LIMIT %s''', (west,south,east,north,*SCOPE,MAX_DETAIL+1)
        ).fetchall()
    return collection(rows[:MAX_DETAIL], len(rows) > MAX_DETAIL)


def lookup(number):
    if not re.fullmatch(r'[0-9]{8}', number):
        raise ValueError('Enter an eight-digit zone number')
    with db() as connection:
        rows = connection.execute(
            f'''SELECT {ATTRIBUTES},
                ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom, 1),4326),6) AS shape
                FROM {TABLE} WHERE {SCOPE_SQL} AND zone_number = %s
                ORDER BY feature_id LIMIT 20''', (*SCOPE,number)
        ).fetchall()
    return collection(rows)


def feature(fid):
    if not re.fullmatch(r'[A-Za-z0-9._:-]{1,100}', fid):
        raise ValueError('Invalid identifier')
    with db() as connection:
        row = connection.execute(
            f'SELECT {ATTRIBUTES} FROM {TABLE} WHERE {SCOPE_SQL} AND feature_id = %s',
            (*SCOPE,fid)
        ).fetchone()
    return row


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, content_type):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, data):
        self.send(code, json.dumps(data).encode(), 'application/json; charset=utf-8')

    def local_host(self):
        try:
            host = urlsplit('//' + self.headers.get('Host', '')).hostname
        except ValueError:
            host = None
        return host in {'localhost', '127.0.0.1', '::1'}

    def do_GET(self):
        if not self.local_host():
            return self.json(403, {'error': 'This explorer is available on localhost only'})
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        try:
            if url.path == '/api/status':
                return self.json(200, status())
            if url.path == '/api/grid':
                return self.json(200, grid())
            if url.path == '/api/zones':
                return self.json(200, zones(query.get('bounds', [''])[0]))
            if url.path == '/api/search':
                return self.json(200, lookup(query.get('number', [''])[0]))
            if url.path == '/api/feature':
                row = feature(query.get('id', [''])[0])
                return self.json(200 if row else 404, row or {'error':'Zone not found'})
            relative = 'index.html' if url.path in {'/', '/workflow', '/map'} else url.path.strip('/')
            asset = (ROOT / relative).resolve()
            if asset.is_relative_to(ROOT.resolve()) and asset.is_file():
                return self.send(200, asset.read_bytes(),
                                 mimetypes.guess_type(asset)[0] or 'application/octet-stream')
            return self.json(404, {'error':'Not found'})
        except ValueError as error:
            return self.json(400, {'error':str(error)})
        except psycopg.Error as error:
            print(f'Explorer query failed: {error}', flush=True)
            return self.json(503, {'error':'PostGIS query unavailable. Please try again.'})

    def do_POST(self):
        if not self.local_host():
            return self.json(403, {'error': 'This explorer is available on localhost only'})
        if self.path != '/api/run':
            return self.json(404, {'error':'Not found'})
        origin = self.headers.get('Origin')
        if origin and urlsplit(origin).netloc != self.headers.get('Host'):
            return self.json(403, {'error':'Cross-origin requests are disabled'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length < 256 or self.headers.get_content_type() != 'application/json':
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict) or body.get('mode') not in ('sample','live'):
                raise ValueError
        except (ValueError, UnicodeError):
            return self.json(400, {'error':'Select real sample or full WFS'})
        if not start(body['mode']):
            return self.json(409, {'error':'An ingestion run is already active'})
        return self.json(HTTPStatus.ACCEPTED, {'state':'running'})


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
