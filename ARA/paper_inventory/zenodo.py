"""Safe, account-later Zenodo deposit support for the paper inventory.

The module deliberately separates local planning from external mutation:
planning never requires a token, draft creation is reversible, and publishing
requires both an explicit paper-ID confirmation and a deposition registered to
that paper.  Tokens are read only from the environment and are never written to
repository files or command output.
"""

from __future__ import annotations

import hashlib
import os
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import quote, urlparse

import httpx

from paper_inventory.inventory import build_inventory, default_repo_root, load_config


ZENODO_ENVIRONMENTS = {
    "sandbox": {
        "api_url": "https://sandbox.zenodo.org/api",
        "token_env": "ZENODO_SANDBOX_ACCESS_TOKEN",
        "doi_prefix": "10.5072/zenodo.",
    },
    "production": {
        "api_url": "https://zenodo.org/api",
        "token_env": "ZENODO_ACCESS_TOKEN",
        "doi_prefix": "10.5281/zenodo.",
    },
}
MAX_FILES = 100
MAX_TOTAL_BYTES = 50_000_000_000


class ZenodoError(RuntimeError):
    """Raised when local validation or a Zenodo API operation fails."""


def token_environment_name(environment: str) -> str:
    return str(_environment(environment)["token_env"])


def token_from_environment(environment: str) -> str:
    variable = token_environment_name(environment)
    token = os.environ.get(variable, "").strip()
    if not token:
        raise ZenodoError(f"Missing {variable}; keep the token in the environment, not in the repository.")
    return token


