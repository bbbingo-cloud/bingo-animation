#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
RUN_DIR="$ROOT_DIR/.run"
LOG_DIR="$ROOT_DIR/logs"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_PID="$RUN_DIR/backend.pid"
FRONTEND_PID="$RUN_DIR/frontend.pid"

mkdir -p "$RUN_DIR" "$LOG_DIR"

is_running() {
  local pid_file="$1"
  if [ -f "$pid_file" ]; then
    local pid
    pid="$(cat "$pid_file")"
    if kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

free_port() {
  local port="$1"
  local pids
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    echo "端口 $port 已被占用，正在清理旧进程：$pids"
    echo "$pids" | xargs kill 2>/dev/null || true
    sleep 1
    pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
    if [ -n "$pids" ]; then
      echo "$pids" | xargs kill -9 2>/dev/null || true
    fi
  fi
}

ensure_venv() {
  local venv_dir="$BACKEND_DIR/.venv"
  local pip_bin="$venv_dir/bin/pip"
  local python_bin="$venv_dir/bin/python"
  local rebuild=0

  if [ ! -x "$python_bin" ] || [ ! -x "$pip_bin" ]; then
    rebuild=1
  elif ! "$python_bin" -c 'import sys' >/dev/null 2>&1; then
    rebuild=1
  elif head -n 1 "$pip_bin" 2>/dev/null | grep -q "/项目/backend/.venv"; then
    rebuild=1
  elif ! head -n 1 "$pip_bin" 2>/dev/null | grep -q "$BACKEND_DIR/.venv"; then
    rebuild=1
  fi

  if [ "$rebuild" = "1" ]; then
    echo "检测到后端虚拟环境路径失效，正在重建 .venv"
    rm -rf "$venv_dir"
    python3 -m venv "$venv_dir"
  fi
}

if is_running "$BACKEND_PID"; then
  echo "后端已在运行，PID=$(cat "$BACKEND_PID")"
else
  echo "正在启动后端：http://localhost:8000"
  free_port 8000
  if [ ! -d "$BACKEND_DIR/.venv" ]; then
    python3 -m venv "$BACKEND_DIR/.venv"
  fi
  ensure_venv
  "$BACKEND_DIR/.venv/bin/pip" install -r "$BACKEND_DIR/requirements.txt" >/dev/null
  (
    cd "$BACKEND_DIR"
    "$BACKEND_DIR/.venv/bin/python" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
  ) > "$LOG_DIR/backend.log" 2>&1 &
  echo $! > "$BACKEND_PID"
  echo "后端已启动，PID=$(cat "$BACKEND_PID")，日志：$LOG_DIR/backend.log"
fi

if is_running "$FRONTEND_PID"; then
  echo "前端已在运行，PID=$(cat "$FRONTEND_PID")"
else
  echo "正在启动前端：http://localhost:5173"
  free_port 5173
  if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    (
      cd "$FRONTEND_DIR"
      npm install
    )
  fi
  (
    cd "$FRONTEND_DIR"
    npm run dev -- --host 0.0.0.0 --port 5173
  ) > "$LOG_DIR/frontend.log" 2>&1 &
  echo $! > "$FRONTEND_PID"
  echo "前端已启动，PID=$(cat "$FRONTEND_PID")，日志：$LOG_DIR/frontend.log"
fi

echo "启动完成"
echo "前端地址：http://0.0.0.0:5173"
echo "后端地址：http://localhost:8000"
