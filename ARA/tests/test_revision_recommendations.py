import json

from ara.agents.revision import RevisionAgent
from ara.shared_fs import ProjectFS


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "ok"


def make_agent(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "reviewer_role": "math",
            "use_external_review": False,
        },
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "recommendation-demo")
    return RevisionAgent(DummyLLM(), project, cfg), project


def base_review():
    return {
        "scores": {
            "clarity": 8,
            "soundness": 9,
            "significance": 8,
            "novelty": 8,
            "overall": 8,
        },
        "strengths": [],
        "weaknesses": [],
        "section_feedback": {},
        "required_changes": ["Minor exposition edits remain."],
        "change_requests": [
            {
                "request": "Clarify one proof transition.",
                "category": "proof_exposition",
                "priority": "low",
                "targets": ["proof"],
                "rationale": "Improve auditability.",
                "text_only": True,
            }
        ],
        "publishability_summary": {
            "text_ready": False,
            "scientific_ready": True,
            "blocking_reason": "Minor exposition only.",
        },
    }


def test_review_model_inherits_active_codex_cli_model(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "llm": {"codex_cli": {"model": "gpt-5.6-sol"}},
        "revision": {"reviewer_role": "math"},
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "model-inheritance-demo")
    agent = RevisionAgent(DummyLLM(), project, cfg)

    assert agent.review_model == "gpt-5.6-sol"
    assert agent.target_review_model == "gpt-5.6-sol"


def test_llm_self_review_quality_gate_defaults(tmp_path):
    agent, _project = make_agent(tmp_path)

    assert agent.target_self_review_score == 7.0
    assert agent.acceptance_venue_type == "both"
    assert agent.max_rounds == 3
    assert agent.review_after_final_revision is True


def test_scientific_repair_skips_generic_writer_when_proposal_is_absent(tmp_path):
    agent, project = make_agent(tmp_path)

    assert not project.exists("idea/proposal.md")
    assert "idea/proposal.md is absent" in agent._scientific_repair_writing_skip_reason()

    project.write_text("idea/proposal.md", "# Proposal\n")
    assert agent._scientific_repair_writing_skip_reason() is None


def test_review_packet_expands_transitive_appendix_and_table_inputs(tmp_path):
    agent, project = make_agent(tmp_path)
    project.write_text(
        "writing/paper/main.tex",
        "\\input{math_commands.tex}\n"
        "\\input{sections/method}\n"
        "\\appendix\n"
        "\\input{appendix/proofs}\n"
        "% \\input{appendix/commented_out}\n",
    )
    project.write_text("writing/paper/math_commands.tex", "MATH COMMAND CONTENT")
    project.write_text(
        "writing/paper/sections/method.tex",
        "METHOD CONTENT\n\\input{tables/results}\n",
    )
    project.write_text("writing/paper/tables/results.tex", "RESULT TABLE CONTENT")
    project.write_text(
        "writing/paper/appendix/proofs.tex",
        "PROOF CONTENT\n\\input{appendix/proof_table}\n"
        "\\input{sections/method}\n",
    )
    project.write_text(
        "writing/paper/appendix/proof_table.tex",
        "PROOF TABLE CONTENT",
    )
    project.write_text(
        "writing/paper/appendix/commented_out.tex",
        "COMMENTED CONTENT",
    )
    project.write_text(
        "writing/paper/sections/unused.tex",
        "UNREFERENCED CONTENT",
    )

    packet = agent._assemble_review_packet(project.writing_dir / "paper")

    assert "--- math_commands.tex ---" in packet
    assert "--- sections/method.tex ---" in packet
    assert "--- tables/results.tex ---" in packet
    assert "--- appendix/proofs.tex ---" in packet
    assert "--- appendix/proof_table.tex ---" in packet
    assert "PROOF CONTENT" in packet
    assert "RESULT TABLE CONTENT" in packet
    assert packet.count("--- sections/method.tex ---") == 1
    assert "COMMENTED CONTENT" not in packet
    assert "UNREFERENCED CONTENT" not in packet


