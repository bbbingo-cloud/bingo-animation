#!/usr/bin/env bash
set -euo pipefail

BASE=/opt/anime-platform
BACKEND=$BASE/backend
LOGDIR=$BASE/logs
NGINX_SITE=/etc/nginx/sites-available/anime-platform
NGINX_LINK=/etc/nginx/sites-enabled/anime-platform

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 sudo 运行: sudo bash $0"
  exit 1
fi

echo '=== stop legacy watchdog ==='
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

echo '=== install nginx if missing ==='
if ! command -v nginx >/dev/null 2>&1; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y nginx
fi

echo '=== dirs and permissions ==='
mkdir -p "$LOGDIR" "$BASE/frontend/dist"
touch "$LOGDIR/backend.log" "$LOGDIR/backend-error.log" "$LOGDIR/deploy.log" "$LOGDIR/deploy-error.log"
chown -R bbbingo:bbbingo "$BASE"
chmod -R 755 "$BASE"

echo '=== network and firewall hardening ==='
cat > /etc/sysctl.d/99-anime-platform.conf <<'SYSCTL'
net.ipv4.tcp_keepalive_time=30
net.ipv4.tcp_keepalive_intvl=10
net.ipv4.tcp_keepalive_probes=3
net.ipv4.tcp_syn_retries=3
net.ipv4.tcp_synack_retries=3
net.ipv4.ip_local_port_range=10240 65535
SYSCTL
sysctl --system >/dev/null || true
if command -v ufw >/dev/null 2>&1; then
  ufw allow 22/tcp || true
  ufw allow 8080/tcp || true
  ufw allow 9999/tcp || true
fi
if command -v iptables >/dev/null 2>&1; then
  iptables -C INPUT -p tcp -m multiport --dports 22,8080,9999 -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -p tcp -m multiport --dports 22,8080,9999 -j ACCEPT || true
  iptables -C INPUT -i lo -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -i lo -j ACCEPT || true
fi
if command -v netfilter-persistent >/dev/null 2>&1; then
  netfilter-persistent save >/dev/null 2>&1 || true
fi

echo '=== backend service on 127.0.0.1:18080 ==='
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
ExecStart=/opt/anime-platform/backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18080 --workers 2 --timeout-keep-alive 20 --limit-concurrency 80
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

echo '=== deploy service on 0.0.0.0:9999 ==='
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