def find_paper_record(
    paper_id: str,
    *,
    repo_root: str | Path | None = None,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(repo_root or default_repo_root()).resolve()
    config = load_config(config_path)
    payload = build_inventory(root, config=config)
    for paper in payload.get("papers", []):
        if isinstance(paper, dict) and paper.get("id") == paper_id:
            return paper
    raise ZenodoError(f"Unknown registered paper_id: {paper_id}")


def require_registered_deposition(
    record: Mapping[str, Any],
    deposition_id: int | str,
    *,
    environment: str,
    operation: str,
) -> None:
    """Reject a mutable Zenodo operation unless its target is bound to the paper."""

    _environment(environment)
    support = record.get("support") if isinstance(record.get("support"), Mapping) else {}
    publication = support.get("publication") if isinstance(support.get("publication"), Mapping) else {}
    zenodo = publication.get("zenodo") if isinstance(publication.get("zenodo"), Mapping) else {}
    paper_id = str(record.get("id") or "<unknown>")
    configured_environment = str(zenodo.get("environment") or "").strip()
    if configured_environment and configured_environment != environment:
        raise ZenodoError(
            f"Zenodo environment mismatch for paper {paper_id}: inventory registers "
            f"{configured_environment}, but the command selected {environment}."
        )

    selected = str(deposition_id).strip()
    if not selected:
        raise ZenodoError("A non-empty Zenodo deposition ID is required.")
    if operation == "publish":
        registered = {
            str(zenodo.get("deposition_id")).strip()
            if zenodo.get("deposition_id") not in (None, "")
            else ""
        }
    elif operation == "new-version":
        registered = {
            str(value).strip()
            for value in (zenodo.get("record_id"), zenodo.get("deposition_id"))
            if value not in (None, "")
        }
    else:
        raise ZenodoError(f"Unsupported deposition validation operation: {operation}")
    registered.discard("")
    if not registered:
        raise ZenodoError(
            f"Paper {paper_id} has no registered Zenodo ID for {operation}; "
            "create the draft and copy its config_registration into the inventory first."
        )
    if selected not in registered:
        expected = ", ".join(sorted(registered))
        raise ZenodoError(
            f"Zenodo deposition {selected} is not registered to paper {paper_id}; "
            f"expected {expected}."
        )
    status = str(publication.get("status") or "").strip()
    sandbox_published_version = (
        operation == "new-version"
        and environment == "sandbox"
        and status == "draft"
        and zenodo.get("record_id") not in (None, "")
    )
    required_state = "draft" if operation == "publish" else "published"
    if status != required_state and not sandbox_published_version:
        raise ZenodoError(
            f"Paper {paper_id} must have Zenodo support status {required_state} "
            f"before {operation}; inventory currently reports {status or 'unknown'}."
        )


def build_zenodo_metadata(record: Mapping[str, Any]) -> dict[str, Any]:
    support = record.get("support") if isinstance(record.get("support"), Mapping) else {}
    publication = support.get("publication") if isinstance(support.get("publication"), Mapping) else {}
    mode = publication.get("mode")
    if mode == "not_required":
        raise ZenodoError("This paper is marked as not requiring public support-material publication.")
    zenodo = publication.get("zenodo") if isinstance(publication.get("zenodo"), Mapping) else {}
    authors = record.get("authors") if isinstance(record.get("authors"), Mapping) else {}
    people = authors.get("people") if isinstance(authors.get("people"), list) else []
    affiliations = authors.get("affiliations") if isinstance(authors.get("affiliations"), list) else []
    affiliation_by_id = {
        str(item.get("id")): str(item.get("name"))
        for item in affiliations
        if isinstance(item, Mapping) and item.get("id") and item.get("name")
    }
    creators: list[dict[str, str]] = []
    for person in people:
        if not isinstance(person, Mapping):
            continue
        name = str(person.get("name") or "").strip()
        if not name or _anonymous_name(name):
            continue
        creator = {"name": _zenodo_person_name(name)}
        affiliation_ids = person.get("affiliation_ids")
        if isinstance(affiliation_ids, list):
            matched = [affiliation_by_id.get(str(value)) for value in affiliation_ids]
            matched = [value for value in matched if value]
            if matched:
                creator["affiliation"] = "; ".join(matched)
        orcid = person.get("orcid")
        if isinstance(orcid, str) and orcid.strip():
            creator["orcid"] = orcid.strip().removeprefix("https://orcid.org/")
        creators.append(creator)
    if not creators:
        names = authors.get("names") if isinstance(authors.get("names"), list) else []
        creators = [
            {"name": _zenodo_person_name(str(name))}
            for name in names
            if str(name).strip() and not _anonymous_name(str(name))
        ]
    if not creators:
        raise ZenodoError("Zenodo metadata requires at least one non-anonymous creator.")

    title = str(zenodo.get("title") or f"{record.get('title')}: supporting materials")
    description = str(
        zenodo.get("description")
        or f"Supporting materials for the manuscript “{record.get('title')}”."
    )
    metadata: dict[str, Any] = {
        "title": title,
        "upload_type": zenodo.get("upload_type") or ("software" if mode == "github_zenodo" else "other"),
        "description": description,
        "creators": creators,
        "publication_date": zenodo.get("publication_date") or date.today().isoformat(),
        "access_right": zenodo.get("access_right") or "open",
        "prereserve_doi": True,
    }
    optional_scalar_fields = ("license", "version", "notes", "language")
    for field in optional_scalar_fields:
        value = zenodo.get(field)
        if isinstance(value, str) and value.strip():
            metadata[field] = value.strip()
    for field in ("keywords", "related_identifiers", "communities", "grants"):
        value = zenodo.get(field)
        if isinstance(value, list) and value:
            metadata[field] = value
    return metadata


def resolve_package_files(
    record: Mapping[str, Any],
    explicit_files: Iterable[str | Path] = (),
    *,
    repo_root: str | Path | None = None,
) -> list[Path]:
    root = Path(repo_root or default_repo_root()).resolve()
    support = record.get("support") if isinstance(record.get("support"), Mapping) else {}
    publication = support.get("publication") if isinstance(support.get("publication"), Mapping) else {}
    configured = publication.get("package_files") if isinstance(publication.get("package_files"), list) else []
    values = [*configured, *explicit_files]
    paths: list[Path] = []
    seen_paths: set[Path] = set()
    for value in values:
        path = Path(value)
        if not path.is_absolute():
            path = root / path
        path = path.resolve()
        if path not in seen_paths:
            seen_paths.add(path)
            paths.append(path)
    return paths


def build_deposit_plan(
    record: Mapping[str, Any],
    files: Iterable[str | Path] = (),
    *,
    environment: str | None = None,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    publication = record.get("support", {}).get("publication", {})
    selected_environment = environment or publication.get("zenodo", {}).get("environment") or "sandbox"
    _environment(selected_environment)
    metadata = build_zenodo_metadata(record)
    paths = resolve_package_files(record, files, repo_root=repo_root)
    errors: list[str] = []
    if not paths:
        errors.append("No support-package files were selected.")
    if len(paths) > MAX_FILES:
        errors.append(f"Zenodo accepts at most {MAX_FILES} files per record.")
    duplicate_names = sorted({path.name for path in paths if sum(item.name == path.name for item in paths) > 1})
    if duplicate_names:
        errors.append(f"Duplicate upload filenames: {', '.join(duplicate_names)}")
    file_records: list[dict[str, Any]] = []
    total_bytes = 0
    for path in paths:
        if not path.is_file():
            errors.append(f"Package file does not exist or is not a regular file: {path}")
            continue
        size = path.stat().st_size
        total_bytes += size
        file_records.append(
            {
                "path": str(path),
                "name": path.name,
                "size": size,
                "sha256": _sha256(path),
            }
        )
    if total_bytes > MAX_TOTAL_BYTES:
        errors.append(f"Selected files exceed the {MAX_TOTAL_BYTES}-byte Zenodo record limit.")
    token_env = token_environment_name(selected_environment)
    return {
        "paper_id": record.get("id"),
        "paper_title": record.get("title"),
        "publication_mode": publication.get("mode"),
        "environment": selected_environment,
        "api_url": _api_url(selected_environment),
        "token_env": token_env,
        "token_configured": bool(os.environ.get(token_env, "").strip()),
        "metadata": metadata,
        "files": file_records,
        "file_count": len(file_records),
        "total_bytes": total_bytes,
        "errors": errors,
        "ready": not errors,
    }


class ZenodoClient:
    """Small synchronous client for the official Zenodo deposition API."""

    def __init__(
        self,
        environment: str,
        token: str,
        *,
        client: httpx.Client | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.environment = environment
        self.api_url = _api_url(environment)
        self._expected_host = urlparse(self.api_url).hostname
        self._owns_client = client is None
        self.client = client or httpx.Client(timeout=timeout)
        self.headers = {"Authorization": f"Bearer {token}"}

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> "ZenodoClient":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def create_draft(self, metadata: Mapping[str, Any]) -> dict[str, Any]:
        return self._json(
            self.client.post(
                f"{self.api_url}/deposit/depositions",
                json={"metadata": dict(metadata)},
                headers=self.headers,
            ),
            "create Zenodo draft",
        )

    def get_deposition(self, deposition_id: int | str) -> dict[str, Any]:
        return self._json(
            self.client.get(
                f"{self.api_url}/deposit/depositions/{deposition_id}",
                headers=self.headers,
            ),
            "read Zenodo deposition",
        )

    def update_metadata(self, deposition_id: int | str, metadata: Mapping[str, Any]) -> dict[str, Any]:
        return self._json(
            self.client.put(
                f"{self.api_url}/deposit/depositions/{deposition_id}",
                json={"metadata": dict(metadata)},
                headers=self.headers,
            ),
            "update Zenodo deposition metadata",
        )

    def upload_file(self, draft: Mapping[str, Any], path: str | Path) -> dict[str, Any]:
        bucket = draft.get("links", {}).get("bucket") if isinstance(draft.get("links"), Mapping) else None
        if not isinstance(bucket, str) or not bucket:
            raise ZenodoError("Zenodo draft response did not include a file bucket URL.")
        parsed = urlparse(bucket)
        if parsed.scheme != "https" or parsed.hostname != self._expected_host:
            raise ZenodoError(f"Refusing unexpected Zenodo bucket URL: {bucket}")
        upload_path = Path(path)
        with upload_path.open("rb") as handle:
            response = self.client.put(
                f"{bucket.rstrip('/')}/{quote(upload_path.name)}",
                content=handle,
                headers=self.headers,
            )
        return self._json(response, f"upload {upload_path.name}")

    def publish(self, deposition_id: int | str) -> dict[str, Any]:
        return self._json(
            self.client.post(
                f"{self.api_url}/deposit/depositions/{deposition_id}/actions/publish",
                headers=self.headers,
            ),
            "publish Zenodo deposition",
        )

    def new_version(self, deposition_id: int | str) -> dict[str, Any]:
        source = self._json(
            self.client.post(
                f"{self.api_url}/deposit/depositions/{deposition_id}/actions/newversion",
                headers=self.headers,
            ),
            "create Zenodo version draft",
        )
        latest_draft = source.get("links", {}).get("latest_draft") if isinstance(source.get("links"), Mapping) else None
        if not isinstance(latest_draft, str) or not latest_draft:
            raise ZenodoError("Zenodo new-version response did not include links.latest_draft.")
        parsed = urlparse(latest_draft)
        if parsed.scheme != "https" or parsed.hostname != self._expected_host:
            raise ZenodoError(f"Refusing unexpected Zenodo draft URL: {latest_draft}")
        return self._json(self.client.get(latest_draft, headers=self.headers), "read Zenodo version draft")

    @staticmethod
    def _json(response: httpx.Response, operation: str) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if not response.is_success:
            detail = payload if payload is not None else response.text[:1000]
            raise ZenodoError(f"Failed to {operation}: HTTP {response.status_code}: {detail}")
        if not isinstance(payload, dict):
            raise ZenodoError(f"Failed to {operation}: Zenodo returned a non-object response.")
        return payload


def create_draft_with_files(
    record: Mapping[str, Any],
    files: Iterable[str | Path],
    *,
    environment: str,
    token: str,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    plan = build_deposit_plan(record, files, environment=environment, repo_root=repo_root)
    if not plan["ready"]:
        raise ZenodoError("Deposit preflight failed: " + "; ".join(plan["errors"]))
    with ZenodoClient(environment, token) as client:
        draft = client.create_draft(plan["metadata"])
        uploads = [client.upload_file(draft, item["path"]) for item in plan["files"]]
    return {
        "plan": plan,
        "draft": draft,
        "uploads": uploads,
        "config_registration": publication_registration(record, draft, environment),
    }


def create_version_with_files(
    record: Mapping[str, Any],
    deposition_id: int | str,
    files: Iterable[str | Path],
    *,
    environment: str,
    token: str,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    require_registered_deposition(
        record,
        deposition_id,
        environment=environment,
        operation="new-version",
    )
    plan = build_deposit_plan(record, files, environment=environment, repo_root=repo_root)
    if not plan["ready"]:
        raise ZenodoError("Deposit preflight failed: " + "; ".join(plan["errors"]))
    with ZenodoClient(environment, token) as client:
        draft = client.new_version(deposition_id)
        draft = client.update_metadata(draft["id"], plan["metadata"])
        uploads = [client.upload_file(draft, item["path"]) for item in plan["files"]]
    return {
        "plan": plan,
        "draft": draft,
        "uploads": uploads,
        "config_registration": publication_registration(record, draft, environment),
    }


def publication_registration(record: Mapping[str, Any], response: Mapping[str, Any], environment: str) -> dict[str, Any]:
    metadata = response.get("metadata") if isinstance(response.get("metadata"), Mapping) else {}
    links = response.get("links") if isinstance(response.get("links"), Mapping) else {}
    version_doi = response.get("doi") or metadata.get("doi")
    if not version_doi and isinstance(metadata.get("prereserve_doi"), Mapping):
        version_doi = metadata["prereserve_doi"].get("doi")
    concept_record_id = response.get("conceptrecid")
    concept_doi = response.get("conceptdoi") or metadata.get("conceptdoi")
    if not concept_doi and concept_record_id:
        concept_doi = f"{_environment(environment)['doi_prefix']}{concept_record_id}"
    return {
        "paper_id": record.get("id"),
        "support": {
            "publication": {
                "status": "published" if response.get("submitted") is True else "draft",
                "zenodo": {
                    "environment": environment,
                    "deposition_id": response.get("id"),
                    "record_id": response.get("record_id"),
                    "concept_record_id": concept_record_id,
                    "concept_doi": concept_doi,
                    "version_doi": version_doi,
                    "record_url": links.get("html") or (f"https://doi.org/{version_doi}" if version_doi else None),
                    "version": metadata.get("version"),
                    "published_at": response.get("modified"),
                },
            }
        },
    }


def _environment(environment: str) -> Mapping[str, str]:
    if environment not in ZENODO_ENVIRONMENTS:
        raise ZenodoError(f"Unknown Zenodo environment: {environment}")
    return ZENODO_ENVIRONMENTS[environment]


def _api_url(environment: str) -> str:
    configured = os.environ.get("ZENODO_API_URL", "").strip()
    return configured.rstrip("/") if configured else str(_environment(environment)["api_url"])


def _anonymous_name(value: str) -> bool:
    folded = value.casefold()
    return any(token in folded for token in ("anonymous", "blind review", "匿名"))


def _zenodo_person_name(value: str) -> str:
    normalized = " ".join(value.split())
    if "," in normalized:
        return normalized
    parts = normalized.split()
    return f"{parts[-1]}, {' '.join(parts[:-1])}" if len(parts) > 1 else normalized


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