def test_authoritative_manifest_supersedes_stale_runner_statuses_in_review_packet(
    tmp_path,
):
    agent, project = make_agent(tmp_path)
    project.write_text("writing/paper/main.tex", "CURRENT PAPER")
    project.write_json(
        "exp/results_summary.json",
        {
            "tasks": {
                "revrun_old_task": {
                    "status": "blocked",
                    "summary": "STALE RESULTS SUMMARY",
                }
            }
        },
    )
    project.write_json(
        "exp/revrun_old_task/results.json",
        {"status": "blocked", "message": "STALE RUNNER STATUS"},
    )
    project.write_text(
        "exp/revrun_old_task/headline_metrics.csv",
        "metric,value\ncoverage,0.9\n",
    )
    project.write_json(
        "exp/authoritative_validation/authoritative_validation_manifest.json",
        {
            "schema_version": "test.authoritative.v1",
            "authoritative": True,
            "created_at_utc": "2026-07-25T00:00:00+00:00",
            "task_status_reconciliation": {"all_tasks_successful": True},
            "numeric_reconciliation": {"headline_reproduced": True},
            "regeneration_command": "python build_manifest.py",
        },
    )

    packet = agent._assemble_review_packet(project.writing_dir / "paper")

    assert "AUTHORITATIVE" in packet
    assert "all_tasks_successful" in packet
    assert "STALE RESULTS SUMMARY" not in packet
    assert "STALE RUNNER STATUS" not in packet
    assert "--- exp/results_summary ---" not in packet
    assert "coverage,0.9" in packet


def test_legacy_review_gets_source_marked_compatibility_recommendations(tmp_path):
    agent, _project = make_agent(tmp_path)

    review = agent._normalize_review(base_review())

    recommendations = review["recommendations"]
    assert recommendations["conference"]["seven_point"]["decision"] == "weak_accept"
    assert recommendations["journal"]["decision"] == "minor_revision"
    assert recommendations["journal"]["source"] == "inferred_legacy"
    assert agent._recommendations_allow_auto_accept(review) is True


def test_direct_recommendations_are_canonicalized_without_losing_rationales(tmp_path):
    agent, _project = make_agent(tmp_path)
    review = base_review()
    review["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "Weak Accept",
                "confidence": "HIGH",
                "rationale": "Sound contribution with minor presentation issues.",
            },
        },
        "journal": {
            "decision": "Minor Revisions",
            "confidence": "high",
            "rationale": "No new central result is required.",
        },
    }

    normalized = agent._normalize_review(review)

    assert normalized["recommendations"]["conference"]["seven_point"] == {
        "decision": "weak_accept",
        "label": "Weak Accept",
        "confidence": "high",
        "rationale": "Sound contribution with minor presentation issues.",
        "source": "reviewer_provided",
    }
    assert normalized["recommendations"]["journal"]["decision"] == "minor_revision"
    assert normalized["recommendations"]["journal"]["source"] == "reviewer_provided"


def test_merged_reviews_use_conservative_recommendations(tmp_path):
    agent, _project = make_agent(tmp_path)
    primary = base_review()
    primary["recommendations"] = {
        "conference": {
            "seven_point": {"decision": "accept", "confidence": "high", "rationale": "Ready."},
        },
        "journal": {"decision": "minor_revision", "confidence": "high", "rationale": "Small edits."},
    }
    target = base_review()
    target["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "weak_reject",
                "confidence": "low",
                "rationale": "A concern remains.",
            },
        },
        "journal": {
            "decision": "major_revision",
            "confidence": "medium",
            "rationale": "Substantial repair is required.",
        },
    }

    merged = agent._merge_reviews_for_action_plan(
        agent._normalize_review(primary),
        agent._normalize_review(target),
    )

    assert merged["recommendations"]["conference"]["seven_point"]["decision"] == "weak_reject"
    assert merged["recommendations"]["journal"]["decision"] == "major_revision"
    assert merged["recommendations"]["conference"]["seven_point"]["confidence"] == "low"
    assert agent._recommendations_allow_auto_accept(merged) is False


def test_default_gate_requires_both_conference_and_journal_thresholds(tmp_path):
    agent, _project = make_agent(tmp_path)
    review = base_review()
    review["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "weak_reject",
                "confidence": "medium",
                "rationale": "Not competitive as a conference paper.",
            }
        },
        "journal": {
            "decision": "minor_revision",
            "confidence": "high",
            "rationale": "Scientifically sound; exposition edits remain.",
        },
    }

    normalized = agent._normalize_review(review)
    assert agent._recommendations_allow_auto_accept(normalized) is False
    gate = agent._evaluate_quality_gate(
        normalized,
        score=8,
        threshold=7,
        review_source_eligible=True,
    )
    assert gate["passed"] is False
    assert gate["score"]["passed"] is True
    assert gate["conference"]["minimum"] == "weak_accept"
    assert gate["conference"]["passed"] is False
    assert gate["journal"]["minimum"] == "minor_revision"
    assert gate["journal"]["passed"] is True
    assert gate["failed_checks"] == ["conference_decision_below_weak_accept"]


