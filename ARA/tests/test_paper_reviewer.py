import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ara.agents.revision import RevisionAgent
from ara.shared_fs import ProjectFS
from ara.tools.paper_reviewer import PaperReviewer


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "ok"


def test_paper_reviewer_matches_links_by_title(tmp_path, monkeypatch):
    links_path = tmp_path / "paperreview_links.txt"
    links_path.write_text(
        "\n".join(
            [
                "https://paperreview.ai/review?token=token_a",
                "https://paperreview.ai/review?token=token_b",
            ]
        ),
        encoding="utf-8",
    )

    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "external": {
                "review_links_file": str(links_path),
                "title_match_min_score": 0.2,
            }
        },
    }

    project = ProjectFS(str(tmp_path), "prompt-compression-tradeoffs")
    project.write_text(
        "writing/paper/main.tex",
        "\\title{Compressing Without Losing: A Systematic Analysis of Prompt Compression Tradeoffs in LLMs}",
    )

    payloads = {
        "token_a": {
            "success": True,
            "title": "Calibrated Margin Thresholds for Selective Classification on Tabular Benchmarks",
            "venue": "NeurIPS",
            "sections": {
                "summary": "Tabular selective classification study.",
                "strengths": "- useful benchmark",
                "weaknesses": "- missing stronger baselines",
                "detailed_comments": "The paper should add stronger baselines and report paired tests.",
                "questions": "",
                "assessment": "I recommend rejection in its current form.",
                "binary_scores": "- Writing_Clarity: [0]\n- Experimental_Soundness: [0]\n- Claims_Support: [0]\n- Question_Importance: [0]\n- Originality: [0]\n- Value_to_Community: [0]",
            },
        },
        "token_b": {
            "success": True,
            "title": "A Two-Task Case Study of Prompt Compression on a Small Open-Weight Model",
            "venue": "ACL",
            "sections": {
                "summary": "Prompt compression case study.",
                "strengths": "- clear evaluation framing",
                "weaknesses": "- missing latency measurements",
                "detailed_comments": "The paper should add latency and cost measurements.",
                "questions": "Can the authors compare against stronger compression baselines?",
                "assessment": "I recommend rejection in its current form.",
                "binary_scores": "- Writing_Clarity: [+1]\n- Experimental_Soundness: [0]\n- Claims_Support: [0]\n- Question_Importance: [+1]\n- Originality: [0]\n- Value_to_Community: [0]",
            },
        },
    }

    def fake_fetch(review_ref: str):
        token = review_ref.split("token=", 1)[1]
        return payloads[token]

    monkeypatch.setattr(PaperReviewer, "_fetch_review_payload", staticmethod(fake_fetch))

    reviewer = PaperReviewer(cfg)
    review = reviewer.submit_and_get_review(str(project.root / "writing" / "paper" / "main.pdf"))

    assert reviewer.last_source_metadata["review_title"] == payloads["token_b"]["title"]
    assert review["external_review"]["venue"] == "ACL"
    assert review["external_review"]["has_numeric_score"] is False
    assert review["external_review"]["score_source"] == "assessment_inferred"
    assert any("latency" in item.lower() for item in review["required_changes"])


def test_revision_agent_reuses_cached_external_review(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "use_external_review": True,
            "external": {
                "review_link": "https://paperreview.ai/review?token=test-token",
                "reuse_cached_review": True,
            },
        },
    }

    project = ProjectFS(str(tmp_path), "demo-project")
    project.write_text("writing/paper/main.tex", "\\title{Demo}")
    project.write_text("writing/paper/main.pdf", "pdf")

    agent = RevisionAgent(DummyLLM(), project, cfg)
    calls = {"count": 0}

    def fake_submit(self, pdf_path: str):
        calls["count"] += 1
        self.last_source_metadata = {"review_ref": "https://paperreview.ai/review?token=test-token"}
        return {
            "scores": {"overall": 4, "clarity": 5, "soundness": 4, "significance": 4, "novelty": 4},
            "strengths": [],
            "weaknesses": ["missing baselines"],
            "required_changes": ["add stronger baselines"],
            "change_requests": ["add stronger baselines"],
            "section_feedback": {},
            "publishability_summary": {
                "text_ready": False,
                "scientific_ready": False,
                "blocking_reason": "missing baselines",
            },
        }

    monkeypatch.setattr("ara.tools.paper_reviewer.PaperReviewer.submit_and_get_review", fake_submit)

    first = agent._get_external_review(project.writing_dir / "paper")
    second = agent._get_external_review(project.writing_dir / "paper")

    assert calls["count"] == 1
    assert first["required_changes"] == second["required_changes"]
    assert project.exists("writing/revisions/external_review_cache.json")
