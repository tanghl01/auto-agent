"""Schema-light loader for domain lab manifests.

The manifest is deliberately small at this layer. Domain repositories own their
internal tooling; ARA only needs enough structure to discover entrypoints,
allowed command surfaces, artifact globs, and produced bundle types.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ManifestValidationResult:
    """Validation details returned with a loaded manifest."""

    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LabManifest:
    """Normalized view of a domain lab manifest."""

    lab_id: str
    system_name: str
    full_name: str
    domain: str
    path: Path
    raw: dict[str, Any]
    validation: ManifestValidationResult

    @property
    def legacy_lab_ids(self) -> list[str]:
        legacy = self.raw.get("legacy", {})
        if not isinstance(legacy, dict):
            return []
        return _string_list(legacy.get("lab_ids"))

    @property
    def legacy_repo_names(self) -> list[str]:
        legacy = self.raw.get("legacy", {})
        if not isinstance(legacy, dict):
            return []
        return _string_list(legacy.get("repo_names"))

    @property
    def entrypoints(self) -> dict[str, list[str]]:
        raw_entrypoints = self.raw.get("entrypoints", {})
        if not isinstance(raw_entrypoints, dict):
            return {"agent_cli": [], "direct_tools": []}
        return {
            "agent_cli": _string_list(raw_entrypoints.get("agent_cli")),
            "direct_tools": _string_list(raw_entrypoints.get("direct_tools")),
        }

    @property
    def produced_bundles(self) -> list[str]:
        bundles = self.raw.get("bundles", {})
        if not isinstance(bundles, dict):
            return []
        return _string_list(bundles.get("produced"))

    @property
    def bundle_types(self) -> list[str]:
        return self.produced_bundles

    @property
    def agent_entrypoints(self) -> list[str]:
        return self.entrypoints["agent_cli"]

    @property
    def command_policy(self) -> dict[str, list[str]]:
        commands = self.raw.get("commands", {})
        if not isinstance(commands, dict):
            return {"allow_prefixes": [], "deny_patterns": []}
        return {
            "allow_prefixes": _string_list(commands.get("allow_prefixes")),
            "deny_patterns": _string_list(commands.get("deny_patterns")),
        }

    @property
    def artifact_globs(self) -> dict[str, list[str]]:
        artifacts = self.raw.get("artifacts", {})
        if not isinstance(artifacts, dict):
            return {"include": [], "exclude": []}
        return {
            "include": _string_list(artifacts.get("include")),
            "exclude": _string_list(artifacts.get("exclude")),
        }

    @property
    def safety(self) -> dict[str, Any]:
        safety = self.raw.get("safety", {})
        return dict(safety) if isinstance(safety, dict) else {}

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable summary for CLI output."""
        return {
            "lab_id": self.lab_id,
            "system_name": self.system_name,
            "full_name": self.full_name,
            "domain": self.domain,
            "path": str(self.path),
            "legacy": {
                "lab_ids": self.legacy_lab_ids,
                "repo_names": self.legacy_repo_names,
            },
            "entrypoints": self.entrypoints,
            "produced_bundles": self.produced_bundles,
            "bundle_types": self.bundle_types,
            "agent_entrypoints": self.agent_entrypoints,
            "commands": self.command_policy,
            "artifact_globs": self.artifact_globs,
            "safety": self.safety,
            "valid": self.validation.valid,
            "errors": list(self.validation.errors),
            "warnings": list(self.validation.warnings),
        }


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _as_mapping(value: Any, field_name: str, errors: list[str]) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        errors.append(f"`{field_name}` must be a mapping.")
        return {}
    return value


def _as_list(value: Any, field_name: str, errors: list[str]) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        errors.append(f"`{field_name}` must be a list.")
        return []
    return value


def _validate_string_items(items: list[Any], field_name: str, errors: list[str]) -> None:
    for index, item in enumerate(items):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"`{field_name}[{index}]` must be a non-empty string.")


