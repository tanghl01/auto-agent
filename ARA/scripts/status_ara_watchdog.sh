#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PIDFILE="$ROOT/.monitor/watchdog.pid"
OUTFILE="$ROOT/.monitor/watchdog.out"
STATEFILE="$ROOT/.monitor/watchdog_state.json"
RUNNING=0
if [[ -f "$PIDFILE" ]]; then
  PID="$(cat "$PIDFILE")"
  if kill -0 "$PID" 2>/dev/null; then
    RUNNING=1
    echo "watchdog running: pid $PID"
  else
    rm -f "$PIDFILE"
    echo "watchdog not running"
  fi
else
  echo "watchdog not running"
fi
if [[ -f "$STATEFILE" ]]; then
  echo "state: $STATEFILE"
fi
if [[ -f "$OUTFILE" ]]; then
  echo "--- tail $OUTFILE ---"
  tail -n 40 "$OUTFILE"
fi
exit 0
