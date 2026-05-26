#!/usr/bin/env bash
# Anime Platform - Start Script
# Usage: bash start.sh [--backend-only | --frontend-only]
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
RUN_DIR="$ROOT_DIR/.run"
LOG_DIR="$ROOT_DIR/logs"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_PID="$RUN_DIR/backend.pid"
FRONTEND_PID="$RUN_DIR/frontend.pid"
BACKEND_PORT=8000
FRONTEND_PORT=5173

mkdir -p "$RUN_DIR" "$LOG_DIR"

# ── helpers ──────────────────────────────────────────
log()  { echo "[$(date '+%H:%M:%S')] $*"; }
ok()   { echo "[$(date '+%H:%M:%S')] [OK]   $*"; }
warn() { echo "[$(date '+%H:%M:%S')] [WARN] $*"; }
fail() { echo "[$(date '+%H:%M:%S')] [FAIL] $*" >&2; }

is_running() {
  local pid_file="$1"
  [ -f "$pid_file" ] || return 1
  local pid; pid="$(cat "$pid_file")"
  kill -0 "$pid" 2>/dev/null && return 0
  warn "Stale PID file: $pid_file (PID=$pid no longer exists)"
  rm -f "$pid_file"
  return 1
}

free_port() {
  local port="$1"
  local pids; pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    warn "Port $port occupied by PID(s): $pids -- killing..."
    echo "$pids" | xargs kill 2>/dev/null || true
    sleep 1
    pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
    [ -n "$pids" ] && echo "$pids" | xargs kill -9 2>/dev/null || true
    ok "Port $port cleared"
  else
    log "Port $port is free"
  fi
}

ensure_venv() {
  local venv_dir="$BACKEND_DIR/.venv"
  local python_bin="$venv_dir/bin/python"
  local pip_bin="$venv_dir/bin/pip"
  local rebuild=0

  log "Checking Python venv at: $venv_dir"

  if [ ! -x "$python_bin" ] || [ ! -x "$pip_bin" ]; then
    warn "venv binaries missing -- will rebuild"
    rebuild=1
  elif ! "$python_bin" -c 'import sys; print(sys.version)' 2>/dev/null | grep -q "3\."; then
    warn "venv Python not functional -- will rebuild"
    rebuild=1
  elif ! head -n 1 "$pip_bin" 2>/dev/null | grep -qF "$BACKEND_DIR/.venv"; then
    warn "venv path mismatch (shebang does not match current dir) -- will rebuild"
    warn "  Expected: $BACKEND_DIR/.venv"
    warn "  Got: $(head -n 1 "$pip_bin" 2>/dev/null)"
    rebuild=1
  fi

  if [ "$rebuild" = "1" ]; then
    log "Rebuilding venv..."
    rm -rf "$venv_dir"
    python3 -m venv "$venv_dir"
    ok "venv created"
  else
    ok "venv OK (Python: $("$python_bin" --version 2>&1))"
  fi
}

# ── environment info ──────────────────────────────────
echo "============================================"
echo " Anime Platform - Startup"
echo "============================================"
log "ROOT_DIR   : $ROOT_DIR"
log "BACKEND    : $BACKEND_DIR"
log "FRONTEND   : $FRONTEND_DIR"
log "OS         : $(uname -sr)"
log "python3    : $(python3 --version 2>&1 || echo 'NOT FOUND')"
log "node       : $(node --version 2>/dev/null || echo 'NOT FOUND')"
log "npm        : $(npm --version 2>/dev/null || echo 'NOT FOUND')"
echo "--------------------------------------------"

MODE="${1:-both}"

