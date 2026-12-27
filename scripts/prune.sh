#!/usr/bin/env bash
# Prune the dumps of scripts/backup.sh in a folder, per schema (<schema>-<UTC time>.dump): keep the newest dump of each of the last <daily> days that have
# one, and the newest dump of each of the last <weekly> weeks (Monday to Sunday, UTC) before the week of the newest dump; delete the others.
#   scripts/prune.sh [--dry-run] <backup folder> <daily> <weekly>
# Run it only after a dump succeeded (the crontab chains it with &&), so a night whose dump failed deletes nothing. The newest dump of a schema is always
# kept; files still being written (.tmp) and files of other names are never touched. Dates come from the file names (no date command: the same on
# GNU and BSD).
set -euo pipefail

dry=0
if [ "${1:-}" = --dry-run ]; then
  dry=1
  shift
fi
if [ $# -ne 3 ]; then
  echo "usage: $0 [--dry-run] <backup folder> <daily> <weekly>" >&2
  exit 2
fi
folder=$1
daily=$2
weekly=$3
[ "$daily" -ge 1 ] || {
  echo "keep at least one daily dump" >&2
  exit 2
}

days_from_civil() {
  # days since 1970-01-01 of a date (Howard Hinnant's algorithm), for whole-day arithmetic without a date command
  local y=$((10#$1)) m=$((10#$2)) d=$((10#$3)) era yoe mp doy doe
  [ "$m" -le 2 ] && y=$((y - 1))
  era=$(((y >= 0 ? y : y - 399) / 400))
  yoe=$((y - era * 400))
  mp=$(((m + 9) % 12))
  doy=$(((153 * mp + 2) / 5 + d - 1))
  doe=$((yoe * 365 + yoe / 4 - yoe / 100 + doy))
  echo $((era * 146097 + doe - 719468))
}

shopt -s nullglob
dumps=("$folder"/*-????????T??????Z.dump)
# nothing to prune (and bash 3.2 counts an empty array as unset under set -u)
[ ${#dumps[@]} -gt 0 ] || exit 0
schemas=$(for path in "${dumps[@]}"; do name=${path##*/}; echo "${name%-*}"; done | sort -u)

for schema in $schemas; do
  # this schema's dumps, newest first (the UTC stamp sorts as text)
  files=()
  while IFS= read -r path; do files+=("$path"); done < <(for path in "$folder/$schema"-????????T??????Z.dump; do echo "$path"; done | sort -r)
  [ ${#files[@]} -gt 0 ] || continue
  keep=("${files[0]}")
  newest=${files[0]##*-}
  newest_week=$((($(days_from_civil "${newest:0:4}" "${newest:4:2}" "${newest:6:2}") + 3) / 7))
  seen_days=() seen_weeks=()
  for path in "${files[@]}"; do
    stamp=${path##*-}
    day=${stamp:0:8}
    # 1970-01-01 was a Thursday: (days + 3) / 7 counts weeks from Monday to Sunday
    week=$((($(days_from_civil "${stamp:0:4}" "${stamp:4:2}" "${stamp:6:2}") + 3) / 7))
    if [[ " ${seen_days[*]:-} " != *" $day "* ]]; then
      seen_days+=("$day")
      [ ${#seen_days[@]} -le "$daily" ] && keep+=("$path")
    fi
    if [ "$week" -lt "$newest_week" ] && [[ " ${seen_weeks[*]:-} " != *" $week "* ]]; then
      seen_weeks+=("$week")
      [ ${#seen_weeks[@]} -le "$weekly" ] && keep+=("$path")
    fi
  done
  for path in "${files[@]}"; do
    if [[ " ${keep[*]} " == *" $path "* ]]; then
      echo "keep   $path"
    elif [ "$dry" = 1 ]; then
      echo "delete $path (dry run)"
    else
      rm -- "$path"
      echo "delete $path"
    fi
  done
done
