#!/usr/bin/env bash
set -euo pipefail

APP_NAME="anime-platform"
BACKEND_SERVICE="anime-backend"
PROJECT_DIR="/opt/proj"
BACKEND_DIR="$PROJECT_DIR/backend"
FRONTEND_DIR="$PROJECT_DIR/frontend"
PYTHON_BIN="python3"
NODE_MAJOR="20"
NGINX_CONF_NAME="anime-platform.conf"

info() { echo "[INFO] $*"; }
warn() { echo "[WARN] $*"; }
fail() { echo "[ERROR] $*"; exit 1; }

need_root_cmd() {
  if command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  else
    "$@"
  fi
}

check_project() {
  [ -d "$BACKEND_DIR" ] || fail "未找到 backend 目录，请把脚本放在项目根目录运行"
  [ -d "$FRONTEND_DIR" ] || fail "未找到 frontend 目录，请把脚本放在项目根目录运行"
  [ -f "$BACKEND_DIR/requirements.txt" ] || fail "未找到 backend/requirements.txt"
  [ -f "$FRONTEND_DIR/package.json" ] || fail "未找到 frontend/package.json"
}

detect_os() {
  if [ -f /etc/os-release ]; then
    . /etc/os-release
    OS_ID="${ID:-unknown}"
  else
    OS_ID="unknown"
  fi
  info "当前系统：$OS_ID"
}

install_base_packages() {
  info "安装基础依赖：Python、curl、git、Nginx"
  if command -v apt >/dev/null 2>&1; then
    need_root_cmd apt update
    need_root_cmd apt install -y python3 python3-venv python3-pip curl git nginx ca-certificates gnupg lsof
  elif command -v dnf >/dev/null 2>&1; then
    need_root_cmd dnf install -y python3 python3-pip curl git nginx ca-certificates lsof
  elif command -v yum >/dev/null 2>&1; then
    need_root_cmd yum install -y python3 python3-pip curl git nginx ca-certificates lsof
  else
    fail "不支持的 Linux 发行版：没有 apt/dnf/yum"
  fi
}

install_node20() {
  local current_major=""
  if command -v node >/dev/null 2>&1; then
    current_major="$(node -v | sed 's/^v//' | cut -d. -f1)"
  fi

  if [ "$current_major" = "$NODE_MAJOR" ] || [ "${current_major:-0}" -gt "$NODE_MAJOR" ] 2>/dev/null; then
    info "Node 版本满足要求：$(node -v)"
    return
  fi

  warn "当前 Node 版本不满足 Vite 要求，开始安装 Node.js $NODE_MAJOR"
  if command -v apt >/dev/null 2>&1; then
    curl -fsSL "https://deb.nodesource.com/setup_${NODE_MAJOR}.x" | need_root_cmd bash -
    need_root_cmd apt install -y nodejs
  elif command -v dnf >/dev/null 2>&1; then
    curl -fsSL "https://rpm.nodesource.com/setup_${NODE_MAJOR}.x" | need_root_cmd bash -
    need_root_cmd dnf install -y nodejs
  elif command -v yum >/dev/null 2>&1; then
    curl -fsSL "https://rpm.nodesource.com/setup_${NODE_MAJOR}.x" | need_root_cmd bash -
    need_root_cmd yum install -y nodejs
  fi

  command -v node >/dev/null 2>&1 || fail "Node.js 安装失败"
  command -v npm >/dev/null 2>&1 || fail "npm 安装失败"
  info "Node 版本：$(node -v)"
  info "npm 版本：$(npm -v)"
}

setup_backend() {
  info "配置后端 Python 虚拟环境"
  cd "$BACKEND_DIR"
  if [ ! -d .venv ]; then
    $PYTHON_BIN -m venv .venv
  fi
  .venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple --upgrade pip
  .venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

  info "创建 systemd 后端服务：$BACKEND_SERVICE"
  need_root_cmd tee "/etc/systemd/system/${BACKEND_SERVICE}.service" >/dev/null <<EOF
[Unit]
Description=Anime Platform FastAPI Backend
After=network.target

[Service]
Type=simple
WorkingDirectory=${BACKEND_DIR}
ExecStart=${BACKEND_DIR}/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

  need_root_cmd systemctl daemon-reload
  need_root_cmd systemctl enable "$BACKEND_SERVICE"
  need_root_cmd systemctl restart "$BACKEND_SERVICE"
}

setup_frontend() {
  info "安装并构建前端"
  cd "$FRONTEND_DIR"
  npm config set registry https://registry.npmmirror.com
  npm install
  npm run build
  [ -d "$FRONTEND_DIR/dist" ] || fail "前端 dist 构建失败"
}

setup_nginx() {
  info "配置 Nginx，将前端部署到 80 端口，并代理 /api 到后端"
  if [ -d /etc/nginx/conf.d ]; then
    NGINX_TARGET="/etc/nginx/conf.d/$NGINX_CONF_NAME"
    need_root_cmd tee "$NGINX_TARGET" >/dev/null <<EOF
server {
    listen 80;
    server_name _;

    root ${FRONTEND_DIR}/dist;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    }

    location /uploads/ {
        proxy_pass http://127.0.0.1:8000/uploads/;
    }

    location / {
        try_files \$uri \$uri/ /index.html;
    }
}
EOF
  else
    NGINX_TARGET="/etc/nginx/sites-available/$APP_NAME"
    need_root_cmd tee "$NGINX_TARGET" >/dev/null <<EOF
server {
    listen 80;
    server_name _;

    root ${FRONTEND_DIR}/dist;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    }

    location /uploads/ {
        proxy_pass http://127.0.0.1:8000/uploads/;
    }

    location / {
        try_files \$uri \$uri/ /index.html;
    }
}
EOF
    need_root_cmd ln -sf "$NGINX_TARGET" "/etc/nginx/sites-enabled/$APP_NAME"
    if [ -f /etc/nginx/sites-enabled/default ]; then
      need_root_cmd rm -f /etc/nginx/sites-enabled/default
    fi
  fi

  need_root_cmd nginx -t
  need_root_cmd systemctl enable nginx
  need_root_cmd systemctl restart nginx
}

open_firewall() {
  info "尝试开放防火墙 80 和 8000 端口"
  if command -v ufw >/dev/null 2>&1; then
    need_root_cmd ufw allow 80 || true
    need_root_cmd ufw allow 8000 || true
  fi
  if command -v firewall-cmd >/dev/null 2>&1; then
    need_root_cmd firewall-cmd --add-port=80/tcp --permanent || true
    need_root_cmd firewall-cmd --add-port=8000/tcp --permanent || true
    need_root_cmd firewall-cmd --reload || true
  fi
}

show_result() {
  local ip
  ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
  echo
  echo "================ 部署完成 ================"
  echo "项目目录：$PROJECT_DIR"
  echo "后端服务：systemctl status $BACKEND_SERVICE"
  echo "后端日志：journalctl -u $BACKEND_SERVICE -f"
  echo "Nginx 状态：systemctl status nginx"
  echo "本机访问：http://127.0.0.1"
  if [ -n "${ip:-}" ]; then
    echo "局域网访问：http://$ip"
  fi
  echo "后端接口：http://${ip:-服务器IP}/api/animes"
  echo "=========================================="
}

main() {
  check_project
  detect_os
  install_base_packages
  install_node20
  setup_backend
  setup_frontend
  setup_nginx
  open_firewall
  show_result
}

main "$@"
