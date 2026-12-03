#!/bin/bash
set -euo pipefail
stage="$(cd "$(dirname "$0")" && pwd)"
fixture="$1"
container="$(docker run --rm -d --platform linux/amd64 --network none \
  -e POSTGRES_DB=iris -e POSTGRES_PASSWORD=local-smoke-only postgis/postgis:16-3.4)"
trap 'docker stop "$container" >/dev/null' EXIT
for i in {1..45}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d iris >/dev/null; then break; fi
    sleep 1
done
docker exec -i "$container" psql -X -v ON_ERROR_STOP=1 -U postgres -d iris < "$stage/init.sql"
args=()
i=0
while IFS= read -r assignment; do
    args+=(-v "$assignment")
    i=$((i + 1))
done < <(python3 "$stage/fixture_args.py" "$fixture")
test "$i" = 5
docker exec -i "$container" psql -X -v ON_ERROR_STOP=1 -U postgres -d iris "${args[@]}" < "$stage/verify.sql"
