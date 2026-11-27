import pytest

pytest.importorskip("fastapi")

from ara.shared_fs import ProjectFS
from frontend.api_server import _build_paper_tracking, _build_project_insights


def test_build_project_insights_collects_experiment_and_repair_timelines(tmp_path):
    project = ProjectFS(str(tmp_path), "demo-api-insights")

    project.write_json(
        "pipeline_status.json",
        {
            "state": "running",
            "current_stage": "experiment",
            "message": "Running experiments",
            "run_id": "run-123",
        },
    )
    project.write_json(
        "pipeline_results.json",
        {
            "experiment": {
                "status": "error",
                "execution_report_path": str(project.root / "exp" / "execution_report.json"),
                "task_events_path": str(project.root / "exp" / "task_events.jsonl"),
            }
        },
    )
    project.append_jsonl(
        "pipeline_events.jsonl",
        {"timestamp": "2026-04-21T10:00:00", "event": "stage_started", "stage": "experiment"},
    )

    project.write_json(
        "exp/status.json",
        {
            "state": "running",
            "step": "task_task_02",
            "message": "Processed task task_02",
            "execution_report_path": str(project.root / "exp" / "execution_report.json"),
            "task_events_path": str(project.root / "exp" / "task_events.jsonl"),
        },
    )
    project.write_json(
        "exp/execution_report.json",
        {
            "task_count": 2,
            "completed_task_count": 1,
            "failed_task_count": 1,
            "reused_task_count": 0,
            "tasks": [
                {"id": "task_01", "status": "success", "has_results_json": True, "has_stdout": True},
                {"id": "task_02", "status": "failed", "has_results_json": False, "has_stdout": False},
            ],
        },
    )
    project.append_jsonl(
        "exp/task_events.jsonl",
        {"timestamp": "2026-04-21T10:01:00", "event": "task_attempt_failed", "task_id": "task_02"},
    )

    repair_events_abs = project.root / "exp" / "demo_round_1_task_events.jsonl"
    repair_report_abs = project.root / "exp" / "demo_round_1_execution_report.json"
    project.write_json(
        "writing/revisions/round_1/repair_validation.json",
        {
            "usable_for_rewrite": False,
            "reason": "repair experiments completed zero tasks",
            "execution_report_path": str(repair_report_abs),
            "task_events_path": str(repair_events_abs),
            "warnings": ["task_events_missing"],
        },
    )
    project.write_json(
        "writing/revisions/round_1/budget_guardrail_run-123.json",
        {
            "allowed": False,
            "reasons": ["repair plan exceeds configured budget"],
        },
    )
    project.append_jsonl(
        "exp/demo_round_1_task_events.jsonl",
        {"timestamp": "2026-04-21T10:05:00", "event": "task_failed", "task_id": "demo_run_r01_task_01"},
    )

    insights = _build_project_insights(project.root)

    assert insights["pipeline_status"]["state"] == "running"
    assert insights["pipeline_events"][0]["event"] == "stage_started"

    experiment = insights["experiment"]
    assert experiment is not None
    assert experiment["summary"]["task_count"] == 2
    assert experiment["summary"]["completed_task_count"] == 1
    assert experiment["execution_report_path"] == "exp/execution_report.json"
    assert experiment["task_events_path"] == "exp/task_events.jsonl"
    assert experiment["recent_events"][0]["event"] == "task_attempt_failed"

    repair_rounds = insights["repair_rounds"]
    assert len(repair_rounds) == 1
    round_1 = repair_rounds[0]
    assert round_1["round"] == "round_1"
    assert round_1["validation"]["reason"] == "repair experiments completed zero tasks"
    assert round_1["budget"]["allowed"] is False
    assert round_1["task_events_path"] == "exp/demo_round_1_task_events.jsonl"
    assert round_1["recent_events"][0]["event"] == "task_failed"


