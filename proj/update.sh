#!/usr/bin/env bash
# 一键更新脚本：在服务器控制台执行
# 用法：bash update.sh
set -e

REPO="https://github.com/bbbingo-cloud/bingo-animation.git"
TMP="/tmp/anime-update"

# 自动查找服务器上的项目目录
PROJ=""
for d in /opt/anime-platform /opt/proj /proj /root/proj; do
  [ -f "$d/backend/app/main.py" ] && PROJ="$d" && break
done
[ -z "$PROJ" ] && echo "[ERROR] 未找到项目目录" && exit 1
echo "[INFO] 项目目录：$PROJ"

# 从 GitHub 拉取最新代码到临时目录
echo "[INFO] 正在从 GitHub 拉取最新代码..."
rm -rf "$TMP"
git clone --depth 1 "$REPO" "$TMP"

# 覆盖前端 dist
rm -rf "$PROJ/frontend/dist"
cp -r "$TMP/proj/frontend/dist" "$PROJ/frontend/"
echo "[INFO] 前端已更新"

# 覆盖后端代码
cp -r "$TMP/proj/backend/app" "$PROJ/backend/"
echo "[INFO] 后端代码已更新"

# 更新 Python 依赖
"$PROJ/backend/.venv/bin/pip" install -q -r "$PROJ/backend/requirements.txt"

# 停止旧进程
pkill -f "uvicorn app.main" 2>/dev/null || true
sleep 2

# 启动后端（必须在 backend 目录下运行，否则无法导入 app.main）
mkdir -p "$PROJ/logs"
cd "$PROJ/backend"
sudo iptables -I INPUT -p tcp --dport 8080 -j ACCEPT 2>/dev/null || true
nohup .venv/bin/python -m uvicorn app.main:app \
  --host 0.0.0.0 --port 8080 \
  >> "$PROJ/logs/backend.log" 2>&1 &
echo "[INFO] 后端已启动，PID=$!"
echo "[INFO] 访问地址：http://10.42.78.235:8080"
echo "[INFO] 查看日志：tail -f $PROJ/logs/backend.log"

# 清理
rm -rf "$TMP"
