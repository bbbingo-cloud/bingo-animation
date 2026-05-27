#!/usr/bin/env bash
# Mac端部署脚本
# 用法: ./deploy.sh [backend|frontend|all]
set -e

TARGET=${1:-all}
VM=10.42.78.235
PORT=9999
SECRET=kunpeng2026
PROJ="$(cd "$(dirname "$0")" && pwd)"

echo ">>> Deploy: $TARGET → $VM:$PORT"

case "$TARGET" in
  frontend)
    echo "Building frontend..."
    cd "$PROJ/frontend" && npm run build --silent
    cd "$PROJ/frontend/dist"
    tar czf /tmp/deploy.tar.gz .
    ;;
  backend)
    cd "$PROJ/backend/app"
    tar czf /tmp/deploy.tar.gz .
    ;;
  all)
    echo "Building frontend..."
    cd "$PROJ/frontend" && npm run build --silent
    cd "$PROJ"
    tar czf /tmp/deploy.tar.gz backend/app/ frontend/dist/
    TARGET=all
    ;;
  *)
    echo "Usage: $0 [backend|frontend|all]"
    exit 1
    ;;
esac

SIZE=$(du -sh /tmp/deploy.tar.gz | cut -f1)
echo "Packed: $SIZE → uploading..."

RESP=$(curl -s -X POST \
  "http://$VM:$PORT/deploy/$TARGET?secret=$SECRET" \
  -H "Content-Type: application/octet-stream" \
  --data-binary @/tmp/deploy.tar.gz \
  --max-time 180)

echo "Server: $RESP"
echo "Done. http://$VM:8080"
