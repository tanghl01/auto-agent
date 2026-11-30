"""Build a compact machine-readable status catalog for ARA workspaces."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping

from ara.domain_context import repo_root
from ara.labs.bundle_ingest import validate_result_bundle
from ara.labs.legacy_projects import LegacyProjectSnapshot, legacy_project_summary, list_legacy_projects
from ara.labs.onboarding import build_onboarding_plan
from ara.labs.registry import LabRegistry
from ara.pipeline_contract import (
    BUNDLE_BACKED_STAGES,
    LEGACY_PIPELINE_STAGES,
    PIPELINE_CONTRACT_SCHEMA_VERSION,
    bundle_backed_pipeline_enabled,
)
from ara.release.status import evaluate_release_completion_status


PROJECT_STATUS_CATALOG_SCHEMA_VERSION = "ara.project_status_catalog.v1"

_PRUNED_DIR_NAMES = {
    ".git",
    ".ara_venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
}


def build_project_status_catalog(
    *,
    root: str | Path | None = None,
    projects_dir: str | Path = "projects",
    cfg: Mapping[str, Any] | None = None,
    lab_registry: LabRegistry | None = None,
    smoke_report_path: str | Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build an index-only project status catalog.

    The catalog records paths, validation statuses, and small manifest-derived
    counts. It does not copy project artifacts, PDFs, or experiment datasets.
    """

    catalog_root = Path(root).expanduser().resolve() if root else repo_root()
    project_root = _resolve_under_root(catalog_root, projects_dir)
    config = dict(cfg or {})
    registry = lab_registry or LabRegistry.from_config(config)

    legacy_snapshots = list_legacy_projects(project_root)
    onboarding = build_onboarding_plan(registry)
    smoke_state = _build_smoke_state(smoke_report_path)
    result_bundles = _index_result_bundles(catalog_root)
    release_bundles = _index_release_bundles(catalog_root)
    domain_run_status = _build_domain_run_status(catalog_root, result_bundles)
    projects = _build_project_entries(
        legacy_snapshots=legacy_snapshots,
        result_bundles=result_bundles,
        release_bundles=release_bundles,
        onboarding=onboarding,
    )
    pipeline_readiness = _build_pipeline_readiness(
        cfg=config,
        onboarding=onboarding,
        result_bundles=result_bundles,
        release_bundles=release_bundles,
    )

    return {
        "schema_version": PROJECT_STATUS_CATALOG_SCHEMA_VERSION,
        "generated_at": generated_at or _utc_now(),
        "root": str(catalog_root),
        "projects_dir": str(project_root),
        "summary": _build_summary(
            legacy_snapshots=legacy_snapshots,
            result_bundles=result_bundles,
            release_bundles=release_bundles,
            onboarding=onboarding,
            pipeline_readiness=pipeline_readiness,
        ),
        "legacy_projects": [
            _legacy_project_catalog_entry(snapshot, onboarding, result_bundles, release_bundles)
            for snapshot in legacy_snapshots
        ],
        "known_result_bundles": result_bundles,
        "release_bundles": release_bundles,
        "domain_run_status": domain_run_status,
        "lab_onboarding_state": onboarding,
        "smoke_state": smoke_state,
        "pipeline_readiness": pipeline_readiness,
        "projects": projects,
        "next_recommended_action": _global_next_action(projects, onboarding, release_bundles, result_bundles),
    }


