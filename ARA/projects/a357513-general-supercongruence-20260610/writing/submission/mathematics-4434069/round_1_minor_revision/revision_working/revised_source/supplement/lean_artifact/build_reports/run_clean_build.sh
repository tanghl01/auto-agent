#!/usr/bin/env bash
set -uo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
package_root="$(cd -- "${script_dir}/.." && pwd)"
source_archive="${package_root}/a357513_lean_support.v1.zip"
audit_driver="${package_root}/AxiomAudit.lean"
log_path="${script_dir}/CLEAN_BUILD_LOG.txt"
task_tmp="$(mktemp -d)"
project_dir="${task_tmp}/a357513_general_supercongruence"
module_name='AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«04_general_supercongruence_zmod_cast»'
overall_status=0

cleanup() {
  if [[ "${task_tmp}" == /tmp/tmp.* && -d "${task_tmp}" ]]; then
    find "${task_tmp}" -depth -delete
  fi
}
trap cleanup EXIT

: > "${log_path}"
exec > >(tee -a "${log_path}") 2>&1

run_step() {
  local label="$1"
  shift
  local started finished status
  started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf '\n===== %s =====\n' "${label}"
  printf 'START_UTC: %s\n' "${started}"
  printf 'COMMAND:'
  printf ' %q' "$@"
  printf '\n'
  set +e
  "$@"
  status=$?
  set -e
  finished="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf 'END_UTC: %s\n' "${finished}"
  printf 'EXIT_STATUS: %s\n' "${status}"
  if (( status != 0 && overall_status == 0 )); then
    overall_status="${status}"
  fi
}

set -e
printf 'ARA CLEAN-EXTRACTION LEAN BUILD LOG\n'
printf 'GENERATED_UTC: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf 'SOURCE_ARCHIVE: a357513_lean_support.v1.zip\n'
printf 'SOURCE_ARCHIVE_SHA256: %s\n' "$(sha256sum "${source_archive}" | awk '{print $1}')"
printf 'TARGET_MODULE: %s\n' "${module_name}"
printf 'RESOURCE_LIMITS: timeout=600s, address_space=22000000000_bytes, LEAN_NUM_THREADS=1, OMP_NUM_THREADS=1\n'

unzip -q "${source_archive}" -d "${task_tmp}"
cp "${audit_driver}" "${task_tmp}/AxiomAudit.lean"
printf 'EXTRACTED_FILE_COUNT: %s\n' "$(find "${project_dir}" -type f | wc -l)"
if find "${project_dir}" -type d -name .lake -print -quit | grep -q .; then
  printf 'PRE_BUILD_LAKE_CACHE: present\n'
  overall_status=1
else
  printf 'PRE_BUILD_LAKE_CACHE: absent\n'
fi

cd "${project_dir}"
run_step 'Lean version' lean --version
run_step 'Lake version' lake --version
run_step 'Dependency cache retrieval' lake exe cache get
run_step 'Target module clean build' \
  timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build "${module_name}"
run_step 'Paper-facing axiom audit' lake env lean ../AxiomAudit.lean

printf '\n===== OVERALL RESULT =====\n'
printf 'OVERALL_EXIT_STATUS: %s\n' "${overall_status}"
if (( overall_status == 0 )); then
  printf 'OVERALL_STATUS: PASSED\n'
else
  printf 'OVERALL_STATUS: FAILED\n'
fi
exit "${overall_status}"
