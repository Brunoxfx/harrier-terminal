#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
VENV="$BACKEND/venv"

REMOTE_MODE=false
for arg in "$@"; do
  if [[ "$arg" == "--remote" || "$arg" == --remote=* ]]; then
    REMOTE_MODE=true
    break
  fi
done

if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
if [[ "$REMOTE_MODE" == true ]]; then
  if ! "$VENV/bin/python" -c 'import textual, httpx' >/dev/null 2>&1; then
    "$VENV/bin/python" -m pip install -r "$BACKEND/requirements-termux.txt"
  fi
elif ! "$VENV/bin/python" -c 'import textual, telethon, fastapi' >/dev/null 2>&1; then
  "$VENV/bin/python" -m pip install -r "$BACKEND/requirements.txt"
fi

cd "$BACKEND"
exec "$VENV/bin/python" -m terminal_main "$@"
