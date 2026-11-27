"""Export read-only legacy ARA projects as sidecar result bundles."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ara.labs.bundle_ingest import BundleValidationResult, validate_result_bundle
from ara.labs.legacy_projects import LegacyProjectSnapshot, inspect_legacy_project


LEGACY_SIDECAR_SCHEMA_VERSION = "ara.legacy_sidecar_bundle_export.v1"
LEGACY_SIDECAR_BUNDLE_TYPE = "legacy_sidecar_result_bundle"

TARGET_BUNDLE_TYPES = {
    "abra": "abra_result_bundle",
    "amra": "amra_result_bundle",
    "aira": "aira_result_bundle",
}

LEGACY_DIRECTIONS = {
    "abra": "ABRA/ARAB",
    "amra": "AMRA/ARAM",
    "aira": "AIRA/ARAA",
}


@dataclass(frozen=True)
class LegacySidecarExportResult:
    """Result of materializing a legacy project sidecar bundle."""

    source_project: Path
    output_dir: Path
    valid: bool
    compatibility_status: str
    missing_evidence: list[str] = field(default_factory=list)
    files_written: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    snapshot: dict[str, Any] | None = None
    validation: BundleValidationResult | None = None
    schema_version: str = LEGACY_SIDECAR_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source_project": str(self.source_project),
            "output_dir": str(self.output_dir),
            "valid": self.valid,
            "compatibility_status": self.compatibility_status,
            "migration_action": "preserve_in_place",
            "missing_evidence": list(self.missing_evidence),
            "files_written": list(self.files_written),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "snapshot": self.snapshot,
            "validation": self.validation.to_dict() if self.validation else None,
        }


def export_legacy_sidecar(project_dir: str | Path, out: str | Path) -> LegacySidecarExportResult:
    """Write a lightweight result-bundle sidecar for a legacy project.

    The source project is inspected and referenced, but never modified. Legacy
    artifacts stay in place; the sidecar contains machine-readable pointers and
    compatibility limitations instead of normalizing the original directory.
    """

    snapshot = inspect_legacy_project(project_dir)
    output_dir = Path(out).expanduser().resolve()
    errors: list[str] = []
    warnings = list(snapshot.warnings)

    if snapshot.compatibility_status == "invalid":
        return LegacySidecarExportResult(
            source_project=snapshot.path,
            output_dir=output_dir,
            valid=False,
            compatibility_status="invalid",
            errors=[f"Cannot export invalid legacy project: {snapshot.path}", *snapshot.warnings],
            warnings=warnings,
            snapshot=snapshot.to_dict(),
        )

    if _is_relative_to(output_dir, snapshot.path):
        return LegacySidecarExportResult(
            source_project=snapshot.path,
            output_dir=output_dir,
            valid=False,
            compatibility_status="invalid",
            errors=["Refusing to write the sidecar bundle inside the legacy source project."],
            warnings=warnings,
            snapshot=snapshot.to_dict(),
        )

    missing_evidence = _missing_evidence(snapshot)
    sidecar_status = "partial" if missing_evidence else "read_only_compatible"
    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = output_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    legacy_source_artifacts = _legacy_source_artifacts(snapshot)
    created_at = _created_at(snapshot)
    manifest = _bundle_manifest(
        snapshot=snapshot,
        output_dir=output_dir,
        created_at=created_at,
        compatibility_status=sidecar_status,
        missing_evidence=missing_evidence,
    )
    artifact_index = {
        "schema_version": "ara.legacy_sidecar_artifact_index.v1",
        "source_project": str(snapshot.path),
        "artifact_paths": snapshot.artifact_paths,
        "legacy_source_artifacts": legacy_source_artifacts,
        "recognized_dirs": list(snapshot.recognized_dirs),
        "recognized_files": list(snapshot.recognized_files),
    }
    missing_evidence_payload = {
        "schema_version": "ara.legacy_sidecar_missing_evidence.v1",
        "compatibility_status": sidecar_status,
        "source_compatibility_status": snapshot.compatibility_status,
        "missing_evidence": missing_evidence,
    }

    files: dict[str, str] = {
        "bundle_manifest.json": _json_dumps(manifest),
        "claims.json": _json_dumps(_claims_payload(snapshot, sidecar_status, missing_evidence)),
        "artifact_manifest.json": _json_dumps(_artifact_manifest(snapshot, legacy_source_artifacts)),
        "writing_brief.md": _writing_brief(snapshot, sidecar_status, missing_evidence),
        "limitations.md": _limitations(snapshot, sidecar_status, missing_evidence),
        "artifacts/legacy_project_snapshot.json": _json_dumps(snapshot.to_dict()),
        "artifacts/legacy_artifact_index.json": _json_dumps(artifact_index),
        "artifacts/legacy_missing_evidence.json": _json_dumps(missing_evidence_payload),
    }

    files_written: list[str] = []
    for relative, content in files.items():
        target = output_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        files_written.append(relative)

    validation = validate_result_bundle(output_dir)
    errors.extend(validation.errors)
    warnings.extend(validation.warnings)
    return LegacySidecarExportResult(
        source_project=snapshot.path,
        output_dir=output_dir,
        valid=validation.valid,
        compatibility_status=sidecar_status,
        missing_evidence=missing_evidence,
        files_written=files_written,
        errors=errors,
        warnings=warnings,
        snapshot=snapshot.to_dict(),
        validation=validation,
    )


def _bundle_manifest(
    *,
    snapshot: LegacyProjectSnapshot,
    output_dir: Path,
    created_at: str,
    compatibility_status: str,
    missing_evidence: list[str],
) -> dict[str, Any]:
    target_bundle_type = TARGET_BUNDLE_TYPES.get(snapshot.canonical_lab_id)
    return {
        "schema_version": "ara.result_bundle.v1",
        "bundle_type": LEGACY_SIDECAR_BUNDLE_TYPE,
        "domain": snapshot.legacy_domain,
        "created_at": created_at,
        "producer": "ara.legacy.export_sidecar",
        "compatibility_status": compatibility_status,
        "source_compatibility_status": snapshot.compatibility_status,
        "migration_action": "preserve_in_place",
        "read_only_source": True,
        "source_contract": "legacy_ara_project_workspace",
        "source_project": {
            "name": snapshot.name,
            "path": str(snapshot.path),
        },
        "sidecar_bundle": {
            "path": str(output_dir),
            "compatibility_mode": "legacy-compatible",
            "normalizes_source": False,
        },
        "canonical_lab_id": snapshot.canonical_lab_id,
        "target_bundle_type": target_bundle_type,
        "legacy_direction": LEGACY_DIRECTIONS.get(snapshot.canonical_lab_id, "unknown"),
        "missing_evidence": list(missing_evidence),
    }


def _artifact_manifest(
    snapshot: LegacyProjectSnapshot,
    legacy_source_artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "schema_version": "ara.artifact_manifest.v1",
        "compatibility_mode": "legacy_sidecar",
        "source_project": str(snapshot.path),
        "artifacts": [
            {
                "artifact_id": "legacy_project_snapshot",
                "path": "artifacts/legacy_project_snapshot.json",
                "kind": "legacy_project_snapshot",
                "description": "Read-only inspection snapshot for the legacy ARA project.",
            },
            {
                "artifact_id": "legacy_artifact_index",
                "path": "artifacts/legacy_artifact_index.json",
                "kind": "legacy_artifact_index",
                "description": "Index of legacy source artifacts referenced by this sidecar.",
            },
            {
                "artifact_id": "legacy_missing_evidence",
                "path": "artifacts/legacy_missing_evidence.json",
                "kind": "compatibility_limitations",
                "description": "Explicit evidence gaps for the legacy sidecar export.",
            },
        ],
        "legacy_source_artifacts": legacy_source_artifacts,
    }


def _claims_payload(
    snapshot: LegacyProjectSnapshot,
    compatibility_status: str,
    missing_evidence: list[str],
) -> dict[str, Any]:
    limitations = [
        "Generated sidecar claims describe archive compatibility, not reproduced scientific results.",
        "Legacy source artifacts remain in place and are only indexed by this bundle.",
    ]
    limitations.extend(missing_evidence)
    return {
        "schema_version": "ara.claims.v1",
        "claims": [
            {
                "claim_id": "legacy-sidecar-compatibility",
                "claim": (
                    f"Legacy project {snapshot.name} is preserved as a read-only "
                    f"{snapshot.canonical_lab_id} sidecar index with {compatibility_status} compatibility."
                ),
                "status": "partial",
                "evidence_level": "L0",
                "supported_by": [
                    "legacy_project_snapshot",
                    "legacy_artifact_index",
                    "legacy_missing_evidence",
                ],
                "limitations": limitations,
            }
        ],
    }


def _writing_brief(
    snapshot: LegacyProjectSnapshot,
    compatibility_status: str,
    missing_evidence: list[str],
) -> str:
    source_artifact_lines = [
        f"- {kind}: {', '.join(paths)}" for kind, paths in sorted(snapshot.artifact_paths.items())
    ]
    if not source_artifact_lines:
        source_artifact_lines = ["- No source artifacts were recognized."]
    missing_lines = [f"- {item}" for item in missing_evidence] or ["- No missing evidence was detected by ARA."]
    return "\n".join(
        [
            "# Legacy Sidecar Writing Brief",
            "",
            f"Source project: `{snapshot.name}`",
            f"Domain: `{snapshot.legacy_domain}`",
            f"Target lab: `{snapshot.canonical_lab_id}`",
            f"Compatibility status: `{compatibility_status}`",
            "",
            "Use this sidecar as an index for historical artifacts only. Do not treat",
            "the generated compatibility claim as a reproduced scientific claim.",
            "",
            "Recognized source artifacts:",
            *source_artifact_lines,
            "",
            "Missing evidence:",
            *missing_lines,
            "",
        ]
    )


def _limitations(
    snapshot: LegacyProjectSnapshot,
    compatibility_status: str,
    missing_evidence: list[str],
) -> str:
    missing_lines = [f"- {item}" for item in missing_evidence] or ["- No missing evidence was detected by ARA."]
    return "\n".join(
        [
            "# Legacy Sidecar Limitations",
            "",
            f"- Compatibility status: `{compatibility_status}`.",
            "- The source project is preserved in place and was not normalized.",
            "- The sidecar indexes legacy artifacts; it does not upgrade them to a native domain bundle.",
            "- Downstream release completion still requires a validated reproduction bundle.",
            f"- Source compatibility status from legacy inspection: `{snapshot.compatibility_status}`.",
            "",
            "Evidence gaps:",
            *missing_lines,
            "",
        ]
    )


def _missing_evidence(snapshot: LegacyProjectSnapshot) -> list[str]:
    missing: list[str] = []
    if "paper_pdf" not in snapshot.artifact_paths and "paper_tex" not in snapshot.artifact_paths:
        missing.append("No final paper artifact was found in the legacy project.")
    if not any(key in snapshot.artifact_paths for key in ["analysis_pdf", "analysis_tex", "analysis_index"]):
        missing.append("No analysis report artifact was found in the legacy project.")
    if "experiment_summary" not in snapshot.artifact_paths:
        missing.append("No experiment results summary was found at exp/results_summary.json.")
    if "execution_report" not in snapshot.artifact_paths:
        missing.append("No execution report was found at exp/execution_report.json.")
    if not (snapshot.path / "claims.json").is_file() and not (snapshot.path / "bundle_manifest.json").is_file():
        missing.append("No native result-bundle claims.json was found; generated claims are compatibility claims only.")
    if not (snapshot.path / "reproduction_status.json").is_file():
        missing.append("No independent reproduction status was found for this legacy project.")
    return missing


def _legacy_source_artifacts(snapshot: LegacyProjectSnapshot) -> list[dict[str, Any]]:
    artifacts: list[dict[str, Any]] = []
    counters: dict[str, int] = {}
    for kind, paths in sorted(snapshot.artifact_paths.items()):
        for relative in paths:
            counters[kind] = counters.get(kind, 0) + 1
            source = snapshot.path / relative
            entry: dict[str, Any] = {
                "artifact_id": f"legacy_{kind}_{counters[kind]}",
                "kind": kind,
                "legacy_path": relative,
                "source_path": str(source),
                "exists": source.is_file(),
            }
            if source.is_file():
                stat = source.stat()
                entry["size_bytes"] = stat.st_size
                entry["mtime_ns"] = stat.st_mtime_ns
            artifacts.append(entry)
    return artifacts


def _created_at(snapshot: LegacyProjectSnapshot) -> str:
    for relative in ["pipeline_status.json", ".ara_codex_status.json"]:
        path = snapshot.path / relative
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(payload, dict):
            for key in ["completed_at", "updated_at", "created_at", "run_started_at"]:
                value = payload.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _json_dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _is_relative_to(path: Path, other: Path) -> bool:
    try:
        path.relative_to(other)
    except ValueError:
        return False
    return True
