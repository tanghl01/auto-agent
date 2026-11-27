import json

import scripts.run_paper_quality_campaign as campaign
from scripts.run_paper_quality_campaign import build_project_config


def test_campaign_inherits_max_model_reasoning_and_long_timeout_configuration():
    base_cfg = {
        "llm": {
            "codex_cli": {
                "model": "gpt-5.6-sol",
                "timeout": 1200,
                "timeout_retries": 2,
                "transient_error_retries": 2,
                "timeout_schedule_seconds": [1200, 1800, 2400],
                "model_reasoning_effort": "max",
                "large_prompt_reasoning_effort": "max",
            }
        },
        "revision": {
            "timeout_schedule_override": [1200, 1800, 2400],
            "review_reasoning_effort_override": "max",
            "revision_reasoning_effort_override": "max",
            "target_self_review_reasoning_effort_override": "max",
        },
        "writing": {"chinese_translation": {"enabled": True}},
    }
    record = {
        "paper_rel_dir": "writing/paper",
        "venue_type": "journal",
    }

    effective = build_project_config(
        base_cfg,
        record,
        max_rounds=3,
        enable_scientific_repair=True,
    )

    codex = effective["llm"]["codex_cli"]
    revision = effective["revision"]
    assert codex["model"] == "gpt-5.6-sol"
    assert codex["timeout"] == 1200
    assert codex["timeout_retries"] == 2
    assert codex["transient_error_retries"] == 2
    assert codex["timeout_schedule_seconds"] == [1200, 1800, 2400]
    assert codex["model_reasoning_effort"] == "max"
    assert codex["large_prompt_reasoning_effort"] == "max"
    assert revision["timeout_schedule_override"] == [1200, 1800, 2400]
    assert revision["review_reasoning_effort_override"] == "max"
    assert revision["revision_reasoning_effort_override"] == "max"
    assert revision["target_self_review_reasoning_effort_override"] == "max"
    assert revision["conference_minimum_decision"] == "weak_accept"
    assert revision["journal_minimum_decision"] == "accept"
    assert "holistic_revision_timeout_schedule_override" not in revision
    assert "revision_model" not in revision
    assert base_cfg["writing"]["chinese_translation"]["enabled"] is True
    assert effective["writing"]["chinese_translation"]["enabled"] is False


def test_update_registry_preserves_pending_editor_decision(tmp_path, monkeypatch):
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "papers": {
                    "projects/pending-paper": {
                        "submission": {
                            "status": "pending_editor_decision",
                            "journal": "Mathematics",
                            "manuscript_id": "mathematics-4434069",
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(campaign, "CONFIG_PATH", config_path)

    campaign.update_registry(
        [
            {
                "root_path": "projects/pending-paper",
                "campaign_status": "frozen",
                "score": 7,
                "best_score": 7,
                "venue_type": "journal",
                "decision": "minor_revision",
                "conference_decision": "weak_accept",
                "journal_decision": "minor_revision",
                "finished_at": "2026-07-23T00:00:00+00:00",
            }
        ],
        "test-campaign",
    )

    updated = json.loads(config_path.read_text(encoding="utf-8"))
    paper = updated["papers"]["projects/pending-paper"]
    assert paper["submission"]["status"] == "pending_editor_decision"
    assert paper["submission"]["journal"] == "Mathematics"
    assert paper["submission"]["manuscript_id"] == "mathematics-4434069"
    assert paper["llm_revision"]["campaign_id"] == "test-campaign"
    assert paper["llm_revision"]["conference_minimum_decision"] == "weak_accept"
    assert paper["llm_revision"]["journal_minimum_decision"] == "accept"
