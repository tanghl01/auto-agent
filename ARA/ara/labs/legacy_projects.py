"""Read-only compatibility catalog for pre-refactor ARA project artifacts."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ara.labs.compatibility import canonical_lab_id


LEGACY_PROJECT_SCHEMA_VERSION = "ara.legacy_project_catalog.v1"

LEGACY_TOP_LEVEL_DIRS = ["idea", "exp", "analysis_reports", "writing", ".ara_revision_outputs"]
LEGACY_TOP_LEVEL_FILES = [
    "pipeline_results.json",
    "pipeline_status.json",
    "pipeline_run.json",
    "pipeline_events.jsonl",
    ".ara_codex_status.json",
]
@dataclass(frozen=True)
class LegacyProjectSnapshot:
    """Normalized read-only view of an old ARA project directory."""

    name: str
    path: Path
    legacy_domain: str
    canonical_lab_id: str
    compatibility_status: str
    migration_action: str
    recognized_dirs: list[str] = field(default_factory=list)
    recognized_files: list[str] = field(default_factory=list)
    artifact_paths: dict[str, list[str]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def compatible(self) -> bool:
        return self.compatibility_status in {"read_only_compatible", "partial"}

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": LEGACY_PROJECT_SCHEMA_VERSION,
            "name": self.name,
            "path": str(self.path),
            "legacy_domain": self.legacy_domain,
            "canonical_lab_id": self.canonical_lab_id,
            "compatibility_status": self.compatibility_status,
            "compatible": self.compatible,
            "migration_action": self.migration_action,
            "recognized_dirs": list(self.recognized_dirs),
            "recognized_files": list(self.recognized_files),
            "artifact_paths": {key: list(value) for key, value in self.artifact_paths.items()},
            "warnings": list(self.warnings),
            "metadata": dict(self.metadata),
        }


def inspect_legacy_project(project_path: str | Path) -> LegacyProjectSnapshot:
    """Inspect one old project without mutating it."""
    path = Path(project_path).expanduser().resolve()
    name = path.name
    if not path.exists() or not path.is_dir():
        return LegacyProjectSnapshot(
            name=name,
            path=path,
            legacy_domain="unknown",
            canonical_lab_id="unknown",
            compatibility_status="invalid",
            migration_action="none",
            warnings=[f"Project path is not a directory: {path}"],
        )

    metadata_payloads = _read_metadata_payloads(path)
    legacy_domain = infer_legacy_domain(name, metadata_payloads)
    recognized_dirs = [relative for relative in LEGACY_TOP_LEVEL_DIRS if (path / relative).is_dir()]
    recognized_files = [relative for relative in LEGACY_TOP_LEVEL_FILES if (path / relative).is_file()]
    artifact_paths = _collect_artifact_paths(path)
    warnings = _build_warnings(recognized_dirs, recognized_files, artifact_paths)
    compatibility_status = _compatibility_status(recognized_dirs, recognized_files, artifact_paths)

    return LegacyProjectSnapshot(
        name=name,
        path=path,
        legacy_domain=legacy_domain,
        canonical_lab_id=canonical_lab_id(legacy_domain),
        compatibility_status=compatibility_status,
        migration_action="preserve_in_place",
        recognized_dirs=recognized_dirs,
        recognized_files=recognized_files,
        artifact_paths=artifact_paths,
        warnings=warnings,
        metadata={
            "is_new_result_bundle": (path / "bundle_manifest.json").is_file(),
            "sidecar_bundle_recommended": compatibility_status != "invalid",
            "source_contract": "legacy_ara_project_workspace",
        },
    )


def list_legacy_projects(projects_dir: str | Path = "projects") -> list[LegacyProjectSnapshot]:
    """List recognized old ARA project directories under a projects root."""
    root = Path(projects_dir).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return []
    snapshots: list[LegacyProjectSnapshot] = []
    for child in sorted(root.iterdir(), key=lambda item: item.name):
        if not child.is_dir():
            continue
        snapshot = inspect_legacy_project(child)
        if snapshot.compatibility_status != "invalid":
            snapshots.append(snapshot)
    return snapshots


def legacy_project_summary(snapshots: list[LegacyProjectSnapshot]) -> dict[str, Any]:
    by_lab: dict[str, int] = {}
    by_status: dict[str, int] = {}
    with_paper_pdf = 0
    with_analysis_pdf = 0
    for snapshot in snapshots:
        by_lab[snapshot.canonical_lab_id] = by_lab.get(snapshot.canonical_lab_id, 0) + 1
        by_status[snapshot.compatibility_status] = by_status.get(snapshot.compatibility_status, 0) + 1
        if snapshot.artifact_paths.get("paper_pdf"):
            with_paper_pdf += 1
        if snapshot.artifact_paths.get("analysis_pdf"):
            with_analysis_pdf += 1
    return {
        "schema_version": LEGACY_PROJECT_SCHEMA_VERSION,
        "project_count": len(snapshots),
        "by_canonical_lab_id": by_lab,
        "by_compatibility_status": by_status,
        "with_paper_pdf": with_paper_pdf,
        "with_analysis_pdf": with_analysis_pdf,
        "migration_action": "preserve_in_place",
    }


def infer_legacy_domain(name: str, metadata_payloads: list[Any] | None = None) -> str:
    domain_hint = _metadata_domain_hint(metadata_payloads or [])
    if domain_hint:
        return domain_hint
    lowered_name = name.lower()
    payload_text = " ".join(_metadata_strings(metadata_payloads or [])).lower()
    haystack = f"{lowered_name} {payload_text}"
    if any(token in haystack for token in ["blockchain", "defi", "smart contract", "replay"]):
        return "blockchain_security"
    if any(
        token in haystack
        for token in ["llm", "lora", "openml", "calibration", "temperature", "prompt", "model", "hallucination"]
    ):
        return "ai_ml"
    if any(token in haystack for token in ["lean", "imo", "theorem", "formal math", "olympiad"]):
        return "math"
    return "ai_ml"


def _metadata_domain_hint(payloads: list[Any]) -> str | None:
    for payload in payloads:
        if isinstance(payload, dict):
            for key in ["domain", "research_domain"]:
                value = payload.get(key)
                if isinstance(value, str):
                    normalized = value.strip().lower()
                    if normalized in {"blockchain", "blockchain-security", "blockchain_security", "abra"}:
                        return "blockchain_security"
                    if normalized in {"math", "formal_math", "ara_math", "ara-math", "amra"}:
                        return "math"
                    if normalized in {"ai", "ai_ml", "aira"}:
                        return "ai_ml"
            nested = _metadata_domain_hint([value for value in payload.values() if isinstance(value, (dict, list))])
            if nested:
                return nested
        elif isinstance(payload, list):
            nested = _metadata_domain_hint(payload)
            if nested:
                return nested
    return None


def _collect_artifact_paths(project_path: Path) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {
        "paper_pdf": _glob_relative(project_path, "writing/paper/main.pdf"),
        "paper_tex": _glob_relative(project_path, "writing/paper/main.tex"),
        "analysis_pdf": _glob_relative(project_path, "analysis_reports/*/analysis_report.pdf"),
        "analysis_tex": _glob_relative(project_path, "analysis_reports/*/analysis_report.tex"),
        "analysis_index": _glob_relative(project_path, "analysis_reports/index.json"),
        "experiment_summary": _glob_relative(project_path, "exp/results_summary.json"),
        "execution_report": _glob_relative(project_path, "exp/execution_report.json"),
        "task_plan": _glob_relative(project_path, "exp/task_plan.json"),
        "idea": _glob_relative(project_path, "idea/proposal.md"),
        "pipeline_state": [relative for relative in LEGACY_TOP_LEVEL_FILES if (project_path / relative).is_file()],
    }
    return {key: value for key, value in grouped.items() if value}


def _glob_relative(root: Path, pattern: str) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.glob(pattern) if path.is_file())


def _read_metadata_payloads(path: Path) -> list[Any]:
    payloads: list[Any] = []
    for relative in ["idea/metadata.json", "pipeline_results.json", "pipeline_status.json"]:
        candidate = path / relative
        if not candidate.is_file():
            continue
        try:
            payloads.append(json.loads(candidate.read_text(encoding="utf-8")))
        except Exception:
            continue
    return payloads


def _metadata_strings(payloads: list[Any]) -> list[str]:
    strings: list[str] = []
    for payload in payloads:
        if isinstance(payload, dict):
            for key in ["domain", "research_domain", "topic", "title", "project_name", "name"]:
                value = payload.get(key)
                if isinstance(value, str):
                    strings.append(value)
            strings.extend(_metadata_strings(list(payload.values())))
        elif isinstance(payload, list):
            strings.extend(_metadata_strings(payload))
        elif isinstance(payload, str):
            strings.append(payload)
    return strings


def _build_warnings(
    recognized_dirs: list[str], recognized_files: list[str], artifact_paths: dict[str, list[str]]
) -> list[str]:
    warnings: list[str] = []
    if not recognized_dirs:
        warnings.append("No legacy stage directories were recognized.")
    if not recognized_files:
        warnings.append("No legacy pipeline state files were found.")
    if "paper_pdf" not in artifact_paths:
        warnings.append("No final paper PDF found at writing/paper/main.pdf.")
    if "paper_tex" not in artifact_paths:
        warnings.append("No final paper TeX found at writing/paper/main.tex.")
    if not any(key.startswith("analysis_") for key in artifact_paths):
        warnings.append("No analysis report artifacts were found.")
    return warnings


def _compatibility_status(
    recognized_dirs: list[str], recognized_files: list[str], artifact_paths: dict[str, list[str]]
) -> str:
    has_core_dir = bool({"idea", "exp", "writing", "analysis_reports"} & set(recognized_dirs))
    has_state = bool(recognized_files)
    has_artifact = bool(artifact_paths)
    has_final_output = any(key in artifact_paths for key in ["paper_pdf", "paper_tex", "analysis_pdf", "analysis_tex"])
    if has_core_dir and has_state and has_final_output:
        return "read_only_compatible"
    if has_core_dir or has_state or has_artifact:
        return "partial"
    return "invalid"