def test_configured_gate_can_require_journal_accept(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "reviewer_role": "math",
            "acceptance_venue_type": "both",
            "conference_minimum_decision": "weak_accept",
            "journal_minimum_decision": "accept",
        },
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "strict-journal-demo")
    agent = RevisionAgent(DummyLLM(), project, cfg)
    review = base_review()
    review["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "weak_accept",
                "confidence": "medium",
                "rationale": "Conference threshold met.",
            }
        },
        "journal": {
            "decision": "minor_revision",
            "confidence": "medium",
            "rationale": "Publication still requires a minor revision.",
        },
    }

    gate = agent._evaluate_quality_gate(
        agent._normalize_review(review),
        score=8,
        threshold=7,
        review_source_eligible=True,
    )

    assert gate["passed"] is False
    assert gate["conference"]["minimum"] == "weak_accept"
    assert gate["conference"]["passed"] is True
    assert gate["journal"]["minimum"] == "accept"
    assert gate["journal"]["passed"] is False
    assert gate["failed_checks"] == ["journal_decision_below_accept"]


def test_quality_gate_reports_score_and_journal_failures(tmp_path):
    agent, _project = make_agent(tmp_path)
    review = base_review()
    review["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "weak_accept",
                "confidence": "medium",
                "rationale": "Conference threshold met.",
            }
        },
        "journal": {
            "decision": "major_revision",
            "confidence": "medium",
            "rationale": "Substantial journal revision remains.",
        },
    }

    gate = agent._evaluate_quality_gate(
        agent._normalize_review(review),
        score=6.9,
        threshold=7,
        review_source_eligible=True,
    )

    assert gate["status"] == "revision_required"
    assert gate["failed_checks"] == [
        "overall_score_below_threshold",
        "journal_decision_below_minor_revision",
    ]


def test_conference_gate_uses_weak_accept_threshold_without_requiring_journal_minor_revision(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "reviewer_role": "cs_top_tier",
            "acceptance_venue_type": "conference",
        },
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "conference-demo")
    agent = RevisionAgent(DummyLLM(), project, cfg)
    review = base_review()
    review["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "weak_accept",
                "confidence": "medium",
                "rationale": "Above the conference line.",
            }
        },
        "journal": {
            "decision": "major_revision",
            "confidence": "medium",
            "rationale": "A journal version would need expansion.",
        },
    }

    assert agent._recommendations_allow_auto_accept(agent._normalize_review(review)) is True


def test_three_revisions_are_followed_by_a_final_review_in_the_canonical_directory(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "reviewer_role": "math",
            "acceptance_venue_type": "both",
            "paper_rel_dir": "writing/paper_journal",
            "target_self_review_score": 7,
            "max_rounds": 3,
            "review_after_final_revision": True,
            "enable_scientific_repair": False,
        },
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "final-review-demo")
    paper_dir = project.root / "writing" / "paper_journal"
    paper_dir.mkdir(parents=True)
    (paper_dir / "main.tex").write_text(
        "\\title{Demo}\n\\begin{document}\nDemo.\n\\end{document}\n",
        encoding="utf-8",
    )
    agent = RevisionAgent(DummyLLM(), project, cfg)
    reviews = []
    for score in (5, 6, 6.5, 7):
        review = base_review()
        review["scores"] = {key: score for key in review["scores"]}
        review["required_changes"] = []
        review["change_requests"] = []
        review["recommendations"] = {
            "conference": {
                "seven_point": {
                    "decision": "weak_accept",
                    "confidence": "medium",
                    "rationale": "Conference threshold met.",
                }
            },
            "journal": {
                "decision": "minor_revision",
                "confidence": "medium",
                "rationale": "Minor revision threshold met.",
            },
        }
        reviews.append(review)

    monkeypatch.setattr(agent, "_get_review", lambda _paper_dir: reviews.pop(0))
    monkeypatch.setattr(agent, "_compile_paper", lambda _paper_dir: None)

    result = agent.run()

    assert result["accepted"] is True
    assert result["rounds"] == 4
    assert result["revision_rounds_completed"] == 3
    assert result["quality_gate"]["passed"] is True
    assert project.read_json("writing/revisions/quality_gate.json")["passed"] is True
    assert project.read_json("writing/revisions/round_4/quality_gate.json")["passed"] is True
    assert project.read_json("writing/revisions/history.json")["history"][-1]["evaluation_only"] is True
    assert (paper_dir / "main.tex").is_file()
    assert not (project.root / "writing" / "paper" / "main.tex").exists()


