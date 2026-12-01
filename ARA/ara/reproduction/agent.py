"""Isolated local evaluator for reproduction bundles."""

from __future__ import annotations

import csv
import json
import math
import shutil
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ara.reproduction.bundle import ReproductionBundleValidationResult
from ara.reproduction.domain_templates import evaluate_domain_template
from ara.reproduction.metrics import METRIC_TOLERANCE, VERIFIER_VERSION, recompute_metric
from ara.shared_fs import file_digest


GATE_STATUSES = {"pass", "conditional_pass", "fail"}
PASSING_STATUSES = {"pass", "conditional_pass"}
OUTPUT_FILE_NAMES = {"independent_reproduction_report.md", "reproduction_status.json"}
WORKSPACE_DIR_NAME = ".ara_reproduction_workspace"


@dataclass(frozen=True)
class ReproductionEvaluationResult:
    status: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    result_checks: list[dict[str, Any]] = field(default_factory=list)
    workspace_path: Path | None = None
    consumed_files: list[str] = field(default_factory=list)

    @property
    def project_completion_allowed(self) -> bool:
        return self.status in PASSING_STATUSES


class IsolatedReproductionAgent:
    """Evaluate a release bundle from a copied workspace only.

    Declarative checks can compare recorded artifacts or recompute metrics from
    pinned CSV evidence. Neither path executes code from the bundle.
    """

    def __init__(
        self,
        validation: ReproductionBundleValidationResult,
        *,
        output_dir: str | Path,
    ) -> None:
        self.validation = validation
        self.bundle_path = validation.path
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.workspace_path = self.output_dir / WORKSPACE_DIR_NAME

    def run(self) -> ReproductionEvaluationResult:
        errors: list[str] = []
        warnings = list(self.validation.warnings)
        result_checks: list[dict[str, Any]] = []
        consumed_files: list[str] = []

        if not self.validation.valid:
            return ReproductionEvaluationResult(
                status="fail",
                errors=[],
                warnings=warnings,
                result_checks=[],
                workspace_path=None,
                consumed_files=[],
            )

        try:
            consumed_files = self._prepare_workspace()
        except Exception as exc:
            return ReproductionEvaluationResult(
                status="fail",
                errors=[f"Could not prepare isolated reproduction workspace: {exc}"],
                warnings=warnings,
                result_checks=[],
                workspace_path=self.workspace_path,
                consumed_files=[],
            )

        if not self.validation.metadata.get("gate_ready"):
            errors.append("No executable expected-result checks were declared.")

        artifact_details = self._load_artifacts(errors)
        tolerances = self._load_tolerances(errors)
        expected_results = self._load_expected_results(errors)
        if not errors:
            for check in expected_results:
                result_checks.append(self._evaluate_check(check, artifact_details, tolerances))
            for check in self._load_domain_templates(errors):
                result_checks.append(self._evaluate_domain_template_check(check, artifact_details))

        hard_failures = [check for check in result_checks if check["status"] == "fail" and not check.get("optional")]
        conditional_failures = [
            check for check in result_checks if check["status"] in {"warn", "fail"} and check.get("optional")
        ]
        if errors or hard_failures:
            status = "fail"
        elif warnings or conditional_failures or any(check["status"] == "warn" for check in result_checks):
            status = "conditional_pass"
        else:
            status = "pass"

        for check in conditional_failures:
            warnings.append(f"Optional check did not pass: {check['id']}")

        return ReproductionEvaluationResult(
            status=status,
            errors=errors,
            warnings=warnings,
            result_checks=result_checks,
            workspace_path=self.workspace_path,
            consumed_files=consumed_files,
        )

    def _prepare_workspace(self) -> list[str]:
        if self.workspace_path.exists():
            shutil.rmtree(self.workspace_path)
        self.workspace_path.mkdir(parents=True, exist_ok=True)

        consumed_files: list[str] = []
        for source_path in sorted(self.bundle_path.rglob("*")):
            relative = source_path.relative_to(self.bundle_path)
            if self._is_gate_output(relative):
                continue
            if source_path.is_symlink():
                raise ValueError(f"bundle contains symlink, which is not allowed: {relative}")

            target_path = self.workspace_path / relative
            if source_path.is_dir():
                target_path.mkdir(parents=True, exist_ok=True)
                continue
            if not source_path.is_file():
                raise ValueError(f"bundle member is not a regular file: {relative}")
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)
            consumed_files.append(relative.as_posix())
        return consumed_files

    @staticmethod
    def _is_gate_output(relative: Path) -> bool:
        parts = relative.parts
        return bool(parts) and (
            parts[0] == WORKSPACE_DIR_NAME
            or parts[0] == "__pycache__"
            or relative.name in OUTPUT_FILE_NAMES
        )

    def _load_artifacts(self, errors: list[str]) -> dict[str, dict[str, Any]]:
        payload = self._read_workspace_json("artifact_manifest.json", errors)
        artifacts = payload.get("artifacts", []) if isinstance(payload, dict) else []
        details: dict[str, dict[str, Any]] = {}
        if not isinstance(artifacts, list):
            errors.append("artifact_manifest.json field `artifacts` must be a list.")
            return details
        for item in artifacts:
            if not isinstance(item, dict):
                continue
            artifact_id = _string_token(item, "artifact_id", "id")
            path_value = _string_token(item, "path")
            detail = {"artifact_id": artifact_id, "path": path_value, "kind": item.get("kind")}
            for ref in (artifact_id, path_value):
                if ref:
                    details[ref] = detail
        return details

    def _load_tolerances(self, errors: list[str]) -> dict[str, dict[str, Any]]:
        payload = self._read_workspace_json("tolerance.json", errors)
        raw = payload.get("tolerances", {}) if isinstance(payload, dict) else {}
        return dict(raw) if isinstance(raw, dict) else {}

    def _load_expected_results(self, errors: list[str]) -> list[dict[str, Any]]:
        payload = self._read_workspace_json("expected_results.json", errors)
        raw = payload.get("results", []) if isinstance(payload, dict) else []
        if not isinstance(raw, list):
            errors.append("expected_results.json field `results` must be a list.")
            return []
        return [item for item in raw if isinstance(item, dict)]

    def _load_domain_templates(self, errors: list[str]) -> list[dict[str, Any]]:
        payload = self._read_workspace_json("expected_results.json", errors)
        raw = payload.get("domain_templates", []) if isinstance(payload, dict) else []
        if not isinstance(raw, list):
            errors.append("expected_results.json field `domain_templates` must be a list.")
            return []
        return [item for item in raw if isinstance(item, dict)]

    def _read_workspace_json(self, relative: str, errors: list[str]) -> Any:
        path = self.workspace_path / relative
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Could not read workspace JSON file {relative}: {exc}")
            return None

    def _evaluate_check(
        self,
        check: dict[str, Any],
        artifact_details: dict[str, dict[str, Any]],
        tolerances: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        result_id = _string_token(check, "result_id", "id") or "<unnamed>"
        optional = bool(check.get("optional", False))
        artifact_id = _string_token(check, "artifact_id", "artifact")
        comparison = _string_token(check, "comparison") or "exact"
        tolerance_id = _string_token(check, "tolerance_id", "tolerance")
        expected = check.get("expected")
        claim_id = _string_token(check, "claim_id")
        base = {
            "id": result_id,
            "claim_id": claim_id or None,
            "artifact_id": artifact_id,
            "comparison": comparison,
            "optional": optional,
            "expected": expected,
            "verification": "metric_recomputation" if "recompute" in check else "artifact_comparison",
        }

        artifact = artifact_details.get(artifact_id)
        if not artifact:
            return {**base, "status": "fail", "message": f"Artifact is not declared: {artifact_id}"}
        artifact_path_value = artifact.get("path")
        if not isinstance(artifact_path_value, str) or not artifact_path_value:
            return {**base, "status": "fail", "message": f"Artifact has no bundle path: {artifact_id}"}
        artifact_path = self._workspace_member_path(artifact_path_value)
        if artifact_path is None:
            return {**base, "status": "fail", "message": f"Artifact path escapes workspace: {artifact_path_value}"}
        if not artifact_path.exists() or not artifact_path.is_file():
            return {**base, "status": "fail", "message": f"Artifact file is missing: {artifact_path_value}"}

        try:
            artifact_payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {**base, "status": "fail", "message": f"Artifact is not readable JSON: {exc}"}

        try:
            actual = _extract_value(artifact_payload, check)
        except KeyError as exc:
            return {**base, "status": "warn" if optional else "fail", "message": str(exc)}

        recompute = check.get("recompute")
        if recompute is not None:
            failure = "warn" if optional else "fail"
            evidence = artifact_details.get(_string_token(recompute, "artifact_id"), {})
            evidence_path = self._workspace_member_path(evidence.get("path") or "")
            try:
                if evidence_path is None or not evidence_path.is_file() or evidence_path.suffix.lower() != ".csv":
                    raise ValueError("Recomputation evidence must be a bundle-local CSV.")
                digest = file_digest(evidence_path)
                if digest != _string_token(recompute, "sha256"):
                    raise ValueError("Metric evidence SHA-256 mismatch.")
                metric = _string_token(recompute, "metric")
                computed, count = recompute_metric(evidence_path, metric)
                base.update(recomputed=computed, rows=count, evidence_sha256=digest, verifier=VERIFIER_VERSION)
                if type(actual) not in {int, float} or not math.isclose(
                    actual, computed, rel_tol=0, abs_tol=METRIC_TOLERANCE,
                ):
                    raise ValueError(f"Reported value {actual!r} differs from recomputed value {computed}.")
            except (OSError, ValueError, OverflowError, csv.Error) as exc:
                return {**base, "status": failure, "actual": actual, "message": str(exc)}

        comparison_result = _compare_values(actual, expected, comparison, tolerances.get(tolerance_id))
        status = "pass" if comparison_result["matched"] else ("warn" if optional else "fail")
        return {
            **base,
            "status": status,
            "actual": actual,
            "tolerance_id": tolerance_id or None,
            "message": comparison_result["message"],
        }

    def _evaluate_domain_template_check(
        self,
        check: dict[str, Any],
        artifact_details: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        result_id = _string_token(check, "result_id", "id") or "<unnamed>"
        optional = bool(check.get("optional", False))
        artifact_id = _string_token(check, "artifact_id", "artifact")
        template = _string_token(check, "template", "domain_template")
        claim_id = _string_token(check, "claim_id")
        base = {
            "id": result_id,
            "claim_id": claim_id or None,
            "artifact_id": artifact_id,
            "comparison": "domain_template",
            "template": template,
            "optional": optional,
            "expected": template,
            "tolerance_id": None,
        }

        artifact = artifact_details.get(artifact_id)
        if not artifact:
            return {**base, "status": "fail", "actual": "missing", "message": f"Artifact is not declared: {artifact_id}"}
        artifact_path_value = artifact.get("path")
        if not isinstance(artifact_path_value, str) or not artifact_path_value:
            return {**base, "status": "fail", "actual": "missing", "message": f"Artifact has no bundle path: {artifact_id}"}
        artifact_path = self._workspace_member_path(artifact_path_value)
        if artifact_path is None:
            return {**base, "status": "fail", "actual": "missing", "message": f"Artifact path escapes workspace: {artifact_path_value}"}
        if not artifact_path.exists() or not artifact_path.is_file():
            return {**base, "status": "fail", "actual": "missing", "message": f"Artifact file is missing: {artifact_path_value}"}

        try:
            artifact_payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {**base, "status": "fail", "actual": "unreadable", "message": f"Artifact is not readable JSON: {exc}"}

        template_result = evaluate_domain_template(template, artifact_payload, check)
        status = "pass" if template_result["matched"] else ("warn" if optional else "fail")
        return {
            **base,
            "status": status,
            "actual": "passed" if template_result["matched"] else "failed",
            "message": template_result["message"],
            "details": template_result["details"],
        }

    def _workspace_member_path(self, relative: str) -> Path | None:
        if not _safe_relative_path(relative):
            return None
        candidate = self.workspace_path / relative
        try:
            candidate.resolve().relative_to(self.workspace_path.resolve())
        except ValueError:
            return None
        return candidate


def _string_token(mapping: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _safe_relative_path(value: str) -> bool:
    if not value.strip():
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def _extract_value(payload: Any, check: dict[str, Any]) -> Any:
    value_path = check.get("value_path")
    if isinstance(value_path, list):
        parts = value_path
    else:
        json_path = check.get("json_path")
        if not isinstance(json_path, str) or not json_path.strip():
            raise KeyError("Check does not define value_path or json_path.")
        path = json_path.strip()
        if path == "$":
            return payload
        if path.startswith("$."):
            path = path[2:]
        parts = [part for part in path.split(".") if part]

    current = payload
    walked: list[str] = []
    for part in parts:
        walked.append(str(part))
        if isinstance(current, dict) and isinstance(part, str) and part in current:
            current = current[part]
            continue
        if isinstance(current, list):
            try:
                current = current[int(part)]
                continue
            except (ValueError, IndexError, TypeError):
                pass
        raise KeyError(f"Value path not found: {'.'.join(walked)}")
    return current


def _compare_values(actual: Any, expected: Any, comparison: str, tolerance: dict[str, Any] | None) -> dict[str, Any]:
    if comparison == "contains":
        matched = expected in actual if isinstance(actual, (list, str, dict)) else False
        return {"matched": matched, "message": "Actual value contains expected value." if matched else "Actual value did not contain expected value."}

    if comparison == "within_tolerance":
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return {"matched": False, "message": "Actual value is not numeric."}
        if not isinstance(expected, (int, float)) or isinstance(expected, bool):
            return {"matched": False, "message": "Expected value is not numeric."}
        if not tolerance:
            return {"matched": False, "message": "Tolerance spec is missing."}
        tolerance_type = str(tolerance.get("type", "exact"))
        if tolerance_type == "exact":
            matched = actual == expected
            return {"matched": matched, "message": "Values matched exactly." if matched else "Values did not match exactly."}
        value = tolerance.get("value")
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return {"matched": False, "message": "Tolerance value is not numeric."}
        delta = math.fabs(float(actual) - float(expected))
        if tolerance_type == "absolute":
            matched = delta <= float(value)
            return {"matched": matched, "message": f"Absolute delta {delta:g} <= {float(value):g}."}
        if tolerance_type == "relative":
            scale = max(math.fabs(float(expected)), 1.0)
            matched = delta <= float(value) * scale
            return {"matched": matched, "message": f"Relative delta {delta / scale:g} <= {float(value):g}."}
        return {"matched": False, "message": f"Unsupported tolerance type: {tolerance_type}"}

    matched = actual == expected
    return {"matched": matched, "message": "Values matched exactly." if matched else "Values did not match exactly."}
