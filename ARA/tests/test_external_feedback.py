import json
from pathlib import Path

from ara.tools.external_feedback import ExternalFeedbackIngestor


def test_external_feedback_normalizes_markdown_comments():
    feedback = """
- The experiments should compare against a stronger baseline.
- The method protocol is unclear and needs reproducibility details.
- The abstract should temper the main claim.
"""

    normalized = ExternalFeedbackIngestor.normalize(
        feedback,
        source="openreview",
        venue="NeurIPS",
        reviewer="Reviewer A",
        review_ref="forum/123",
    )

    review = normalized["normalized_review"]
    assert normalized["feedback_count"] == 3
    assert review["external_review"]["source"] == "openreview"
    assert any(not request["text_only"] for request in review["change_requests"])
    assert any(request["category"] == "title_abstract_scope" for request in review["change_requests"])
    assert review["publishability_summary"]["scientific_ready"] is False


def test_external_feedback_ingestion_returns_pointer_without_private_text(tmp_path: Path):
    feedback = {
        "reviews": [
            {
                "reviewer": "R1",
                "comment": "The experiments must add a baseline and report uncertainty.",
            },
            {
                "reviewer": "R2",
                "comment": "The related work should discuss the closest prior system.",
            },
        ],
        "scores": {"overall": 4, "clarity": 5, "soundness": 4, "significance": 5, "novelty": 5},
    }

    result = ExternalFeedbackIngestor(
        "feedback-demo",
        workspaces_root=tmp_path / "workspaces",
    ).ingest_to_workspace(feedback, source="operator", venue="ICML")

    assert result["status"] == "ingested"
    assert result["content_included"] is False
    serialized = json.dumps(result)
    assert "report uncertainty" not in serialized
    assert "closest prior system" not in serialized

    workspace = Path(result["private_workspace"]["private_workspace"])
    artifact_path = workspace / result["artifact_pointer"]["workspace_relative_path"]
    archived = json.loads(artifact_path.read_text(encoding="utf-8"))
    assert archived["content_included"] is True
    assert archived["normalized_review"]["scores"]["overall"] == 4.0
    assert any("baseline" in item.lower() for item in archived["normalized_review"]["required_changes"])


def test_external_feedback_reads_json_file(tmp_path: Path):
    feedback_path = tmp_path / "feedback.json"
    feedback_path.write_text(
        json.dumps({"comments": [{"body": "The paper should clarify dataset selection."}]}),
        encoding="utf-8",
    )

    normalized = ExternalFeedbackIngestor.normalize(feedback_path, source="file")

    assert normalized["feedback_count"] == 1
    assert normalized["normalized_review"]["change_requests"][0]["targets"] == ["experiments"]
