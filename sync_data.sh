#!/bin/sh
# Explicit, one-way legacy state/media copy. This does not sync Firestore.
set -eu
cd "$(dirname "$0")"
bucket="gs://arby-state-gen-lang-client-0397594216"
local_dir="./state"
case "$#" in
  1|2) ;;
  *) echo 'Usage · ./sync_data.sh push|pull [--dry-run]' >&2; exit 1 ;;
esac
mode=$1
shift
if [ "$#" -gt 0 ] && [ "$1" != "--dry-run" ]; then
  echo 'The only optional flag is --dry-run.' >&2
  exit 1
fi
case "$mode" in
  push) source_path=$local_dir; destination=$bucket ;;
  pull) source_path=$bucket; destination=$local_dir ;;
  *) echo 'Choose push or pull.' >&2; exit 1 ;;
esac
exclude=$(python3 app/scripts/transfer_policy.py)
test -n "$exclude"
printf '%s\n' 'Legacy files only. Objects at the destination can be overwritten. Prefer --dry-run first.'
gcloud storage rsync "$source_path" "$destination" --recursive --exclude="$exclude" "$@"
