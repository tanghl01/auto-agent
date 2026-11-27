"""Read-only checks for physically renaming the ARA repository."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

from ara.domain_context import repo_root


RENAME_COMPATIBILITY_SCHEMA_VERSION = "ara.rename_compatibility.v1"
LEGACY_REPO_SLUG = "auto-research-agent"
TARGET_REPO_SLUG = "ara"
PYTHON_PACKAGE = "ara"
LEGACY_PYTHON_PACKAGE = "auto_research_agent"
MIGRATION_DOC_PATH = "docs/ara_physical_rename_migration.zh.md"

_SCAN_ROOTS = ("README.md", "docs", "scripts", "ara")
_REFERENCE_PATTERNS = (
    LEGACY_REPO_SLUG,
    LEGACY_PYTHON_PACKAGE,
)
_SKIP_DIR_NAMES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    "__pycache__",
}
_SKIP_SUFFIXES = {
    ".pyc",
    ".png",
    ".jpg",
    ".jpeg",
    ".pdf",
    ".svg",
    ".zip",
}


def build_rename_compatibility_report(
    *,
    root: str | Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a deterministic physical-rename compatibility report.

    The report is intentionally read-only. It accepts the current legacy
    repository slug during the migration window and the target ``ara`` slug
    after the physical rename.
    """

    workspace = Path(root).expanduser().resolve() if root else repo_root()
    references = _scan_legacy_references(workspace)
    unsafe_references = [reference for reference in references if not reference["allowed"]]
    checks = [
        _check_python_package(workspace),
        _check_repository_slug(workspace),
        _check_legacy_path_fallback(workspace),
        _check_scripts_preserved(workspace),
        _check_reference_scan(references, unsafe_references),
        _check_migration_docs(workspace),
    ]
    blocked_checks = [check for check in checks if check["status"] == "blocked"]
    warning_checks = [check for check in checks if check["status"] == "warning"]

    return {
        "schema_version": RENAME_COMPATIBILITY_SCHEMA_VERSION,
        "generated_at": generated_at or _utc_now(),
        "status": "blocked" if blocked_checks else "ok",
        "root": str(workspace),
        "current_repo_slug": workspace.name,
        "legacy_repo_slug": LEGACY_REPO_SLUG,
        "target_repo_slug": TARGET_REPO_SLUG,
        "python_package": PYTHON_PACKAGE,
        "remote_repository_rename": {
            "status": "completed",
            "message": "Remote repository slug is expected to be `chainstart/ara`; legacy GitHub redirects may exist temporarily.",
        },
        "summary": {
            "check_count": len(checks),
            "blocked_check_count": len(blocked_checks),
            "warning_check_count": len(warning_checks),
            "legacy_reference_count": len(references),
            "unsafe_reference_count": len(unsafe_references),
        },
        "checks": checks,
        "legacy_references": references,
        "unsafe_references": unsafe_references,
        "migration_actions": [
            {
                "phase": "after_physical_rename",
                "action": "Keep the Python package and CLI as `ara`; scripts should resolve the repository root from their own location.",
            },
            {
                "phase": "remote_slug",
                "action": "Use `chainstart/ara` as the canonical remote repository.",
            },
            {
                "phase": "compatibility_window",
                "action": "Keep an `auto-research-agent` symlink or documented fallback for one development cycle.",
            },
            {
                "phase": "after_physical_rename",
                "action": "Update operator docs and harness invocations to point at the `ara` path, then retire the fallback after consumers migrate.",
            },
        ],
    }


def _check_python_package(root: Path) -> dict[str, Any]:
    package_path = root / PYTHON_PACKAGE
    legacy_package_path = root / LEGACY_PYTHON_PACKAGE
    exists = package_path.is_dir() and (package_path / "__init__.py").is_file()
    legacy_exists = legacy_package_path.exists()
    status = "pass" if exists and not legacy_exists else "blocked"
    details: list[str] = []
    if not exists:
        details.append(f"Expected Python package `{PYTHON_PACKAGE}` at {package_path}.")
    if legacy_exists:
        details.append(f"Unexpected legacy Python package path exists: {legacy_package_path}.")
    return {
        "id": "python_package_name",
        "status": status,
        "message": "Python package remains `ara` with no legacy package directory."
        if status == "pass"
        else "Python package layout is not rename-compatible.",
        "package_path": str(package_path),
        "legacy_package_path": str(legacy_package_path),
        "details": details,
    }


def _check_repository_slug(root: Path) -> dict[str, Any]:
    if root.name == TARGET_REPO_SLUG:
        return {
            "id": "repository_directory_slug",
            "status": "pass",
            "message": "Repository directory already uses the target slug `ara`.",
            "current_slug": root.name,
            "accepted_slugs": [LEGACY_REPO_SLUG, TARGET_REPO_SLUG],
        }
    if root.name == LEGACY_REPO_SLUG:
        return {
            "id": "repository_directory_slug",
            "status": "pass",
            "compatibility_state": "legacy_slug_current",
            "message": "Repository directory still uses `auto-research-agent`; this is supported only through the temporary legacy compatibility window.",
            "current_slug": root.name,
            "accepted_slugs": [LEGACY_REPO_SLUG, TARGET_REPO_SLUG],
        }
    return {
        "id": "repository_directory_slug",
        "status": "warning",
        "message": "Repository directory is neither the legacy slug nor the target slug.",
        "current_slug": root.name,
        "accepted_slugs": [LEGACY_REPO_SLUG, TARGET_REPO_SLUG],
    }