def write_project_status_catalog(catalog: Mapping[str, Any], output_path: str | Path) -> Path:
    """Write a catalog JSON file and return the resolved path."""

    path = Path(output_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _index_result_bundles(root: Path) -> list[dict[str, Any]]:
    bundles: list[dict[str, Any]] = []
    for manifest_path in _find_manifest_files(root, "bundle_manifest.json"):
        bundle_path = manifest_path.parent
        if (bundle_path / "release_manifest.json").is_file():
            continue
        validation = validate_result_bundle(bundle_path)
        metadata = validation.metadata
        artifact_paths = [
            str(artifact["path"])
            for artifact in metadata.get("artifacts", [])
            if isinstance(artifact, dict) and isinstance(artifact.get("path"), str)
        ]
        domain_run = _result_bundle_domain_run_status(
            root=root,
            bundle_path=bundle_path,
            manifest_path=manifest_path,
            validation_valid=validation.valid,
            bundle_type=validation.bundle_type,
            metadata=metadata,
        )
        embedded_release = _enclosing_release_bundle(bundle_path)
        bundles.append(
            {
                "path": str(bundle_path),
                "relative_path": _relative_to_root(root, bundle_path),
                "manifest_path": str(manifest_path),
                "status": "valid" if validation.valid else "invalid",
                "valid": validation.valid,
                "bundle_type": validation.bundle_type,
                "domain": metadata.get("domain"),
                "created_at": metadata.get("created_at"),
                "required_files": _required_file_index(validation.files),
                "artifact_count": int(metadata.get("artifact_count") or 0),
                "claim_count": int(metadata.get("claim_count") or 0),
                "artifact_paths": sorted(artifact_paths),
                "checks": _checks_summary(validation.checks),
                "errors": list(validation.errors),
                "warnings": list(validation.warnings),
                "domain_run_status": domain_run,
                "embedded_in_release_bundle": str(embedded_release) if embedded_release else None,
                "next_recommended_action": "ready_for_release" if validation.valid else "repair_result_bundle",
            }
        )
    return sorted(bundles, key=lambda item: item["relative_path"])


def _index_release_bundles(root: Path) -> list[dict[str, Any]]:
    bundles: list[dict[str, Any]] = []
    for manifest_path in _find_manifest_files(root, "release_manifest.json"):
        release_path = manifest_path.parent
        status = evaluate_release_completion_status(release_path)
        validation = status.release_validation
        release_paths = validation.metadata.get("release_paths", {}) if validation else {}
        bundles.append(
            {
                "path": str(release_path),
                "relative_path": _relative_to_root(root, release_path),
                "manifest_path": str(manifest_path),
                "status": status.status,
                "completed": status.completed,
                "project_completion_allowed": status.project_completion_allowed,
                "release_bundle_valid": status.release_bundle_valid,
                "bundle_type": (
                    validation.metadata.get("bundle_type")
                    if validation and isinstance(validation.metadata, dict)
                    else None
                ),
                "member_paths": _release_member_paths(release_path, release_paths),
                "reproduction_status": status.reproduction_status,
                "checks": _checks_summary(status.checks),
                "errors": list(status.errors),
                "warnings": list(status.warnings),
                "next_recommended_action": _release_next_action(status.status),
            }
        )
    return sorted(bundles, key=lambda item: item["relative_path"])


def _build_domain_run_status(root: Path, result_bundles: list[dict[str, Any]]) -> dict[str, Any]:
    runs = [
        dict(run)
        for run in (bundle.get("domain_run_status") for bundle in result_bundles)
        if isinstance(run, Mapping) and run.get("lab_id") in {"abra", "amra", "aira"}
    ]
    runs.extend(_index_reproduction_template_runs(root))
    runs = sorted(runs, key=lambda item: (str(item.get("lab_id") or ""), str(item.get("source_relative_path") or "")))

    domains: list[dict[str, Any]] = []
    by_lab: dict[str, dict[str, Any]] = {}
    for lab_id, label in [
        ("amra", "AMRA proof status"),
        ("abra", "ABRA evidence/replay status"),
        ("aira", "AIRA experiment/benchmark status"),
    ]:
        lab_runs = [run for run in runs if run.get("lab_id") == lab_id]
        health_counts: dict[str, int] = {}
        for run in lab_runs:
            _count(health_counts, run.get("health"))
        latest = lab_runs[-1] if lab_runs else None
        domain = {
            "lab_id": lab_id,
            "label": label,
            "run_count": len(lab_runs),
            "latest_status": latest.get("status") if latest else "missing",
            "latest_health": latest.get("health") if latest else "missing",
            "health_counts": health_counts,
            "runs": lab_runs,
        }
        domains.append(domain)
        by_lab[lab_id] = {
            "run_count": domain["run_count"],
            "latest_status": domain["latest_status"],
            "latest_health": domain["latest_health"],
            "health_counts": health_counts,
        }

    return {
        "schema_version": "ara.domain_run_status.v1",
        "summary": {
            "run_count": len(runs),
            "passing": sum(1 for run in runs if run.get("health") == "pass"),
            "attention_required": sum(1 for run in runs if run.get("health") in {"warn", "fail", "missing"}),
            "by_lab": by_lab,
        },
        "domains": domains,
        "runs": runs,
    }


def _result_bundle_domain_run_status(
    *,
    root: Path,
    bundle_path: Path,
    manifest_path: Path,
    validation_valid: bool,
    bundle_type: str | None,
    metadata: Mapping[str, Any],
) -> dict[str, Any]:
    lab_id = _bundle_lab_id(bundle_type, metadata.get("domain"))
    claims = _read_json_object(bundle_path / "claims.json").get("claims", [])
    claim_items = claims if isinstance(claims, list) else []
    artifacts = [item for item in _as_list(metadata.get("artifacts")) if isinstance(item, Mapping)]
    artifact_kinds = sorted(
        {
            str(artifact.get("kind") or "").strip()
            for artifact in artifacts
            if str(artifact.get("kind") or "").strip()
        }
    )
    base = {
        "source_type": "result_bundle",
        "source_path": str(bundle_path),
        "source_relative_path": _relative_to_root(root, bundle_path),
        "manifest_path": str(manifest_path),
        "bundle_type": bundle_type,
        "domain": metadata.get("domain"),
        "lab_id": lab_id,
        "valid": validation_valid,
        "artifact_count": int(metadata.get("artifact_count") or len(artifacts)),
        "claim_count": int(metadata.get("claim_count") or len(claim_items)),
        "artifact_kinds": artifact_kinds,
    }
    if lab_id == "amra":
        return {
            **base,
            "kind": "proof",
            "label": "AMRA proof status",
            "status": _first_claim_string(claim_items, "verification_status") or _first_claim_string(claim_items, "status") or "indexed",
            "health": _domain_health(
                validation_valid
                and bool(_matching_artifacts(artifacts, ("lean", "proof", "theorem", "verification")))
                and _first_claim_string(claim_items, "verification_status") in {"lean_verified", "verified"}
            ),
            "proof_status": _first_claim_string(claim_items, "verification_status"),
            "proof_artifacts": _matching_artifacts(artifacts, ("lean", "proof", "theorem", "verification")),
        }
    if lab_id == "abra":
        evidence_level = _first_claim_string(claim_items, "evidence_level")
        replay_artifacts = _matching_artifacts(artifacts, ("replay", "fork", "evidence", "trace"))
        return {
            **base,
            "kind": "evidence_replay",
            "label": "ABRA evidence/replay status",
            "status": "replayed" if replay_artifacts and evidence_level else _first_claim_string(claim_items, "status") or "indexed",
            "health": _domain_health(validation_valid and bool(replay_artifacts) and bool(evidence_level)),
            "evidence_level": evidence_level,
            "replay_artifacts": replay_artifacts,
        }
    if lab_id == "aira":
        reproduction_status = _first_claim_string(claim_items, "reproduction_status")
        benchmark_artifacts = _matching_artifacts(artifacts, ("benchmark", "metric", "table", "reproduction"))
        return {
            **base,
            "kind": "experiment_benchmark",
            "label": "AIRA experiment/benchmark status",
            "status": reproduction_status or ("benchmark_indexed" if benchmark_artifacts else "indexed"),
            "health": _domain_health(validation_valid and bool(benchmark_artifacts) and reproduction_status in {"reproduced", "replicated"}),
            "reproduction_status": reproduction_status,
            "benchmark_artifacts": benchmark_artifacts,
        }
    return {**base, "kind": "unknown", "label": "Unknown domain status", "status": "unknown", "health": "missing"}


def _index_reproduction_template_runs(root: Path) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for expected_path in _find_manifest_files(root, "expected_results.json"):
        bundle_path = expected_path.parent
        if not (bundle_path / "artifact_manifest.json").is_file():
            continue
        expected = _read_json_object(expected_path)
        templates = expected.get("domain_templates", [])
        if not isinstance(templates, list) or not templates:
            continue
        artifact_manifest = _read_json_object(bundle_path / "artifact_manifest.json")
        artifacts_by_id = {
            str(artifact.get("artifact_id")): artifact
            for artifact in _as_list(artifact_manifest.get("artifacts"))
            if isinstance(artifact, Mapping) and artifact.get("artifact_id")
        }
        for template in templates:
            if not isinstance(template, Mapping):
                continue
            run = _reproduction_template_run(
                root=root,
                bundle_path=bundle_path,
                expected_path=expected_path,
                template=template,
                artifacts_by_id=artifacts_by_id,
            )
            if run:
                runs.append(run)
    return runs


def _reproduction_template_run(
    *,
    root: Path,
    bundle_path: Path,
    expected_path: Path,
    template: Mapping[str, Any],
    artifacts_by_id: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any] | None:
    template_id = str(template.get("template") or "")
    lab_id = template_id.split(".", 1)[0] if "." in template_id else ""
    if lab_id not in {"abra", "amra", "aira"}:
        return None
    artifact_id = str(template.get("artifact_id") or "")
    artifact = artifacts_by_id.get(artifact_id, {})
    artifact_path = artifact.get("path")
    artifact_payload: Mapping[str, Any] = {}
    if isinstance(artifact_path, str):
        artifact_payload = _read_json_object(bundle_path / artifact_path)
    checks = _as_list(artifact_payload.get("checks"))
    checks_pass = bool(checks) and all(
        isinstance(check, Mapping) and str(check.get("status") or "").lower() == "pass"
        for check in checks
    )
    base = {
        "source_type": "reproduction_template",
        "source_path": str(bundle_path),
        "source_relative_path": _relative_to_root(root, bundle_path),
        "manifest_path": str(expected_path),
        "lab_id": lab_id,
        "domain": artifact_payload.get("domain") or lab_id,
        "kind": _template_kind(lab_id),
        "label": _template_label(lab_id),
        "result_id": template.get("result_id"),
        "claim_id": template.get("claim_id"),
        "artifact_id": artifact_id,
        "artifact_path": str(bundle_path / artifact_path) if isinstance(artifact_path, str) else None,
        "artifact_kind": artifact.get("kind"),
        "check_count": len(checks) if isinstance(checks, list) else 0,
    }
    if lab_id == "amra":
        proof = _as_mapping(artifact_payload.get("proof"))
        status = _first_string(proof, ("verification_status", "status")) or "indexed"
        return {
            **base,
            "status": status,
            "health": _domain_health(checks_pass and status in {"lean_verified", "verified"}),
            "proof_status": status,
            "theorem": proof.get("theorem"),
            "uses_sorry": proof.get("uses_sorry"),
        }
    if lab_id == "abra":
        evidence = _as_mapping(artifact_payload.get("evidence"))
        status = _first_string(evidence, ("status",)) or "indexed"
        return {
            **base,
            "status": status,
            "health": _domain_health(checks_pass and status in {"replayed", "verified", "supported"}),
            "evidence_level": evidence.get("evidence_level"),
            "replay_mode": _as_mapping(artifact_payload.get("replay")).get("mode"),
        }
    metrics = _as_mapping(artifact_payload.get("metrics"))
    improvement = metrics.get("improvement")
    return {
        **base,
        "status": "benchmarked" if improvement is not None else "indexed",
        "health": _domain_health(checks_pass and isinstance(improvement, (int, float))),
        "improvement": improvement,
        "benchmark_mode": _as_mapping(artifact_payload.get("benchmark")).get("mode"),
    }


def _build_project_entries(
    *,
    legacy_snapshots: list[LegacyProjectSnapshot],
    result_bundles: list[dict[str, Any]],
    release_bundles: list[dict[str, Any]],
    onboarding: Mapping[str, Any],
) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    for snapshot in legacy_snapshots:
        project_results = _entries_under(snapshot.path, result_bundles)
        project_releases = _entries_under(snapshot.path, release_bundles)
        readiness = _project_pipeline_readiness(snapshot, project_results, project_releases, onboarding)
        projects.append(
            {
                "name": snapshot.name,
                "path": str(snapshot.path),
                "source_type": "legacy_project",
                "legacy_domain": snapshot.legacy_domain,
                "canonical_lab_id": snapshot.canonical_lab_id,
                "compatibility_status": snapshot.compatibility_status,
                "pipeline_state": _read_project_pipeline_state(snapshot.path),
                "artifact_index": {key: list(value) for key, value in snapshot.artifact_paths.items()},
                "result_bundle_paths": [entry["path"] for entry in project_results],
                "release_bundle_paths": [entry["path"] for entry in project_releases],
                "pipeline_readiness": readiness,
                "next_recommended_action": _project_next_action(snapshot, project_results, project_releases, onboarding),
            }
        )
    return projects


def _legacy_project_catalog_entry(
    snapshot: LegacyProjectSnapshot,
    onboarding: Mapping[str, Any],
    result_bundles: list[dict[str, Any]],
    release_bundles: list[dict[str, Any]],
) -> dict[str, Any]:
    payload = snapshot.to_dict()
    project_results = _entries_under(snapshot.path, result_bundles)
    project_releases = _entries_under(snapshot.path, release_bundles)
    payload["pipeline_state"] = _read_project_pipeline_state(snapshot.path)
    payload["pipeline_readiness"] = _project_pipeline_readiness(snapshot, project_results, project_releases, onboarding)
    payload["result_bundle_paths"] = [entry["path"] for entry in project_results]
    payload["release_bundle_paths"] = [entry["path"] for entry in project_releases]
    payload["next_recommended_action"] = _project_next_action(
        snapshot,
        project_results,
        project_releases,
        onboarding,
    )
    return payload


def _build_pipeline_readiness(
    *,
    cfg: Mapping[str, Any],
    onboarding: Mapping[str, Any],
    result_bundles: list[dict[str, Any]],
    release_bundles: list[dict[str, Any]],
) -> dict[str, Any]:
    ready_labs = int(onboarding.get("summary", {}).get("ready", 0))
    blocked_labs = int(onboarding.get("summary", {}).get("blocked", 0))
    missing_labs = int(onboarding.get("summary", {}).get("missing", 0))
    valid_results = [bundle for bundle in result_bundles if bundle.get("valid")]
    completed_releases = [bundle for bundle in release_bundles if bundle.get("status") == "completed"]
    needs_reproduction = [
        bundle
        for bundle in release_bundles
        if bundle.get("status") in {"needs_reproduction", "failed"}
    ]

    if completed_releases:
        status = "completed_release_available"
    elif needs_reproduction:
        status = "needs_reproduction"
    elif valid_results and ready_labs:
        status = "ready_for_release_inputs"
    elif missing_labs or blocked_labs:
        status = "needs_domain_lab"
    else:
        status = "waiting_for_result_bundle"

    return {
        "schema_version": PIPELINE_CONTRACT_SCHEMA_VERSION,
        "status": status,
        "bundle_backed_pipeline_enabled": bundle_backed_pipeline_enabled(cfg),
        "legacy_pipeline_preserved": True,
        "legacy_stages": list(LEGACY_PIPELINE_STAGES),
        "bundle_backed_stages": list(BUNDLE_BACKED_STAGES),
        "checks": [
            {
                "id": "domain_labs",
                "status": "pass" if ready_labs else "block",
                "ready": ready_labs,
                "blocked": blocked_labs,
                "missing": missing_labs,
            },
            {
                "id": "result_bundles",
                "status": "pass" if valid_results else "pending",
                "valid": len(valid_results),
                "total": len(result_bundles),
            },
            {
                "id": "release_bundles",
                "status": "pass" if completed_releases else ("block" if needs_reproduction else "pending"),
                "completed": len(completed_releases),
                "needs_reproduction_or_failed": len(needs_reproduction),
                "total": len(release_bundles),
            },
        ],
        "next_recommended_action": _pipeline_next_action(status),
    }


def _build_smoke_state(smoke_report_path: str | Path | None) -> dict[str, Any]:
    if not smoke_report_path:
        return {
            "available": False,
            "status": "not_run",
            "source_path": None,
            "message": "No domain smoke report was supplied; run `python3 -m ara labs smoke --json` to refresh it.",
        }

    path = Path(smoke_report_path).expanduser().resolve()
    if not path.is_file():
        return {
            "available": False,
            "status": "missing",
            "source_path": str(path),
            "message": "Smoke report path does not exist or is not a file.",
        }

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "available": False,
            "status": "invalid",
            "source_path": str(path),
            "message": f"Smoke report is not readable JSON: {exc}",
        }

    labs = payload.get("labs", []) if isinstance(payload, dict) else []
    return {
        "available": True,
        "status": payload.get("status") if isinstance(payload, dict) else "invalid",
        "source_path": str(path),
        "schema_version": payload.get("schema_version") if isinstance(payload, dict) else None,
        "summary": payload.get("summary") if isinstance(payload, dict) else None,
        "labs": [
            {
                "lab_id": lab.get("lab_id"),
                "status": lab.get("status"),
                "path": lab.get("path") or lab.get("repo_path"),
                "manifest_path": lab.get("manifest_path"),
            }
            for lab in labs
            if isinstance(lab, dict)
        ],
    }


