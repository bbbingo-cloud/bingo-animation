#!/usr/bin/env bash
set -u

LOG_FILE="/var/log/anime-port-watchdog.log"
LOCK_FILE="/run/anime-port-watchdog.lock"
HOST="127.0.0.1"
PORTS=(22 8080 9999)
SERVICES=(ssh anime-backend anime-deploy)

log() {
  printf '[%s] %s\n' "$(date '+%F %T')" "$*" | tee -a "$LOG_FILE" >/dev/null
}

port_listening() {
  ss -tln "sport = :$1" | grep -q LISTEN
}

http_ok() {
  curl -fsS --max-time 5 "$1" >/dev/null 2>&1
}

restart_services() {
  log "restart services: ${SERVICES[*]}"
  systemctl reset-failed "${SERVICES[@]}" >/dev/null 2>&1 || true
  systemctl restart "${SERVICES[@]}" >/dev/null 2>&1 || systemctl start "${SERVICES[@]}" >/dev/null 2>&1 || true
}

fix_limits() {
  sysctl -w net.ipv4.tcp_keepalive_time=60 >/dev/null 2>&1 || true
  sysctl -w net.ipv4.tcp_keepalive_intvl=10 >/dev/null 2>&1 || true
  sysctl -w net.ipv4.tcp_keepalive_probes=6 >/dev/null 2>&1 || true
}

main() {
  mkdir -p "$(dirname "$LOCK_FILE")"
  exec 9>"$LOCK_FILE"
  flock -n 9 || exit 0

  touch "$LOG_FILE"
  chmod 644 "$LOG_FILE" >/dev/null 2>&1 || true

  local failed=0
  for port in "${PORTS[@]}"; do
    if ! port_listening "$port"; then
      log "port $port is not listening"
      failed=1
    fi
  done

  if ! http_ok "http://$HOST:8080/api/animes?limit=1"; then
    log "backend http health failed"
    failed=1
  fi

  if ! http_ok "http://$HOST:9999/status"; then
    log "deploy http health failed"
    failed=1
  fi

  if [ "$failed" -eq 1 ]; then
    fix_limits
    restart_services
    sleep 5
    for port in "${PORTS[@]}"; do
      if port_listening "$port"; then
        log "port $port recovered"
      else
        log "port $port still down"
      fi
    done
  else
    log "all ports healthy"
  fi
}

main "$@"
