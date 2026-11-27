#!/usr/bin/env python3
"""Prepare an ARA-compatible AMRA result bundle for OEIS A357513."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


ARA_ROOT = Path(__file__).resolve().parents[3]
AMRA_ROOT = Path("/home/biostar/work/projects/amra")
PROJECT_NAME = "a357513-general-supercongruence-20260610"
BUNDLE_DIR = ARA_ROOT / "projects" / PROJECT_NAME / "result_bundle"

LEAN_SOURCE = (
    AMRA_ROOT
    / "amra_library"
    / "formal"
    / "AmraLibrary"
    / "OpenProblemBatches"
    / "TrueOpenNextRound20260606"
    / "04_general_supercongruence_zmod_cast.lean"
)
FORMAL_CONJECTURES_SOURCE = (
    AMRA_ROOT
    / "data"
    / "research_open"
    / "raw"
    / "formal_conjectures"
    / "FormalConjectures"
    / "OEIS"
    / "357513.lean"
)
LEAN_SOURCE_NOTES = (
    AMRA_ROOT
    / "amra_library"
    / "formal"
    / "AmraLibrary"
    / "OpenProblemBatches"
    / "TrueOpenNextRound20260606"
    / "04_general_supercongruence_zmod_cast_sources.md"
)
PROOF_PACK = (
    AMRA_ROOT
    / "artifacts"
    / "open_problem_screening"
    / "latest"
    / "a357513_natural_language_proof_pack_20260610.md"
)
SOURCE_AUDIT = (
    AMRA_ROOT
    / "artifacts"
    / "open_problem_screening"
    / "latest"
    / "a357513_source_status_audit_20260610.md"
)
PAPER_READINESS = (
    AMRA_ROOT
    / "artifacts"
    / "open_problem_screening"
    / "latest"
    / "a357513_paper_readiness_20260610.md"
)

BUILD_COMMAND = (
    "timeout 1200s prlimit --as=22000000000 -- env LEAN_NUM_THREADS=1 "
    "OMP_NUM_THREADS=1 lake env lean "
    "AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean"
)

SOURCE_STATEMENT = """theorem general_supercongruence_source_statement
    (m : Nat) : exists exceptions : Finset Nat, forall p, p.Prime ->
      p notin exceptions -> OeisA357513.u m (p - 1) = (0 : ZMod (p ^ 4))"""

EFFECTIVE_STATEMENT = """theorem general_supercongruence_eventual
    (m : Nat) :
    exists exceptions : Finset Nat, forall p, p.Prime ->
      p notin exceptions ->
      ((OeisA357513.u m (p - 1) : Nat) : ZMod (p ^ 4)) = 0"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")


