from __future__ import annotations

import json

import httpx
import pytest

import paper_inventory.zenodo as zenodo_module
from paper_inventory import __main__ as inventory_cli
from paper_inventory.zenodo import (
    ZenodoClient,
    ZenodoError,
    build_deposit_plan,
    build_zenodo_metadata,
    create_version_with_files,
    publication_registration,
    require_registered_deposition,
)


def _record(mode: str = "zenodo_only") -> dict:
    return {
        "id": "20260720aillm0001",
        "title": "A Reproducible Study",
        "authors": {
            "names": ["Ada Lovelace", "Grace Hopper"],
            "people": [
                {"name": "Ada Lovelace", "affiliation_ids": ["lab"]},
                {"name": "Grace Hopper", "affiliation_ids": ["lab"]},
            ],
            "affiliations": [{"id": "lab", "name": "Example Laboratory"}],
        },
        "support": {
            "publication": {
                "mode": mode,
                "status": "planned" if mode != "not_required" else "not_required",
                "package_files": [],
                "zenodo": {
                    "environment": "sandbox",
                    "upload_type": "other",
                    "access_right": "open",
                    "license": "cc-by-4.0",
                    "version": "1.0.0",
                    "keywords": ["reproducibility"],
                },
                "github": {},
            }
        },
    }


def _register(
    record: dict,
    *,
    environment: str,
    status: str,
    deposition_id: int,
    record_id: int | None = None,
) -> dict:
    publication = record["support"]["publication"]
    publication["status"] = status
    publication["zenodo"].update(
        {
            "environment": environment,
            "deposition_id": deposition_id,
            "record_id": record_id,
        }
    )
    return record


def test_build_deposit_plan_is_local_and_hashes_selected_files(tmp_path, monkeypatch):
    monkeypatch.delenv("ZENODO_SANDBOX_ACCESS_TOKEN", raising=False)
    bundle = tmp_path / "support-v1.0.zip"
    bundle.write_bytes(b"fixture bundle")

    plan = build_deposit_plan(_record(), [bundle], environment="sandbox", repo_root=tmp_path)

    assert plan["ready"] is True
    assert plan["token_configured"] is False
    assert plan["file_count"] == 1
    assert len(plan["files"][0]["sha256"]) == 64
    assert plan["metadata"]["creators"] == [
        {"name": "Lovelace, Ada", "affiliation": "Example Laboratory"},
        {"name": "Hopper, Grace", "affiliation": "Example Laboratory"},
    ]
    assert plan["metadata"]["prereserve_doi"] is True
    assert plan["metadata"]["license"] == "cc-by-4.0"


def test_build_metadata_rejects_not_required_publication():
    with pytest.raises(ZenodoError, match="not requiring"):
        build_zenodo_metadata(_record("not_required"))


def test_zenodo_client_uses_official_draft_bucket_and_publish_actions(tmp_path):
    requests: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, str(request.url)))
        if request.method == "POST" and request.url.path == "/api/deposit/depositions":
            payload = json.loads(request.content)
            assert payload["metadata"]["title"] == "Fixture"
            return httpx.Response(
                201,
                json={
                    "id": 42,
                    "links": {"bucket": "https://sandbox.zenodo.org/api/files/bucket-1"},
                    "metadata": {},
                },
            )
        if request.method == "PUT" and request.url.path == "/api/files/bucket-1/support.zip":
            return httpx.Response(200, json={"key": "support.zip", "size": len(request.content)})
        if request.method == "POST" and request.url.path == "/api/deposit/depositions/42/actions/publish":
            return httpx.Response(202, json={"id": 42, "doi": "10.5072/zenodo.42", "submitted": True})
        return httpx.Response(404, json={"message": "unexpected request"})

    bundle = tmp_path / "support.zip"
    bundle.write_bytes(b"content")
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = ZenodoClient("sandbox", "secret", client=http_client)

    draft = client.create_draft({"title": "Fixture"})
    uploaded = client.upload_file(draft, bundle)
    published = client.publish(42)

    assert uploaded["key"] == "support.zip"
    assert published["doi"] == "10.5072/zenodo.42"
    assert requests[-1] == ("POST", "https://sandbox.zenodo.org/api/deposit/depositions/42/actions/publish")
    http_client.close()


