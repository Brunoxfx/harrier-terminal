#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [[ "${PREFIX:-}" != *com.termux* ]]; then
  echo "This installer must be run inside Termux."
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pkg update
pkg install -y python git clang libjpeg-turbo libpng freetype openssl
python -m venv "$ROOT/backend/venv"
"$ROOT/backend/venv/bin/python" -m pip install --upgrade pip
"$ROOT/backend/venv/bin/python" -m pip install -r "$ROOT/backend/requirements-termux.txt"
"$ROOT/backend/venv/bin/python" -m pip install cryptg || echo "cryptg acceleration unavailable; Telethon will use its Python fallback."

echo "Harrier is ready. Run: ./harrier.sh"
echo "For shared exports, run termux-setup-storage once."
echo "Disable battery optimization for Termux before long local jobs."
