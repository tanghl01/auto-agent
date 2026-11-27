"""Build and validate final ARA release bundles."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ara.labs.bundle_ingest import BundleValidationResult, validate_result_bundle
from ara.reproduction.agent import OUTPUT_FILE_NAMES, PASSING_STATUSES, WORKSPACE_DIR_NAME
from ara.reproduction.bundle import ReproductionBundleValidationResult, validate_reproduction_bundle
from ara.reproduction.checker import ReproductionRunResult, run_reproduction_check


RELEASE_MANIFEST_SCHEMA_VERSION = "ara.release_bundle.v1"
VALIDATION_SCHEMA_VERSION = "ara.release_bundle.validation.v1"
BUILD_SCHEMA_VERSION = "ara.release_bundle.build.v1"
RELEASE_BUNDLE_TYPE = "ara_release_bundle"
DETERMINISTIC_CREATED_AT = "2026-05-18T00:00:00Z"

DEFAULT_RELEASE_PATHS = {
    "paper": "paper/paper.tex",
    "domain_result_bundle": "domain_result_bundle",
    "reproduction_bundle": "reproduction_bundle",
    "independent_reproduction_report": "independent_reproduction_report.md",
    "reproduction_status": "reproduction_status.json",
}

REQUIRED_RELEASE_NODES = {
    "release_manifest.json": "file",
    "paper": "dir",
    "domain_result_bundle": "dir",
    "reproduction_bundle": "dir",
    "independent_reproduction_report.md": "file",
    "reproduction_status.json": "file",
}


@dataclass(frozen=True)
class ReleaseValidationResult:
    path: Path
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    checks: list[dict[str, str]] = field(default_factory=list)
    domain_result_validation: BundleValidationResult | None = None
    reproduction_bundle_validation: ReproductionBundleValidationResult | None = None
    schema_version: str = VALIDATION_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "valid": self.valid,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "files": self.files,
            "checks": self.checks,
            "metadata": self.metadata,
            "domain_result_validation": (
                self.domain_result_validation.to_dict() if self.domain_result_validation else None
            ),
            "reproduction_bundle_validation": (
                self.reproduction_bundle_validation.to_dict() if self.reproduction_bundle_validation else None
            ),
        }


@dataclass(frozen=True)
class ReleaseBuildResult:
    path: Path
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    output_files: dict[str, str] = field(default_factory=dict)
    source_result_validation: BundleValidationResult | None = None
    source_reproduction_validation: ReproductionBundleValidationResult | None = None
    reproduction_run: ReproductionRunResult | None = None
    release_validation: ReleaseValidationResult | None = None
    schema_version: str = BUILD_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "valid": self.valid,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "output_files": dict(self.output_files),
            "source_result_validation": (
                self.source_result_validation.to_dict() if self.source_result_validation else None
            ),
            "source_reproduction_validation": (
                self.source_reproduction_validation.to_dict() if self.source_reproduction_validation else None
            ),
            "reproduction_run": self.reproduction_run.to_dict() if self.reproduction_run else None,
            "release_validation": self.release_validation.to_dict() if self.release_validation else None,
        }


def validate_release_bundle(release_path: str | Path) -> ReleaseValidationResult:
    """Validate the final release bundle contract."""
    path = Path(release_path).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    metadata: dict[str, Any] = {
        "required_nodes": dict(REQUIRED_RELEASE_NODES),
        "passing_reproduction_statuses": sorted(PASSING_STATUSES),
    }
    files: dict[str, dict[str, Any]] = {}
    checks: list[dict[str, str]] = []
    domain_validation: BundleValidationResult | None = None
    reproduction_validation: ReproductionBundleValidationResult | None = None

    if not path.exists():
        _check(checks, "release_path", "fail", "Release bundle path does not exist.")
        return ReleaseValidationResult(
            path=path,
            valid=False,
            errors=[f"Release bundle path does not exist: {path}"],
            metadata=metadata,
            checks=checks,
        )
    if not path.is_dir():
        _check(checks, "release_path", "fail", "Release bundle path is not a directory.")
        return ReleaseValidationResult(
            path=path,
            valid=False,
            errors=[f"Release bundle path is not a directory: {path}"],
            metadata=metadata,
            checks=checks,
        )

    _check(checks, "release_path", "pass", "Release bundle path exists and is a directory.")
    files = {relative: _node_report(path, relative, kind) for relative, kind in REQUIRED_RELEASE_NODES.items()}
    missing_nodes = [
        relative
        for relative, report in files.items()
        if not report["present"] or not report.get(f"is_{REQUIRED_RELEASE_NODES[relative]}", False)
    ]
    for relative in missing_nodes:
        kind = REQUIRED_RELEASE_NODES[relative]
        errors.append(f"Missing required release {kind}: {relative}")
    _check(
        checks,
        "required_nodes",
        "fail" if missing_nodes else "pass",
        "Required release files and directories are present."
        if not missing_nodes
        else "One or more required release files or directories are missing.",
    )

    manifest = _load_manifest(path / "release_manifest.json", errors, checks, metadata)
    release_paths = dict(DEFAULT_RELEASE_PATHS)
    if isinstance(manifest, dict):
        before_errors = len(errors)
        for key in DEFAULT_RELEASE_PATHS:
            release_paths[key] = _manifest_path(manifest, key, DEFAULT_RELEASE_PATHS[key], errors)
        _check(
            checks,
            "manifest_bindings",
            "fail" if len(errors) > before_errors else "pass",
            "release_manifest.json binds all required release members."
            if len(errors) == before_errors
            else "release_manifest.json has invalid release member bindings.",
        )
    metadata["release_paths"] = dict(release_paths)

    paper_path = _member_path(path, release_paths["paper"], errors, "release_manifest.json paper.path")
    domain_path = _member_path(
        path,
        release_paths["domain_result_bundle"],
        errors,
        "release_manifest.json domain_result_bundle.path",
    )
    reproduction_path = _member_path(
        path,
        release_paths["reproduction_bundle"],
        errors,
        "release_manifest.json reproduction_bundle.path",
    )
    report_path = _member_path(
        path,
        release_paths["independent_reproduction_report"],
        errors,
        "release_manifest.json independent_reproduction_report.path",
    )
    status_path = _member_path(
        path,
        release_paths["reproduction_status"],
        errors,
        "release_manifest.json reproduction_status.path",
    )

    _validate_paper_binding(path, paper_path, release_paths["paper"], manifest, errors, checks)
    _validate_report_binding(report_path, manifest, errors, checks)

    if domain_path and domain_path.exists() and domain_path.is_dir():
        before_errors = len(errors)
        domain_validation = validate_result_bundle(domain_path)
        if not domain_validation.valid:
            errors.extend(f"Domain result bundle validation failed: {error}" for error in domain_validation.errors)
        _check(
            checks,
            "domain_result_bundle",
            "fail" if len(errors) > before_errors else "pass",
            "Embedded domain result bundle validates."
            if len(errors) == before_errors
            else "Embedded domain result bundle failed validation.",
        )
        metadata["domain_result_bundle"] = {
            "path": str(domain_path),
            "valid": domain_validation.valid,
            "bundle_type": domain_validation.bundle_type,
        }
        _compare_manifest_value(manifest, "domain_result_bundle", "bundle_type", domain_validation.bundle_type, errors)
    elif domain_path:
        errors.append(f"Domain result bundle path is not a directory: {release_paths['domain_result_bundle']}")
        _check(checks, "domain_result_bundle", "fail", "Embedded domain result bundle is missing.")

    if reproduction_path and reproduction_path.exists() and reproduction_path.is_dir():
        before_errors = len(errors)
        reproduction_validation = validate_reproduction_bundle(reproduction_path)
        if not reproduction_validation.valid:
            errors.extend(
                f"Reproduction bundle validation failed: {error}" for error in reproduction_validation.errors
            )
        _check(
            checks,
            "reproduction_bundle",
            "fail" if len(errors) > before_errors else "pass",
            "Embedded reproduction bundle validates."
            if len(errors) == before_errors
            else "Embedded reproduction bundle failed validation.",
        )
        metadata["reproduction_bundle"] = {
            "path": str(reproduction_path),
            "valid": reproduction_validation.valid,
            "gate_ready": bool(reproduction_validation.metadata.get("gate_ready")),
        }
    elif reproduction_path:
        errors.append(f"Reproduction bundle path is not a directory: {release_paths['reproduction_bundle']}")
        _check(checks, "reproduction_bundle", "fail", "Embedded reproduction bundle is missing.")

    _validate_reproduction_status(
        release_root=path,
        status_path=status_path,
        report_path=report_path,
        reproduction_path=reproduction_path,
        manifest=manifest,
        metadata=metadata,
        errors=errors,
        checks=checks,
    )

    return ReleaseValidationResult(
        path=path,
        valid=not errors,
        errors=errors,
        warnings=warnings,
        metadata=metadata,
        files=files,
        checks=checks,
        domain_result_validation=domain_validation,
        reproduction_bundle_validation=reproduction_validation,
    )


def build_release_bundle(
    *,
    paper: str | Path,
    result_bundle: str | Path,
    reproduction_bundle: str | Path,
    out: str | Path,
) -> ReleaseBuildResult:
    """Copy validated inputs into a release bundle and run the reproduction gate."""
    paper_path = Path(paper).expanduser().resolve()
    result_path = Path(result_bundle).expanduser().resolve()
    reproduction_path = Path(reproduction_bundle).expanduser().resolve()
    out_path = Path(out).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    source_result_validation: BundleValidationResult | None = None
    source_reproduction_validation: ReproductionBundleValidationResult | None = None

    if not paper_path.exists() or not paper_path.is_file():
        errors.append(f"Paper path must be an existing file: {paper_path}")
    elif paper_path.is_symlink():
        errors.append(f"Paper path must not be a symlink: {paper_path}")

    source_result_validation = validate_result_bundle(result_path)
    if not source_result_validation.valid:
        errors.extend(f"Source domain result bundle invalid: {error}" for error in source_result_validation.errors)

    source_reproduction_validation = validate_reproduction_bundle(reproduction_path)
    if not source_reproduction_validation.valid:
        errors.extend(
            f"Source reproduction bundle invalid: {error}" for error in source_reproduction_validation.errors
        )

    if out_path.exists() and not out_path.is_dir():
        errors.append(f"Output path exists and is not a directory: {out_path}")
    elif out_path.exists() and any(out_path.iterdir()):
        errors.append(f"Output directory already exists and is not empty: {out_path}")
    if _path_is_within(out_path, result_path) or _path_is_within(out_path, reproduction_path):
        errors.append("Output directory must not be inside a source bundle directory.")

    if errors:
        return ReleaseBuildResult(
            path=out_path,
            valid=False,
            errors=errors,
            warnings=warnings,
            source_result_validation=source_result_validation,
            source_reproduction_validation=source_reproduction_validation,
        )

    try:
        out_path.mkdir(parents=True, exist_ok=True)
        paper_dir = out_path / "paper"
        paper_dir.mkdir()
        release_paper_path = paper_dir / paper_path.name
        shutil.copy2(paper_path, release_paper_path)

        release_result_path = out_path / "domain_result_bundle"
        release_reproduction_path = out_path / "reproduction_bundle"
        _copy_bundle_tree(result_path, release_result_path)
        _copy_bundle_tree(reproduction_path, release_reproduction_path, ignore_reproduction_outputs=True)

        reproduction_run = run_reproduction_check(release_reproduction_path, output_dir=out_path)
        manifest = _build_manifest(
            release_paper_path=release_paper_path,
            release_root=out_path,
            source_paper=paper_path,
            source_result_validation=source_result_validation,
            source_reproduction_validation=source_reproduction_validation,
            reproduction_run=reproduction_run,
        )
        manifest_path = out_path / "release_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        release_validation = validate_release_bundle(out_path)
    except Exception as exc:
        return ReleaseBuildResult(
            path=out_path,
            valid=False,
            errors=[f"Could not build release bundle: {exc}"],
            warnings=warnings,
            source_result_validation=source_result_validation,
            source_reproduction_validation=source_reproduction_validation,
        )

    build_errors = list(release_validation.errors)
    build_warnings = [*warnings, *release_validation.warnings]
    output_files = {
        "release_manifest.json": str(out_path / "release_manifest.json"),
        "paper": str(release_paper_path),
        "domain_result_bundle": str(release_result_path),
        "reproduction_bundle": str(release_reproduction_path),
        "independent_reproduction_report.md": str(out_path / "independent_reproduction_report.md"),
        "reproduction_status.json": str(out_path / "reproduction_status.json"),
    }
    return ReleaseBuildResult(
        path=out_path,
        valid=release_validation.valid,
        errors=build_errors,
        warnings=build_warnings,
        output_files=output_files,
        source_result_validation=source_result_validation,
        source_reproduction_validation=source_reproduction_validation,
        reproduction_run=reproduction_run,
        release_validation=release_validation,
    )


def _check(checks: list[dict[str, str]], check_id: str, status: str, message: str) -> None:
    checks.append({"id": check_id, "status": status, "message": message})


def _node_report(bundle_path: Path, relative: str, expected_kind: str) -> dict[str, Any]:
    node_path = bundle_path / relative
    report: dict[str, Any] = {
        "required": True,
        "expected_kind": expected_kind,
        "present": node_path.exists(),
        "is_file": node_path.is_file() if node_path.exists() else False,
        "is_dir": node_path.is_dir() if node_path.exists() else False,
    }
    if node_path.exists() and node_path.is_file():
        report["size_bytes"] = node_path.stat().st_size
    return report


def _load_manifest(
    manifest_path: Path,
    errors: list[str],
    checks: list[dict[str, str]],
    metadata: dict[str, Any],
) -> dict[str, Any] | None:
    if not manifest_path.exists() or not manifest_path.is_file():
        _check(checks, "release_manifest", "fail", "release_manifest.json is missing.")
        return None

    before_errors = len(errors)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Could not read JSON file release_manifest.json: {exc}")
        _check(checks, "release_manifest", "fail", "release_manifest.json is not readable JSON.")
        return None

    if not isinstance(manifest, dict):
        errors.append("release_manifest.json must contain a JSON object.")
        _check(checks, "release_manifest", "fail", "release_manifest.json is not an object.")
        return None

    metadata["release_manifest"] = manifest
    schema_version = manifest.get("schema_version")
    bundle_type = manifest.get("bundle_type")
    created_at = manifest.get("created_at")
    if schema_version != RELEASE_MANIFEST_SCHEMA_VERSION:
        errors.append(
            f"release_manifest.json field `schema_version` must be `{RELEASE_MANIFEST_SCHEMA_VERSION}`."
        )
    if bundle_type != RELEASE_BUNDLE_TYPE:
        errors.append(f"release_manifest.json field `bundle_type` must be `{RELEASE_BUNDLE_TYPE}`.")
    if not isinstance(created_at, str) or not created_at.strip():
        errors.append("release_manifest.json field `created_at` is required and must be a non-empty string.")

    metadata["bundle_type"] = bundle_type if isinstance(bundle_type, str) else None
    metadata["created_at"] = created_at if isinstance(created_at, str) else None
    _check(
        checks,
        "release_manifest",
        "fail" if len(errors) > before_errors else "pass",
        "release_manifest.json has required manifest fields."
        if len(errors) == before_errors
        else "release_manifest.json failed schema checks.",
    )
    return manifest


def _manifest_path(manifest: dict[str, Any], key: str, default: str, errors: list[str]) -> str:
    raw = manifest.get(key)
    path_value = ""
    if isinstance(raw, str):
        path_value = raw.strip()
    elif isinstance(raw, dict):
        value = raw.get("path")
        if isinstance(value, str):
            path_value = value.strip()
    if not path_value:
        errors.append(f"release_manifest.json field `{key}.path` is required and must be a non-empty string.")
        return default
    if not _safe_relative_path(path_value):
        errors.append(f"release_manifest.json field `{key}.path` must be a safe relative path.")
        return default
    return path_value


def _member_path(root: Path, relative: str, errors: list[str], source: str) -> Path | None:
    if not _safe_relative_path(relative):
        errors.append(f"{source} must be a safe relative path.")
        return None
    candidate = root / relative
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError:
        errors.append(f"{source} escapes the release bundle root: {relative}")
        return None
    return candidate


def _validate_paper_binding(
    release_root: Path,
    paper_path: Path | None,
    paper_relative: str,
    manifest: dict[str, Any] | None,
    errors: list[str],
    checks: list[dict[str, str]],
) -> None:
    before_errors = len(errors)
    parts = PurePosixPath(paper_relative).parts
    if not parts or parts[0] != "paper":
        errors.append("release_manifest.json paper.path must point inside the paper/ directory.")
    if paper_path is None or not paper_path.exists():
        errors.append(f"Paper file declared in release_manifest.json is missing: {paper_relative}")
    elif not paper_path.is_file():
        errors.append(f"Paper path declared in release_manifest.json is not a file: {paper_relative}")
    elif paper_path.stat().st_size == 0:
        errors.append(f"Paper file declared in release_manifest.json is empty: {paper_relative}")
    else:
        _compare_manifest_hash(manifest, "paper", paper_path, errors)

    paper_dir = release_root / "paper"
    if not paper_dir.exists() or not paper_dir.is_dir():
        errors.append("Release bundle must contain a paper/ directory.")
    _check(
        checks,
        "paper",
        "fail" if len(errors) > before_errors else "pass",
        "Paper artifact is present and bound by release_manifest.json."
        if len(errors) == before_errors
        else "Paper artifact binding failed validation.",
    )


def _validate_report_binding(
    report_path: Path | None,
    manifest: dict[str, Any] | None,
    errors: list[str],
    checks: list[dict[str, str]],
) -> None:
    before_errors = len(errors)
    if report_path is None or not report_path.exists():
        errors.append("independent_reproduction_report.md is missing.")
    elif not report_path.is_file():
        errors.append("independent_reproduction_report.md is not a file.")
    elif not report_path.read_text(encoding="utf-8").strip():
        errors.append("independent_reproduction_report.md must not be empty.")
    else:
        _compare_manifest_hash(manifest, "independent_reproduction_report", report_path, errors)
    _check(
        checks,
        "independent_reproduction_report",
        "fail" if len(errors) > before_errors else "pass",
        "Independent reproduction report is present."
        if len(errors) == before_errors
        else "Independent reproduction report failed validation.",
    )


def _validate_reproduction_status(
    *,
    release_root: Path,
    status_path: Path | None,
    report_path: Path | None,
    reproduction_path: Path | None,
    manifest: dict[str, Any] | None,
    metadata: dict[str, Any],
    errors: list[str],
    checks: list[dict[str, str]],
) -> None:
    before_errors = len(errors)
    status_payload: dict[str, Any] | None = None
    if status_path is None or not status_path.exists():
        errors.append("reproduction_status.json is missing.")
    elif not status_path.is_file():
        errors.append("reproduction_status.json is not a file.")
    else:
        try:
            loaded = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Could not read JSON file reproduction_status.json: {exc}")
        else:
            if isinstance(loaded, dict):
                status_payload = loaded
                _compare_manifest_hash(manifest, "reproduction_status", status_path, errors)
            else:
                errors.append("reproduction_status.json must contain a JSON object.")

    if status_payload is not None:
        status = status_payload.get("status")
        completion_allowed = status_payload.get("project_completion_allowed")
        validation_valid = status_payload.get("validation_valid")
        metadata["reproduction_status"] = {
            "status": status if isinstance(status, str) else None,
            "project_completion_allowed": completion_allowed if isinstance(completion_allowed, bool) else None,
            "validation_valid": validation_valid if isinstance(validation_valid, bool) else None,
        }
        if "status" in status_payload and not isinstance(status, str):
            errors.append("reproduction_status.json field `status` must be a string when present.")
        if "project_completion_allowed" in status_payload and not isinstance(completion_allowed, bool):
            errors.append("reproduction_status.json field `project_completion_allowed` must be a boolean when present.")
        if "validation_valid" in status_payload and not isinstance(validation_valid, bool):
            errors.append("reproduction_status.json field `validation_valid` must be a boolean when present.")

        _compare_status_path(
            release_root,
            status_payload.get("path"),
            reproduction_path,
            "reproduction_status.json field `path`",
            errors,
        )
        _compare_status_path(
            release_root,
            status_payload.get("status_path"),
            status_path,
            "reproduction_status.json field `status_path`",
            errors,
        )
        _compare_status_path(
            release_root,
            status_payload.get("report_path"),
            report_path,
            "reproduction_status.json field `report_path`",
            errors,
        )
        _compare_manifest_value(manifest, "reproduction_status", "status", status, errors)
        _compare_manifest_value(
            manifest,
            "reproduction_status",
            "project_completion_allowed",
            completion_allowed,
            errors,
        )

    _check(
        checks,
        "reproduction_status",
        "fail" if len(errors) > before_errors else "pass",
        "Reproduction status is present and structurally bound."
        if len(errors) == before_errors
        else "Reproduction status failed structural validation.",
    )


def _compare_status_path(
    release_root: Path,
    raw_value: Any,
    expected: Path | None,
    source: str,
    errors: list[str],
) -> None:
    if raw_value is None or expected is None:
        return
    if not isinstance(raw_value, str) or not raw_value.strip():
        errors.append(f"{source} must be a non-empty string when present.")
        return
    candidate = Path(raw_value).expanduser()
    if not candidate.is_absolute():
        candidate = release_root / candidate
    if candidate.resolve() != expected.resolve():
        errors.append(f"{source} must point to {expected}.")


def _compare_manifest_value(
    manifest: dict[str, Any] | None,
    section: str,
    field_name: str,
    actual: Any,
    errors: list[str],
) -> None:
    if not isinstance(manifest, dict):
        return
    raw = manifest.get(section)
    if not isinstance(raw, dict) or field_name not in raw:
        return
    expected = raw[field_name]
    if expected != actual:
        errors.append(f"release_manifest.json field `{section}.{field_name}` does not match validated release data.")


def _compare_manifest_hash(
    manifest: dict[str, Any] | None,
    section: str,
    path: Path,
    errors: list[str],
) -> None:
    if not isinstance(manifest, dict):
        return
    raw = manifest.get(section)
    if not isinstance(raw, dict) or "sha256" not in raw:
        return
    expected = raw.get("sha256")
    if not isinstance(expected, str) or not expected.strip():
        errors.append(f"release_manifest.json field `{section}.sha256` must be a non-empty string when present.")
        return
    actual = _sha256_file(path)
    if expected != actual:
        errors.append(f"release_manifest.json field `{section}.sha256` does not match {path.name}.")


def _copy_bundle_tree(source: Path, target: Path, *, ignore_reproduction_outputs: bool = False) -> None:
    def ignore(_directory: str, names: list[str]) -> set[str]:
        ignored = {name for name in names if name == "__pycache__" or name.endswith(".pyc")}
        if ignore_reproduction_outputs:
            ignored.update(
                name
                for name in names
                if name == WORKSPACE_DIR_NAME or name in OUTPUT_FILE_NAMES
            )
        return ignored

    shutil.copytree(source, target, ignore=ignore)


def _build_manifest(
    *,
    release_paper_path: Path,
    release_root: Path,
    source_paper: Path,
    source_result_validation: BundleValidationResult,
    source_reproduction_validation: ReproductionBundleValidationResult,
    reproduction_run: ReproductionRunResult,
) -> dict[str, Any]:
    paper_relative = release_paper_path.relative_to(release_root).as_posix()
    return {
        "schema_version": RELEASE_MANIFEST_SCHEMA_VERSION,
        "bundle_type": RELEASE_BUNDLE_TYPE,
        "created_at": DETERMINISTIC_CREATED_AT,
        "paper": {
            "path": paper_relative,
            "sha256": _sha256_file(release_paper_path),
            "source_name": source_paper.name,
        },
        "domain_result_bundle": {
            "path": "domain_result_bundle",
            "bundle_type": source_result_validation.bundle_type,
            "validation_schema_version": source_result_validation.schema_version,
            "validation_valid": source_result_validation.valid,
        },
        "reproduction_bundle": {
            "path": "reproduction_bundle",
            "validation_schema_version": source_reproduction_validation.schema_version,
            "validation_valid": source_reproduction_validation.valid,
        },
        "independent_reproduction_report": {
            "path": "independent_reproduction_report.md",
            "sha256": _sha256_file(release_root / "independent_reproduction_report.md"),
        },
        "reproduction_status": {
            "path": "reproduction_status.json",
            "sha256": _sha256_file(release_root / "reproduction_status.json"),
            "status": reproduction_run.status,
            "project_completion_allowed": reproduction_run.project_completion_allowed,
        },
    }


def _safe_relative_path(value: str) -> bool:
    if not value.strip():
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def _path_is_within(candidate: Path, parent: Path) -> bool:
    try:
        candidate.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
