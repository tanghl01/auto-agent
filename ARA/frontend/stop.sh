#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
runtime_dir=${ARA_RUNTIME_DIR:-"$PWD/.ara-runtime"}
pidfile="$runtime_dir/api.pid"
[[ -f "$pidfile" ]] || exit 0
pid=$(cat "$pidfile")
if [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/cmdline" ]]; then
  if [[ $(readlink "/proc/$pid/cwd") == "$PWD" ]] && tr '\0' '\n' < "/proc/$pid/cmdline" | grep -Fxq frontend.api_server; then
    kill "$pid"
    for ((i=0; i<50; i++)); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.1
    done
  fi
fi
rm -f "$pidfile"
