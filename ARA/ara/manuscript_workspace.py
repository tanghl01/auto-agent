"""Top-venue manuscript workspace management.

The workspace records formal manuscripts, reviews, revisions, and submission
packages with hashes and version metadata. Pointer metadata remains available
for workflows that need summaries without embedding full manuscript content.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


WORKSPACE_SCHEMA_VERSION = "ara.manuscript_private.topvenue_workspace.v1"
POINTER_SCHEMA_VERSION = "ara.manuscript_private.topvenue_pointer.v1"
DEFAULT_WORKSPACES_ROOT = Path(__file__).resolve().parent / "workspaces"
WORKSPACE_CATEGORIES = (
    "formal_manuscripts",
    "reviews",
    "revisions",
    "submission_packages",
)
_PROJECT_SLUG_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_UNSAFE_POINTER_KEYS = {
    "content",
    "contents",
    "text",
    "body",
    "latex",
    "markdown",
    "manuscript",
    "review",
}


class WorkspaceError(ValueError):
    """Raised when a manuscript workspace request is invalid."""


@dataclass(frozen=True)
class WorkspaceArtifactRecord:
    """Immutable manifest record for one manuscript artifact version."""

    artifact_id: str
    category: str
    role: str
    version: int
    source_path: str | None
    workspace_path: str
    workspace_relative_path: str
    sha256: str
    size_bytes: int
    created_at: str
    metadata: dict[str, Any]

    def to_manifest_entry(self) -> dict[str, Any]:
        return asdict(self)

    def to_pointer(self, workspace_root: Path, manifest_path: Path) -> dict[str, Any]:
        """Return pointer metadata without embedding manuscript content."""

        return {
            "schema_version": POINTER_SCHEMA_VERSION,
            "artifact_id": self.artifact_id,
            "category": self.category,
            "role": self.role,
            "version": self.version,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
            "private_workspace": str(workspace_root),
            "workspace_relative_path": self.workspace_relative_path,
            "manifest_path": str(manifest_path),
            "content_included": False,
        }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize_project_name(project_name: str) -> str:
    """Return a filesystem-safe project slug for workspace storage."""

    slug = _PROJECT_SLUG_RE.sub("-", str(project_name or "").strip()).strip(".-")
    if not slug:
        raise WorkspaceError("Workspace project name must not be empty.")
    return slug[:120]


def _safe_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    if not metadata:
        return {}
    safe: dict[str, Any] = {}
    for key, value in metadata.items():
        key_text = str(key)
        if key_text.lower() in _UNSAFE_POINTER_KEYS:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe[key_text] = value
        elif isinstance(value, (list, tuple)) and all(
            isinstance(item, (str, int, float, bool)) or item is None for item in value
        ):
            safe[key_text] = list(value)
        elif isinstance(value, dict) and all(
            isinstance(item, (str, int, float, bool)) or item is None for item in value.values()
        ):
            safe[key_text] = {str(item_key): item_value for item_key, item_value in value.items()}
    return safe


class TopVenueWorkspaceManager:
    """Manage top-tier manuscript artifacts for one ARA project."""

    def __init__(
        self,
        project_name: str,
        *,
        workspaces_root: str | Path | None = None,
    ) -> None:
        self.project_name = sanitize_project_name(project_name)
        self.workspaces_root = Path(workspaces_root) if workspaces_root is not None else DEFAULT_WORKSPACES_ROOT
        self.workspace_root = (self.workspaces_root / self.project_name).resolve()
        self.manifest_path = self.workspace_root / "workspace_manifest.json"
        self.history_path = self.workspace_root / "versions" / "history.jsonl"
        self._ensure_workspace()

    @classmethod
    def for_project(
        cls,
        project_name: str,
        *,
        workspaces_root: str | Path | None = None,
    ) -> "TopVenueWorkspaceManager":
        return cls(project_name, workspaces_root=workspaces_root)

    def _ensure_workspace(self) -> None:
        for category in WORKSPACE_CATEGORIES:
            (self.workspace_root / category).mkdir(parents=True, exist_ok=True)
        (self.workspace_root / "versions").mkdir(parents=True, exist_ok=True)
        if not self.manifest_path.exists():
            self._write_manifest(
                {
                    "schema_version": WORKSPACE_SCHEMA_VERSION,
                    "project": self.project_name,
                    "workspace_root": str(self.workspace_root),
                    "created_at": _now_iso(),
                    "updated_at": _now_iso(),
                    "categories": list(WORKSPACE_CATEGORIES),
                    "artifacts": [],
                }
            )

    def _read_manifest(self) -> dict[str, Any]:
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def _write_manifest(self, manifest: dict[str, Any]) -> None:
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")

    def _validate_category(self, category: str) -> str:
        if category not in WORKSPACE_CATEGORIES:
            raise WorkspaceError(
                f"Unsupported workspace category {category!r}; expected one of {', '.join(WORKSPACE_CATEGORIES)}."
            )
        return category

    def _next_version(self, artifact_id: str, category: str) -> int:
        manifest = self._read_manifest()
        versions = [
            int(item["version"])
            for item in manifest.get("artifacts", [])
            if item.get("artifact_id") == artifact_id and item.get("category") == category
        ]
        return max(versions, default=0) + 1

    def _record_copied_artifact(
        self,
        *,
        category: str,
        role: str,
        source_path: Path | None,
        workspace_path: Path,
        metadata: dict[str, Any] | None = None,
    ) -> WorkspaceArtifactRecord:
        category = self._validate_category(category)
        workspace_path = workspace_path.resolve()
        if self.workspace_root not in workspace_path.parents:
            raise WorkspaceError(f"Workspace artifact path escapes manuscript workspace: {workspace_path}")
        artifact_id = workspace_path.stem
        version = self._next_version(artifact_id, category)
        versioned_name = f"{artifact_id}.v{version}{workspace_path.suffix}"
        final_path = self.workspace_root / category / versioned_name
        if workspace_path != final_path:
            workspace_path.replace(final_path)
        record = WorkspaceArtifactRecord(
            artifact_id=artifact_id,
            category=category,
            role=role,
            version=version,
            source_path=str(source_path.resolve()) if source_path is not None else None,
            workspace_path=str(final_path),
            workspace_relative_path=final_path.relative_to(self.workspace_root).as_posix(),
            sha256=_sha256(final_path),
            size_bytes=final_path.stat().st_size,
            created_at=_now_iso(),
            metadata=_safe_metadata(metadata),
        )

        manifest = self._read_manifest()
        manifest["updated_at"] = record.created_at
        manifest.setdefault("artifacts", []).append(record.to_manifest_entry())
        self._write_manifest(manifest)

        version_path = self.workspace_root / "versions" / f"{record.artifact_id}.v{record.version}.json"
        version_path.write_text(json.dumps(record.to_manifest_entry(), indent=2, sort_keys=True), encoding="utf-8")
        category_version_dir = self.workspace_root / "versions" / record.category
        category_version_dir.mkdir(parents=True, exist_ok=True)
        (category_version_dir / f"{record.artifact_id}.v{record.version}.json").write_text(
            json.dumps(record.to_manifest_entry(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        with self.history_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_manifest_entry(), sort_keys=True) + "\n")
        return record

    def record_artifact(
        self,
        category: str,
        source_path: str | Path,
        *,
        artifact_name: str | None = None,
        role: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkspaceArtifactRecord:
        """Copy an existing file into workspace storage and record it."""

        category = self._validate_category(category)
        source = Path(source_path).resolve()
        if not source.is_file():
            raise WorkspaceError(f"Workspace artifact source does not exist or is not a file: {source}")
        name = artifact_name or source.name
        destination = self.workspace_root / category / Path(name).name
        shutil.copy2(source, destination)
        return self._record_copied_artifact(
            category=category,
            role=role or category[:-1],
            source_path=source,
            workspace_path=destination,
            metadata=metadata,
        )

    def write_artifact(
        self,
        category: str,
        artifact_name: str,
        content: str | bytes,
        *,
        role: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkspaceArtifactRecord:
        """Write content directly into workspace storage and record it."""

        category = self._validate_category(category)
        destination = self.workspace_root / category / Path(artifact_name).name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            destination.write_bytes(content)
        else:
            destination.write_text(content, encoding="utf-8", newline="\n")
        return self._record_copied_artifact(
            category=category,
            role=role or category[:-1],
            source_path=None,
            workspace_path=destination,
            metadata=metadata,
        )

    def record_formal_manuscript(self, source_path: str | Path, **kwargs: Any) -> WorkspaceArtifactRecord:
        return self.record_artifact("formal_manuscripts", source_path, **kwargs)

    def record_review(self, source_path: str | Path, **kwargs: Any) -> WorkspaceArtifactRecord:
        return self.record_artifact("reviews", source_path, **kwargs)

    def record_revision(self, source_path: str | Path, **kwargs: Any) -> WorkspaceArtifactRecord:
        return self.record_artifact("revisions", source_path, **kwargs)

    def record_submission_package(self, source_path: str | Path, **kwargs: Any) -> WorkspaceArtifactRecord:
        return self.record_artifact("submission_packages", source_path, **kwargs)

    def pointer_metadata(
        self,
        records: list[WorkspaceArtifactRecord] | None = None,
        *,
        status: str = "completed",
    ) -> dict[str, Any]:
        """Return public-safe metadata with artifact pointers only."""

        if records is None:
            records = [
                WorkspaceArtifactRecord(**item)
                for item in self._read_manifest().get("artifacts", [])
            ]
        return {
            "schema_version": POINTER_SCHEMA_VERSION,
            "project": self.project_name,
            "status": status,
            "private_workspace": str(self.workspace_root),
            "manifest_path": str(self.manifest_path),
            "artifact_count": len(records),
            "artifact_pointers": [
                record.to_pointer(self.workspace_root, self.manifest_path) for record in records
            ],
            "content_included": False,
        }

    def record_pipeline_outputs(
        self,
        project_root: str | Path,
        results: dict[str, Any],
    ) -> list[WorkspaceArtifactRecord]:
        """Archive known manuscript outputs from ARA pipeline results."""

        root = Path(project_root).resolve()
        records: list[WorkspaceArtifactRecord] = []

        def maybe_record(path_value: Any, category: str, role: str, stage: str) -> None:
            if not path_value:
                return
            path = Path(path_value)
            source = path if path.is_absolute() else root / path
            if source.is_file():
                records.append(
                    self.record_artifact(
                        category,
                        source,
                        role=role,
                        metadata={"stage": stage, "project_root": str(root)},
                    )
                )

        writing = results.get("writing") if isinstance(results.get("writing"), dict) else {}
        maybe_record(writing.get("blueprint_path"), "formal_manuscripts", "paper_blueprint", "writing")
        maybe_record(writing.get("author_profile_path"), "formal_manuscripts", "author_profile", "writing")
        maybe_record(writing.get("tex_path"), "formal_manuscripts", "latex_source", "writing")
        maybe_record(writing.get("pdf_path"), "formal_manuscripts", "compiled_pdf", "writing")
        maybe_record(writing.get("chinese_markdown_path"), "formal_manuscripts", "chinese_markdown", "writing")
        maybe_record(writing.get("chinese_tex_path"), "formal_manuscripts", "chinese_latex", "writing")
        maybe_record(writing.get("chinese_pdf_path"), "formal_manuscripts", "chinese_pdf", "writing")

        revision = results.get("revision") if isinstance(results.get("revision"), dict) else {}
        for key in ("review_path", "merged_review_path", "target_self_review_path"):
            maybe_record(revision.get(key), "reviews", key.removesuffix("_path"), "revision")
        for key in (
            "revised_tex_path",
            "revised_pdf_path",
            "change_log_path",
            "rebuttal_path",
            "chinese_markdown_path",
            "chinese_tex_path",
            "chinese_pdf_path",
        ):
            maybe_record(revision.get(key), "revisions", key.removesuffix("_path"), "revision")
        for key in (
            "submission_package_path",
            "submission_zip_path",
            "checklist_path",
            "forms_path",
            "required_forms_path",
            "submission_manifest_path",
        ):
            maybe_record(revision.get(key), "submission_packages", key.removesuffix("_path"), "revision")

        submission = results.get("submission") if isinstance(results.get("submission"), dict) else {}
        for key in (
            "submission_plan_path",
            "submission_report_path",
            "author_profile_path",
            "template_report_path",
            "adapted_main_tex_path",
        ):
            maybe_record(submission.get(key), "submission_packages", key.removesuffix("_path"), "submission")

        revisions_dir = root / "writing" / "revisions"
        if revisions_dir.is_dir():
            for review_path in sorted(revisions_dir.glob("round_*/review.json")):
                records.append(
                    self.record_artifact(
                        "reviews",
                        review_path,
                        role="round_review",
                        metadata={"stage": "revision", "round": review_path.parent.name},
                    )
                )
            for review_path in sorted(revisions_dir.glob("round_*/merged_review.json")):
                records.append(
                    self.record_artifact(
                        "reviews",
                        review_path,
                        role="merged_review",
                        metadata={"stage": "revision", "round": review_path.parent.name},
                    )
                )
            for review_path in sorted(revisions_dir.glob("round_*/target_self_review.json")):
                records.append(
                    self.record_artifact(
                        "reviews",
                        review_path,
                        role="target_self_review",
                        metadata={"stage": "revision", "round": review_path.parent.name},
                    )
                )
            for revision_path in (
                revisions_dir / "history.json",
                revisions_dir / "scientific_gap_report.json",
                revisions_dir / "best_checkpoint.json",
            ):
                if revision_path.is_file():
                    records.append(
                        self.record_artifact(
                            "revisions",
                            revision_path,
                            role=revision_path.stem,
                            metadata={"stage": "revision"},
                        )
                    )
        if "revision" in results:
            for final_path, role in (
                (root / "writing" / "paper" / "main.tex", "final_revised_latex"),
                (root / "writing" / "paper" / "main.pdf", "final_revised_pdf"),
                (root / "writing" / "paper" / "main.zh.md", "final_revised_chinese_markdown"),
                (root / "writing" / "paper" / "main.zh.tex", "final_revised_chinese_latex"),
                (root / "writing" / "paper" / "main.zh.pdf", "final_revised_chinese_pdf"),
            ):
                if final_path.is_file():
                    records.append(
                        self.record_artifact(
                            "revisions",
                            final_path,
                            role=role,
                            metadata={"stage": "revision"},
                        )
                    )
        for package_dir in (
            root / "writing" / "submission_package",
            root / "writing" / "submission_packages",
            root / "writing" / "submission",
        ):
            if package_dir.is_dir():
                for package_path in sorted(path for path in package_dir.rglob("*") if path.is_file()):
                    records.append(
                        self.record_artifact(
                            "submission_packages",
                            package_path,
                            role="submission_package_file",
                            metadata={"stage": "submission_package"},
                        )
                    )
        return records


def pointer_metadata_for_records(
    project_name: str,
    records: list[WorkspaceArtifactRecord],
    *,
    workspaces_root: str | Path | None = None,
    status: str = "completed",
) -> dict[str, Any]:
    project = sanitize_project_name(project_name)
    root = Path(workspaces_root) if workspaces_root is not None else DEFAULT_WORKSPACES_ROOT
    workspace_root = (root / project).resolve()
    manifest_path = workspace_root / "workspace_manifest.json"
    return {
        "schema_version": POINTER_SCHEMA_VERSION,
        "project": project,
        "status": status,
        "private_workspace": str(workspace_root),
        "manifest_path": str(manifest_path),
        "artifact_count": len(records),
        "artifact_pointers": [
            record.to_pointer(workspace_root, manifest_path) for record in records
        ],
        "content_included": False,
    }


def empty_pointer_metadata(
    project_name: str,
    *,
    workspaces_root: str | Path | None = None,
    status: str = "completed",
) -> dict[str, Any]:
    """Return pointer metadata for a run that produced no archived artifacts."""

    project = sanitize_project_name(project_name)
    root = Path(workspaces_root) if workspaces_root is not None else DEFAULT_WORKSPACES_ROOT
    workspace_root = (root / project).resolve()
    return {
        "schema_version": POINTER_SCHEMA_VERSION,
        "project": project,
        "status": status,
        "private_workspace": str(workspace_root),
        "manifest_path": str(workspace_root / "workspace_manifest.json"),
        "artifact_count": 0,
        "artifact_pointers": [],
        "content_included": False,
    }


__all__ = [
    "DEFAULT_WORKSPACES_ROOT",
    "POINTER_SCHEMA_VERSION",
    "WORKSPACE_CATEGORIES",
    "WORKSPACE_SCHEMA_VERSION",
    "TopVenueWorkspaceManager",
    "WorkspaceArtifactRecord",
    "WorkspaceError",
    "empty_pointer_metadata",
    "pointer_metadata_for_records",
    "sanitize_project_name",
]
