#!/bin/sh
# Local preview on macOS and Linux. No API keys or cloud sync required.
set -eu
cd "$(dirname "$0")"
umask 077
py="$PWD/.venv/bin/python"
if [ ! -x "$py" ]; then
    python3 -m venv .venv
fi
if ! "$py" -X utf8 verify_app.py; then
    "$py" -m pip install -r requirements.txt
    "$py" -X utf8 verify_app.py
fi
if [ "${1:-}" = "--prepare" ]; then exit 0; fi
printf '%s\n' 'RB Kitchen opens at http://localhost:5005'
exec "$py" -X utf8 -m app.scripts.preview 5005
