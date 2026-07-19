#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
VENV="$BACKEND/venv"

if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
if ! "$VENV/bin/python" -c 'import textual, telethon, fastapi' >/dev/null 2>&1; then
  "$VENV/bin/python" -m pip install -r "$BACKEND/requirements.txt"
fi

cd "$BACKEND"
exec "$VENV/bin/python" -m terminal_main "$@"
