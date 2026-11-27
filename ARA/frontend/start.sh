#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ARA_ROOT=$(cd .. && pwd)
export PYTHONPATH="${ARA_ROOT}${PYTHONPATH:+:${PYTHONPATH}}"
python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
npm install
npm run build
if [[ -f /tmp/ara_frontend_api.pid ]]; then
  previous_pid=$(cat /tmp/ara_frontend_api.pid 2>/dev/null || true)
  if [[ -n "${previous_pid}" ]] && kill -0 "${previous_pid}" 2>/dev/null; then
    kill "${previous_pid}"
  fi
fi
while read -r existing_pid; do
  [[ -n "${existing_pid}" ]] && kill "${existing_pid}" 2>/dev/null || true
done < <(pgrep -f "${ARA_ROOT}/frontend/.venv/bin/python ${ARA_ROOT}/frontend/api_server.py" || true)
nohup "${ARA_ROOT}/frontend/.venv/bin/python" "${ARA_ROOT}/frontend/api_server.py" > /tmp/ara_frontend_api.log 2>&1 &
echo $! > /tmp/ara_frontend_api.pid
echo "API: http://localhost:8000"
echo "WEB: http://localhost:8000"
