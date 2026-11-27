"""Unified operator dashboard for ARA ecosystem state."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ara.catalog import build_project_status_catalog
from ara.labs.bundle_ingest import validate_result_bundle
from ara.labs.registry import LabRegistry
from ara.drafting.context import build_claim_backed_drafting_context


UNIFIED_DASHBOARD_SCHEMA_VERSION = "ara.unified_dashboard.v1"


def build_unified_dashboard(
    *,
    root: str | Path | None = None,
    projects_dir: str | Path = "projects",
    cfg: Mapping[str, Any] | None = None,
    lab_registry: LabRegistry | None = None,
    smoke_report_path: str | Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a JSON-safe, index-only operator dashboard.

    The dashboard deliberately records paths, manifest fields, validation
    statuses, and claim summaries. It does not copy experiment artifacts,
    datasets, PDFs, or release members.
    """

    catalog = build_project_status_catalog(
        root=root,
        projects_dir=projects_dir,
        cfg=cfg,
        lab_registry=lab_registry,
        smoke_report_path=smoke_report_path,
        generated_at=generated_at,
    )
    result_bundles, claims = _build_result_bundle_views(catalog["known_result_bundles"])
    release_bundles = _build_release_views(catalog["release_bundles"])
    reproduction = _build_reproduction_view(release_bundles)
    domain_runs = _as_mapping(catalog.get("domain_run_status"))
    legacy_artifacts = _build_legacy_artifact_view(catalog["legacy_projects"])
    operator = _build_operator_view(
        catalog=catalog,
        result_bundles=result_bundles,
        release_bundles=release_bundles,
    )

    return {
        "schema_version": UNIFIED_DASHBOARD_SCHEMA_VERSION,
        "generated_at": catalog["generated_at"],
        "root": catalog["root"],
        "projects_dir": catalog["projects_dir"],
        "artifact_policy": {
            "mode": "index_only",
            "copies_large_artifacts": False,
            "copied_artifacts": [],
            "indexed_fields": [
                "path",
                "relative_path",
                "manifest_path",
                "artifact_paths",
                "member_paths",
            ],
        },
        "summary": _build_dashboard_summary(
            catalog=catalog,
            result_bundles=result_bundles,
            claims=claims,
            release_bundles=release_bundles,
            reproduction=reproduction,
            domain_runs=domain_runs,
        ),
        "ecosystem": {
            "ara": {
                "pipeline_readiness": catalog["pipeline_readiness"],
                "smoke_state": catalog["smoke_state"],
                "project_catalog_schema_version": catalog["schema_version"],
                "domain_run_status_schema_version": domain_runs.get("schema_version"),
            },
            "labs": catalog["lab_onboarding_state"]["labs"],
            "lab_summary": catalog["lab_onboarding_state"]["summary"],
        },
        "projects": _build_project_views(catalog["projects"]),
        "legacy_artifacts": legacy_artifacts,
        "result_bundles": result_bundles,
        "claims": claims,
        "domain_runs": domain_runs,
        "release_bundles": release_bundles,
        "reproduction": reproduction,
        "operator": operator,
        "source_catalog": {
            "schema_version": catalog["schema_version"],
            "summary": catalog["summary"],
            "next_recommended_action": catalog["next_recommended_action"],
        },
    }


