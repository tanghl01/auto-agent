"""Domain lab integration primitives for ARA."""

from ara.labs.bundle_ingest import BundleValidationResult, validate_result_bundle
from ara.labs.legacy_projects import (
    LegacyProjectSnapshot,
    inspect_legacy_project,
    legacy_project_summary,
    list_legacy_projects,
)
from ara.labs.manifest import LabManifest, ManifestValidationResult, load_lab_manifest
from ara.labs.onboarding import build_onboarding_plan
from ara.labs.registry import LabEntry, LabRegistry
from ara.labs.smoke import CommandExecution, run_domain_smoke_contracts

__all__ = [
    "BundleValidationResult",
    "CommandExecution",
    "LabEntry",
    "LabManifest",
    "LabRegistry",
    "LegacyProjectSnapshot",
    "ManifestValidationResult",
    "build_onboarding_plan",
    "inspect_legacy_project",
    "legacy_project_summary",
    "list_legacy_projects",
    "load_lab_manifest",
    "run_domain_smoke_contracts",
    "validate_result_bundle",
]
