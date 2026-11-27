"""Pointer-only handoff bundles for ara-manuscript-private."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ara.claim_evidence_scoring import (
    ClaimEvidenceScoringResult,
    score_claim_evidence,
    write_claim_evidence_score_artifacts,
)
from ara.research_deepening import build_research_deepening_plan


PRIVATE_HANDOFF_SCHEMA_VERSION = "ara.private_manuscript_handoff.v1"
PRIVATE_POINTER_SCHEMA_VERSION = "ara.private_manuscript_pointer.v1"
RELEASE_GATE_REQUIREMENTS_SCHEMA_VERSION = "ara.release_gate_requirements.v1"

FORBIDDEN_PUBLIC_MANUSCRIPT_FILENAMES = {
    "main.tex",
    "main.pdf",
    "paper.tex",
    "paper.pdf",
    "draft_manuscript.tex",
    "draft_manuscript.pdf",
}


@dataclass(frozen=True)
class PrivateManuscriptHandoffResult:
    project: str
    bundle_dir: Path
    score_result: ClaimEvidenceScoringResult
    manuscript_pointer: dict[str, Any]
    handoff_manifest: dict[str, Any]
    release_gate_requirements: dict[str, Any]
    output_files: dict[str, str] = field(default_factory=dict)
    schema_version: str = PRIVATE_HANDOFF_SCHEMA_VERSION

    @property
    def private_handoff_ready(self) -> bool:
        return self.score_result.private_handoff_ready

    @property
    def release_ready(self) -> bool:
        return self.score_result.release_ready

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "project": self.project,
            "bundle_dir": str(self.bundle_dir),
            "private_handoff_ready": self.private_handoff_ready,
            "release_ready": self.release_ready,
            "formal_manuscript_generated": False,
            "public_ara_formal_manuscript_generated": False,
            "export_policy": "pointer_only_by_default",
            "manuscript_pointer": dict(self.manuscript_pointer),
            "handoff_manifest": dict(self.handoff_manifest),
            "release_gate_requirements": dict(self.release_gate_requirements),
            "claim_evidence_scoring": self.score_result.to_dict(),
            "output_files": dict(self.output_files),
        }


def build_private_manuscript_handoff(
    result_bundle: str | Path,
    *,
    project: str,
    output_dir: str | Path,
    private_workspace: str | Path | None = None,
    topic: str | None = None,
    domain_id: str | None = None,
    venue_id: str = "generic_top_tier",
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    reference_audit_path: str | Path | None = None,
    release_bundle: str | Path | None = None,
) -> PrivateManuscriptHandoffResult:
    """Build and write a public, pointer-only bundle for the private writer."""

    score_result = score_claim_evidence(
        result_bundle,
        topic=topic,
        domain_id=domain_id,
        venue_id=venue_id,
        metadata_path=metadata_path,
        memory_path=memory_path,
        reference_audit_path=reference_audit_path,
        release_bundle=release_bundle,
    )
    deepening_plan = build_research_deepening_plan(
        result_bundle,
        topic=topic,
        domain_id=domain_id,
        venue_id=venue_id,
        metadata_path=metadata_path,
        memory_path=memory_path,
    )
    return write_private_manuscript_handoff_bundle(
        score_result,
        output_dir,
        project=project,
        private_workspace=private_workspace,
        research_deepening_plan=deepening_plan.to_dict(),
        result_bundle=result_bundle,
    )


def build_private_manuscript_handoff_bundle(
    result_bundle: str | Path,
    **kwargs: Any,
) -> PrivateManuscriptHandoffResult:
    """Compatibility alias for the named handoff artifact."""

    return build_private_manuscript_handoff(result_bundle, **kwargs)


def write_private_manuscript_handoff_bundle(
    score_result: ClaimEvidenceScoringResult,
    output_dir: str | Path,
    *,
    project: str,
    private_workspace: str | Path | None = None,
    research_deepening_plan: dict[str, Any] | None = None,
    result_bundle: str | Path | None = None,
) -> PrivateManuscriptHandoffResult:
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    project_id = _safe_project_id(project)
    workspace = _private_workspace(project_id, private_workspace)
    pointer = private_manuscript_pointer(project_id, workspace, score_result)
    release_requirements = release_gate_requirements(score_result)

    score_written = write_claim_evidence_score_artifacts(score_result, out)
    files = {
        "manuscript_manifest_pointer.json": pointer,
        "venue_profile.json": score_result.venue.to_dict(),
        "domain_profile.json": score_result.domain.to_dict(),
        "contribution_alignment.json": [
            item.to_dict() for item in score_result.contribution_model.contribution_alignment
        ],
        "reference_audit.json": score_result.reference_audit,
        "release_gate_requirements.json": release_requirements,
        "research_deepening_plan.json": research_deepening_plan or {},
    }
    for filename, payload in files.items():
        (out / filename).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    handoff_manifest = _handoff_manifest(
        project_id=project_id,
        out=out,
        score_result=score_written,
        pointer=pointer,
        release_requirements=release_requirements,
        result_bundle=result_bundle,
        research_deepening_plan=research_deepening_plan or {},
    )
    (out / "handoff_manifest.json").write_text(
        json.dumps(handoff_manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    readme = render_private_handoff_readme(project_id, score_written)
    (out / "README.md").write_text(readme, encoding="utf-8")

    output_files = dict(score_written.output_files)
    output_files.update({filename: str(out / filename) for filename in files})
    output_files["handoff_manifest.json"] = str(out / "handoff_manifest.json")
    output_files["README.md"] = str(out / "README.md")
    _assert_pointer_only_bundle(out)
    return PrivateManuscriptHandoffResult(
        project=project_id,
        bundle_dir=out,
        score_result=score_written,
        manuscript_pointer=pointer,
        handoff_manifest=handoff_manifest,
        release_gate_requirements=release_requirements,
        output_files=output_files,
    )


def private_manuscript_pointer(
    project: str,
    private_workspace: str | Path,
    score_result: ClaimEvidenceScoringResult,
) -> dict[str, Any]:
    workspace = str(private_workspace)
    manifest_path = str(PurePosixPath(workspace) / "manuscript_manifest.json")
    status = "ready_for_private_writer" if score_result.private_handoff_ready else "blocked_by_evidence_scoring"
    return {
        "schema": PRIVATE_POINTER_SCHEMA_VERSION,
        "schema_version": PRIVATE_POINTER_SCHEMA_VERSION,
        "project": project,
        "private_workspace": workspace,
        "manifest_path": manifest_path,
        "paper_pdf_sha256": None,
        "paper_tex_sha256": None,
        "status": status,
        "release_eligible": score_result.release_ready,
        "export_policy": "pointer_only_by_default",
        "formal_manuscript_generated_in_public_ara": False,
        "private_workspace_created_by_ara": False,
        "handoff_digest": _digest(score_result.summary),
    }


def release_gate_requirements(score_result: ClaimEvidenceScoringResult) -> dict[str, Any]:
    gates = score_result.gates
    return {
        "schema_version": RELEASE_GATE_REQUIREMENTS_SCHEMA_VERSION,
        "release_ready": score_result.release_ready,
        "private_handoff_ready": score_result.private_handoff_ready,
        "required_before_public_release": [
            "private_manuscript_manifest_pointer",
            "reference_integrity_gate_pass",
            "reproduction_release_gate_pass",
            "submission_checklist_gate_resolved",
            "explicit_release_export_command",
        ],
        "gate_status": {
            key: {
                "status": value.get("status"),
                "passed": value.get("passed"),
                "blockers": list(value.get("blockers") or []),
            }
            for key, value in gates.items()
            if isinstance(value, dict)
        },
        "release_reproduction_readiness": score_result.release_reproduction_readiness,
        "reference_audit": score_result.reference_audit,
        "public_ara_formal_manuscript_generated": False,
    }


def render_private_handoff_readme(project: str, score_result: ClaimEvidenceScoringResult) -> str:
    return "\n".join(
        [
            f"# Private Manuscript Handoff: {project}",
            "",
            "This bundle is a public ARA control handoff for ara-manuscript-private.",
            "It contains evidence scores, profile data, gate status, and a pointer to the private workspace.",
            "It does not contain formal manuscript source, PDF, review cache, or submission-package content.",
            "",
            f"- Private handoff ready: `{str(score_result.private_handoff_ready).lower()}`",
            f"- Release ready: `{str(score_result.release_ready).lower()}`",
            f"- Allowed private claims: `{score_result.summary['private_manuscript_allowed_claim_count']}`",
            "",
        ]
    )


def _handoff_manifest(
    *,
    project_id: str,
    out: Path,
    score_result: ClaimEvidenceScoringResult,
    pointer: dict[str, Any],
    release_requirements: dict[str, Any],
    result_bundle: str | Path | None,
    research_deepening_plan: dict[str, Any],
) -> dict[str, Any]:
    members = {
        "claim_evidence_scores": "claim_evidence_scores.json",
        "evidence_score_summary": "evidence_score_summary.json",
        "venue_profile": "venue_profile.json",
        "domain_profile": "domain_profile.json",
        "contribution_alignment": "contribution_alignment.json",
        "research_deepening_plan": "research_deepening_plan.json",
        "reference_audit": "reference_audit.json",
        "release_gate_requirements": "release_gate_requirements.json",
        "manuscript_manifest_pointer": "manuscript_manifest_pointer.json",
    }
    return {
        "schema_version": PRIVATE_HANDOFF_SCHEMA_VERSION,
        "project": project_id,
        "bundle_dir": str(out),
        "bundle_type": "ara_private_manuscript_handoff",
        "target_private_plugin": "ara-manuscript-private",
        "topic": score_result.topic,
        "domain_id": score_result.domain.domain_id,
        "venue_id": score_result.venue.venue_id,
        "result_bundle": str(result_bundle) if result_bundle is not None else None,
        "members": members,
        "member_sha256": {
            filename: _file_sha256(out / filename)
            for filename in members.values()
            if (out / filename).exists()
        },
        "private_handoff_ready": score_result.private_handoff_ready,
        "release_ready": score_result.release_ready,
        "export_policy": "pointer_only_by_default",
        "formal_manuscript_generated": False,
        "public_ara_formal_manuscript_generated": False,
        "private_manuscript_pointer": pointer,
        "release_gate_requirements": release_requirements,
        "research_deepening_gate": (research_deepening_plan.get("writing_gate") or {}),
    }


def _private_workspace(project: str, private_workspace: str | Path | None) -> str:
    if private_workspace is not None:
        return str(private_workspace)
    return f"../ara-manuscript-private/workspaces/{project}"


def _safe_project_id(project: str) -> str:
    value = str(project or "").strip().replace("/", "-").replace("\\", "-")
    return value or "ara-private-manuscript-handoff"


def _digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _assert_pointer_only_bundle(path: Path) -> None:
    forbidden = [
        item
        for item in path.rglob("*")
        if item.is_file() and item.name in FORBIDDEN_PUBLIC_MANUSCRIPT_FILENAMES
    ]
    if forbidden:
        names = ", ".join(str(item.relative_to(path)) for item in forbidden)
        raise RuntimeError(f"Private handoff bundle contains formal manuscript content: {names}")
