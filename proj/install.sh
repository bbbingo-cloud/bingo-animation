#!/usr/bin/env bash
# =====================================================
# 冰奇动漫网 - 全量安装脚本（全新环境从零部署）
# 适用：Ubuntu 20.04+ / 鲲鹏云 FusionCompute VM
# 用法：sudo bash install.sh
# =====================================================
set -e

PROJ="/opt/anime-platform"
REPO="https://github.com/bbbingo-cloud/bingo-animation.git"
PORT=8080

echo "=============================="
echo " 冰奇动漫网 全量安装脚本"
echo "=============================="

# ---------- 1. 系统依赖 ----------
echo "[1/7] 安装系统依赖..."
apt-get update -q
apt-get install -y -q \
    python3 python3-pip python3-venv \
    git curl wget \
    iptables

# ---------- 2. Node.js（用于构建前端，可选） ----------
if ! command -v node &>/dev/null; then
    echo "[2/7] 安装 Node.js 20..."
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - 2>/dev/null || true
    apt-get install -y -q nodejs 2>/dev/null || \
        (wget -qO- https://nodejs.org/dist/v20.19.0/node-v20.19.0-linux-arm64.tar.xz \
        | tar -xJ -C /usr/local --strip-components=1)
else
    echo "[2/7] Node.js 已安装：$(node -v)"
fi

# ---------- 3. 拉取代码 ----------
echo "[3/7] 拉取项目代码..."
mkdir -p "$PROJ"
if [ -d "$PROJ/.git" ]; then
    git -C "$PROJ" pull origin main
else
    TMP="/tmp/anime-clone"
    rm -rf "$TMP"
    git clone --depth 1 "$REPO" "$TMP"
    cp -r "$TMP/proj/"* "$PROJ/"
    rm -rf "$TMP"
fi

# ---------- 4. Python 虚拟环境 & 依赖 ----------
echo "[4/7] 配置 Python 虚拟环境..."
cd "$PROJ/backend"
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt -q
echo "      Python 依赖安装完成"

# ---------- 5. 构建前端（如果有 dist 则跳过） ----------
if [ ! -f "$PROJ/frontend/dist/index.html" ]; then
    echo "[5/7] 构建前端..."
    cd "$PROJ/frontend"
    npm install --silent
    npm run build --silent
    echo "      前端构建完成"
else
    echo "[5/7] 前端 dist 已存在，跳过构建"
fi

# ---------- 6. 创建目录 & systemd 服务 ----------
echo "[6/7] 配置 systemd 服务..."
mkdir -p "$PROJ/logs"

cat > /etc/systemd/system/anime-platform.service << EOF
[Unit]
Description=Anime Platform Backend
After=network.target

[Service]
Type=simple
User=$(logname 2>/dev/null || echo bbbingo)
WorkingDirectory=$PROJ/backend
ExecStart=$PROJ/backend/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=5
StandardOutput=append:$PROJ/logs/backend.log
StandardError=append:$PROJ/logs/backend.log

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable anime-platform
systemctl restart anime-platform

# ---------- 7. 防火墙 ----------
echo "[7/7] 配置防火墙..."
iptables -I INPUT -p tcp --dport "$PORT" -j ACCEPT 2>/dev/null || true
# 持久化 iptables
(apt-get install -y -q iptables-persistent 2>/dev/null && netfilter-persistent save 2>/dev/null) || \
    (echo "iptables -I INPUT -p tcp --dport $PORT -j ACCEPT" >> /etc/rc.local && chmod +x /etc/rc.local)

# ---------- 完成 ----------
sleep 3
STATUS=$(systemctl is-active anime-platform)
echo ""
echo "=============================="
if [ "$STATUS" = "active" ]; then
    echo " 安装成功！"
    echo " 访问地址：http://$(hostname -I | awk '{print $1}'):$PORT"
else
    echo " 服务未正常启动，查看日志："
    echo " sudo journalctl -u anime-platform -n 30"
fi
echo "=============================="
