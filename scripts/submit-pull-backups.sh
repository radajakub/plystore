#!/usr/bin/env bash
# The forced command of the server's trigger key on the cluster (rci): it submits one short Slurm job that runs scripts/pull-backups.sh on a compute node,
# whatever the server sent. In ~/.ssh/authorized_keys on the cluster:
#   restrict,command="<this clone>/scripts/submit-pull-backups.sh <folder> <daily> <weekly>" ssh-ed25519 AAAA... plystore-rci-trigger
# The job reads the dumps through the read-only alias plystore-backups: (DEPLOY.md) and appends its output to <folder>/pull.log; NTFY_URL and NTFY_TOPIC
# come from ~/.config/plystore-backups.env (sbatch passes the environment on). PULL_PARTITION (default cpufast) and PULL_TIME (default 0:15:00): the job's.
set -euo pipefail

HERE=$(cd "$(dirname "$0")/.." && pwd)
if [ $# -ne 3 ]; then
  echo "usage: $0 <folder> <daily> <weekly>" >&2
  exit 2
fi
folder=$1
env=$HOME/.config/plystore-backups.env
[ -f "$env" ] && . "$env"
mkdir -p "$folder"
# --wrap runs the script where it is: sbatch would run a copy from Slurm's spool folder, where prune.sh beside it is missing
exec sbatch -p "${PULL_PARTITION:-cpufast}" -t "${PULL_TIME:-0:15:00}" -c 1 --mem=1G -J plystore-backups -o "$folder/pull.log" --open-mode=append \
  --wrap "$(printf '%q ' "$HERE/scripts/pull-backups.sh" plystore-backups: "$folder" "$2" "$3")"
