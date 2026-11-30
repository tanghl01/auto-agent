#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
runtime_dir=${ARA_RUNTIME_DIR:-"$PWD/.ara-runtime"}
printf 'API PID: '; cat "$runtime_dir/api.pid" 2>/dev/null || echo not-running
curl -s -o /dev/null -w 'HTTP %{http_code}\n' "http://127.0.0.1:${ARA_API_PORT:-8000}/api/status"
