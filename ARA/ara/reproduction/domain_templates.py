"""Domain-specific deterministic reproduction templates."""

from __future__ import annotations

import math
from typing import Any


SUPPORTED_DOMAIN_TEMPLATES = {
    "abra.replay_evidence.v1": "ABRA fork replay evidence bundle",
    "amra.lean_proof.v1": "AMRA Lean/proof bundle",
    "aira.benchmark.v1": "AIRA benchmark bundle",
}

_PASS_STATUSES = {"pass", "passed", "replayed", "reproduced", "confirmed", "verified", "lean_verified"}
_DISABLED_LIVE_MODES = {"disabled", "fixture", "fixture_only", "local_fixture", "none", "offline"}
_VERIFIED_LEAN_STATUSES = {"lean_verified", "formal_verified", "verified", "formalized"}


def validate_domain_template_specs(
    payload: dict[str, Any],
    *,
    artifact_refs: set[str],
    errors: list[str],
) -> list[dict[str, Any]]:
    """Validate optional domain template declarations in expected_results.json."""

    raw_templates = payload.get("domain_templates", [])
    if raw_templates is None:
        return []
    if not isinstance(raw_templates, list):
        errors.append("expected_results.json field `domain_templates` must be a list.")
        return []

    summaries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw_templates):
        prefix = f"expected_results.json domain_templates[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        result_id = _string_token(item, "result_id", "id")
        artifact_id = _string_token(item, "artifact_id", "artifact")
        template = _string_token(item, "template", "domain_template")
        optional = item.get("optional", False)

        if not result_id:
            errors.append(f"{prefix}.result_id is required and must be a non-empty string.")
        elif result_id in seen_ids:
            errors.append(f"{prefix}.result_id duplicates an earlier domain template id: {result_id}")
        seen_ids.add(result_id)

        if not artifact_id:
            errors.append(f"{prefix}.artifact_id is required and must be a non-empty string.")
        elif artifact_id not in artifact_refs:
            errors.append(f"{prefix}.artifact_id references an undeclared artifact: {artifact_id}")

        if not template:
            errors.append(f"{prefix}.template is required and must be a non-empty string.")
        elif template not in SUPPORTED_DOMAIN_TEMPLATES:
            errors.append(f"{prefix}.template must be one of {sorted(SUPPORTED_DOMAIN_TEMPLATES)}.")

        if "optional" in item and not isinstance(optional, bool):
            errors.append(f"{prefix}.optional must be a boolean when present.")
        if "minimum_improvement" in item and not _is_number(item["minimum_improvement"]):
            errors.append(f"{prefix}.minimum_improvement must be a number when present.")

        summaries.append(
            {
                "result_id": result_id or None,
                "claim_id": _string_token(item, "claim_id") or None,
                "artifact_id": artifact_id or None,
                "template": template or None,
                "optional": bool(optional),
            }
        )
    return summaries


