#!/usr/bin/env bash
# 从本机把当前 proj 目录部署到 192.168.20.128:/opt/anime-platform
# 目标机: CentOS Stream 9 (需 Python 3.10+，脚本会安装 python3.11)
# 用法: ./deploy-via-ssh.sh
# 说明: 当前虚拟机是密码登录，rsync/ssh 会提示输入 root 密码
set -euo pipefail

VM="${VM:-root@192.168.20.128}"
DEST="${DEST:-/opt/anime-platform}"
LOCAL="$(cd "$(dirname "$0")" && pwd)"

echo "========== 1. 同步代码到 ${VM}:${DEST} =========="
ssh "$VM" "mkdir -p '$DEST' '$DEST/logs'"
rsync -az \
  --exclude 'node_modules' \
  --exclude '.venv' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.run' \
  --exclude 'logs' \
  --exclude '*.log' \
  --exclude 'backend/anime.db' \
  --exclude 'backend/anime.db-wal' \
  --exclude 'backend/anime.db-shm' \
  "$LOCAL/" "$VM:$DEST/"
echo "同步完成"

echo "========== 2. 安装 Python 3.11（如缺失） =========="
ssh "$VM" 'bash -s' <<'REMOTE'
set -e
if ! command -v python3.11 >/dev/null 2>&1; then
  dnf install -y python3.11 python3.11-pip
fi
python3.11 -V
REMOTE

echo "========== 3. 后端虚拟环境 =========="
ssh "$VM" "bash -s" <<REMOTE
set -e
cd '$DEST/backend'
[ -d .venv ] || python3.11 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -c "import fastapi, uvicorn, sqlalchemy, jose, pydantic; print('deps ok', fastapi.__version__)"
REMOTE

echo "========== 4. 创建/更新 backend systemd 服务 =========="
ssh "$VM" "bash -s" <<REMOTE
set -e
cat > /etc/systemd/system/anime-backend.service <<'EOF'
[Unit]
Description=Anime Platform Backend (+frontend dist)
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=root
WorkingDirectory=$DEST/backend
Environment=PATH=$DEST/backend/.venv/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$DEST/backend/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1 --timeout-keep-alive 20
Restart=always
RestartSec=5
KillMode=control-group
TimeoutStopSec=10
LimitNOFILE=65535
StandardOutput=append:$DEST/logs/backend.log
StandardError=append:$DEST/logs/backend-error.log

[Install]
WantedBy=multi-user.target
EOF
# 旧的 5173 dev server 不再需要
systemctl disable --now anime-frontend 2>/dev/null || true
systemctl daemon-reload
systemctl enable anime-backend
systemctl restart anime-backend
REMOTE

echo "========== 5. 虚拟机内验证 =========="
sleep 5
ssh "$VM" "systemctl is-active anime-backend; ss -tlnp | grep ':8080 ' || true; curl -s -o /dev/null -w 'local root: %{http_code}\n' http://127.0.0.1:8080/; curl -s -o /dev/null -w 'local api: %{http_code}\n' 'http://127.0.0.1:8080/api/animes?page=1&page_size=1'"

echo "========== 6. 从本机验证 =========="
curl -s -o /dev/null -w "http://192.168.20.128:8080/ -> %{http_code}\n" --max-time 10 http://192.168.20.128:8080/
curl -s -o /dev/null -w "http://192.168.20.128:8080/api/animes -> %{http_code}\n" --max-time 10 "http://192.168.20.128:8080/api/animes?page=1&page_size=1"
echo "部署完成。浏览器访问: http://192.168.20.128:8080/"
