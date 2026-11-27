"""ARA-side onboarding plan for ecosystem domain labs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ara.labs.registry import LabEntry, LabRegistry


LAB_ONBOARDING_ORDER = ("abra", "amra", "aira")


@dataclass(frozen=True)
class LabOnboardingSpec:
    lab_id: str
    display_name: str
    expected_result_bundle_type: str
    smoke_command_templates: tuple[str, ...]


ONBOARDING_SPECS: dict[str, LabOnboardingSpec] = {
    "abra": LabOnboardingSpec(
        lab_id="abra",
        display_name="ABRA",
        expected_result_bundle_type="abra_result_bundle",
        smoke_command_templates=(
            "python3 -m ara labs inspect abra --json",
            "cd {lab_path} && python3 -m abra --help",
            "cd {lab_path} && python3 -m abra tools list",
            "cd {lab_path} && python3 -m abra run --mode replay-feasibility --max-rounds 2 --out runs/smoke",
            "python3 -m ara bundles validate {lab_path}/runs/smoke/abra_result_bundle --json",
        ),
    ),
    "amra": LabOnboardingSpec(
        lab_id="amra",
        display_name="AMRA",
        expected_result_bundle_type="amra_result_bundle",
        smoke_command_templates=(
            "python3 -m ara labs inspect amra --json",
            "cd {lab_path} && python3 run.py --help",
            "cd {lab_path} && python3 -m amra --help",
            "python3 -m ara bundles validate {lab_path}/amra_result_bundle --json",
        ),
    ),
    "aira": LabOnboardingSpec(
        lab_id="aira",
        display_name="AIRA",
        expected_result_bundle_type="aira_result_bundle",
        smoke_command_templates=(
            "python3 -m ara labs inspect aira --json",
            "cd {lab_path} && python3 -m aira --help",
            "cd {lab_path} && python3 -m aira tools list",
            "cd {lab_path} && python3 -m aira run --mode benchmark-smoke --max-rounds 1 --out runs/smoke",
            "python3 -m ara bundles validate {lab_path}/runs/smoke/aira_result_bundle --json",
        ),
    ),
}


def build_onboarding_plan(registry: LabRegistry) -> dict[str, Any]:
    """Build a non-executing onboarding plan for ABRA, AMRA, and AIRA."""
    labs = [_build_lab_plan(registry.inspect(lab_id), ONBOARDING_SPECS[lab_id]) for lab_id in LAB_ONBOARDING_ORDER]
    summary = {
        "ready": sum(1 for lab in labs if lab["status"] == "ready"),
        "missing": sum(1 for lab in labs if lab["status"] == "missing"),
        "blocked": sum(1 for lab in labs if lab["status"] == "blocked"),
    }
    return {
        "schema_version": "ara.lab_onboarding_plan.v1",
        "order": list(LAB_ONBOARDING_ORDER),
        "summary": summary,
        "labs": labs,
    }


def _build_lab_plan(entry: LabEntry, spec: LabOnboardingSpec) -> dict[str, Any]:
    expected_bundle = spec.expected_result_bundle_type
    manifest_bundle_types = entry.manifest.produced_bundles if entry.manifest else []
    old_repo_names = _dedupe(entry.legacy_repo_names + (entry.manifest.legacy_repo_names if entry.manifest else []))
    status = _onboarding_status(entry, expected_bundle)
    blocked_reasons = _blocked_reasons(entry, expected_bundle)
    lab_path = str(entry.path) if entry.path else "<missing-lab-path>"

    return {
        "lab_id": spec.lab_id,
        "display_name": spec.display_name,
        "old_repo_names": old_repo_names,
        "legacy_repo_names": old_repo_names,
        "path_candidates": entry.path_candidates,
        "path": str(entry.path) if entry.path else None,
        "expected_manifest_path": str(entry.manifest_path) if entry.manifest_path else None,
        "manifest_path": str(entry.manifest_path) if entry.manifest_path else None,
        "manifest_found": entry.manifest_found,
        "produced_result_bundle_type": expected_bundle,
        "expected_result_bundle_type": expected_bundle,
        "produced_result_bundle_types": [expected_bundle],
        "manifest_bundle_types": manifest_bundle_types,
        "smoke_commands": [_render_command(template, lab_path) for template in spec.smoke_command_templates],
        "smoke_steps": [
            {"command": _render_command(template, lab_path)}
            for template in spec.smoke_command_templates
        ],
        "registry_status": entry.status,
        "registry": {
            "status": entry.status,
            "found": entry.found,
            "manifest_found": entry.manifest_found,
            "valid": entry.valid,
            "errors": list(entry.errors),
        },
        "status": status,
        "blocked": status == "blocked",
        "blocked_reasons": blocked_reasons,
        "errors": list(entry.errors),
    }


def _render_command(template: str, lab_path: str) -> str:
    return template.format(lab_path=lab_path)


def _onboarding_status(entry: LabEntry, expected_bundle: str) -> str:
    if not entry.found:
        return "missing"
    if not entry.manifest_found or not entry.valid:
        return "blocked"
    if entry.manifest and expected_bundle not in entry.manifest.produced_bundles:
        return "blocked"
    return "ready"


def _blocked_reasons(entry: LabEntry, expected_bundle: str) -> list[str]:
    reasons = list(entry.errors)
    if not entry.found:
        reasons.append(f"Repository path is missing for candidates: {', '.join(entry.path_candidates)}.")
    elif not entry.manifest_found and entry.manifest_path:
        reasons.append(f"Expected manifest is missing at {entry.manifest_path}.")
    elif entry.manifest and expected_bundle not in entry.manifest.produced_bundles:
        reasons.append(
            f"Manifest does not declare required result bundle type `{expected_bundle}`."
        )
    return list(dict.fromkeys(reasons))


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