def test_build_paper_tracking_marks_only_explicit_outcomes_as_terminal():
    abandoned = _build_paper_tracking(
        {
            "id": "paper-1",
            "title": "Example",
            "root_path": "projects/example",
            "llm_revision": {"status": "frozen", "score": 4},
            "submission_screening": {
                "disposition": "abandon",
                "reason_codes": ["negative_result"],
                "rationale": "The central experiment was negative.",
                "compute_class": "single_local_gpu",
                "open_data_basis": "Public benchmark",
                "next_evidence": "Archive only.",
                "reviewed_at": "2026-07-20T11:30:00+00:00",
            },
            "target_journal": {"name": "Example Journal"},
            "manuscript": {"version": {"label": "v4"}},
            "self_review": {"score": 7.5, "scale": 10},
            "support": {
                "score": 82,
                "publication": {
                    "mode": "github_zenodo",
                    "mode_label": "GitHub + Zenodo",
                    "status": "published",
                    "status_label": "Zenodo 已归档",
                    "requires_github": True,
                    "package_files": [],
                    "zenodo": {
                        "concept_doi": "10.5281/zenodo.100",
                        "version_doi": "10.5281/zenodo.101",
                        "version_doi_url": "https://doi.org/10.5281/zenodo.101",
                    },
                    "github": {"repository_url": "https://github.com/example/project"},
                },
            },
            "authors": {
                "names": ["Ada Lovelace", "Grace Hopper"],
                "people": [
                    {"name": "Ada Lovelace", "name_zh": "艾达"},
                    {"name": "Grace Hopper", "name_zh": "格蕾丝"},
                ],
                "affiliations": [{"id": "lab", "name": "Example Lab"}],
                "funding": [{"statement": "Supported by Example Fund."}],
                "source": "projects/example/writing/paper/main.tex",
                "status": "declared",
            },
            "submission": {
                "status": "abandoned",
                "rounds": [],
                "submitted_by": "格蕾丝",
                "submitted_by_source": "second_author",
            },
            "research_records": {
                "generation": {"count": 2, "files": []},
                "experiments": {"count": 4, "files": []},
                "internal_revisions": {"count": 3, "files": []},
            },
            "metadata": {
                "project_name": "example",
                "created_at": "2026-07-19",
                "domain": "ai",
                "subdomain": "llm",
                "title_history": [],
                "review_file": "paper_inventory/reviews/paper-1.md",
                "status_updated_at": "2026-07-19T00:00:00+00:00",
            },
        }
    )
    rejected = _build_paper_tracking(
        {
            "submission": {"status": "rejected", "rounds": []},
            "target_journal": {},
            "manuscript": {},
            "self_review": {},
            "support": {},
        }
    )
    pending_decision = _build_paper_tracking(
        {
            "submission": {"status": "pending_editor_decision", "rounds": []},
            "target_journal": {},
            "manuscript": {},
            "self_review": {},
            "support": {},
        }
    )

    assert abandoned["status_label"] == "放弃投稿"
    assert abandoned["progress"] == 100
    assert abandoned["terminal"] is True
    assert abandoned["terminal_outcome"] == "abandoned"
    assert abandoned["project_name"] == "example"
    assert abandoned["authors"] == ["Ada Lovelace", "Grace Hopper"]
    assert abandoned["author_people"][1]["name_zh"] == "格蕾丝"
    assert abandoned["author_affiliations"][0]["name"] == "Example Lab"
    assert abandoned["author_funding"][0]["statement"] == "Supported by Example Fund."
    assert abandoned["authors_status"] == "declared"
    assert abandoned["submitted_by"] == "格蕾丝"
    assert abandoned["submitted_by_source"] == "second_author"
    assert abandoned["support_publication"]["mode"] == "github_zenodo"
    assert abandoned["support_publication"]["zenodo"]["version_doi"] == "10.5281/zenodo.101"
    assert abandoned["research_records"]["experiments"]["count"] == 4
    assert abandoned["review_file"] == "paper_inventory/reviews/paper-1.md"
    assert abandoned["quality_gate_status"] == "frozen"
    assert abandoned["screening_disposition"] == "abandon"
    assert abandoned["screening_reason_codes"] == ["negative_result"]
    assert abandoned["screening_rationale"] == "The central experiment was negative."
    assert rejected["terminal"] is False
    assert rejected["progress"] < 100
    assert pending_decision["status_label"] == "等待编辑决定"
    assert pending_decision["progress"] == 50
    assert pending_decision["terminal"] is False


def test_build_paper_tracking_exposes_frozen_quality_gate():
    tracking = _build_paper_tracking(
        {
            "submission": {"status": "on_hold", "rounds": []},
            "llm_revision": {
                "status": "frozen",
                "score": 6,
                "decision": "major_revision",
                "revision_rounds_completed": 3,
                "max_revision_rounds": 3,
            },
            "target_journal": {},
            "manuscript": {},
            "self_review": {"score": 6, "scale": 10},
            "support": {},
        }
    )

    assert tracking["status"] == "on_hold"
    assert tracking["status_label"] == "冻结"
    assert tracking["quality_gate_status"] == "frozen"
    assert tracking["quality_gate_score"] == 6
    assert tracking["quality_gate_decision"] == "major_revision"
    assert tracking["quality_gate_revision_rounds"] == 3


def test_build_paper_tracking_prioritizes_retained_screening_over_frozen_label():
    tracking = _build_paper_tracking(
        {
            "submission": {"status": "on_hold", "rounds": []},
            "llm_revision": {"status": "frozen", "score": 5},
            "submission_screening": {
                "disposition": "retain_candidate",
                "reason_codes": ["promising_idea", "open_data_feasible"],
                "rationale": "The experiment is feasible on public data.",
                "compute_class": "single_local_gpu",
                "open_data_basis": "OpenML",
                "next_evidence": "Run repeated splits.",
                "reviewed_at": "2026-07-20T11:30:00+00:00",
            },
            "target_journal": {},
            "manuscript": {},
            "self_review": {"score": 5, "scale": 10},
            "support": {},
        }
    )

    assert tracking["status"] == "on_hold"
    assert tracking["status_label"] == "保留投稿机会"
    assert tracking["terminal"] is False
    assert tracking["screening_disposition"] == "retain_candidate"
    assert tracking["screening_compute_class"] == "single_local_gpu"
    assert tracking["screening_next_evidence"] == "Run repeated splits."


def test_build_paper_tracking_prioritizes_post_submission_status_over_screening_label():
    tracking = _build_paper_tracking(
        {
            "submission": {"status": "major_revision", "rounds": []},
            "submission_screening": {
                "disposition": "retain_candidate",
                "reason_codes": ["active_snapp_submission"],
                "rationale": "The journal portal requests a revision.",
            },
            "target_journal": {"name": "Machine Learning"},
            "manuscript": {},
            "self_review": {},
            "support": {},
        }
    )

    assert tracking["status"] == "major_revision"
    assert tracking["status_label"] == "大修"
    assert tracking["screening_disposition"] == "retain_candidate"
