#!/usr/bin/env bash
# 一键更新脚本：在服务器控制台运行此脚本以拉取最新代码并重启后端
set -e

# 自动查找项目目录
PROJ=""
for d in /opt/proj /proj /root/proj /home/user/proj; do
  [ -f "$d/backend/app/main.py" ] && PROJ="$d" && break
done
[ -z "$PROJ" ] && echo "[ERROR] 未找到项目目录，请手动指定 PROJ 路径" && exit 1
echo "[INFO] 项目目录：$PROJ"

# 拉取最新代码
cd "$PROJ"
git pull origin main
echo "[INFO] 代码已更新"

# 更新 Python 依赖（如有变化）
"$PROJ/backend/.venv/bin/pip" install -q -r "$PROJ/backend/requirements.txt"

# 停止旧进程
pkill -f "uvicorn app.main" 2>/dev/null || true
sleep 2

# 清理 pid 文件
rm -f "$PROJ/.run/backend.pid"

# 启动后端（生产模式，2个worker，不卡顿）
mkdir -p "$PROJ/logs"
nohup "$PROJ/backend/.venv/bin/python" -m uvicorn app.main:app \
  --host 0.0.0.0 --port 8000 --workers 2 \
  >> "$PROJ/logs/backend.log" 2>&1 &
echo $! > "$PROJ/.run/backend.pid"
echo "[INFO] 后端已启动，PID=$!, 日志：$PROJ/logs/backend.log"
echo "[INFO] 访问：http://10.42.78.235:8000"