def _build_summary(
    *,
    legacy_snapshots: list[LegacyProjectSnapshot],
    result_bundles: list[dict[str, Any]],
    release_bundles: list[dict[str, Any]],
    onboarding: Mapping[str, Any],
    pipeline_readiness: Mapping[str, Any],
) -> dict[str, Any]:
    valid_results = sum(1 for bundle in result_bundles if bundle.get("valid"))
    release_statuses: dict[str, int] = {}
    for bundle in release_bundles:
        status = str(bundle.get("status") or "unknown")
        release_statuses[status] = release_statuses.get(status, 0) + 1
    return {
        "legacy_projects": legacy_project_summary(legacy_snapshots),
        "legacy_project_count": len(legacy_snapshots),
        "known_result_bundle_count": len(result_bundles),
        "valid_result_bundle_count": valid_results,
        "release_bundle_count": len(release_bundles),
        "release_bundles_by_status": release_statuses,
        "lab_onboarding": dict(onboarding.get("summary", {})),
        "pipeline_readiness_status": pipeline_readiness.get("status"),
    }


def _project_pipeline_readiness(
    snapshot: LegacyProjectSnapshot,
    result_bundles: list[dict[str, Any]],
    release_bundles: list[dict[str, Any]],
    onboarding: Mapping[str, Any],
) -> dict[str, Any]:
    lab_status = _lab_status(onboarding, snapshot.canonical_lab_id)
    release_statuses = [str(bundle.get("status") or "unknown") for bundle in release_bundles]
    valid_result_count = sum(1 for bundle in result_bundles if bundle.get("valid"))
    if "completed" in release_statuses:
        status = "completed"
    elif any(item in {"needs_reproduction", "failed"} for item in release_statuses):
        status = "needs_reproduction"
    elif valid_result_count:
        status = "ready_for_release"
    elif snapshot.compatible:
        status = "legacy_read_only"
    elif lab_status in {"missing", "blocked"}:
        status = "needs_domain_lab"
    else:
        status = "unknown"
    return {
        "status": status,
        "lab_status": lab_status,
        "valid_result_bundle_count": valid_result_count,
        "release_statuses": release_statuses,
    }