def evaluate_domain_template(template: str, payload: Any, spec: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a supported template against a local artifact JSON payload."""

    errors: list[str] = []
    details: dict[str, Any] = {}
    if template == "abra.replay_evidence.v1":
        details = _evaluate_abra_replay(payload, errors)
    elif template == "amra.lean_proof.v1":
        details = _evaluate_amra_lean(payload, errors)
    elif template == "aira.benchmark.v1":
        details = _evaluate_aira_benchmark(payload, spec, errors)
    else:
        errors.append(f"Unsupported domain reproduction template: {template}")

    if errors:
        return {"matched": False, "message": "; ".join(errors), "details": details}
    return {
        "matched": True,
        "message": f"{SUPPORTED_DOMAIN_TEMPLATES[template]} satisfied by bundled local evidence.",
        "details": details,
    }


def _evaluate_abra_replay(payload: Any, errors: list[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        errors.append("ABRA replay evidence artifact must be a JSON object.")
        return {}

    replay = payload.get("replay")
    evidence = payload.get("evidence")
    checks = payload.get("checks", [])
    if not isinstance(replay, dict):
        errors.append("ABRA replay evidence must include a replay object.")
        replay = {}
    if not isinstance(evidence, dict):
        errors.append("ABRA replay evidence must include an evidence object.")
        evidence = {}

    rpc_access = _string_token(replay, "rpc_access", "live_rpc", "rpc_mode").lower()
    evidence_level = _string_token(evidence, "evidence_level")
    status = _string_token(evidence, "status", "reproduction_status").lower()
    tx_hashes = replay.get("transaction_hashes")

    if _string_token(payload, "domain").lower() not in {"", "abra", "blockchain_security"}:
        errors.append("ABRA replay evidence domain must be abra or blockchain_security.")
    if rpc_access not in _DISABLED_LIVE_MODES:
        errors.append("ABRA replay evidence must disable live RPC access.")
    if replay.get("deterministic") is not True:
        errors.append("ABRA replay evidence must declare deterministic=true.")
    if _evidence_rank(evidence_level) < 4:
        errors.append("ABRA replay evidence must declare evidence_level L4 or higher.")
    if status not in _PASS_STATUSES:
        errors.append("ABRA replay evidence status must be replayed/passed/reproduced.")
    if not isinstance(tx_hashes, list) or not tx_hashes:
        errors.append("ABRA replay evidence must include at least one transaction hash.")
    if not _checks_pass(checks):
        errors.append("ABRA replay evidence checks must all pass.")

    return {
        "domain": _string_token(payload, "domain") or "abra",
        "network": _string_token(replay, "network"),
        "block_number": replay.get("block_number"),
        "evidence_level": evidence_level,
        "status": status or None,
        "check_count": len(checks) if isinstance(checks, list) else 0,
    }


def _evaluate_amra_lean(payload: Any, errors: list[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        errors.append("AMRA Lean proof artifact must be a JSON object.")
        return {}

    proof = payload.get("proof")
    checks = payload.get("checks", [])
    if not isinstance(proof, dict):
        errors.append("AMRA Lean proof bundle must include a proof object.")
        proof = {}

    verification_status = _string_token(proof, "verification_status", "status").lower()
    lean_source = _string_token(proof, "lean_source", "source")
    campaign = _string_token(proof, "long_campaign", "campaign").lower()
    build_mode = _string_token(proof, "build_mode", "mode").lower()

    if _string_token(payload, "domain").lower() not in {"", "amra", "formal_math"}:
        errors.append("AMRA Lean proof domain must be amra or formal_math.")
    if verification_status not in _VERIFIED_LEAN_STATUSES:
        errors.append("AMRA Lean proof must declare a verified Lean/formal status.")
    if not lean_source.endswith(".lean"):
        errors.append("AMRA Lean proof must reference a .lean source file.")
    if proof.get("uses_sorry") is not False:
        errors.append("AMRA Lean proof must declare uses_sorry=false.")
    if proof.get("deterministic") is not True:
        errors.append("AMRA Lean proof must declare deterministic=true.")
    if campaign not in _DISABLED_LIVE_MODES:
        errors.append("AMRA Lean proof template must disable long proof campaigns.")
    if "long" in build_mode or "campaign" in build_mode:
        errors.append("AMRA Lean proof build_mode must be a short local fixture/check.")
    if not _checks_pass(checks):
        errors.append("AMRA Lean proof checks must all pass.")

    return {
        "domain": _string_token(payload, "domain") or "amra",
        "theorem": _string_token(proof, "theorem"),
        "verification_status": verification_status or None,
        "lean_source": lean_source or None,
        "check_count": len(checks) if isinstance(checks, list) else 0,
    }


def _evaluate_aira_benchmark(payload: Any, spec: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        errors.append("AIRA benchmark artifact must be a JSON object.")
        return {}

    benchmark = payload.get("benchmark")
    metrics = payload.get("metrics")
    checks = payload.get("checks", [])
    if not isinstance(benchmark, dict):
        errors.append("AIRA benchmark bundle must include a benchmark object.")
        benchmark = {}
    if not isinstance(metrics, dict):
        errors.append("AIRA benchmark bundle must include a metrics object.")
        metrics = {}

    live_api = _string_token(benchmark, "live_model_api", "model_api", "api_mode").lower()
    accuracy = metrics.get("accuracy")
    baseline = metrics.get("baseline_accuracy")
    improvement = metrics.get("improvement")
    minimum_improvement = spec.get("minimum_improvement", 0)

    if _string_token(payload, "domain").lower() not in {"", "aira", "ai_ml"}:
        errors.append("AIRA benchmark domain must be aira or ai_ml.")
    if live_api not in _DISABLED_LIVE_MODES:
        errors.append("AIRA benchmark must disable live model API access.")
    if benchmark.get("deterministic") is not True:
        errors.append("AIRA benchmark must declare deterministic=true.")
    if not _string_token(benchmark, "dataset"):
        errors.append("AIRA benchmark must declare a dataset.")
    if not _string_token(benchmark, "model"):
        errors.append("AIRA benchmark must declare a model.")
    if not isinstance(benchmark.get("seed"), int) or isinstance(benchmark.get("seed"), bool):
        errors.append("AIRA benchmark must declare an integer seed.")
    if not isinstance(benchmark.get("sample_count"), int) or benchmark.get("sample_count", 0) <= 0:
        errors.append("AIRA benchmark must declare a positive sample_count.")
    if not all(_is_number(value) for value in (accuracy, baseline, improvement)):
        errors.append("AIRA benchmark metrics must include numeric accuracy, baseline_accuracy, and improvement.")
    elif not math.isclose(float(accuracy) - float(baseline), float(improvement), abs_tol=1e-9):
        errors.append("AIRA benchmark improvement must equal accuracy - baseline_accuracy.")
    elif float(improvement) < float(minimum_improvement):
        errors.append("AIRA benchmark improvement is below the declared minimum_improvement.")
    if not _checks_pass(checks):
        errors.append("AIRA benchmark checks must all pass.")

    return {
        "domain": _string_token(payload, "domain") or "aira",
        "dataset": _string_token(benchmark, "dataset"),
        "model": _string_token(benchmark, "model"),
        "seed": benchmark.get("seed"),
        "sample_count": benchmark.get("sample_count"),
        "improvement": improvement,
        "check_count": len(checks) if isinstance(checks, list) else 0,
    }


def _checks_pass(checks: Any) -> bool:
    if not isinstance(checks, list) or not checks:
        return False
    for item in checks:
        if not isinstance(item, dict):
            return False
        if _string_token(item, "status").lower() not in _PASS_STATUSES:
            return False
    return True


def _string_token(mapping: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _evidence_rank(value: str) -> int:
    if value.startswith("L") and value[1:].isdigit():
        return int(value[1:])
    return -1


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
