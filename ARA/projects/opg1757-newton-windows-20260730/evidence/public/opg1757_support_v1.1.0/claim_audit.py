#!/usr/bin/env python3
"""Claim-oriented exact replay for the finite endpoint certificates."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "CLAIM_SCHEMA.json"
MANIFEST_PATH = ROOT / "MANIFEST.sha256"

TEST_GROUPS = {
    "bottom_layer_3": [
        "code/final_opg1757/third_layer_2026-07-30/"
        "test_verify_third_active_newton.py"
    ],
    "bottom_layer_4": [
        "code/final_opg1757/fourth_layer_2026-07-30/"
        "test_verify_fourth_active_newton.py"
    ],
    "bottom_layer_5": [
        "code/final_opg1757/fifth_layer_2026-07-30/"
        "test_verify_fifth_active_newton.py"
    ],
    "bottom_layer_6": [
        "code/final_opg1757/sixth_layer_2026-07-30/"
        "test_verify_sixth_active_newton.py"
    ],
    "bottom_layer_7": [
        "code/final_opg1757/seventh_layer_2026-07-30/"
        "test_verify_seventh_active_newton.py"
    ],
    "top_depths_0_through_8": [
        "code/final_opg1757/top_newton_tail_2026-07-30/"
        "test_verify_top_nine_newton_tail.py",
        "code/final_opg1757/top_newton_tail_2026-07-30/"
        "test_independent_verify_top_nine.py",
    ],
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_manifest() -> int:
    checked = 0
    for raw_line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines():
        expected, relative = raw_line.split("  ", 1)
        candidate = (ROOT / relative).resolve()
        candidate.relative_to(ROOT)
        if not candidate.is_file():
            raise RuntimeError(f"manifest file missing: {relative}")
        observed = sha256(candidate)
        if observed != expected:
            raise RuntimeError(
                f"manifest mismatch: {relative}: {observed} != {expected}"
            )
        checked += 1
    return checked


def run_group(group_id: str, paths: list[str]) -> dict[str, object]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        *paths,
    ]
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(
            f"{group_id} failed with exit code {completed.returncode}:\n"
            f"{completed.stdout[-4000:]}"
        )
    return {
        "group": group_id,
        "status": "PASS",
        "targets": paths,
        "pytest_summary": completed.stdout.strip().splitlines()[-1],
    }


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    if schema.get("schema") != "ara.opg1757.claim-map.v1":
        raise RuntimeError("unexpected claim schema")
    manifest_files = validate_manifest()
    groups = [run_group(group_id, paths) for group_id, paths in TEST_GROUPS.items()]
    passed_groups = {entry["group"] for entry in groups}
    claim_results = []
    for claim in schema["claims"]:
        group = (
            "top_depths_0_through_8"
            if claim["id"].startswith("top_depth_")
            else claim["id"].rsplit("_", 1)[0]
        )
        status = "PASS" if group in passed_groups else "FAIL"
        claim_results.append(
            {
                "id": claim["id"],
                "status": status,
                "identity": claim["identity"],
                "stable_range": claim["stable_range"],
                "residual_set": claim["residual_set"],
                "proof_source": claim["proof_source"],
                "verifier": claim["verifier"],
                "independent_verifier": claim.get("independent_verifier"),
                "certificate_output": claim.get(
                    "certificate_output",
                    schema["verification_contract"]["bottom_output"],
                ),
            }
        )
    result = {
        "schema": "ara.opg1757.claim-audit.v1",
        "version": schema["version"],
        "status": (
            "PASS"
            if all(entry["status"] == "PASS" for entry in claim_results)
            else "FAIL"
        ),
        "manifest": "PASS",
        "manifest_files": manifest_files,
        "claim_count": len(claim_results),
        "verification_contract": schema["verification_contract"],
        "claims": claim_results,
        "test_groups": groups,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
