#!/usr/bin/env bash
set -euo pipefail

archive_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$archive_root"

sha256sum -c MANIFEST.sha256

python_bin="${OPG1757_PYTHON:-python3}"
"$python_bin" -c 'import sys; raise SystemExit(0 if sys.version_info[:3] == (3, 12, 3) else "CPython 3.12.3 is required")'

venv_dir="$archive_root/.venv-replay-v1.1.0"
result_dir="$archive_root/.replay-results-v1.1.0"
"$python_bin" -m venv "$venv_dir"
"$venv_dir/bin/python" -m pip --disable-pip-version-check install \
  -r "$archive_root/environment/requirements.txt"
mkdir -p "$result_dir"

(
  cd "$archive_root/code/q1_reduction"
  "$venv_dir/bin/python" -m pytest -q \
    --junitxml="$result_dir/reduction.xml"
)
(
  cd "$archive_root/code/final_opg1757"
  "$venv_dir/bin/python" -m pytest -q \
    --junitxml="$result_dir/endpoints.xml"
)
"$venv_dir/bin/python" "$archive_root/claim_audit.py" \
  > "$result_dir/claim-audit.json"

"$venv_dir/bin/python" - "$result_dir" <<'PY'
import json
import pathlib
import sys
import xml.etree.ElementTree as ET

result_dir = pathlib.Path(sys.argv[1])
expected = {"reduction.xml": 5, "endpoints.xml": 42}
observed = {}
for name, expected_tests in expected.items():
    root = ET.parse(result_dir / name).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = sum(int(suite.attrib.get("tests", "0")) for suite in suites)
    failures = sum(int(suite.attrib.get("failures", "0")) for suite in suites)
    errors = sum(int(suite.attrib.get("errors", "0")) for suite in suites)
    skipped = sum(int(suite.attrib.get("skipped", "0")) for suite in suites)
    if (tests, failures, errors, skipped) != (expected_tests, 0, 0, 0):
        raise SystemExit(
            f"unexpected replay result for {name}: "
            f"tests={tests}, failures={failures}, errors={errors}, skipped={skipped}"
        )
    observed[name] = tests

claim_audit = json.loads((result_dir / "claim-audit.json").read_text())
if (
    claim_audit.get("status") != "PASS"
    or claim_audit.get("manifest") != "PASS"
    or claim_audit.get("claim_count") != 19
):
    raise SystemExit(f"unexpected claim audit result: {claim_audit}")

print(
    json.dumps(
        {
            "schema": "ara.opg1757.replay.v1",
            "version": "1.1.0",
            "status": "PASS",
            "manifest": "PASS",
            "reduction_tests": observed["reduction.xml"],
            "endpoint_tests": observed["endpoints.xml"],
            "total_tests": sum(observed.values()),
            "claim_audit": "PASS",
            "claim_count": claim_audit["claim_count"],
        },
        sort_keys=True,
    )
)
PY
