#!/usr/bin/env bash
set -euo pipefail
for pidfile in /tmp/ara_frontend_api.pid; do
  if [[ -f "$pidfile" ]]; then
    pid=$(cat "$pidfile")
    kill "$pid" 2>/dev/null || true
    rm -f "$pidfile"
  fi
done
pkill -f 'frontend/api_server.py' 2>/dev/null || true