def _project_next_action(
    snapshot: LegacyProjectSnapshot,
    result_bundles: list[dict[str, Any]],
    release_bundles: list[dict[str, Any]],
    onboarding: Mapping[str, Any],
) -> str:
    release_statuses = {str(bundle.get("status") or "unknown") for bundle in release_bundles}
    if "completed" in release_statuses:
        return "preserve_legacy_artifacts"
    if release_statuses & {"needs_reproduction", "failed"}:
        return "run_reproduction"
    if any(bundle.get("valid") for bundle in result_bundles):
        return "ready_for_release"
    if snapshot.compatible:
        return "export_sidecar"
    if _lab_status(onboarding, snapshot.canonical_lab_id) in {"missing", "blocked"}:
        return "needs_domain_lab"
    return "preserve_legacy_artifacts"


def _global_next_action(
    projects: list[dict[str, Any]],
    onboarding: Mapping[str, Any],
    release_bundles: list[dict[str, Any]],
    result_bundles: list[dict[str, Any]],
) -> str:
    project_actions = [str(project.get("next_recommended_action")) for project in projects]
    if any(bundle.get("status") in {"needs_reproduction", "failed"} for bundle in release_bundles):
        return "run_reproduction"
    if "export_sidecar" in project_actions:
        return "export_sidecar"
    if any(bundle.get("valid") for bundle in result_bundles):
        return "ready_for_release"
    summary = onboarding.get("summary", {})
    if int(summary.get("missing", 0)) or int(summary.get("blocked", 0)):
        return "needs_domain_lab"
    return "preserve_legacy_artifacts"


