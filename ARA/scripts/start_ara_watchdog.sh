#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PIDFILE="$ROOT/.monitor/watchdog.pid"
OUTFILE="$ROOT/.monitor/watchdog.out"
mkdir -p "$ROOT/.monitor"
if [[ -f "$PIDFILE" ]]; then
  OLD_PID="$(cat "$PIDFILE")"
  if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "watchdog already running: pid $OLD_PID"
    exit 0
  fi
  rm -f "$PIDFILE"
fi
setsid -f bash -lc "cd '$ROOT' && exec python3 -u '$ROOT/scripts/monitor_ara.py' \"\$@\" </dev/null >>'$OUTFILE' 2>&1" _ "$@"
sleep 1
PID="$(pgrep -fo "python3 -u $ROOT/scripts/monitor_ara.py")"
if [[ -z "$PID" ]]; then
  echo "failed to start watchdog"
  exit 1
fi
echo "$PID" > "$PIDFILE"
echo "started watchdog pid $PID"
echo "log: $OUTFILE"
