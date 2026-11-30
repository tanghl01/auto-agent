#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
runtime_dir=${ARA_RUNTIME_DIR:-"$PWD/.ara-runtime"}
export ARA_RUNTIME_DIR="$runtime_dir"
mkdir -p "$runtime_dir"
if [[ -f "$runtime_dir/api.pid" ]]; then
  bash frontend/stop.sh
fi
if [[ ! -x frontend/.venv/bin/python ]]; then
  python3 -m venv frontend/.venv
fi
frontend/.venv/bin/python -m pip install -q -r frontend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
nohup frontend/.venv/bin/python -m frontend.api_server > "$runtime_dir/api.log" 2>&1 </dev/null &
pid=$!
echo "$pid" > "$runtime_dir/api.pid"
port=${ARA_API_PORT:-8000}
for ((i=0; i<30; i++)); do
  kill -0 "$pid" 2>/dev/null || break
  status=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/" || true)
  if [[ "$status" == 200 || "$status" == 401 ]]; then
    echo "ARA is listening at http://127.0.0.1:$port"
    exit 0
  fi
  sleep 1
done
echo "ARA did not start. See $runtime_dir/api.log" >&2
exit 1