# ── backend ──────────────────────────────────────────
if [ "$MODE" != "--frontend-only" ]; then
  echo ""
  log "=== BACKEND ==="
  if is_running "$BACKEND_PID"; then
    ok "Backend already running (PID=$(cat "$BACKEND_PID"))"
  else
    free_port $BACKEND_PORT
    ensure_venv

    log "Installing Python dependencies..."
    "$BACKEND_DIR/.venv/bin/pip" install -r "$BACKEND_DIR/requirements.txt" \
      --quiet --disable-pip-version-check 2>&1 | grep -v "^$" | sed 's/^/  pip: /' || true
    ok "Dependencies installed"

    log "Checking app.main importable..."
    (cd "$BACKEND_DIR" && "$BACKEND_DIR/.venv/bin/python" -c "import app.main; print('  app.main: OK')") || {
      fail "Cannot import app.main -- check backend code"
      fail "Run manually: cd $BACKEND_DIR && .venv/bin/python -c 'import app.main'"
      exit 1
    }

    log "Starting uvicorn on port $BACKEND_PORT..."
    (
      cd "$BACKEND_DIR"
      exec "$BACKEND_DIR/.venv/bin/python" -m uvicorn app.main:app \
        --host 0.0.0.0 --port $BACKEND_PORT --workers 2
    ) > "$LOG_DIR/backend.log" 2>&1 &
    echo $! > "$BACKEND_PID"

    sleep 2
    if is_running "$BACKEND_PID"; then
      ok "Backend started  PID=$(cat "$BACKEND_PID")"
      log "Smoke test: GET http://localhost:$BACKEND_PORT/api/animes"
      HTTP_CODE=$(curl -so /dev/null -w "%{http_code}" --max-time 5 \
        "http://localhost:$BACKEND_PORT/api/animes" 2>/dev/null || echo "000")
      if [ "$HTTP_CODE" = "200" ]; then
        ok "Backend responding HTTP $HTTP_CODE"
      else
        warn "Backend returned HTTP $HTTP_CODE (check log below)"
        warn "Last 20 lines of $LOG_DIR/backend.log :"
        tail -20 "$LOG_DIR/backend.log" | sed 's/^/  | /'
      fi
    else
      fail "Backend process died immediately!"
      fail "Last 30 lines of $LOG_DIR/backend.log :"
      tail -30 "$LOG_DIR/backend.log" | sed 's/^/  | /' >&2
      exit 1
    fi
    log "Backend log : $LOG_DIR/backend.log"
  fi
fi

# ── frontend ─────────────────────────────────────────
if [ "$MODE" != "--backend-only" ]; then
  echo ""
  log "=== FRONTEND ==="
  if is_running "$FRONTEND_PID"; then
    ok "Frontend already running (PID=$(cat "$FRONTEND_PID"))"
  else
    free_port $FRONTEND_PORT
    if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
      log "node_modules not found -- running npm install..."
      (cd "$FRONTEND_DIR" && npm install) 2>&1 | tail -5 | sed 's/^/  npm: /'
      ok "npm install done"
    else
      ok "node_modules present"
    fi

    log "Starting Vite dev server on port $FRONTEND_PORT..."
    (
      cd "$FRONTEND_DIR"
      exec npm run dev -- --host 0.0.0.0 --port $FRONTEND_PORT
    ) > "$LOG_DIR/frontend.log" 2>&1 &
    echo $! > "$FRONTEND_PID"

    sleep 3
    if is_running "$FRONTEND_PID"; then
      ok "Frontend started  PID=$(cat "$FRONTEND_PID")"
    else
      fail "Frontend process died immediately!"
      fail "Last 20 lines of $LOG_DIR/frontend.log :"
      tail -20 "$LOG_DIR/frontend.log" | sed 's/^/  | /' >&2
      exit 1
    fi
    log "Frontend log: $LOG_DIR/frontend.log"
  fi
fi

# ── summary ──────────────────────────────────────────
echo ""
echo "============================================"
ok "All services running"
echo "  Frontend : http://localhost:$FRONTEND_PORT"
echo "  Backend  : http://localhost:$BACKEND_PORT"
echo "  Logs dir : $LOG_DIR/"
echo "  To tail  : tail -f $LOG_DIR/backend.log"
echo "============================================"