def _pipeline_next_action(status: str) -> str:
    if status == "needs_domain_lab":
        return "needs_domain_lab"
    if status == "needs_reproduction":
        return "run_reproduction"
    if status == "ready_for_release_inputs":
        return "ready_for_release"
    return "preserve_legacy_artifacts"


def _release_next_action(status: str) -> str:
    if status == "completed":
        return "preserve_legacy_artifacts"
    if status in {"needs_reproduction", "failed"}:
        return "run_reproduction"
    return "ready_for_release"


def _find_manifest_files(root: Path, manifest_name: str) -> list[Path]:
    matches: list[Path] = []
    for current, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in _PRUNED_DIR_NAMES and not name.endswith(".egg-info")
        )
        if manifest_name in filenames:
            matches.append(Path(current) / manifest_name)
    return sorted(matches)


def _read_project_pipeline_state(project_path: Path) -> dict[str, Any]:
    files: dict[str, dict[str, Any]] = {}
    statuses: list[str] = []
    for relative in ["pipeline_status.json", "pipeline_results.json", "pipeline_run.json"]:
        path = project_path / relative
        if not path.is_file():
            continue
        entry: dict[str, Any] = {"path": str(path), "present": True}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            entry["readable"] = False
            entry["error"] = str(exc)
        else:
            entry["readable"] = isinstance(payload, dict)
            if isinstance(payload, dict):
                status = _first_string(payload, ("status", "state", "final_state"))
                topic = _first_string(payload, ("topic", "project_name", "name"))
                if status:
                    entry["status"] = status
                    statuses.append(status)
                if topic:
                    entry["label"] = topic
        files[relative] = entry
    return {
        "status": statuses[0] if statuses else "unknown",
        "files": files,
    }


