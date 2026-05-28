#!/usr/bin/env bash
set -euo pipefail

BASE=/opt/anime-platform
BACKEND=$BASE/backend
LOGDIR=$BASE/logs

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 sudo 运行: sudo bash $0"
  exit 1
fi

echo '=== stop bad watchdog ==='
if systemctl list-unit-files 'anime-port-watchdog.*' --no-legend | grep -q anime-port-watchdog; then
  systemctl stop anime-port-watchdog.service anime-port-watchdog.timer 2>/dev/null || true
  systemctl disable anime-port-watchdog.service anime-port-watchdog.timer 2>/dev/null || true
fi
rm -f /etc/systemd/system/anime-port-watchdog.service /etc/systemd/system/anime-port-watchdog.timer
pkill -9 -f 'keep-anime-ports-alive|gunicorn|uvicorn|deploy-server.py' || true

echo '=== swap 2G ==='
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  chmod 600 /swapfile
  mkswap /swapfile || true
  swapon /swapfile || true
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
free -m

echo '=== dirs and perms ==='
mkdir -p "$LOGDIR" "$BASE/frontend/dist"
touch "$LOGDIR/backend.log" "$LOGDIR/backend-error.log" "$LOGDIR/deploy.log" "$LOGDIR/deploy-error.log"
chown -R bbbingo:bbbingo "$BASE"
chmod -R 755 "$BASE"

echo '=== backend low-memory uvicorn service ==='
cat > /etc/systemd/system/anime-backend.service <<'SVC'
[Unit]
Description=Anime Platform Backend
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=bbbingo
WorkingDirectory=/opt/anime-platform/backend
Environment=PYTHONUNBUFFERED=1
Environment=MALLOC_ARENA_MAX=2
ExecStart=/opt/anime-platform/backend/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1 --timeout-keep-alive 20 --limit-concurrency 20
Restart=always
RestartSec=5
KillMode=control-group
TimeoutStopSec=10
LimitNOFILE=65535
StandardOutput=append:/opt/anime-platform/logs/backend.log
StandardError=append:/opt/anime-platform/logs/backend-error.log

[Install]
WantedBy=multi-user.target
SVC

echo '=== deploy service ==='
cat > /etc/systemd/system/anime-deploy.service <<'SVC'
[Unit]
Description=Anime Deploy Server
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=root
WorkingDirectory=/opt/anime-platform
ExecStart=/usr/bin/python3 /opt/anime-platform/deploy-server.py 9999
Restart=always
RestartSec=5
KillMode=control-group
TimeoutStopSec=10
LimitNOFILE=65535
StandardOutput=append:/opt/anime-platform/logs/deploy.log
StandardError=append:/opt/anime-platform/logs/deploy-error.log

[Install]
WantedBy=multi-user.target
SVC

echo '=== boot recovery cron ==='
cat > /etc/cron.d/anime-platform-keepalive <<'CRON'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
@reboot root sleep 20 && systemctl restart ssh anime-backend anime-deploy
* * * * * root systemctl is-active --quiet ssh || systemctl restart ssh
* * * * * root systemctl is-active --quiet anime-backend || systemctl restart anime-backend
* * * * * root systemctl is-active --quiet anime-deploy || systemctl restart anime-deploy
CRON

echo '=== start services ==='
systemctl daemon-reload
systemctl reset-failed
systemctl unmask ssh anime-backend anime-deploy || true
systemctl enable ssh anime-backend anime-deploy
systemctl restart ssh
systemctl restart anime-backend
systemctl restart anime-deploy

sleep 10

echo '=== status ==='
systemctl is-active ssh anime-backend anime-deploy || true
ss -tlnp | grep -E ':(22|8080|9999) ' || true

echo '=== local health ==='
curl -sS --max-time 10 http://127.0.0.1:8080/api/animes?limit=1 | head -c 200 || true
echo
curl -sS --max-time 10 http://127.0.0.1:9999/status || true
echo
