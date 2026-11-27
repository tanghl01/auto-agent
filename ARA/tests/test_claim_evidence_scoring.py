import json
import shutil
from pathlib import Path

from ara import cli
from ara.claim_evidence_scoring import score_claim_evidence, write_claim_evidence_score_artifacts


def _write_reference_audit(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "status": "verified",
                "summary": {
                    "declared_reference_count": 3,
                    "cited_reference_count": 3,
                    "require_live_verification": False,
                },
                "errors": [],
            }
        ),
        encoding="utf-8",
    )


def _strong_aira_bundle(tmp_path: Path) -> Path:
    bundle = tmp_path / "aira_strong"
    shutil.copytree("tests/fixtures/bundles/aira_valid", bundle)
    claims = {
        "claims": [
            {
                "claim_id": "aira-strong-c1",
                "claim": "The benchmark improvement is reproduced with baseline, uncertainty, error, and prior-art evidence.",
                "status": "confirmed",
                "reproduction_status": "reproduced",
                "evidence_level": "confirmed_with_reproduction",
                "supported_by": ["reproduction_status", "metrics_table", "top_venue_evidence"],
                "limitations": ["Fixture evidence is deterministic and local."],
            }
        ]
    }
    artifacts = {
        "artifacts": [
            {
                "artifact_id": "reproduction_status",
                "path": "artifacts/reproduction_status.json",
                "kind": "reproduction_status",
                "description": "Reproduction status for the strong fixture.",
            },
            {
                "artifact_id": "metrics_table",
                "path": "artifacts/metrics_table.csv",
                "kind": "table",
                "description": "Benchmark table with baseline comparison.",
            },
            {
                "artifact_id": "top_venue_evidence",
                "path": "artifacts/top_venue_evidence.json",
                "kind": "evidence_report",
                "description": (
                    "Statistical uncertainty, error analysis, artifact availability, prior art contrast, "
                    "clear primary contribution, and broad insight."
                ),
            },
        ]
    }
    (bundle / "claims.json").write_text(json.dumps(claims, indent=2), encoding="utf-8")
    (bundle / "artifact_manifest.json").write_text(json.dumps(artifacts, indent=2), encoding="utf-8")
    (bundle / "artifacts/top_venue_evidence.json").write_text('{"status":"ok"}\n', encoding="utf-8")
    return bundle


def test_claim_evidence_scoring_blocks_weak_main_claim_until_deepened():
    result = score_claim_evidence(
        "tests/fixtures/bundles/aira_valid",
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
    )
    payload = result.to_dict()

    assert payload["schema_version"] == "ara.claim_evidence_scoring.v1"
    score = payload["claim_scores"][0]
    assert score["claim_id"] == "aira-c1"
    assert score["evidence_level"] == "confirmed_with_reproduction"
    assert score["venue_sufficiency"] == "insufficient"
    assert score["allowed_in_private_manuscript"] is False
    assert "venue_sufficiency_below_threshold" in score["blockers"]
    assert payload["summary"]["private_handoff_ready"] is False
    assert payload["formal_manuscript_generated"] is False


def test_claim_evidence_scoring_allows_deepened_claim_but_keeps_release_gate_separate(tmp_path):
    bundle = _strong_aira_bundle(tmp_path)
    reference_audit = tmp_path / "reference_audit.json"
    _write_reference_audit(reference_audit)

    result = score_claim_evidence(
        bundle,
        topic="deepened benchmark",
        venue_id="top_ml_conference",
        reference_audit_path=reference_audit,
        release_bundle="tests/fixtures/release_bundle",
    )
    payload = result.to_dict()
    score = payload["claim_scores"][0]

    assert score["venue_sufficiency"] == "strong"
    assert score["allowed_in_private_manuscript"] is True
    assert score["manuscript_destination"] == "private_main_text"
    assert payload["gates"]["reference_integrity_gate"]["status"] == "pass"
    assert payload["gates"]["reproduction_release_gate"]["status"] == "pass"
    assert payload["summary"]["private_handoff_ready"] is True
    assert payload["summary"]["release_ready"] is True


def test_claim_evidence_scoring_writes_artifacts(tmp_path):
    result = score_claim_evidence(
        "tests/fixtures/bundles/amra_valid",
        topic="fixture theorem",
        venue_id="top_math_journal",
    )
    written = write_claim_evidence_score_artifacts(result, tmp_path)

    assert set(written.output_files) == {
        "claim_evidence_scores.json",
        "evidence_score_summary.json",
        "claim_evidence_scores.md",
    }
    payload = json.loads((tmp_path / "claim_evidence_scores.json").read_text(encoding="utf-8"))
    assert payload["claim_scores"][0]["evidence_level"] == "machine_verified"
    assert "Formal manuscript generated in public ARA: `false`" in (
        tmp_path / "claim_evidence_scores.md"
    ).read_text(encoding="utf-8")


def test_cli_top_venue_evidence_score(tmp_path, capsys):
    exit_code = cli.main(
        [
            "top-venue",
            "evidence-score",
            "tests/fixtures/bundles/aira_valid",
            "--topic",
            "fixture benchmark reproducibility",
            "--venue",
            "top_ml_conference",
            "--out",
            str(tmp_path),
            "--json",
        ]
    )

    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.claim_evidence_scoring.v1"
    assert payload["output_files"]["claim_evidence_scores.json"] == str(tmp_path / "claim_evidence_scores.json")