def render_unified_dashboard_markdown(dashboard: Mapping[str, Any]) -> str:
    """Render a compact Markdown operator view for a dashboard payload."""

    summary = _as_mapping(dashboard.get("summary"))
    operator = _as_mapping(dashboard.get("operator"))
    ecosystem = _as_mapping(dashboard.get("ecosystem"))
    reproduction = _as_mapping(dashboard.get("reproduction"))
    claims = _as_mapping(dashboard.get("claims"))
    domain_runs = _as_mapping(dashboard.get("domain_runs"))

    lines = [
        "# ARA Unified Operator Dashboard",
        "",
        f"Generated: `{dashboard.get('generated_at', 'unknown')}`",
        f"Root: `{dashboard.get('root', 'unknown')}`",
        f"Overall status: `{operator.get('overall_status', 'unknown')}`",
        f"Next action: `{operator.get('next_recommended_action', 'none')}`",
        "",
        "## Summary",
        "",
    ]
    lines.extend(
        _markdown_table(
            ["Metric", "Value"],
            [
                ["Projects", summary.get("project_count", 0)],
                ["Legacy projects", summary.get("legacy_project_count", 0)],
                ["Result bundles", summary.get("result_bundle_count", 0)],
                ["Valid result bundles", summary.get("valid_result_bundle_count", 0)],
                ["Claims", summary.get("claim_count", 0)],
                ["Citable claims", summary.get("citable_claim_count", 0)],
                ["Release bundles", summary.get("release_bundle_count", 0)],
                ["Completed releases", summary.get("completed_release_count", 0)],
                ["Reproduction passed", _as_mapping(reproduction.get("summary")).get("pass", 0)],
                ["Domain runs", summary.get("domain_run_count", 0)],
            ],
        )
    )

    lines.extend(["", "## Labs", ""])
    lab_rows = []
    for lab in _as_list(ecosystem.get("labs")):
        lab_map = _as_mapping(lab)
        lab_rows.append(
            [
                lab_map.get("display_name") or str(lab_map.get("lab_id", "")).upper(),
                lab_map.get("status", "unknown"),
                lab_map.get("registry_status", "unknown"),
                lab_map.get("expected_result_bundle_type", ""),
                lab_map.get("path") or "",
            ]
        )
    lines.extend(_markdown_table(["Lab", "Status", "Registry", "Bundle", "Path"], lab_rows))

    lines.extend(["", "## Projects", ""])
    project_rows = []
    for project in _as_list(dashboard.get("projects")):
        project_map = _as_mapping(project)
        readiness = _as_mapping(project_map.get("pipeline_readiness"))
        project_rows.append(
            [
                project_map.get("name", ""),
                project_map.get("canonical_lab_id", ""),
                readiness.get("status", "unknown"),
                project_map.get("release_bundle_count", 0),
                project_map.get("next_recommended_action", ""),
            ]
        )
    lines.extend(_markdown_table(["Project", "Lab", "Readiness", "Releases", "Next Action"], project_rows))

    lines.extend(["", "## Result Bundles", ""])
    bundle_rows = []
    for bundle in _as_list(dashboard.get("result_bundles")):
        bundle_map = _as_mapping(bundle)
        claim_summary = _as_mapping(bundle_map.get("claim_summary"))
        bundle_rows.append(
            [
                bundle_map.get("relative_path", ""),
                bundle_map.get("bundle_type", ""),
                bundle_map.get("status", ""),
                claim_summary.get("total", 0),
                claim_summary.get("citable", 0),
                bundle_map.get("next_recommended_action", ""),
            ]
        )
    lines.extend(
        _markdown_table(
            ["Bundle", "Type", "Status", "Claims", "Citable", "Next Action"],
            bundle_rows,
        )
    )

    lines.extend(["", "## Claims", ""])
    claim_rows = []
    for claim in _as_list(claims.get("items")):
        claim_map = _as_mapping(claim)
        claim_rows.append(
            [
                claim_map.get("claim_id", ""),
                claim_map.get("bundle_type", ""),
                claim_map.get("status", ""),
                claim_map.get("operator_status", ""),
                claim_map.get("evidence_level")
                or claim_map.get("verification_status")
                or claim_map.get("reproduction_status")
                or "",
            ]
        )
    lines.extend(_markdown_table(["Claim", "Bundle", "Status", "Operator", "Evidence"], claim_rows))

    lines.extend(["", "## Domain Run Status", ""])
    domain_rows = []
    for domain in _as_list(domain_runs.get("domains")):
        domain_map = _as_mapping(domain)
        domain_rows.append(
            [
                str(domain_map.get("lab_id", "")).upper(),
                domain_map.get("label", ""),
                domain_map.get("latest_status", ""),
                domain_map.get("latest_health", ""),
                domain_map.get("run_count", 0),
            ]
        )
    lines.extend(_markdown_table(["Lab", "Board", "Latest Status", "Health", "Runs"], domain_rows))

    lines.extend(["", "## Domain Run Sources", ""])
    run_rows = []
    for run in _as_list(domain_runs.get("runs")):
        run_map = _as_mapping(run)
        run_rows.append(
            [
                str(run_map.get("lab_id", "")).upper(),
                run_map.get("kind", ""),
                run_map.get("status", ""),
                run_map.get("health", ""),
                run_map.get("source_type", ""),
                run_map.get("source_relative_path", ""),
            ]
        )
    lines.extend(_markdown_table(["Lab", "Kind", "Status", "Health", "Source", "Path"], run_rows))

    lines.extend(["", "## Releases And Reproduction", ""])
    release_rows = []
    for release in _as_list(dashboard.get("release_bundles")):
        release_map = _as_mapping(release)
        release_rows.append(
            [
                release_map.get("relative_path", ""),
                release_map.get("status", ""),
                release_map.get("reproduction_status_label", ""),
                str(release_map.get("project_completion_allowed", False)).lower(),
                release_map.get("next_recommended_action", ""),
            ]
        )
    lines.extend(
        _markdown_table(
            ["Release", "Status", "Reproduction", "Completion Allowed", "Next Action"],
            release_rows,
        )
    )

    lines.extend(["", "## Next Recommended Actions", ""])
    actions = _as_list(operator.get("next_actions"))
    if actions:
        for action in actions:
            action_map = _as_mapping(action)
            lines.append(
                f"- `{action_map.get('action', 'unknown')}` for "
                f"`{action_map.get('target_type', 'target')}:"
                f"{action_map.get('target', '')}` - {action_map.get('reason', '')}"
            )
            command = action_map.get("command")
            if command:
                lines.append(f"  - Command: `{command}`")
    else:
        lines.append("- None")

    lines.extend(
        [
            "",
            "## Artifact Policy",
            "",
            "- Mode: `index_only`",
            "- Copies large artifacts: `false`",
            "- Copied artifacts: `0`",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def write_unified_dashboard_markdown(dashboard: Mapping[str, Any], output_path: str | Path) -> Path:
    """Write Markdown for a dashboard payload and return the resolved path."""

    path = Path(output_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_unified_dashboard_markdown(dashboard), encoding="utf-8")
    return path


def _build_result_bundle_views(result_bundles: list[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    views: list[dict[str, Any]] = []
    claim_items: list[dict[str, Any]] = []
    for bundle in result_bundles:
        bundle_path = Path(str(bundle["path"]))
        validation = validate_result_bundle(bundle_path)
        drafting_context = build_claim_backed_drafting_context(bundle_path, validation=validation)
        raw_claims = _read_claims(bundle_path)
        normalized_claims = _normalize_claims(
            raw_claims,
            bundle=bundle,
            validation_valid=validation.valid,
            allowed_claims=drafting_context.allowed_claims,
            blocked_claims=drafting_context.blocked_claims,
        )
        claim_items.extend(normalized_claims)
        claim_summary = _claim_summary(normalized_claims)
        views.append(
            {
                **dict(bundle),
                "claim_summary": claim_summary,
                "drafting_context": {
                    "valid": drafting_context.valid,
                    "allowed_claim_count": len(drafting_context.allowed_claims),
                    "blocked_claim_count": len(drafting_context.blocked_claims),
                    "errors": list(drafting_context.errors),
                    "warnings": list(drafting_context.warnings),
                },
                "claims": normalized_claims,
                "next_recommended_action": _result_bundle_next_action(
                    bundle_valid=validation.valid,
                    citable_claim_count=int(claim_summary["citable"]),
                    blocked_claim_count=int(claim_summary["blocked"]),
                ),
            }
        )

    return views, {
        "summary": _claim_summary(claim_items),
        "items": sorted(
            claim_items,
            key=lambda item: (
                str(item.get("bundle_relative_path") or ""),
                str(item.get("claim_id") or ""),
            ),
        ),
    }


def _build_release_views(release_bundles: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    views: list[dict[str, Any]] = []
    for release in release_bundles:
        reproduction_status = _as_mapping(release.get("reproduction_status"))
        member_paths = _as_mapping(release.get("member_paths"))
        views.append(
            {
                **dict(release),
                "reproduction_status_label": _status_label(reproduction_status),
                "reproduction_project_completion_allowed": bool(
                    reproduction_status.get("project_completion_allowed")
                ),
                "reproduction_bundle_path": member_paths.get("reproduction_bundle"),
            }
        )
    return views


def _build_reproduction_view(release_bundles: list[Mapping[str, Any]]) -> dict[str, Any]:
    statuses: list[dict[str, Any]] = []
    by_status: dict[str, int] = {}
    for release in release_bundles:
        reproduction_status = _as_mapping(release.get("reproduction_status"))
        label = str(release.get("reproduction_status_label") or _status_label(reproduction_status))
        by_status[label] = by_status.get(label, 0) + 1
        statuses.append(
            {
                "release_path": release.get("path"),
                "release_relative_path": release.get("relative_path"),
                "status": label,
                "project_completion_allowed": bool(reproduction_status.get("project_completion_allowed")),
                "validation_valid": reproduction_status.get("validation_valid"),
                "result_check_count": len(_as_list(reproduction_status.get("result_checks"))),
                "next_recommended_action": release.get("next_recommended_action"),
            }
        )
    return {
        "summary": by_status,
        "statuses": statuses,
        "next_recommended_action": "run_reproduction"
        if any(status.get("status") not in {"pass", "passed"} for status in statuses)
        else "preserve_legacy_artifacts",
    }


def _build_legacy_artifact_view(legacy_projects: list[Mapping[str, Any]]) -> dict[str, Any]:
    projects: list[dict[str, Any]] = []
    total_artifacts = 0
    for project in legacy_projects:
        artifact_index = _as_mapping(project.get("artifact_paths"))
        artifact_counts = {key: len(_as_list(value)) for key, value in artifact_index.items()}
        total_artifacts += sum(artifact_counts.values())
        projects.append(
            {
                "name": project.get("name"),
                "path": project.get("path"),
                "canonical_lab_id": project.get("canonical_lab_id"),
                "compatibility_status": project.get("compatibility_status"),
                "artifact_counts": artifact_counts,
                "artifact_paths": {key: list(_as_list(value)) for key, value in artifact_index.items()},
                "next_recommended_action": project.get("next_recommended_action"),
            }
        )
    return {
        "summary": {
            "project_count": len(projects),
            "indexed_artifact_count": total_artifacts,
            "copy_policy": "preserve_in_place",
        },
        "projects": projects,
    }


def _build_project_views(projects: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    views: list[dict[str, Any]] = []
    for project in projects:
        artifact_index = _as_mapping(project.get("artifact_index"))
        views.append(
            {
                **dict(project),
                "artifact_counts": {key: len(_as_list(value)) for key, value in artifact_index.items()},
                "result_bundle_count": len(_as_list(project.get("result_bundle_paths"))),
                "release_bundle_count": len(_as_list(project.get("release_bundle_paths"))),
            }
        )
    return views


def _build_dashboard_summary(
    *,
    catalog: Mapping[str, Any],
    result_bundles: list[Mapping[str, Any]],
    claims: Mapping[str, Any],
    release_bundles: list[Mapping[str, Any]],
    reproduction: Mapping[str, Any],
    domain_runs: Mapping[str, Any],
) -> dict[str, Any]:
    claim_summary = _as_mapping(claims.get("summary"))
    completed_releases = sum(1 for release in release_bundles if release.get("status") == "completed")
    domain_run_summary = _as_mapping(domain_runs.get("summary"))
    return {
        "project_count": len(_as_list(catalog.get("projects"))),
        "legacy_project_count": int(_as_mapping(catalog.get("summary")).get("legacy_project_count", 0)),
        "result_bundle_count": len(result_bundles),
        "valid_result_bundle_count": sum(1 for bundle in result_bundles if bundle.get("valid")),
        "invalid_result_bundle_count": sum(1 for bundle in result_bundles if not bundle.get("valid")),
        "claim_count": int(claim_summary.get("total", 0)),
        "citable_claim_count": int(claim_summary.get("citable", 0)),
        "blocked_claim_count": int(claim_summary.get("blocked", 0)),
        "release_bundle_count": len(release_bundles),
        "completed_release_count": completed_releases,
        "release_bundles_by_status": dict(_as_mapping(_as_mapping(catalog.get("summary")).get("release_bundles_by_status"))),
        "reproduction_statuses": dict(_as_mapping(reproduction.get("summary"))),
        "domain_run_count": int(domain_run_summary.get("run_count", 0)),
        "passing_domain_run_count": int(domain_run_summary.get("passing", 0)),
        "domain_runs_by_lab": dict(_as_mapping(domain_run_summary.get("by_lab"))),
        "lab_onboarding": dict(_as_mapping(_as_mapping(catalog.get("lab_onboarding_state")).get("summary"))),
        "pipeline_readiness_status": _as_mapping(catalog.get("pipeline_readiness")).get("status"),
    }


def _build_operator_view(
    *,
    catalog: Mapping[str, Any],
    result_bundles: list[Mapping[str, Any]],
    release_bundles: list[Mapping[str, Any]],
) -> dict[str, Any]:
    actions: list[dict[str, Any]] = []
    actions.extend(_lab_actions(catalog))
    actions.extend(_smoke_actions(catalog))
    actions.extend(_release_actions(release_bundles))
    actions.extend(_result_bundle_actions(result_bundles))
    actions.extend(_project_actions(catalog))
    actions = _dedupe_actions(sorted(actions, key=lambda item: (int(item["priority"]), str(item["target"]))))

    if not actions:
        actions.append(
            {
                "priority": 90,
                "action": "preserve_legacy_artifacts",
                "target_type": "workspace",
                "target": catalog.get("root"),
                "reason": "No blocking dashboard action was detected.",
                "command": None,
            }
        )

    first_action = actions[0]["action"]
    if first_action in {"run_reproduction", "repair_result_bundle", "onboard_domain_lab"}:
        overall_status = "attention_required"
    elif first_action in {"export_sidecar", "build_release_bundle", "run_domain_smoke"}:
        overall_status = "pending_operator_action"
    else:
        overall_status = "operational"

    return {
        "overall_status": overall_status,
        "next_recommended_action": first_action,
        "next_actions": actions,
    }


def _lab_actions(catalog: Mapping[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for lab in _as_list(_as_mapping(catalog.get("lab_onboarding_state")).get("labs")):
        lab_map = _as_mapping(lab)
        status = lab_map.get("status")
        if status not in {"missing", "blocked"}:
            continue
        actions.append(
            {
                "priority": 30,
                "action": "onboard_domain_lab",
                "target_type": "lab",
                "target": lab_map.get("lab_id"),
                "reason": f"Domain lab is {status}; dashboard cannot rely on live lab dispatch.",
                "command": "python3 -m ara labs onboarding-plan --json",
            }
        )
    return actions


def _smoke_actions(catalog: Mapping[str, Any]) -> list[dict[str, Any]]:
    smoke_state = _as_mapping(catalog.get("smoke_state"))
    if smoke_state.get("status") in {"passed", "pass"}:
        return []
    return [
        {
            "priority": 40,
            "action": "run_domain_smoke",
            "target_type": "workspace",
            "target": catalog.get("root"),
            "reason": f"Domain smoke status is {smoke_state.get('status', 'unknown')}.",
            "command": "python3 -m ara labs smoke --json",
        }
    ]


def _release_actions(release_bundles: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for release in release_bundles:
        if release.get("status") not in {"needs_reproduction", "failed"}:
            continue
        reproduction_bundle = _as_mapping(release.get("member_paths")).get("reproduction_bundle")
        command = None
        if reproduction_bundle:
            command = (
                "python3 -m ara reproduce run "
                f"{_shell_token(str(reproduction_bundle))} --out {_shell_token(str(release.get('path')))} --json"
            )
        actions.append(
            {
                "priority": 10,
                "action": "run_reproduction",
                "target_type": "release_bundle",
                "target": release.get("relative_path") or release.get("path"),
                "reason": f"Release status is {release.get('status')}.",
                "command": command,
            }
        )
    return actions


def _result_bundle_actions(result_bundles: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for bundle in result_bundles:
        if not bundle.get("valid"):
            actions.append(
                {
                    "priority": 20,
                    "action": "repair_result_bundle",
                    "target_type": "result_bundle",
                    "target": bundle.get("relative_path") or bundle.get("path"),
                    "reason": "Result bundle failed validation.",
                    "command": f"python3 -m ara bundles validate {_shell_token(str(bundle.get('path')))} --json",
                }
            )
            continue
        if bundle.get("embedded_in_release_bundle"):
            continue
        action = bundle.get("next_recommended_action")
        if action == "ready_for_release":
            actions.append(
                {
                    "priority": 60,
                    "action": "build_release_bundle",
                    "target_type": "result_bundle",
                    "target": bundle.get("relative_path") or bundle.get("path"),
                    "reason": "Valid standalone result bundle is available for release assembly.",
                    "command": (
                        "python3 -m ara release build --paper <paper> "
                        f"--result-bundle {_shell_token(str(bundle.get('path')))} "
                        "--reproduction-bundle <reproduction_bundle> --out <release_bundle> --json"
                    ),
                }
            )
    return actions


def _project_actions(catalog: Mapping[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    projects_dir = catalog.get("projects_dir") or "projects"
    for project in _as_list(catalog.get("projects")):
        project_map = _as_mapping(project)
        if project_map.get("next_recommended_action") != "export_sidecar":
            continue
        actions.append(
            {
                "priority": 50,
                "action": "export_sidecar",
                "target_type": "legacy_project",
                "target": project_map.get("name"),
                "reason": "Legacy project is read-only compatible and has no indexed result bundle.",
                "command": (
                    "python3 -m ara legacy export-sidecar "
                    f"{_shell_token(str(project_map.get('path')))} --out "
                    f"{_shell_token(str(projects_dir))}/<project>.sidecar --json"
                ),
            }
        )
    return actions


def _normalize_claims(
    raw_claims: list[Any],
    *,
    bundle: Mapping[str, Any],
    validation_valid: bool,
    allowed_claims: list[Mapping[str, Any]],
    blocked_claims: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    allowed_ids = {str(claim.get("claim_id")) for claim in allowed_claims if claim.get("claim_id")}
    blocked_by_id = {
        str(claim.get("claim_id")): claim
        for claim in blocked_claims
        if claim.get("claim_id")
    }
    normalized: list[dict[str, Any]] = []
    for index, claim in enumerate(raw_claims):
        if not isinstance(claim, Mapping):
            normalized.append(
                {
                    "claim_id": f"claim[{index}]",
                    "bundle_path": bundle.get("path"),
                    "bundle_relative_path": bundle.get("relative_path"),
                    "bundle_type": bundle.get("bundle_type"),
                    "status": "invalid",
                    "operator_status": "blocked",
                    "reason": "Claim is not a JSON object.",
                    "supported_by": [],
                    "limitation_count": 0,
                }
            )
            continue

        claim_id = _first_string(claim, ("claim_id", "id")) or f"claim[{index}]"
        text = _first_string(claim, ("claim", "text")) or ""
        supported_by = claim.get("supported_by", claim.get("supported_artifacts", claim.get("artifacts", [])))
        limitations = claim.get("limitations", [])
        is_allowed = validation_valid and claim_id in allowed_ids
        blocked = blocked_by_id.get(claim_id)
        normalized.append(
            {
                "claim_id": claim_id,
                "bundle_path": bundle.get("path"),
                "bundle_relative_path": bundle.get("relative_path"),
                "bundle_type": bundle.get("bundle_type"),
                "status": claim.get("status"),
                "operator_status": "citable" if is_allowed else "blocked",
                "reason": blocked.get("reason") if isinstance(blocked, Mapping) else None,
                "evidence_level": claim.get("evidence_level"),
                "verification_status": claim.get("verification_status"),
                "reproduction_status": claim.get("reproduction_status"),
                "supported_by": list(supported_by) if isinstance(supported_by, list) else [],
                "limitation_count": len(limitations) if isinstance(limitations, list) else 0,
                "text": _truncate(text, 180),
            }
        )
    return normalized


def _claim_summary(claims: list[Mapping[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_operator_status: dict[str, int] = {}
    evidence_levels: dict[str, int] = {}
    verification_statuses: dict[str, int] = {}
    reproduction_statuses: dict[str, int] = {}
    for claim in claims:
        _count(by_status, claim.get("status"))
        _count(by_operator_status, claim.get("operator_status"))
        _count(evidence_levels, claim.get("evidence_level"))
        _count(verification_statuses, claim.get("verification_status"))
        _count(reproduction_statuses, claim.get("reproduction_status"))
    return {
        "total": len(claims),
        "citable": by_operator_status.get("citable", 0),
        "blocked": by_operator_status.get("blocked", 0),
        "by_status": by_status,
        "by_operator_status": by_operator_status,
        "evidence_levels": evidence_levels,
        "verification_statuses": verification_statuses,
        "reproduction_statuses": reproduction_statuses,
    }


def _result_bundle_next_action(
    *,
    bundle_valid: bool,
    citable_claim_count: int,
    blocked_claim_count: int,
) -> str:
    if not bundle_valid:
        return "repair_result_bundle"
    if not citable_claim_count and blocked_claim_count:
        return "repair_claims"
    return "ready_for_release"


def _read_claims(bundle_path: Path) -> list[Any]:
    try:
        payload = json.loads((bundle_path / "claims.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    claims = payload.get("claims") if isinstance(payload, Mapping) else None
    return claims if isinstance(claims, list) else []


def _status_label(status_payload: Mapping[str, Any]) -> str:
    status = status_payload.get("status")
    if isinstance(status, str) and status.strip():
        return status.strip()
    return "missing"


def _count(counter: dict[str, int], value: Any) -> None:
    if isinstance(value, str) and value.strip():
        counter[value.strip()] = counter.get(value.strip(), 0) + 1


def _first_string(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _dedupe_actions(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for action in actions:
        key = (
            str(action.get("action")),
            str(action.get("target_type")),
            str(action.get("target")),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(action)
    return deduped


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    if not rows:
        return ["_None._"]
    escaped_headers = [_escape_markdown_cell(header) for header in headers]
    lines = [
        "| " + " | ".join(escaped_headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        padded = [*row, *([""] * max(0, len(headers) - len(row)))]
        lines.append("| " + " | ".join(_escape_markdown_cell(value) for value in padded[: len(headers)]) + " |")
    return lines


def _escape_markdown_cell(value: Any) -> str:
    text = str(value if value is not None else "")
    return text.replace("|", "\\|").replace("\n", " ")


def _truncate(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _shell_token(value: str) -> str:
    if not value:
        return "''"
    if all(ch.isalnum() or ch in "/._:-" for ch in value):
        return value
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