def _required_file_index(files: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for relative, report in files.items():
        indexed[relative] = {
            "present": bool(report.get("present")),
            "is_file": bool(report.get("is_file")),
            "size_bytes": report.get("size_bytes"),
        }
    return indexed


def _release_member_paths(release_path: Path, release_paths: Any) -> dict[str, str | None]:
    if not isinstance(release_paths, Mapping):
        release_paths = {}
    indexed: dict[str, str | None] = {"release_manifest": (release_path / "release_manifest.json").as_posix()}
    for key in [
        "paper",
        "domain_result_bundle",
        "reproduction_bundle",
        "independent_reproduction_report",
        "reproduction_status",
    ]:
        relative = release_paths.get(key)
        indexed[key] = (release_path / relative).as_posix() if isinstance(relative, str) else None
    return indexed


def _checks_summary(checks: list[Mapping[str, Any]]) -> list[dict[str, str]]:
    summary: list[dict[str, str]] = []
    for check in checks:
        check_id = check.get("id") or check.get("code") or check.get("name")
        status = check.get("status")
        if isinstance(check_id, str) and isinstance(status, str):
            summary.append({"id": check_id, "status": status})
    return summary


def _entries_under(project_path: Path, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    project_resolved = project_path.resolve()
    for entry in entries:
        try:
            Path(str(entry["path"])).resolve().relative_to(project_resolved)
        except (KeyError, ValueError):
            continue
        selected.append(entry)
    return selected


def _lab_status(onboarding: Mapping[str, Any], lab_id: str) -> str:
    for lab in onboarding.get("labs", []):
        if isinstance(lab, Mapping) and lab.get("lab_id") == lab_id:
            return str(lab.get("status") or "unknown")
    return "unknown"


def _enclosing_release_bundle(path: Path) -> Path | None:
    for parent in [path, *path.parents]:
        if (parent / "release_manifest.json").is_file():
            return parent
    return None


def _resolve_under_root(root: Path, path: str | Path) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.resolve()


def _relative_to_root(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path)


def _first_string(payload: Mapping[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _first_claim_string(claims: list[Any], key: str) -> str | None:
    for claim in claims:
        if not isinstance(claim, Mapping):
            continue
        value = claim.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _bundle_lab_id(bundle_type: str | None, domain: Any) -> str:
    bundle = str(bundle_type or "").lower()
    if bundle.startswith("abra_") or bundle == "abra_result_bundle":
        return "abra"
    if bundle.startswith("amra_") or bundle == "amra_result_bundle":
        return "amra"
    if bundle.startswith("aira_") or bundle == "aira_result_bundle":
        return "aira"
    domain_text = str(domain or "").lower()
    if domain_text in {"blockchain_security", "abra"}:
        return "abra"
    if domain_text in {"formal_math", "amra"}:
        return "amra"
    if domain_text in {"ai_ml", "aira"}:
        return "aira"
    return "unknown"


def _matching_artifacts(artifacts: list[Mapping[str, Any]], tokens: tuple[str, ...]) -> list[dict[str, str]]:
    matches: list[dict[str, str]] = []
    for artifact in artifacts:
        haystack = " ".join(
            str(artifact.get(key) or "").lower()
            for key in ("artifact_id", "kind", "path", "description")
        )
        if not any(token in haystack for token in tokens):
            continue
        matches.append(
            {
                "artifact_id": str(artifact.get("artifact_id") or ""),
                "kind": str(artifact.get("kind") or ""),
                "path": str(artifact.get("path") or ""),
            }
        )
    return matches


def _domain_health(passing: bool) -> str:
    return "pass" if passing else "fail"


def _template_kind(lab_id: str) -> str:
    return {
        "amra": "proof",
        "abra": "evidence_replay",
        "aira": "experiment_benchmark",
    }.get(lab_id, "unknown")


def _template_label(lab_id: str) -> str:
    return {
        "amra": "AMRA proof status",
        "abra": "ABRA evidence/replay status",
        "aira": "AIRA experiment/benchmark status",
    }.get(lab_id, "Unknown domain status")


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _count(counter: dict[str, int], value: Any) -> None:
    if isinstance(value, str) and value.strip():
        counter[value.strip()] = counter.get(value.strip(), 0) + 1


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