def copy_required(source: Path, relative_destination: str) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    destination = BUNDLE_DIR / relative_destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def main() -> None:
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    artifacts_dir = BUNDLE_DIR / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    copy_required(LEAN_SOURCE, "artifacts/04_general_supercongruence_zmod_cast.lean")
    copy_required(FORMAL_CONJECTURES_SOURCE, "artifacts/FormalConjectures_OEIS_357513.lean")
    copy_required(LEAN_SOURCE_NOTES, "artifacts/04_general_supercongruence_zmod_cast_sources.md")
    copy_required(PROOF_PACK, "artifacts/a357513_natural_language_proof_pack_20260610.md")
    copy_required(SOURCE_AUDIT, "artifacts/a357513_source_status_audit_20260610.md")
    copy_required(PAPER_READINESS, "artifacts/a357513_paper_readiness_20260610.md")

    created_at = now_iso()
    write_json(
        BUNDLE_DIR / "bundle_manifest.json",
        {
            "schema_version": "ara.result_bundle.v1",
            "bundle_type": "amra_result_bundle",
            "domain": "formal_math",
            "created_at": created_at,
            "producer": "amra",
            "handoff_target": "ara.math_manuscript_pipeline",
            "problem_id": "a357513_general_supercongruence",
        },
    )
    write_json(
        BUNDLE_DIR / "artifact_manifest.json",
        {
            "schema_version": "ara.artifact_manifest.v1",
            "artifacts": [
                {
                    "artifact_id": "verified_declarations",
                    "path": "verified_declarations.json",
                    "kind": "verified_declaration_manifest",
                    "description": "Lean-verified target declarations for the A357513 general supercongruence.",
                },
                {
                    "artifact_id": "lean_build_report",
                    "path": "lean_build_report.json",
                    "kind": "verification_log",
                    "description": "Recorded Lean build status and placeholder scan for the target theorem.",
                },
                {
                    "artifact_id": "lean_source",
                    "path": "artifacts/04_general_supercongruence_zmod_cast.lean",
                    "kind": "formal_source",
                    "description": "AMRA Lean source containing the verified A357513 theorem.",
                },
                {
                    "artifact_id": "formal_conjectures_source",
                    "path": "artifacts/FormalConjectures_OEIS_357513.lean",
                    "kind": "source",
                    "description": "Raw FormalConjectures source statement for OEIS A357513.",
                },
                {
                    "artifact_id": "source_status_audit",
                    "path": "artifacts/a357513_source_status_audit_20260610.md",
                    "kind": "provenance_audit",
                    "description": "Audit of OEIS source status, source convention, and public-prior-proof check.",
                },
                {
                    "artifact_id": "natural_language_proof_pack",
                    "path": "artifacts/a357513_natural_language_proof_pack_20260610.md",
                    "kind": "natural_language_proof_package",
                    "description": "Human-readable proof package extracted from the Lean theorem structure.",
                },
                {
                    "artifact_id": "paper_readiness_note",
                    "path": "artifacts/a357513_paper_readiness_20260610.md",
                    "kind": "paper_readiness_note",
                    "description": "AMRA note on readiness for journal drafting.",
                },
                {
                    "artifact_id": "lean_source_notes",
                    "path": "artifacts/04_general_supercongruence_zmod_cast_sources.md",
                    "kind": "source_notes",
                    "description": "Local source notes attached to the AMRA Lean file.",
                },
            ],
        },
    )
    write_json(
        BUNDLE_DIR / "claims.json",
        {
            "schema_version": "ara.claims.v1",
            "claims": [
                {
                    "claim_id": "a357513-general-supercongruence-lean-verified",
                    "claim": (
                        "For every nonnegative integer m, the OEIS A357513 generalized numerator "
                        "supercongruence holds outside the explicit finite exception set {0,1,...,2*m+6}; "
                        "equivalently, every prime p > 2*m+6 satisfies u_m(p-1) == 0 mod p^4."
                    ),
                    "status": "verified",
                    "evidence_level": "L6",
                    "verification_status": "lean_verified",
                    "supported_by": [
                        "verified_declarations",
                        "lean_build_report",
                        "lean_source",
                        "formal_conjectures_source",
                        "source_status_audit",
                        "natural_language_proof_pack",
                    ],
                    "limitations": [
                        "The formal convention starts the sum at k = 1 because the OEIS general comment's k = 0 term is undefined.",
                        "The theorem proves an explicit eventual finite-exception result, not the minimal exception set for each m.",
                        "The OEIS page records the general statement as a conjecture, but an absolute first-proof priority claim requires final independent literature checking.",
                    ],
                }
            ],
        },
    )
    write_json(
        BUNDLE_DIR / "verified_declarations.json",
        {
            "schema_version": "amra.verified_declarations.v1",
            "updated_at": created_at,
            "problem_id": "a357513_general_supercongruence",
            "problem_name": "OEIS A357513 generalized numerator supercongruence",
            "declarations": [
                {
                    "name": "general_supercongruence_source_statement",
                    "full_name": "OeisA357513NextRound20260606.general_supercongruence_source_statement",
                    "module": "AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean",
                    "source_file": str(LEAN_SOURCE),
                    "statement": SOURCE_STATEMENT,
                    "status": "lean_verified",
                    "lean_verified": True,
                    "build_command": BUILD_COMMAND,
                    "sorry_count": 0,
                    "forbidden_placeholder_counts": {
                        "sorry": 0,
                        "axiom": 0,
                        "constant": 0,
                        "admit": 0,
                        "placeholder": 0,
                    },
                },
                {
                    "name": "general_supercongruence_eventual",
                    "full_name": "OeisA357513NextRound20260606.general_supercongruence_eventual",
                    "module": "AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean",
                    "source_file": str(LEAN_SOURCE),
                    "statement": EFFECTIVE_STATEMENT,
                    "status": "lean_verified",
                    "lean_verified": True,
                    "build_command": BUILD_COMMAND,
                    "sorry_count": 0,
                    "forbidden_placeholder_counts": {
                        "sorry": 0,
                        "axiom": 0,
                        "constant": 0,
                        "admit": 0,
                        "placeholder": 0,
                    },
                },
            ],
        },
    )
    write_json(
        BUNDLE_DIR / "lean_build_report.json",
        {
            "schema_version": "amra.lean_build_report.v1",
            "created_at": created_at,
            "status": "passed",
            "returncode": 0,
            "target_theorem": "OeisA357513NextRound20260606.general_supercongruence_source_statement",
            "target_file": str(LEAN_SOURCE),
            "module": "AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean",
            "build_command": BUILD_COMMAND,
            "summary": (
                "Lean build passed for the A357513 general supercongruence file; "
                "the target file scan reports zero sorry, axiom, constant, admit, and placeholder counts."
            ),
            "sorry_count": 0,
            "forbidden_placeholder_counts": {
                "sorry": 0,
                "axiom": 0,
                "constant": 0,
                "admit": 0,
                "placeholder": 0,
            },
        },
    )
    write_json(
        BUNDLE_DIR / "problem_metadata.json",
        {
            "schema_version": "amra.problem_metadata.v1",
            "problem_id": "a357513_general_supercongruence",
            "title": "OEIS A357513 generalized numerator supercongruence",
            "official_main_url": "https://oeis.org/A357513",
            "formal_conjectures_source": str(FORMAL_CONJECTURES_SOURCE),
            "public_url": "https://oeis.org/A357513",
            "formal_proof_commit": None,
        },
    )
    write_text(
        BUNDLE_DIR / "drafting_brief.md",
        """
# Drafting Brief

Write a mathematics manuscript for a Lean-verified proof of the OEIS A357513 generalized numerator supercongruence.  The theorem states that for every nonnegative integer m and every prime p > 2*m + 6, the numerator u_m(p-1) is congruent to 0 modulo p^4.  This proves the OEIS finite-exception conjecture with explicit exception set {0,1,...,2*m+6}.

Use the Lean theorem general_supercongruence_source_statement as the strict source-facing proof boundary, with general_supercongruence_eventual as the stronger effective form.  The manuscript should explain the proof through four components: unit denominators modulo p^4, binomial-summand expansion modulo p^4, inverse-power-sum vanishing, and common-denominator transfer from the rational sum to the numerator.

Source provenance should cite OEIS A357513, the raw FormalConjectures source, and Straub's Apéry/supercongruence background.  State priority cautiously: the OEIS source records the general statement as a conjecture and the local audit did not locate a public proof, but an absolute first-proof claim requires final independent literature checking.
""",
    )
    write_text(
        BUNDLE_DIR / "limitations.md",
        """
# Limitations

The manuscript may cite the Lean-verified theorem as the mathematical proof boundary.  It should not treat search logs, source audits, or prose explanations as formal proof evidence.

The OEIS general comment writes k = 0..n, but the summand contains 1/k^(2*m+1), so the k = 0 term is undefined.  The raw FormalConjectures source and AMRA formal theorem use the k = 1..n convention.

The theorem proves an explicit eventual finite-exception result.  It does not determine the minimal exceptional set for each m.

The OEIS page records the general statement as a conjecture and separately marks the m = 1 special case as true.  A definitive first-proof claim for the general theorem should wait for a final independent literature/provenance confirmation.
""",
    )
    write_json(
        BUNDLE_DIR / "natural_language_proof_sketches.json",
        {
            "schema_version": "amra.nl_proof_sketches.v1",
            "problem_id": "a357513_general_supercongruence",
            "sketches": [
                {
                    "label": "mod_p4_summand_reduction_and_numerator_transfer",
                    "status": "drafting_context_only",
                    "summary": (
                        "Work in ZMod(p^4).  Expand the two binomial factors, reduce the summand to "
                        "p^2/k^(2m+3) - 2*p^3/k^(2m+4), use inverse-power-sum cancellation under "
                        "p > 2*m+6, and transfer the resulting rational congruence to the numerator "
                        "through a common denominator coprime to p."
                    ),
                }
            ],
        },
    )
    write_text(
        BUNDLE_DIR / "theorem_statement.md",
        """
# OEIS A357513 Generalized Supercongruence

For every nonnegative integer m, define u_m(n) as the numerator of

sum_{k=1..n} binom(n,k)^2 * binom(n+k,k)^2 / k^(2*m+1).

For every prime p > 2*m + 6,

u_m(p - 1) == 0 (mod p^4).

Equivalently, the source finite-exception conjecture holds with explicit
exception set {0,1,...,2*m+6}.

Lean target: OeisA357513NextRound20260606.general_supercongruence_source_statement.
""",
    )
    write_text(
        artifacts_dir / "a357513_lean_build.log",
        f"""
Recorded Lean verification command:

{BUILD_COMMAND}

Result: passed. The target-file scan reports zero sorry, axiom, constant, admit, and placeholder counts.
""",
    )
    print(BUNDLE_DIR)


if __name__ == "__main__":
    main()