def _validate_manifest(raw: dict[str, Any]) -> ManifestValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    required_strings = ["lab_id", "system_name", "full_name", "domain"]
    for key in required_strings:
        value = raw.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"`{key}` is required and must be a non-empty string.")

    entrypoints = _as_mapping(raw.get("entrypoints"), "entrypoints", errors)
    agent_cli = _as_list(entrypoints.get("agent_cli"), "entrypoints.agent_cli", errors)
    _validate_string_items(agent_cli, "entrypoints.agent_cli", errors)
    direct_tools = _as_list(entrypoints.get("direct_tools"), "entrypoints.direct_tools", errors)
    _validate_string_items(direct_tools, "entrypoints.direct_tools", errors)
    if not agent_cli:
        warnings.append("`entrypoints.agent_cli` is empty; ARA can only inspect this lab.")

    commands = _as_mapping(raw.get("commands"), "commands", errors)
    allow_prefixes = _as_list(commands.get("allow_prefixes"), "commands.allow_prefixes", errors)
    deny_patterns = _as_list(commands.get("deny_patterns"), "commands.deny_patterns", errors)
    _validate_string_items(allow_prefixes, "commands.allow_prefixes", errors)
    _validate_string_items(deny_patterns, "commands.deny_patterns", errors)

    artifacts = _as_mapping(raw.get("artifacts"), "artifacts", errors)
    include = _as_list(artifacts.get("include"), "artifacts.include", errors)
    exclude = _as_list(artifacts.get("exclude"), "artifacts.exclude", errors)
    _validate_string_items(include, "artifacts.include", errors)
    _validate_string_items(exclude, "artifacts.exclude", errors)

    bundles = _as_mapping(raw.get("bundles"), "bundles", errors)
    produced = _as_list(bundles.get("produced"), "bundles.produced", errors)
    _validate_string_items(produced, "bundles.produced", errors)
    if not produced:
        warnings.append("`bundles.produced` is empty; ARA cannot infer expected result bundle types.")

    legacy = _as_mapping(raw.get("legacy"), "legacy", errors)
    legacy_lab_ids = _as_list(legacy.get("lab_ids"), "legacy.lab_ids", errors)
    legacy_repo_names = _as_list(legacy.get("repo_names"), "legacy.repo_names", errors)
    _validate_string_items(legacy_lab_ids, "legacy.lab_ids", errors)
    _validate_string_items(legacy_repo_names, "legacy.repo_names", errors)

    environment = _as_mapping(raw.get("environment"), "environment", errors)
    required_env = _as_list(environment.get("required"), "environment.required", errors)
    optional_env = _as_list(environment.get("optional"), "environment.optional", errors)
    _validate_string_items(required_env, "environment.required", errors)
    _validate_string_items(optional_env, "environment.optional", errors)

    safety = _as_mapping(raw.get("safety"), "safety", errors)
    if "destructive_commands" in safety and not isinstance(safety["destructive_commands"], bool):
        errors.append("`safety.destructive_commands` must be a boolean when present.")
    if "max_wall_time_minutes" in safety and not isinstance(safety["max_wall_time_minutes"], int):
        errors.append("`safety.max_wall_time_minutes` must be an integer when present.")
    if "network_policy" in safety and not isinstance(safety["network_policy"], str):
        errors.append("`safety.network_policy` must be a string when present.")

    return ManifestValidationResult(valid=not errors, errors=errors, warnings=warnings)


def load_lab_manifest(path: str | Path) -> LabManifest:
    """Load and validate a research_lab.yaml file."""
    manifest_path = Path(path).expanduser().resolve()
    if not manifest_path.exists():
        raise FileNotFoundError(f"Lab manifest not found: {manifest_path}")
    raw_obj = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw_obj, dict):
        validation = ManifestValidationResult(valid=False, errors=["Manifest root must be a mapping."])
        raw: dict[str, Any] = {}
    else:
        raw = raw_obj
        validation = _validate_manifest(raw)
    return LabManifest(
        lab_id=str(raw.get("lab_id") or ""),
        system_name=str(raw.get("system_name") or ""),
        full_name=str(raw.get("full_name") or ""),
        domain=str(raw.get("domain") or ""),
        path=manifest_path,
        raw=raw,
        validation=validation,
    )