def test_publication_registration_returns_fields_to_copy_into_inventory():
    registration = publication_registration(
        _record(),
        {
            "id": 101,
            "record_id": 101,
            "conceptrecid": "100",
            "doi": "10.5281/zenodo.101",
            "modified": "2026-07-20T12:00:00Z",
            "submitted": True,
            "links": {"html": "https://zenodo.org/records/101"},
            "metadata": {"version": "1.0.0"},
        },
        "production",
    )

    zenodo = registration["support"]["publication"]["zenodo"]
    assert zenodo["concept_doi"] == "10.5281/zenodo.100"
    assert zenodo["version_doi"] == "10.5281/zenodo.101"
    assert zenodo["record_url"] == "https://zenodo.org/records/101"
    assert registration["support"]["publication"]["status"] == "published"


def test_publication_registration_keeps_production_draft_reversible():
    registration = publication_registration(
        _record(),
        {
            "id": 102,
            "submitted": False,
            "metadata": {"prereserve_doi": {"doi": "10.5281/zenodo.102"}},
        },
        "production",
    )

    assert registration["support"]["publication"]["status"] == "draft"
    assert registration["support"]["publication"]["zenodo"]["deposition_id"] == 102


def test_registered_deposition_gate_accepts_only_bound_environment_id_and_state():
    draft = _register(
        _record(),
        environment="production",
        status="draft",
        deposition_id=42,
    )
    require_registered_deposition(
        draft,
        "42",
        environment="production",
        operation="publish",
    )
    with pytest.raises(ZenodoError, match="not registered to paper"):
        require_registered_deposition(
            draft,
            "99",
            environment="production",
            operation="publish",
        )
    with pytest.raises(ZenodoError, match="environment mismatch"):
        require_registered_deposition(
            draft,
            "42",
            environment="sandbox",
            operation="publish",
        )

    published = _register(
        _record(),
        environment="production",
        status="published",
        deposition_id=42,
        record_id=42,
    )
    require_registered_deposition(
        published,
        42,
        environment="production",
        operation="new-version",
    )

    sandbox_published = _register(
        _record(),
        environment="sandbox",
        status="draft",
        deposition_id=43,
        record_id=43,
    )
    require_registered_deposition(
        sandbox_published,
        43,
        environment="sandbox",
        operation="new-version",
    )


def test_publish_mismatch_is_rejected_before_token_or_client(monkeypatch, capsys):
    record = _register(
        _record(),
        environment="production",
        status="draft",
        deposition_id=42,
    )
    external_calls: list[str] = []
    monkeypatch.setattr(zenodo_module, "find_paper_record", lambda *args, **kwargs: record)
    monkeypatch.setattr(
        zenodo_module,
        "token_from_environment",
        lambda environment: external_calls.append("token") or "secret",
    )
    monkeypatch.setattr(
        zenodo_module,
        "ZenodoClient",
        lambda *args, **kwargs: external_calls.append("client"),
    )

    status = inventory_cli.main(
        [
            "zenodo",
            "publish",
            "--paper-id",
            record["id"],
            "--environment",
            "production",
            "--deposition-id",
            "99",
            "--confirm-production",
            "--confirm-paper-id",
            record["id"],
        ]
    )

    assert status == 2
    assert external_calls == []
    assert "not registered to paper" in capsys.readouterr().out


def test_new_version_mismatch_is_rejected_before_external_mutation(monkeypatch):
    record = _register(
        _record(),
        environment="production",
        status="published",
        deposition_id=42,
        record_id=42,
    )
    external_calls: list[str] = []
    monkeypatch.setattr(
        zenodo_module,
        "ZenodoClient",
        lambda *args, **kwargs: external_calls.append("client"),
    )

    with pytest.raises(ZenodoError, match="not registered to paper"):
        create_version_with_files(
            record,
            99,
            [],
            environment="production",
            token="secret",
        )

    assert external_calls == []