def test_failed_quality_gate_stops_after_three_default_revisions(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {"enable_scientific_repair": False},
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "failed-gate-demo")
    paper_dir = project.root / "writing" / "paper"
    paper_dir.mkdir(parents=True)
    (paper_dir / "main.tex").write_text(
        "\\title{Demo}\n\\begin{document}\nDemo.\n\\end{document}\n",
        encoding="utf-8",
    )
    agent = RevisionAgent(DummyLLM(), project, cfg)
    reviews = []
    for _ in range(4):
        review = base_review()
        review["required_changes"] = []
        review["change_requests"] = []
        review["recommendations"] = {
            "conference": {
                "seven_point": {
                    "decision": "weak_accept",
                    "confidence": "medium",
                    "rationale": "Conference threshold met.",
                }
            },
            "journal": {
                "decision": "major_revision",
                "confidence": "medium",
                "rationale": "Journal threshold not met.",
            },
        }
        reviews.append(review)

    monkeypatch.setattr(agent, "_get_review", lambda _paper_dir: reviews.pop(0))
    monkeypatch.setattr(agent, "_compile_paper", lambda _paper_dir: None)

    result = agent.run()

    assert result["accepted"] is False
    assert result["rounds"] == 4
    assert result["revision_rounds_completed"] == 3
    assert result["quality_gate"]["status"] == "revision_required"
    assert result["quality_gate"]["failed_checks"] == [
        "journal_decision_below_minor_revision"
    ]


def test_equal_score_checkpoint_prefers_passing_recommendation(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "revision": {
            "reviewer_role": "math",
            "acceptance_venue_type": "journal",
            "target_self_review_score": 7,
            "max_rounds": 1,
            "review_after_final_revision": True,
            "enable_scientific_repair": False,
        },
        "writing": {"chinese_translation": {"enabled": False}},
    }
    project = ProjectFS(str(tmp_path), "equal-score-demo")
    paper_dir = project.root / "writing" / "paper"
    paper_dir.mkdir(parents=True)
    (paper_dir / "main.tex").write_text(
        "\\title{Demo}\n\\begin{document}\nDemo.\n\\end{document}\n",
        encoding="utf-8",
    )
    agent = RevisionAgent(DummyLLM(), project, cfg)
    reviews = []
    for decision in ("major_revision", "minor_revision"):
        review = base_review()
        review["scores"] = {key: 7 for key in review["scores"]}
        review["required_changes"] = []
        review["change_requests"] = []
        review["recommendations"] = {
            "conference": {
                "seven_point": {
                    "decision": "weak_reject",
                    "confidence": "medium",
                    "rationale": "Conference view is unused.",
                }
            },
            "journal": {
                "decision": decision,
                "confidence": "medium",
                "rationale": "The journal recommendation changed.",
            },
        }
        reviews.append(review)

    monkeypatch.setattr(agent, "_get_review", lambda _paper_dir: reviews.pop(0))
    monkeypatch.setattr(agent, "_compile_paper", lambda _paper_dir: None)

    result = agent.run()

    assert result["accepted"] is True
    assert result["best_round"] == 2
    assert result["retained_score"] == 7
    assert result["retained_recommendations"]["journal"]["decision"] == "minor_revision"
    final_review = project.read_json("writing/revisions/final_self_review.json")
    assert final_review["review_metadata"]["best_round"] == 2


def test_llm_review_prompt_requests_all_recommendation_views(tmp_path, monkeypatch):
    agent, project = make_agent(tmp_path)
    paper_dir = project.writing_dir / "paper"
    paper_dir.mkdir(parents=True, exist_ok=True)
    (paper_dir / "main.tex").write_text(
        "\\title{Demo}\\n\\begin{document}\\n\\begin{theorem}A.\\end{theorem}\\n\\end{document}\\n",
        encoding="utf-8",
    )
    captured = {}
    response = base_review()
    response["recommendations"] = {
        "conference": {
            "seven_point": {
                "decision": "weak_accept",
                "confidence": "medium",
                "rationale": "Above the seven-point line.",
            },
        },
        "journal": {
            "decision": "minor_revision",
            "confidence": "medium",
            "rationale": "Only minor revision remains.",
        },
    }

    def fake_review_chat(prompt, system):
        captured["prompt"] = prompt
        captured["system"] = system
        return json.dumps(response)

    monkeypatch.setattr(agent, "_review_chat", fake_review_chat)
    review = agent._normalize_review(agent._get_llm_review(paper_dir))

    assert '"five_point"' not in captured["prompt"]
    assert "reject_and_resubmit" in captured["prompt"]
    assert review["recommendations"]["conference"]["seven_point"]["decision"] == "weak_accept"
    assert review["recommendations"]["journal"]["decision"] == "minor_revision"
