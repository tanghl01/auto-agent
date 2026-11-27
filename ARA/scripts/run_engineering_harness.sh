#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ARA_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
HARNESS_ROOT="${ENGINEERING_HARNESS_ROOT:-/home/biostar/work/projects/engineering-harness}"
HARNESS_SRC="${HARNESS_ROOT}/src"

if [[ ! -d "${HARNESS_SRC}/engineering_harness" ]]; then
  echo "engineering harness package not found at: ${HARNESS_SRC}/engineering_harness" >&2
  echo "Set ENGINEERING_HARNESS_ROOT to the sibling engineering-harness repository." >&2
  exit 2
fi

export PYTHONPATH="${HARNESS_SRC}${PYTHONPATH:+:${PYTHONPATH}}"
export PYTHONDONTWRITEBYTECODE=1

has_project_root=0
for arg in "$@"; do
  if [[ "${arg}" == "--project-root" || "${arg}" == --project-root=* ]]; then
    has_project_root=1
    break
  fi
done

args=("$@")
if [[ "$#" -gt 0 && "${has_project_root}" -eq 0 ]]; then
  case "$1" in
    init|plan-goal|status|operator-console|validate|next|run|advance|frontend-tasks|plan-spec|spec-backlog|self-iterate|pause|resume|cancel|approvals|approve|drive)
      args=("$1" "--project-root" "${ARA_ROOT}" "${@:2}")
      ;;
  esac
fi

exec python3 -m engineering_harness.cli "${args[@]}"
