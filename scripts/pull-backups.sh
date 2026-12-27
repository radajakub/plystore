#!/usr/bin/env bash
# Copy the server's nightly dumps (scripts/backup.sh) to this machine, check that every schema's newest copy is recent, and prune the copies: the server
# keeps only its newest dump, so the older ones live here (rci). The server starts it after each nightly dump, as a Slurm job (submit-pull-backups.sh):
#   scripts/pull-backups.sh [--dry-run] <source> <folder> <daily> <weekly>
# <source> is rsync's source of the server's dump folder, e.g. plystore-backups: (an ssh alias whose key the server restricts to reading that folder,
# DEPLOY.md). Only finished dumps are copied (no .tmp, no logs), into a hidden folder first when a transfer breaks off, and nothing here is deleted
# because the server deleted it: scripts/prune.sh keeps the newest of each of the last <daily> days and <weekly> weeks. A failure is pushed to ntfy when
# NTFY_URL and NTFY_TOPIC are set. MAX_AGE_HOURS (default 36): the age of a schema's newest copy (its time on the server) that counts as a missed dump.
set -euo pipefail

HERE=$(cd "$(dirname "$0")/.." && pwd)
MAX_AGE_HOURS=${MAX_AGE_HOURS:-36}
reason=""

notify() {
  [ -n "${NTFY_URL:-}" ] && [ -n "${NTFY_TOPIC:-}" ] || return 0
  curl -fsS -m 20 -H "Title: plystore backups" -d "$1" "$NTFY_URL/$NTFY_TOPIC" >/dev/null || true
}
fail() {
  reason=$1
  printf 'error: %s\n' "$1" >&2
  exit 1
}
# any exit but success is pushed, also one set -e caused
on_exit() {
  local code=$?
  [ "$code" = 0 ] || notify "pull-backups on $(hostname -s) failed: ${reason:-exit $code}"
}
trap on_exit EXIT

dry=0
if [ "${1:-}" = --dry-run ]; then
  dry=1
  shift
fi
if [ $# -ne 4 ]; then
  echo "usage: $0 [--dry-run] <source> <folder> <daily> <weekly>" >&2
  exit 2
fi
source=$1
folder=$2
daily=$3
weekly=$4

mkdir -p "$folder"
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) pulling $source into $folder"
flags=(-a --partial-dir=.rsync-partial --include='*-????????T??????Z.dump' --exclude='*')
[ "$dry" = 1 ] && flags+=(--dry-run --itemize-changes)
rsync "${flags[@]}" "$source" "$folder/" || fail "rsync from $source failed"

if [ "$dry" = 1 ]; then
  echo "dry run: nothing copied, so the copies' age is not checked"
  "$HERE/scripts/prune.sh" --dry-run "$folder" "$daily" "$weekly"
  exit 0
fi

# rsync keeps the server's modification time: a schema whose newest copy is older than MAX_AGE_HOURS missed a dump (a schema dropped on purpose: delete
# its copies here)
shopt -s nullglob
dumps=("$folder"/*-????????T??????Z.dump)
[ ${#dumps[@]} -gt 0 ] || fail "no dumps in $folder after the copy"
stale=()
for schema in $(for path in "${dumps[@]}"; do name=${path##*/}; echo "${name%-*}"; done | sort -u); do
  [ -n "$(find "$folder" -maxdepth 1 -name "$schema-????????T??????Z.dump" -mmin -$((MAX_AGE_HOURS * 60)))" ] || stale+=("$schema")
done
[ ${#stale[@]} -eq 0 ] || fail "no dump newer than $MAX_AGE_HOURS h for ${stale[*]} (the server's nightly dump failed?)"

"$HERE/scripts/prune.sh" "$folder" "$daily" "$weekly" || fail "prune.sh failed"
echo "done: $(du -sh "$folder" | cut -f1) in $folder"
