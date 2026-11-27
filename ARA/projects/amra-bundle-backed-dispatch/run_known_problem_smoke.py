"""Deterministic local AMRA known-problem smoke producer for ARA tests.

This fallback is used only when a sibling AMRA repository is not available.
It writes the ARA result-bundle handoff shape directly and does not import
AMRA internals, use the network, or call a model backend.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


CREATED_AT = "2026-05-19T00:00:00Z"


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_bundle(out: Path, *, problem: str, max_seconds: int) -> dict[str, object]:
    out.mkdir(parents=True, exist_ok=True)
    declaration = "AMRA.KnownProblemSmoke.imo_2025_p1_fixture_identity"
    statement = "theorem imo_2025_p1_fixture_identity (n : Nat) : n = n"

    _write_json(
        out / "bundle_manifest.json",
        {
            "schema_version": "ara.result_bundle.v1",
            "bundle_type": "amra_result_bundle",
            "domain": "formal_math",
            "created_at": CREATED_AT,
            "producer": "amra-local-bundle-backed-dispatch",
            "problem_id": problem,
        },
    )
    _write_json(
        out / "artifact_manifest.json",
        {
            "artifacts": [
                {
                    "artifact_id": "verified_declarations",
                    "path": "verified_declarations.json",
                    "kind": "formal_source",
                    "description": "Lean verified declarations for the known-problem smoke.",
                },
                {
                    "artifact_id": "lean_build_report",
                    "path": "lean_build_report.json",
                    "kind": "verification_log",
                    "description": "Deterministic Lean build report for the known-problem smoke.",
                },
                {
                    "artifact_id": "theorem_statement",
                    "path": "theorem_statement.md",
                    "kind": "theorem_statement",
                    "description": "Known-problem theorem statement.",
                },
            ]
        },
    )
    _write_json(
        out / "claims.json",
        {
            "claims": [
                {
                    "claim_id": "amra-known-problem-smoke-lean-verified",
                    "claim": f"AMRA Lean verified declaration `{declaration}` for known problem `{problem}`.",
                    "status": "verified",
                    "verification_status": "lean_verified",
                    "supported_by": ["verified_declarations", "lean_build_report"],
                    "limitations": [
                        "This is a bounded deterministic known-problem smoke, not a full AMRA campaign.",
                        f"Verified statement: {statement}",
                    ],
                }
            ]
        },
    )
    _write_json(
        out / "verified_declarations.json",
        {
            "schema_version": "amra.verified_declarations.v1",
            "problem_id": problem,
            "declarations": [
                {
                    "full_name": declaration,
                    "name": "imo_2025_p1_fixture_identity",
                    "kind": "theorem",
                    "statement": statement,
                    "status": "lean_verified",
                    "lean_verified": True,
                    "verification_basis": "deterministic_fixture",
                }
            ],
        },
    )
    _write_json(
        out / "lean_build_report.json",
        {
            "schema_version": "amra.lean_build_report.v1",
            "status": "passed",
            "verification_status": "verified",
            "returncode": 0,
            "sorry_count": 0,
            "forbidden_placeholder_counts": {"admit": 0, "axiom": 0, "opaque": 0, "sorry": 0},
            "summary": "Deterministic fallback fixture verified the reflexivity declaration.",
        },
    )
    _write_json(
        out / "known_problem_smoke_report.json",
        {
            "schema_version": "amra.known_problem_smoke.v1",
            "problem_id": problem,
            "status": "verified",
            "backend": "ara_local_deterministic_fixture",
            "llm_calls": 0,
            "max_seconds": max_seconds,
            "bundle_dir": str(out),
        },
    )
    _write_text(
        out / "theorem_statement.md",
        f"# AMRA Known-Problem Smoke\n\nProblem `{problem}` fixture statement:\n\n```lean\n{statement}\n```\n",
    )
    _write_text(
        out / "drafting_brief.md",
        "Use only the Lean verified declaration claim. Treat this run as a bounded deterministic smoke.\n",
    )
    _write_text(
        out / "limitations.md",
        "This fallback proves only a deterministic reflexivity fixture and is not a full theorem campaign.\n",
    )
    return {
        "schema_version": "amra.known_problem_smoke.v1",
        "problem_id": problem,
        "status": "verified",
        "backend": "ara_local_deterministic_fixture",
        "llm_calls": 0,
        "bundle_dir": str(out),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?", default="run-known-problem-smoke")
    parser.add_argument("--problem", default="imo_2025_p1")
    parser.add_argument("--max-seconds", type=int, default=60)
    parser.add_argument("--out", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.command != "run-known-problem-smoke":
        parser.error(f"unknown command: {args.command}")

    payload = write_bundle(Path(args.out).expanduser().resolve(), problem=args.problem, max_seconds=args.max_seconds)
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
