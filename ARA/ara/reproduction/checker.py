"""Independent reproduction gate runner."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ara.reproduction.agent import PASSING_STATUSES, IsolatedReproductionAgent
from ara.reproduction.bundle import validate_reproduction_bundle


STATUS_SCHEMA_VERSION = "ara.independent_reproduction_status.v1"


@dataclass(frozen=True)
class ReproductionRunResult:
    path: Path
    status: str
    validation_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    report_path: Path | None = None
    status_path: Path | None = None
    workspace_path: Path | None = None
    consumed_files: list[str] = field(default_factory=list)
    result_checks: list[dict[str, Any]] = field(default_factory=list)
    schema_version: str = STATUS_SCHEMA_VERSION

    @property
    def project_completion_allowed(self) -> bool:
        return self.status in PASSING_STATUSES

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "status": self.status,
            "validation_valid": self.validation_valid,
            "project_completion_allowed": self.project_completion_allowed,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "report_path": str(self.report_path) if self.report_path else None,
            "status_path": str(self.status_path) if self.status_path else None,
            "workspace_path": str(self.workspace_path) if self.workspace_path else None,
            "consumed_files": list(self.consumed_files),
            "result_checks": self.result_checks,
        }


def run_reproduction_check(bundle_path: str | Path, output_dir: str | Path | None = None) -> ReproductionRunResult:
    """Validate and evaluate a reproduction bundle in an isolated workspace."""
    validation = validate_reproduction_bundle(bundle_path)
    out_dir = Path(output_dir).expanduser().resolve() if output_dir else validation.path
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "independent_reproduction_report.md"
    status_path = out_dir / "reproduction_status.json"

    agent = IsolatedReproductionAgent(validation, output_dir=out_dir)
    evaluation = agent.run()
    result = ReproductionRunResult(
        path=validation.path,
        status=evaluation.status,
        validation_valid=validation.valid,
        errors=[*validation.errors, *evaluation.errors],
        warnings=evaluation.warnings,
        report_path=report_path,
        status_path=status_path,
        workspace_path=evaluation.workspace_path,
        consumed_files=evaluation.consumed_files,
        result_checks=evaluation.result_checks,
    )

    report_path.write_text(_render_report(result, validation.to_dict()), encoding="utf-8")
    status_payload = result.to_dict()
    status_payload["validation"] = validation.to_dict()
    status_path.write_text(json.dumps(status_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def _render_report(result: ReproductionRunResult, validation: dict[str, Any]) -> str:
    lines = [
        "# Independent Reproduction Gate",
        "",
        f"Bundle: `{result.path}`",
        f"Status: `{result.status}`",
        f"Project completion allowed: `{str(result.project_completion_allowed).lower()}`",
        "",
        "## Validation",
        "",
        f"- Valid: `{str(result.validation_valid).lower()}`",
        f"- Schema: `{validation.get('schema_version')}`",
        "",
        "## Result Checks",
    ]
    if result.result_checks:
        for check in result.result_checks:
            method = " (independent metric recomputation)" if check.get("verification") == "metric_recomputation" else ""
            lines.append(
                f"- `{check.get('id')}`: `{check.get('status')}`{method} - {check.get('message', '')}"
            )
    else:
        lines.append("- None")

    lines.extend(["", "## Errors"])
    lines.extend(f"- {error}" for error in result.errors)
    if not result.errors:
        lines.append("- None")

    lines.extend(["", "## Warnings"])
    lines.extend(f"- {warning}" for warning in result.warnings)
    if not result.warnings:
        lines.append("- None")

    lines.extend(["", "## Isolation"])
    if result.workspace_path:
        lines.append(f"- Workspace: `{result.workspace_path}`")
    else:
        lines.append("- Workspace: `not_created`")
    lines.append(f"- Consumed files: `{len(result.consumed_files)}`")
    lines.append("- Command execution: `disabled`")
    return "\n".join(lines) + "\n"
