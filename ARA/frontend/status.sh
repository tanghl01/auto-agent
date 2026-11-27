#!/usr/bin/env bash
set -euo pipefail
printf 'API PID: '; cat /tmp/ara_frontend_api.pid 2>/dev/null || echo not-running
curl -fsS http://localhost:8000/api/status >/dev/null && echo 'API OK' || echo 'API FAIL'
curl -fsS http://localhost:8000 >/dev/null && echo 'WEB OK' || echo 'WEB FAIL'
