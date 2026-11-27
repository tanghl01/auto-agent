import json

from ara.literature.novelty import assess_idea_text
from ara.literature.scout import (
    build_literature_report,
    render_literature_artifacts,
    write_literature_artifacts,
)


def test_literature_report_builds_prior_art_claims_and_seed_bank():
    report = build_literature_report("DeFi replay reproducibility")
    payload = report.to_dict()

    assert payload["schema_version"] == "ara.literature_scout.v1"
    assert payload["topic"] == "DeFi replay reproducibility"
    assert payload["paper_count"] >= 3
    assert any("prior art" in query for query in payload["search_queries"])
    assert "DeFi replay reproducibility reproducibility" not in payload["search_queries"]
    assert payload["prior_art"]
    assert payload["paper_claims"]
    assert payload["idea_seed_bank"]["seeds"]

    artifacts = render_literature_artifacts(report)
    assert set(artifacts) == {
        "literature_review.md",
        "prior_art_table.csv",
        "paper_claims.jsonl",
        "idea_seed_bank.json",
        "literature_memory.json",
    }
    assert "DeFi replay reproducibility" in artifacts["literature_review.md"]
    assert artifacts["prior_art_table.csv"].startswith("paper_id,title,year")
    first_claim = json.loads(artifacts["paper_claims.jsonl"].splitlines()[0])
    assert first_claim["claim_id"]


def test_literature_report_imports_paper_metadata_json(tmp_path):
    metadata_path = tmp_path / "papers.json"
    metadata_path.write_text(
        json.dumps(
            {
                "papers": [
                    {
                        "id": "paper-custom-replay",
                        "title": "Imported Replay Reproducibility Study",
                        "year": 2025,
                        "abstract": "Measures replay reproducibility across pinned DeFi fork environments.",
                        "claims": ["Imported paper claim survives into paper_claims.jsonl."],
                        "methods": ["manual metadata import"],
                        "limitations": ["Only evaluates replay on one fixture environment."],
                        "open_questions": ["Can replay memory identify reusable novelty gaps?"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    report = build_literature_report("DeFi replay reproducibility", metadata_path=metadata_path)

    assert report.metadata_source == str(metadata_path)
    assert report.papers[0].paper_id == "paper-custom-replay"
    assert report.paper_claims[0]["claim"] == "Imported paper claim survives into paper_claims.jsonl."
    assert report.prior_art[0].limitations == ("Only evaluates replay on one fixture environment.",)
    assert report.prior_art[0].open_questions == ("Can replay memory identify reusable novelty gaps?",)


def test_literature_memory_persists_and_reuses_imported_papers(tmp_path):
    metadata_path = tmp_path / "papers.json"
    memory_path = tmp_path / "literature_memory.json"
    metadata_path.write_text(
        json.dumps(
            {
                "papers": [
                    {
                        "id": "paper-agentic-proof-memory",
                        "title": "Agentic Theorem Proving Memory for Prior-Art Reuse",
                        "year": 2026,
                        "summary": "Stores proof-agent papers as reusable summaries for theorem proving follow-up ideas.",
                        "claims": ["Paper memory improves reuse of theorem-proving prior-art claims."],
                        "methods": ["paper memory index", "prior-art extraction"],
                        "limitations": ["Does not execute a live proof search."],
                        "open_questions": ["Which paper claims should block duplicate proof-agent ideas?"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    first_report = build_literature_report(
        "agentic theorem proving", metadata_path=metadata_path, memory_path=memory_path, persist_memory=True
    )
    second_report = build_literature_report("agentic theorem proving", memory_path=memory_path)
    assessment = assess_idea_text(
        """
        # Agentic theorem proving memory

        This novel study contrasts against prior theorem proving memory baselines and will evaluate
        a reusable paper-claim artifact with explicit metrics, baseline comparison, and ablation.
        """,
        memory_path=memory_path,
    )

    assert first_report.literature_memory["persisted"] is True
    assert memory_path.exists()
    assert "paper-agentic-proof-memory" in second_report.literature_memory["reused_paper_ids"]
    assert any(paper.paper_id == "paper-agentic-proof-memory" for paper in second_report.papers)
    assert any(match["paper_id"] == "paper-agentic-proof-memory" for match in assessment.matched_prior_art)


def test_literature_artifacts_are_written_when_output_dir_is_requested(tmp_path):
    report = build_literature_report("DeFi replay reproducibility", memory_path=tmp_path / "memory.json")
    written = write_literature_artifacts(report, tmp_path)

    assert set(written.output_files) == {
        "literature_review.md",
        "prior_art_table.csv",
        "paper_claims.jsonl",
        "idea_seed_bank.json",
        "literature_memory.json",
    }
    assert (tmp_path / "prior_art_table.csv").read_text(encoding="utf-8").startswith("paper_id,title")
    memory_payload = json.loads((tmp_path / "literature_memory.json").read_text(encoding="utf-8"))
    assert memory_payload["schema_version"] == "ara.literature_memory.v1"


def test_novelty_accepts_example_idea():
    idea_text = open(
        "tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md",
        encoding="utf-8",
    ).read()

    assessment = assess_idea_text(idea_text)

    assert assessment.decision == "accept"
    assert assessment.study_plan_ready is True
    assert assessment.to_dict()["study_plan_ready"] is True


def test_novelty_reject_does_not_advance_to_study_plan():
    idea_text = """
    # Replay Clone

    This is no novelty and will just reproduce exactly the same as prior work.
    It copies the prior replay benchmark without a new claim, baseline contrast,
    metric, artifact, or validation path for a study plan.
    """

    assessment = assess_idea_text(idea_text)

    assert assessment.decision == "reject"
    assert assessment.study_plan_ready is False
    assert assessment.to_dict()["study_plan_ready"] is False
