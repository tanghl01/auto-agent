"""Domain lab registry and path discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ara.domain_context import repo_root
from ara.labs.manifest import LabManifest, load_lab_manifest


DEFAULT_LABS: dict[str, dict[str, Any]] = {
    "amra": {
        "path_candidates": ["../AMRA", "../amra", "../ara-math", "projects/amra-bundle-backed-dispatch"],
        "manifest": "research_lab.yaml",
        "legacy_lab_ids": ["ara_math"],
        "legacy_repo_names": ["ara-math"],
    },
    "abra": {
        "path_candidates": ["../abra", "../blockchain-security"],
        "manifest": "research_lab.yaml",
        "legacy_lab_ids": ["blockchain-security", "blockchain_security"],
        "legacy_repo_names": ["blockchain-security"],
    },
    "aira": {
        "path_candidates": ["../aira", "../ai-research-lab"],
        "manifest": "research_lab.yaml",
        "legacy_lab_ids": ["ai", "ai_ml"],
        "legacy_repo_names": ["ai-research-lab", "auto-research-agent"],
    },
}


@dataclass(frozen=True)
class LabEntry:
    """A discovered or configured lab."""

    lab_id: str
    path: Path | None
    manifest_path: Path | None
    manifest: LabManifest | None = None
    configured: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return self.path is not None and self.path.exists()

    @property
    def manifest_found(self) -> bool:
        return self.manifest_path is not None and self.manifest_path.exists()

    @property
    def valid(self) -> bool:
        return not self.errors and bool(self.manifest and self.manifest.validation.valid)

    @property
    def status(self) -> str:
        if self.valid:
            return "found"
        if not self.path or not self.path.exists() or not self.manifest_found:
            return "missing"
        return "invalid"

    @property
    def path_candidates(self) -> list[str]:
        raw_candidates = self.configured.get("path_candidates") or self.configured.get("paths") or []
        if not isinstance(raw_candidates, list):
            raw_candidates = [raw_candidates]
        if "path" in self.configured:
            raw_candidates = [self.configured["path"], *raw_candidates]
        return _dedupe([str(candidate) for candidate in raw_candidates if str(candidate).strip()])

    @property
    def legacy_lab_ids(self) -> list[str]:
        return _dedupe(
            _configured_string_list(self.configured, "legacy_lab_ids")
            + _legacy_string_list(self.configured, "lab_ids")
        )

    @property
    def legacy_repo_names(self) -> list[str]:
        return _dedupe(
            _configured_string_list(self.configured, "legacy_repo_names")
            + _legacy_string_list(self.configured, "repo_names")
        )

    def to_dict(self) -> dict[str, Any]:
        manifest_payload = self.manifest.to_dict() if self.manifest else None
        return {
            "lab_id": self.lab_id,
            "status": self.status,
            "path": str(self.path) if self.path else None,
            "manifest_path": str(self.manifest_path) if self.manifest_path else None,
            "path_candidates": self.path_candidates,
            "legacy_lab_ids": self.legacy_lab_ids,
            "legacy_repo_names": self.legacy_repo_names,
            "found": self.found,
            "manifest_found": self.manifest_found,
            "valid": self.valid,
            "errors": list(self.errors),
            "manifest": manifest_payload,
            "entrypoints": manifest_payload.get("entrypoints") if manifest_payload else None,
            "bundle_types": manifest_payload.get("bundle_types") if manifest_payload else [],
            "artifact_globs": manifest_payload.get("artifact_globs") if manifest_payload else None,
            "safety": manifest_payload.get("safety") if manifest_payload else None,
        }


class LabRegistry:
    """Resolve domain lab manifests from default paths and optional config."""

    def __init__(self, base_dir: str | Path | None = None, labs: dict[str, dict[str, Any]] | None = None):
        self.base_dir = Path(base_dir).expanduser().resolve() if base_dir else repo_root()
        self._labs = dict(DEFAULT_LABS)
        if labs:
            for lab_id, lab_cfg in labs.items():
                merged = dict(self._labs.get(str(lab_id), {}))
                merged.update(lab_cfg)
                self._labs[str(lab_id)] = merged

    @classmethod
    def from_config(cls, cfg: dict[str, Any] | None, base_dir: str | Path | None = None) -> "LabRegistry":
        raw_labs: dict[str, dict[str, Any]] = {}
        if isinstance(cfg, dict):
            raw_labs.update(_labs_from_external_repositories(cfg))
            labs_cfg = cfg.get("labs", {})
            if isinstance(labs_cfg, dict):
                raw_labs.update({str(k): v for k, v in labs_cfg.items() if isinstance(v, dict)})
        return cls(base_dir=base_dir, labs=raw_labs)

    def list(self) -> list[LabEntry]:
        return [self.inspect(lab_id) for lab_id in sorted(self._labs)]

    def inspect(self, lab_id: str) -> LabEntry:
        canonical_id = self._canonical_lab_id(lab_id)
        if canonical_id not in self._labs:
            return LabEntry(
                lab_id=lab_id,
                path=None,
                manifest_path=None,
                errors=[f"Unknown lab id `{lab_id}`."],
            )
        cfg = self._labs[canonical_id]
        manifest_name = str(cfg.get("manifest") or "research_lab.yaml")
        path = self._first_existing_path(cfg)
        manifest_path = (path / manifest_name) if path else None
        errors: list[str] = []
        manifest = None
        if not path or not path.exists():
            errors.append(f"No path candidate exists for lab `{canonical_id}`.")
        elif not manifest_path or not manifest_path.exists():
            errors.append(f"Manifest not found for lab `{canonical_id}` at {manifest_path}.")
        else:
            try:
                manifest = load_lab_manifest(manifest_path)
                accepted_ids = {canonical_id, *self._configured_aliases(cfg, "legacy_lab_ids", "lab_ids")}
                accepted_ids.update(manifest.legacy_lab_ids)
                if manifest.lab_id and manifest.lab_id not in accepted_ids:
                    errors.append(
                        f"Manifest lab_id `{manifest.lab_id}` does not match configured lab `{canonical_id}`."
                    )
            except Exception as exc:  # pragma: no cover - defensive path for malformed local files
                errors.append(str(exc))
        return LabEntry(
            lab_id=canonical_id,
            path=path,
            manifest_path=manifest_path,
            manifest=manifest,
            configured=cfg,
            errors=errors,
        )

    def _canonical_lab_id(self, lab_id: str) -> str:
        candidate = str(lab_id).strip()
        if candidate in self._labs:
            return candidate
        for current_id, cfg in self._labs.items():
            aliases = set(self._configured_aliases(cfg, "legacy_lab_ids", "lab_ids"))
            aliases.update(self._configured_aliases(cfg, "legacy_repo_names", "repo_names"))
            if candidate in aliases:
                return current_id
        return candidate

    def _first_existing_path(self, cfg: dict[str, Any]) -> Path | None:
        resolved = self._candidate_paths(cfg)
        for path in resolved:
            if path.exists():
                return path
        return resolved[0] if resolved else None

    def _candidate_paths(self, cfg: dict[str, Any]) -> list[Path]:
        candidates = cfg.get("path_candidates") or cfg.get("paths") or []
        if not isinstance(candidates, list):
            candidates = [candidates]
        if "path" in cfg:
            candidates = [cfg["path"], *candidates]
        return [
            self._resolve_candidate(candidate)
            for candidate in _dedupe([str(candidate) for candidate in candidates if str(candidate).strip()])
        ]

    def _resolve_candidate(self, candidate: str) -> Path:
        path = Path(candidate).expanduser()
        if not path.is_absolute():
            path = self.base_dir / path
        return path.resolve()

    @staticmethod
    def _configured_aliases(cfg: dict[str, Any], direct_key: str, legacy_key: str) -> list[str]:
        return _configured_string_list(cfg, direct_key) + _legacy_string_list(cfg, legacy_key)


def _configured_string_list(cfg: dict[str, Any], key: str) -> list[str]:
    value = cfg.get(key, [])
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _legacy_string_list(cfg: dict[str, Any], key: str) -> list[str]:
    legacy = cfg.get("legacy", {})
    if not isinstance(legacy, dict):
        return []
    value = legacy.get(key, [])
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _labs_from_external_repositories(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    external = cfg.get("external_repositories", {})
    if not isinstance(external, dict):
        return {}

    repo_to_lab: dict[str, str] = {}
    for lab_id, lab_cfg in DEFAULT_LABS.items():
        repo_to_lab[str(lab_id)] = str(lab_id)
        for repo_name in _configured_string_list(lab_cfg, "legacy_repo_names"):
            repo_to_lab[repo_name] = str(lab_id)

    labs: dict[str, dict[str, Any]] = {}
    for repo_name, repo_cfg in external.items():
        lab_id = repo_to_lab.get(str(repo_name))
        if not lab_id or not isinstance(repo_cfg, dict):
            continue

        lab_cfg: dict[str, Any] = {}
        if repo_cfg.get("path"):
            lab_cfg["path"] = repo_cfg["path"]
        if repo_cfg.get("allowed_command_prefixes"):
            lab_cfg["commands"] = {"allow_prefixes": repo_cfg["allowed_command_prefixes"]}
        if repo_cfg.get("artifact_globs"):
            lab_cfg["artifacts"] = {"include": repo_cfg["artifact_globs"]}
        labs[lab_id] = lab_cfg
    return labs
