#!/bin/bash
# Run from the project directory against a fresh verification database.
set -euo pipefail
compose=(docker compose)
if [[ -n "${IRIS_VERIFY_PROJECT:-}" ]]; then
    compose+=(-p "$IRIS_VERIFY_PROJECT")
fi
fixture=tests/fixtures/boris-hessen-2024-zonal.gml
query() {
    "${compose[@]}" exec -T db psql -X -v ON_ERROR_STOP=1 -At -U postgres -d iris -c "$1"
}
snapshot() {
    query "SELECT count(*) || '|' ||
        md5(string_agg(feature_id || ':' || loaded_at::text, '|' ORDER BY feature_id)) || '|' ||
        count(*) FILTER (WHERE ST_SRID(geom)=25832 AND ST_IsValid(geom))
        FROM iris_staging.land_value_zones;"
}
[[ "$(query 'SELECT count(*) FROM iris_staging.land_value_zones')" = 0 ]] || {
    echo 'Verification requires an empty staging table. Use a fresh Compose project.' >&2
    exit 1
}
first=$("${compose[@]}" run --rm -T ingest --fixture "$fixture")
before=$(snapshot)
second=$("${compose[@]}" run --rm -T ingest --fixture "$fixture")
after=$(snapshot)
[[ "$before" = "$after" ]]

# Alter local loader metadata, then confirm the real source row restores it.
query "UPDATE iris_staging.land_value_zones SET geometry_repaired = true
       WHERE feature_id = (SELECT min(feature_id) FROM iris_staging.land_value_zones);" >/dev/null
third=$("${compose[@]}" run --rm -T ingest --fixture "$fixture")

printf 'First load:  %s\nSecond load: %s\nUpdate test: %s\nBefore and after the second load: %s\n' \
    "$first" "$second" "$third" "$after"
python3 - "$first" "$second" "$third" "$after" <<'PY'
import json
import sys

first, second, third = [json.loads(item) for item in sys.argv[1:4]]
for result in (first, second, third):
    assert result['processed'] == result['staging_rows'] == 25
    assert result['invalid'] == result['wrong_srid'] == result['staging_repaired'] == 0
assert (first['written'], second['written'], third['written']) == (25, 0, 1)
assert (first['unchanged'], second['unchanged'], third['unchanged']) == (0, 25, 24)
rows, _, valid = sys.argv[4].split('|')
assert (rows, valid) == ('25', '25')
PY

if "${compose[@]}" run --rm -T ingest --fixture /missing/boris.gml; then
    echo 'Missing fixture unexpectedly succeeded' >&2
    exit 1
fi
echo 'Missing fixture correctly failed'