echo '=== nginx frontend and api proxy on 0.0.0.0:8080 ==='
cat > "$NGINX_SITE" <<'NGINX'
server {
    listen 8080 default_server;
    listen [::]:8080 default_server;
    server_name _;
    root /opt/anime-platform/frontend/dist;
    index index.html;
    client_max_body_size 8m;
    keepalive_timeout 75s;

    location /api/ {
        proxy_pass http://127.0.0.1:18080/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 3s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
        proxy_next_upstream error timeout http_502 http_503 http_504;
        proxy_next_upstream_tries 2;
    }

    location /uploads/ {
        proxy_pass http://127.0.0.1:18080/uploads/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 3s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
NGINX

rm -f /etc/nginx/sites-enabled/default
ln -sfn "$NGINX_SITE" "$NGINX_LINK"
nginx -t

echo '=== healthcheck watchdog ==='
cat > /usr/local/sbin/anime-platform-healthcheck <<'CHECK'
#!/usr/bin/env bash
set -u

LOG=/opt/anime-platform/logs/healthcheck.log
mkdir -p /opt/anime-platform/logs
touch "$LOG"
exec 9>/run/anime-platform-healthcheck.lock
flock -n 9 || exit 0

now() { date '+%F %T'; }
log() { echo "[$(now)] $*" >> "$LOG"; }
snapshot() {
  log "snapshot begin"
  hostname -I >> "$LOG" 2>&1 || true
  ip -br addr >> "$LOG" 2>&1 || true
  ip route >> "$LOG" 2>&1 || true
  ss -tlnp | grep -E ':(22|8080|9999|18080) ' >> "$LOG" 2>&1 || true
  systemctl --no-pager --plain is-active ssh nginx anime-backend anime-deploy anime-platform-healthcheck.timer >> "$LOG" 2>&1 || true
  free -m >> "$LOG" 2>&1 || true
  df -h / /opt >> "$LOG" 2>&1 || true
  log "snapshot end"
}
restart_unit() {
  local unit="$1"
  log "restart $unit"
  systemctl restart "$unit" >> "$LOG" 2>&1 || true
}
ensure_firewall() {
  if command -v ufw >/dev/null 2>&1; then
    ufw allow 22/tcp >> "$LOG" 2>&1 || true
    ufw allow 8080/tcp >> "$LOG" 2>&1 || true
    ufw allow 9999/tcp >> "$LOG" 2>&1 || true
  fi
  if command -v iptables >/dev/null 2>&1; then
    iptables -C INPUT -p tcp -m multiport --dports 22,8080,9999 -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -p tcp -m multiport --dports 22,8080,9999 -j ACCEPT >> "$LOG" 2>&1 || true
    iptables -C INPUT -i lo -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -i lo -j ACCEPT >> "$LOG" 2>&1 || true
  fi
}
ensure_network() {
  if ! ip route | grep -q '^default '; then
    log "default route missing"
    snapshot
    systemctl restart NetworkManager >> "$LOG" 2>&1 || systemctl restart networking >> "$LOG" 2>&1 || systemctl restart systemd-networkd >> "$LOG" 2>&1 || true
    sleep 5
  fi
  if ! hostname -I | grep -Eq '([0-9]{1,3}\.){3}[0-9]{1,3}'; then
    log "ipv4 address missing"
    snapshot
    systemctl restart NetworkManager >> "$LOG" 2>&1 || systemctl restart networking >> "$LOG" 2>&1 || systemctl restart systemd-networkd >> "$LOG" 2>&1 || true
    sleep 5
  fi
}
ensure_active() {
  local unit="$1"
  if ! systemctl is-active --quiet "$unit"; then
    log "$unit inactive"
    snapshot
    restart_unit "$unit"
  fi
}
ensure_listen() {
  local name="$1"
  local port="$2"
  local unit="$3"
  if ! ss -tlnp | grep -Eq "[:.]$port[[:space:]]"; then
    log "$name port $port not listening"
    snapshot
    restart_unit "$unit"
    sleep 3
    ss -tlnp | grep -Eq "[:.]$port[[:space:]]" || log "$name port $port still not listening after restarting $unit"
  fi
}
ensure_http() {
  local name="$1"
  local url="$2"
  local unit="$3"
  if ! curl -fsS --max-time 6 "$url" >/dev/null 2>&1; then
    log "$name failed: $url"
    snapshot
    restart_unit "$unit"
    sleep 3
    curl -fsS --max-time 6 "$url" >/dev/null 2>&1 || log "$name still failed after restarting $unit"
  fi
}

ensure_firewall
ensure_network
ensure_active ssh
ensure_active nginx
ensure_active anime-backend
ensure_active anime-deploy
ensure_listen ssh 22 ssh
ensure_listen nginx 8080 nginx
ensure_listen deploy 9999 anime-deploy
ensure_listen backend 18080 anime-backend
ensure_http backend-local http://127.0.0.1:18080/api/animes?limit=1 anime-backend
ensure_http nginx-api http://127.0.0.1:8080/api/animes?limit=1 anime-backend
ensure_http deploy-local http://127.0.0.1:9999/status anime-deploy
CHECK
chmod 755 /usr/local/sbin/anime-platform-healthcheck

cat > /etc/systemd/system/anime-platform-healthcheck.service <<'SVC'
[Unit]
Description=Anime Platform Healthcheck
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/anime-platform-healthcheck
SVC

cat > /etc/systemd/system/anime-platform-healthcheck.timer <<'SVC'
[Unit]
Description=Run Anime Platform Healthcheck

[Timer]
OnBootSec=30
OnUnitActiveSec=20
AccuracySec=5
Unit=anime-platform-healthcheck.service

[Install]
WantedBy=timers.target
SVC

cat > /etc/logrotate.d/anime-platform <<'ROTATE'
/opt/anime-platform/logs/*.log {
    size 10M
    rotate 5
    compress
    missingok
    notifempty
    copytruncate
}
ROTATE

echo '=== boot recovery cron ==='
cat > /etc/cron.d/anime-platform-keepalive <<'CRON'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
@reboot root sleep 20 && systemctl restart ssh nginx anime-backend anime-deploy anime-platform-healthcheck.timer
@reboot root sleep 25 && /usr/local/sbin/anime-platform-healthcheck
* * * * * root systemctl is-active --quiet ssh || systemctl restart ssh
* * * * * root systemctl is-active --quiet nginx || systemctl restart nginx
* * * * * root systemctl is-active --quiet anime-backend || systemctl restart anime-backend
* * * * * root systemctl is-active --quiet anime-deploy || systemctl restart anime-deploy
* * * * * root systemctl is-active --quiet anime-platform-healthcheck.timer || systemctl restart anime-platform-healthcheck.timer
* * * * * root /usr/local/sbin/anime-platform-healthcheck
CRON

echo '=== start services ==='
systemctl daemon-reload
systemctl reset-failed
systemctl unmask ssh nginx anime-backend anime-deploy anime-platform-healthcheck.timer || true
systemctl enable ssh nginx anime-backend anime-deploy anime-platform-healthcheck.timer
systemctl restart ssh
systemctl restart anime-backend
systemctl restart anime-deploy
systemctl restart nginx
systemctl restart anime-platform-healthcheck.timer
/usr/local/sbin/anime-platform-healthcheck || true

sleep 10

echo '=== status ==='
systemctl is-active ssh nginx anime-backend anime-deploy anime-platform-healthcheck.timer || true
ss -tlnp | grep -E ':(22|8080|9999|18080) ' || true

echo '=== local health ==='
curl -sS --max-time 10 http://127.0.0.1:18080/api/animes?limit=1 | head -c 160 || true
echo
curl -sS --max-time 10 http://127.0.0.1:8080/api/animes?limit=1 | head -c 160 || true
echo
curl -sS --max-time 10 http://127.0.0.1:9999/status || true
echo