def _check_legacy_path_fallback(root: Path) -> dict[str, Any]:
    legacy_alias = root.parent / LEGACY_REPO_SLUG
    migration_doc = root / MIGRATION_DOC_PATH
    if root.name == LEGACY_REPO_SLUG:
        status = "pass"
        message = "Legacy path is the current path; a symlink fallback is only needed after the physical rename."
    elif legacy_alias.exists() and legacy_alias.resolve() == root:
        status = "pass"
        message = "Legacy path alias resolves to the target `ara` repository."
    elif migration_doc.is_file():
        status = "pass"
        message = "Legacy path fallback is documented for environments that cannot create a symlink."
    else:
        status = "warning"
        message = "No legacy path alias or migration document was found."
    return {
        "id": "legacy_path_fallback",
        "status": status,
        "message": message,
        "legacy_alias_path": str(legacy_alias),
        "migration_doc_path": str(migration_doc),
        "legacy_alias_exists": legacy_alias.exists(),
    }


def _check_scripts_preserved(root: Path) -> dict[str, Any]:
    scripts_dir = root / "scripts"
    expected_scripts = [
        "run_engineering_harness.sh",
        "start_ara_watchdog.sh",
        "status_ara_watchdog.sh",
        "stop_ara_watchdog.sh",
    ]
    missing_scripts = [script for script in expected_scripts if not (scripts_dir / script).is_file()]
    return {
        "id": "scripts_preserved",
        "status": "pass" if not missing_scripts else "blocked",
        "message": "Existing operational scripts are present."
        if not missing_scripts
        else "One or more expected operational scripts are missing.",
        "scripts_dir": str(scripts_dir),
        "expected_scripts": expected_scripts,
        "missing_scripts": missing_scripts,
    }


def _check_reference_scan(references: list[dict[str, Any]], unsafe_references: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": "legacy_reference_scan",
        "status": "pass" if not unsafe_references else "blocked",
        "message": "Legacy name references are documented compatibility references."
        if not unsafe_references
        else "Unsafe legacy name references remain in runtime code or scripts.",
        "scan_roots": list(_SCAN_ROOTS),
        "legacy_reference_count": len(references),
        "unsafe_reference_count": len(unsafe_references),
    }


def _check_migration_docs(root: Path) -> dict[str, Any]:
    doc_path = root / MIGRATION_DOC_PATH
    readme = root / "README.md"
    missing = [str(path) for path in (doc_path, readme) if not path.is_file()]
    if not missing:
        readme_text = readme.read_text(encoding="utf-8")
        doc_text = doc_path.read_text(encoding="utf-8")
        if "migration check-rename" in readme_text and LEGACY_REPO_SLUG in doc_text and TARGET_REPO_SLUG in doc_text:
            return {
                "id": "migration_documentation",
                "status": "pass",
                "message": "README and migration guide describe the physical rename compatibility path.",
                "doc_path": str(doc_path),
            }
        missing.append("README or migration guide does not mention the rename check and slug mapping.")
    return {
        "id": "migration_documentation",
        "status": "blocked",
        "message": "Physical rename migration documentation is incomplete.",
        "doc_path": str(doc_path),
        "missing": missing,
    }


def _scan_legacy_references(root: Path) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []
    for path in _iter_scan_files(root):
        rel_path = path.relative_to(root).as_posix()
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for line_number, line in enumerate(lines, start=1):
            for pattern in _REFERENCE_PATTERNS:
                if pattern not in line:
                    continue
                classification = _classify_reference(rel_path, line)
                references.append(
                    {
                        "path": rel_path,
                        "line": line_number,
                        "match": pattern,
                        "classification": classification["classification"],
                        "allowed": classification["allowed"],
                        "reason": classification["reason"],
                        "snippet": _snippet(line, pattern),
                    }
                )
    return references


def _iter_scan_files(root: Path) -> Iterable[Path]:
    for scan_root in _SCAN_ROOTS:
        path = root / scan_root
        if path.is_file():
            yield path
            continue
        if not path.is_dir():
            continue
        for candidate in sorted(path.rglob("*")):
            if not candidate.is_file():
                continue
            if any(part in _SKIP_DIR_NAMES for part in candidate.relative_to(root).parts):
                continue
            if candidate.suffix.lower() in _SKIP_SUFFIXES:
                continue
            yield candidate


def _classify_reference(rel_path: str, line: str) -> dict[str, Any]:
    if rel_path == "ara/labs/registry.py" and LEGACY_REPO_SLUG in line:
        return {
            "classification": "runtime_compatibility_alias",
            "allowed": True,
            "reason": "Lab registry keeps legacy repository names as aliases.",
        }
    if rel_path.startswith("ara/migration/"):
        return {
            "classification": "rename_check_definition",
            "allowed": True,
            "reason": "Rename checker constants and documentation need the legacy slug.",
        }
    if rel_path == "README.md" or rel_path.startswith("docs/"):
        return {
            "classification": "migration_documentation",
            "allowed": True,
            "reason": "Documentation may reference old and new repository names during migration.",
        }
    if LEGACY_PYTHON_PACKAGE in line:
        return {
            "classification": "legacy_python_package_reference",
            "allowed": False,
            "reason": "Runtime code must not import or create an `auto_research_agent` package.",
        }
    return {
        "classification": "unsafe_legacy_repo_reference",
        "allowed": False,
        "reason": "Runtime code and scripts should use location-relative paths or `ara` naming.",
    }


def _snippet(line: str, pattern: str) -> str:
    compact = re.sub(r"\s+", " ", line).strip()
    index = compact.find(pattern)
    if index < 0:
        return compact[:120]
    start = max(0, index - 45)
    end = min(len(compact), index + len(pattern) + 45)
    prefix = "..." if start else ""
    suffix = "..." if end < len(compact) else ""
    return f"{prefix}{compact[start:end]}{suffix}"


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
