#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
WATCHDOG_SRC="$SRC_DIR/keep-ports-alive.sh"
WATCHDOG_DST="/usr/local/sbin/keep-anime-ports-alive.sh"
SERVICE_FILE="/etc/systemd/system/anime-port-watchdog.service"
TIMER_FILE="/etc/systemd/system/anime-port-watchdog.timer"

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 sudo 运行: sudo bash $0"
  exit 1
fi

install -m 755 "$WATCHDOG_SRC" "$WATCHDOG_DST"

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Anime platform port watchdog
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=$WATCHDOG_DST
EOF

cat > "$TIMER_FILE" <<EOF
[Unit]
Description=Run anime platform port watchdog every 30 seconds

[Timer]
OnBootSec=20s
OnUnitActiveSec=30s
AccuracySec=5s
Unit=anime-port-watchdog.service

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now anime-port-watchdog.timer
systemctl start anime-port-watchdog.service || true
systemctl list-timers anime-port-watchdog.timer --no-pager
