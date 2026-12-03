"""Smoke-check a running local explorer, including an idempotent real-sample replay."""
import json
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler

base = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:48726'
opener = build_opener(ProxyHandler({}))


def fetch(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {'Content-Type': 'application/json'} if data is not None else {}
    with opener.open(Request(base + path, data=data, headers=headers), timeout=20) as response:
        return response.status, response.read()


def read(path):
    return json.loads(fetch(path)[1])


def sample():
    code, _ = fetch('/api/run', {'mode': 'sample'})
    assert code == 202
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        job = read('/api/status')['job']
        if job['state'] == 'complete':
            return job['result']
        if job['state'] == 'failed':
            raise RuntimeError(job['error'])
        time.sleep(0.5)
    raise RuntimeError('Sample did not finish in time')


for route in ('/', '/workflow', '/map'):
    code, content = fetch(route)
    assert code == 200 and b'/app.js' in content
assert read('/api/status')['database'] == 'ready'

first, replay = sample(), sample()
assert first['processed'] == replay['processed'] == replay['unchanged'] == 25
assert replay['written'] == replay['invalid'] == replay['wrong_srid'] == 0
assert first['staging_rows'] == replay['staging_rows']
grid = read('/api/grid')
assert grid['features'] and all(row['geometry']['type'] == 'Point' for row in grid['features'])
result = read('/api/search?number=30190200')
assert result['features']
zone = next(row for row in result['features']
            if row['properties']['feature_id'] == 'DEHE06120002Ky3z')
record = read('/api/feature?id=DEHE06120002Ky3z')
assert record['zone_number'] == '30190200' and record['value'] == 4.7
assert record['area_m2'] > 0 and record['reference_date'] == '2024-01-01'
geometry = zone['geometry']
rings = geometry['coordinates']
if geometry['type'] == 'MultiPolygon':
    rings = rings[0]
x, y = rings[0][0]
bounds = ','.join(str(v) for v in (x - 0.02, y - 0.02, x + 0.02, y + 0.02))
assert read('/api/zones?bounds=' + bounds)['features']

print(f'Explorer pages available, sample replay unchanged: {replay["unchanged"]}')
print(f'Stored rows: {replay["staging_rows"]}; regional map cells: {len(grid["features"])}')
print(f'Real zone {record["zone_number"]}: {record["value"]} EUR/m²; viewport returned polygons')
