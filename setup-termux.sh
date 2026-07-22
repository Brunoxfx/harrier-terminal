#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [[ "${PREFIX:-}" != *com.termux* ]]; then
  echo "This installer must be run inside Termux."
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pkg update
pkg install -y python git
python -m venv "$ROOT/backend/venv"
"$ROOT/backend/venv/bin/python" -m pip install --upgrade pip
"$ROOT/backend/venv/bin/python" -m pip install -r "$ROOT/backend/requirements-termux.txt"

echo "Harrier remote client is ready."
echo "Run: ./harrier.sh --remote http://PC-IP:8000 --token YOUR_TOKEN"
echo "For shared exports, run termux-setup-storage once."
echo "Keep the PC Harrier process running while using the mobile client."
