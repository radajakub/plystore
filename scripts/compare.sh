#!/usr/bin/env bash
# Whether one schema holds the same data in two databases: per table, the row count and a checksum over its rows (the sums of two halves of each row's md5,
# so no order and no table-sized string: string_agg over a large table passes Postgres' 1 GB limit).
#   scripts/compare.sh <postgres container> <schema> <database> <other database> [counts]
# Used after a restore (make backup-check); prints the tables that differ and exits 1 when any does. With `counts` only the row counts are compared,
# for a schema that is written while it is checked (the autonomous agent's): its checksums would differ by the rows changed since the dump.
set -euo pipefail

if [ $# -ne 4 ] && { [ $# -ne 5 ] || [ "$5" != counts ]; }; then
  echo "usage: $0 <postgres container> <schema> <database> <other database> [counts]" >&2
  exit 2
fi
container=$1
schema=$2
user=${PGUSER:-plystore}

summary() {
  local tables
  tables=$(docker exec "$container" psql -U "$user" -d "$1" -tAc "SELECT tablename FROM pg_tables WHERE schemaname = '$schema' ORDER BY tablename") || exit 1
  [ -n "$tables" ] || { echo "no tables in the schema $schema of $1" >&2; exit 1; }
  for table in $tables; do
    docker exec "$container" psql -U "$user" -d "$1" -tAc "SELECT '$table ' || count(*) || ' ' || coalesce(sum(('x' || left(h, 16))::bit(64)::bigint::numeric) || ':' || sum(('x' || right(h, 16))::bit(64)::bigint::numeric), '-') FROM \"$schema\".\"$table\" t, md5(t::text) h" || exit 1  # a failed table must fail the comparison, not drop out of it
  done
}

first=$(summary "$3")
second=$(summary "$4")
if [ "${5:-}" = counts ]; then
  # the table and its row count, without the checksum
  first=$(echo "$first" | cut -d' ' -f1,2)
  second=$(echo "$second" | cut -d' ' -f1,2)
fi
if [ "$first" != "$second" ]; then
  diff <(echo "$first") <(echo "$second") >&2 || true
  echo "the databases differ" >&2
  exit 1
fi
echo "$schema: $(echo "$first" | wc -l | tr -d ' ') tables, the same ${5:+row counts }in $3 and $4${5:+ (written while checked: checksums not compared)}"
