#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$SCRIPT_DIR/backend"
FRONTEND="$SCRIPT_DIR/frontend"
VENV="$BACKEND/venv"
LOG_BACKEND="/tmp/harrier-backend.log"
PYENV_ROOT="${PYENV_ROOT:-$HOME/.pyenv}"

if ! command -v node &>/dev/null || ! command -v npm &>/dev/null; then
  echo ""
  echo "  [ERROR] Node.js and npm are required but not found."
  echo "  Install Node.js 18+ from https://nodejs.org or via your package manager:"
  echo "    Arch:   sudo pacman -S nodejs npm"
  echo "    Debian: sudo apt install nodejs npm"
  echo "    Fedora: sudo dnf install nodejs npm"
  echo ""
  exit 1
fi

if [ ! -f "$BACKEND/.env" ]; then
  cp "$BACKEND/.env.example" "$BACKEND/.env"
fi

find_compatible_python() {
  if [[ -d "$PYENV_ROOT/bin" ]]; then
    export PATH="$PYENV_ROOT/bin:$PATH"
    eval "$(pyenv init - bash)" 2>/dev/null || true
  fi

  for candidate in python3.13 python3.12 python3.11 python3 python; do
    if command -v "$candidate" &>/dev/null; then
      VERSION=$("$candidate" -c 'import sys; print(sys.version_info[:2])' 2>/dev/null)
      if [[ "$VERSION" == "(3, 11)"* ]] || [[ "$VERSION" == "(3, 12)"* ]] || [[ "$VERSION" == "(3, 13)"* ]]; then
        echo "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

ensure_python() {
  if find_compatible_python &>/dev/null; then
    return 0
  fi

  echo "[harrier] No compatible Python (3.11–3.13) found. Installing via pyenv..."

  if ! command -v curl &>/dev/null; then
    echo "  [ERROR] curl is required to install pyenv. Install it and try again."
    exit 1
  fi

  if [ ! -d "$PYENV_ROOT" ]; then
    echo "[harrier] Installing pyenv..."
    curl -fsSL https://pyenv.run | bash
  fi

  export PATH="$PYENV_ROOT/bin:$PATH"
  eval "$(pyenv init - bash)" 2>/dev/null || true

  echo "[harrier] Installing Python 3.13 via pyenv (this may take a few minutes)..."
  pyenv install -s 3.13
  pyenv global 3.13
  hash -r
}

if [ ! -f "$VENV/bin/uvicorn" ]; then
  echo "[harrier] Setting up Python environment..."

  if [[ -d "$PYENV_ROOT/bin" ]]; then
    export PATH="$PYENV_ROOT/bin:$PATH"
    eval "$(pyenv init - bash)" 2>/dev/null || true
  fi

  PYTHON_BIN=$(find_compatible_python 2>/dev/null) || {
    ensure_python
    if [[ -d "$PYENV_ROOT/bin" ]]; then
      export PATH="$PYENV_ROOT/bin:$PATH"
      eval "$(pyenv init - bash)" 2>/dev/null || true
    fi
    PYTHON_BIN=$(find_compatible_python)
  }

  if [ -z "$PYTHON_BIN" ]; then
    echo "  [ERROR] Could not find or install a compatible Python. Install Python 3.13 manually."
    exit 1
  fi

  PYTHON_BIN=$(command -v "$PYTHON_BIN" 2>/dev/null || echo "$PYTHON_BIN")
  echo "[harrier] Using $PYTHON_BIN ($($PYTHON_BIN --version))"
  "$PYTHON_BIN" -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -r "$BACKEND/requirements.txt"
  echo "[harrier] Python dependencies installed."
fi

if ! "$VENV/bin/python" -c 'import httpx, bs4, telegram' >/dev/null 2>&1; then
  echo "[harrier] Installing automation dependencies..."
  "$VENV/bin/pip" install -q -r "$BACKEND/requirements.txt"
fi

if [ ! -d "$FRONTEND/node_modules" ]; then
  echo "[harrier] Installing frontend dependencies..."
  cd "$FRONTEND" && npm install
  echo "[harrier] Frontend dependencies installed."
fi

cleanup() {
  echo ""
  echo "[harrier] Shutting down..."
  kill "$BOT_PID" "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  wait "$BOT_PID" "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM

echo "[harrier] Starting backend..."
cd "$BACKEND"
"$VENV/bin/python" -m uvicorn main:app --host 0.0.0.0 --port 8000 2>&1 | tee "$LOG_BACKEND" | sed 's/^/[backend] /' &
BACKEND_PID=$!

echo "[harrier] Waiting for backend to be ready..."
for i in $(seq 1 20); do
  if curl -sf http://localhost:8000/settings > /dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo ""
    echo "  [ERROR] Backend crashed. Last output:"
    echo "  ----------------------------------------"
    tail -20 "$LOG_BACKEND" | sed 's/^/  /'
    echo "  ----------------------------------------"
    echo ""
    exit 1
  fi
  sleep 0.5
done

echo "[harrier] Starting frontend..."
cd "$FRONTEND"
npm run dev 2>&1 | sed 's/^/[frontend] /' &
FRONTEND_PID=$!

cd "$BACKEND"
if "$VENV/bin/python" -c 'from config import settings; raise SystemExit(0 if settings.telegram_bot_token else 1)' >/dev/null 2>&1; then
  echo "[harrier] Starting Telegram control bot..."
  "$VENV/bin/python" -m bot_main 2>&1 | sed 's/^/[telegram-bot] /' &
  BOT_PID=$!
else
  BOT_PID=""
  echo "[harrier] Telegram control bot disabled (TELEGRAM_BOT_TOKEN is empty)."
fi

sleep 1
echo ""
echo "  ┌─────────────────────────────────────┐"
echo "  │   Harrier is running                │"
echo "  │                                     │"
echo "  │   UI  →  http://localhost:3000      │"
echo "  │   API →  http://localhost:8000      │"
echo "  │                                     │"
echo "  │   Press Ctrl+C to stop              │"
echo "  └─────────────────────────────────────┘"
echo ""

wait
