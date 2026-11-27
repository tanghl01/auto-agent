#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PIDFILE="$ROOT/.monitor/watchdog.pid"
if [[ ! -f "$PIDFILE" ]]; then
  echo "watchdog not running"
  exit 0
fi
PID="$(cat "$PIDFILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "stopped watchdog pid $PID"
else
  echo "stale pid file: $PID"
fi
rm -f "$PIDFILE"
