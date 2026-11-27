from pathlib import Path

from ara.agents.analysis_report import AnalysisReportAgent
from ara.shared_fs import ProjectFS


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "\n".join(
            [
                "\\section{Executive Summary}",
                "task_01 produced metric 0.42.",
                "\\section{Experiment Set Covered}",
                "The report covers task_01.",
                "\\section{Data and Artifact Inventory}",
                "The artifact path is \\path{exp/task_01/results.json}.",
                "\\section{Task-by-Task Results}",
                "task_01 completed successfully.",
                "\\section{Quantitative Analysis}",
                "The metric value is 0.42.",
                "\\section{Robustness, Failures, and Caveats}",
                "No failed task is recorded.",
                "\\section{Evidence Gaps and Follow-up Experiments}",
                "A follow-up should repeat task_01.",
            ]
        )


class RepairingLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, *args, **kwargs):
        self.calls += 1
        if self.calls == 1:
            return "\\section{Executive Summary}\nThis prompt excerpt says task_01 ran."
        return DummyLLM().chat(*args, **kwargs)


def test_analysis_report_agent_creates_immutable_report_snapshots(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
        "analysis_report": {"enabled": True, "output_dir": "analysis_reports"},
    }
    project = ProjectFS(str(tmp_path), "demo-report")
    project.write_text("idea/proposal.md", "# Proposal")
    project.write_json("exp/task_plan.json", {"tasks": [{"id": "task_01", "name": "Demo"}]})
    project.write_json("exp/results_summary.json", {"tasks": {"task_01": {"status": "success"}}})
    project.write_json("exp/execution_report.json", {"completed_tasks": ["task_01"], "failed_tasks": []})
    project.write_json("exp/task_01/results.json", {"success": True, "metric": 0.42})

    agent = AnalysisReportAgent(DummyLLM(), project, cfg)
    monkeypatch.setattr(agent, "_collect_task_details", lambda **kwargs: "task_01 produced metric=0.42")

    def fake_compile(tex_path, report_dir):
        pdf_path = report_dir / "analysis_report.pdf"
        pdf_path.write_bytes(b"%PDF-1.4\n")
        return pdf_path

    monkeypatch.setattr(agent, "_compile_report_pdf", fake_compile)

    first = agent.run()
    second = agent.run()

    assert first["status"] == "completed"
    assert second["status"] == "completed"
    assert first["report_dir"] != second["report_dir"]
    assert Path(first["report_path"]).exists()
    assert Path(second["report_path"]).exists()
    assert first["report_path"].endswith("analysis_report.pdf")
    assert Path(first["pdf_path"]).exists()
    assert Path(first["tex_path"]).exists()
    first_tex = Path(first["tex_path"]).read_text(encoding="utf-8")
    assert "\\section{Report Metadata}" in first_tex
    assert "\\footnotesize" in first_tex

    index = project.read_json("analysis_reports/index.json")
    assert len(index) == 2
    assert index[0]["report_path"] != index[1]["report_path"]
    assert index[0]["format"] == "latex_pdf"
    assert index[0]["pdf_path"].endswith("analysis_report.pdf")
    assert index[0]["tex_path"].endswith("analysis_report.tex")
    assert index[0]["artifact_count"] >= 1

    status = project.read_json("analysis_reports/status.json")
    assert status["state"] == "completed"
    assert status["step"] == "complete"


def test_analysis_report_agent_can_be_disabled(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
        "analysis_report": {"enabled": False},
    }
    project = ProjectFS(str(tmp_path), "demo-report-disabled")
    agent = AnalysisReportAgent(DummyLLM(), project, cfg)

    result = agent.run()

    assert result["status"] == "skipped"
    assert project.list_dir("analysis_reports") == ["status.json"]


def test_analysis_report_structured_digest_keeps_late_task_metrics(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
        "analysis_report": {
            "enabled": True,
            "max_structured_digest_chars": 9000,
            "max_structured_task_digest_chars": 1200,
        },
    }
    project = ProjectFS(str(tmp_path), "demo-report-digest")
    project.write_json(
        "exp/task_01/results.json",
        {"regime_summary": [{"n": idx, "metric": idx / 10} for idx in range(80)]},
    )
    project.write_json(
        "exp/task_02/results.json",
        {
            "overall_by_variant": {
                "percentile": {"coverage_rate": 0.62, "mean_ci_width": 0.18},
                "beta_posterior": {"coverage_rate": 0.94, "mean_ci_width": 0.29},
            },
            "boundary_regime_worst_cases": [
                {"variant": "percentile", "n": idx, "violation_rate": 0.8}
                for idx in range(40)
            ],
            "zero_error_summary": {
                "beta_posterior": {
                    "2000": {"violation_rate": 0.002, "zero_collapse_rate": 0.0}
                }
            },
        },
    )

    agent = AnalysisReportAgent(DummyLLM(), project, cfg)
    digest = agent._format_structured_result_digest()

    assert "task_02" in digest
    assert "beta_posterior" in digest
    assert "mean_ci_width" in digest
    assert "__count__" in digest


def test_analysis_report_repairs_invalid_body_and_inserts_metric_tables(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
        "analysis_report": {"enabled": True, "repair_attempts": 1},
    }
    project = ProjectFS(str(tmp_path), "demo-report-repair")
    project.write_text("idea/proposal.md", "# Proposal")
    project.write_json(
        "exp/task_plan.json",
        {"tasks": [{"id": "task_01", "name": "Demo metric task"}]},
    )
    project.write_json("exp/results_summary.json", {"tasks": {"task_01": {"status": "success"}}})
    project.write_json(
        "exp/execution_report.json",
        {"completed_tasks": ["task_01"], "failed_tasks": [], "executed_tasks": ["task_01"]},
    )
    project.write_json(
        "exp/task_01/results.json",
        {
            "overall_by_variant": {
                "percentile": {"coverage_rate": 0.62, "violation_rate": 0.38},
                "smoothed": {"coverage_rate": 0.94, "violation_rate": 0.06},
            }
        },
    )

    llm = RepairingLLM()
    agent = AnalysisReportAgent(llm, project, cfg)

    def fake_compile(tex_path, report_dir):
        pdf_path = report_dir / "analysis_report.pdf"
        pdf_path.write_bytes(b"%PDF-1.4\n")
        return pdf_path

    monkeypatch.setattr(agent, "_compile_report_pdf", fake_compile)

    result = agent.run()
    tex = Path(result["tex_path"]).read_text(encoding="utf-8")

    assert llm.calls == 2
    assert "System-Generated Metric Tables" in tex
    assert "task\\_01 Bootstrap Variant Overview" in tex
    assert "percentile" in tex
    assert "0.38" in tex
    assert "prompt excerpt" not in tex.lower()


def test_analysis_report_inserts_existing_experiment_figures(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
        "analysis_report": {"enabled": True, "max_report_figures": 2},
    }
    project = ProjectFS(str(tmp_path), "demo-report-figures")
    project.write_text("idea/proposal.md", "# Proposal")
    project.write_json(
        "exp/task_plan.json",
        {
            "research_question": "Does calibration/threshold reporting stay readable?",
            "tasks": [{"id": "task_01", "name": "Demo figure task"}],
        },
    )
    project.write_json("exp/results_summary.json", {"tasks": {"task_01": {"status": "success"}}})
    project.write_json("exp/execution_report.json", {"completed_tasks": ["task_01"], "failed_tasks": []})
    project.write_json(
        "exp/task_01/results.json",
        {
            "headline": {"divergence_cases": 3, "max_fdp_gap": 0.51},
            "status": "ok",
        },
    )
    figure_dir = project.root / "exp/task_01/artifacts/figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    (figure_dir / "diagnostic.png").write_bytes(b"not-a-real-png-but-nonempty")

    agent = AnalysisReportAgent(DummyLLM(), project, cfg)

    def fake_compile(tex_path, report_dir):
        pdf_path = report_dir / "analysis_report.pdf"
        pdf_path.write_bytes(b"%PDF-1.4\n")
        return pdf_path

    monkeypatch.setattr(agent, "_compile_report_pdf", fake_compile)

    result = agent.run()
    tex = Path(result["tex_path"]).read_text(encoding="utf-8")
    metadata = project.read_json(Path(result["metadata_path"]).relative_to(project.root).as_posix())

    assert "Data Figures" in tex
    assert "fig:analysis-report-1" in tex
    assert "includegraphics" in tex
    assert "task\\_01 Headline Metrics" in tex
    assert "0.51" in tex
    assert r"\path{Does calibration/threshold reporting stay readable?}" not in tex
    assert metadata["report_figure_count"] == 1
    assert (Path(result["report_dir"]) / "figures/diagnostic.png").exists()


def test_analysis_report_generates_tabular_diagnostic_figures(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
        "analysis_report": {"enabled": True, "max_report_figures": 4},
    }
    project = ProjectFS(str(tmp_path), "demo-report-tabular-figures")
    project.write_text(
        "exp/task_05/artifacts/tables/final_model_split_summary.csv",
        "\n".join(
            [
                "model,eval_split,auroc_mean,fdp_alert_1pct_mean,rows",
                "model_a,test,0.91,0.42,12",
                "model_a,shifted_test__mean_drift,0.88,0.62,12",
                "model_b,test,0.93,0.35,12",
                "model_b,shifted_test__mean_drift,0.89,0.71,12",
            ]
        ),
    )
    project.write_text(
        "exp/task_05/artifacts/tables/auroc_reliability_divergence_cases.csv",
        "\n".join(
            [
                "eval_split,fdp_gap_alert_1pct,auroc_gap",
                "shifted_test__mean_drift,0.22,0.01",
                "shifted_test__mean_drift,0.31,0.02",
                "shifted_test__unseen_component,0.44,0.01",
            ]
        ),
    )
    project.write_text(
        "exp/task_04/artifacts/tables/paired_reliability_deltas.csv",
        "\n".join(
            [
                "method,split,threshold_policy,delta_fdp_vs_identity",
                "temperature,test,alert_budget_1pct,-0.02",
                "temperature,test,alert_budget_1pct,0.01",
                "temperature,shifted_test__mean_drift,alert_budget_1pct,0.04",
                "identity,test,alert_budget_1pct,0.00",
            ]
        ),
    )

    agent = AnalysisReportAgent(DummyLLM(), project, cfg)
    report_dir = project.root / "analysis_reports/report_test"
    report_dir.mkdir(parents=True)
    payload = {
        "artifact_paths": [
            project.root / "exp/task_05/artifacts/tables/final_model_split_summary.csv",
            project.root / "exp/task_05/artifacts/tables/auroc_reliability_divergence_cases.csv",
            project.root / "exp/task_04/artifacts/tables/paired_reliability_deltas.csv",
        ]
    }

    figures = agent._ensure_report_figures(payload, report_dir)
    names = {path.name for path in figures}

    assert names == {
        "model_split_auroc_fdp_tradeoff.png",
        "model_split_fdp_heatmap.png",
        "divergence_gap_distribution.png",
        "calibration_delta_fdp_distribution.png",
    }
    assert all(path.exists() and path.stat().st_size > 0 for path in figures)


def test_analysis_report_prioritizes_late_summary_tables_for_figures(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
    }
    project = ProjectFS(str(tmp_path), "demo-report-priority-artifacts")
    for idx in range(70):
        project.write_json(
            f"exp/task_03/artifacts/metrics/seed42_metric_{idx:03d}.json",
            {"metric": idx},
        )
    project.write_text(
        "exp/task_05/artifacts/tables/final_model_split_summary.csv",
        "model,eval_split,auroc_mean,fdp_alert_1pct_mean,rows\nmodel_a,test,0.9,0.4,1\n",
    )

    agent = AnalysisReportAgent(DummyLLM(), project, cfg)
    artifacts = agent._collect_report_artifacts()
    rel_paths = {path.relative_to(project.root).as_posix() for path in artifacts}

    assert "exp/task_05/artifacts/tables/final_model_split_summary.csv" in rel_paths


def test_analysis_report_relativizes_project_paths(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
    }
    project = ProjectFS(str(tmp_path), "demo-report-relative-paths")
    agent = AnalysisReportAgent(DummyLLM(), project, cfg)
    absolute_path = project.root / "exp/task_01/results.json"

    prepared = agent._prepare_report_body(
        "\\section{Executive Summary}\n"
        f"The artifact is \\path{{{absolute_path.as_posix()}}}.\n"
        "\\section{Experiment Set Covered}\n"
        "task_01 ran."
    )

    assert absolute_path.as_posix() not in prepared
    assert r"\path{exp/task_01/results.json}" in prepared


def test_analysis_report_protects_paths_in_latex_moving_arguments(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
    }
    project = ProjectFS(str(tmp_path), "demo-report-moving-path")
    agent = AnalysisReportAgent(DummyLLM(), project, cfg)

    prepared = agent._prepare_report_body(
        "\\section{Data and Artifact Inventory}\n"
        "\\begin{table}[h]\n"
        "\\centering\n"
        "\\begin{tabular}{ll}\n"
        "A & B \\\\\n"
        "\\end{tabular}\n"
        "\\caption{Status from \\path{exp/execution_report.json}.}\n"
        "\\end{table}\n"
    )

    assert r"\caption{Status from \protect\path{exp/execution_report.json}.}" in prepared


def test_analysis_report_uses_readable_table_font_when_wrapping_tables(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
    }
    project = ProjectFS(str(tmp_path), "demo-report-table-font")
    agent = AnalysisReportAgent(DummyLLM(), project, cfg)

    prepared = agent._prepare_report_body(
        "\\section{Quantitative Analysis}\n"
        "\\begin{table}[h]\n"
        "\\centering\n"
        "\\tiny\n"
        "\\begin{tabular}{ll}\n"
        "Metric & Value \\\\\n"
        "A & 0.123456789 \\\\\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
    )

    assert "\\footnotesize" in prepared
    assert "\\tiny" not in prepared
    assert "\\begin{adjustbox}{max width=\\linewidth}" in prepared


def test_analysis_report_adds_readable_font_to_pre_wrapped_tables(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}},
    }
    project = ProjectFS(str(tmp_path), "demo-report-prewrapped-table-font")
    agent = AnalysisReportAgent(DummyLLM(), project, cfg)

    prepared = agent._prepare_report_body(
        "\\section{Quantitative Analysis}\n"
        "\\begin{table}[h]\n"
        "\\centering\n"
        "\\tiny\n"
        "\\setlength{\\tabcolsep}{2pt}\n"
        "\\begin{adjustbox}{max width=\\linewidth}\n"
        "\\begin{tabular}{ll}\n"
        "Metric & Value \\\\\n"
        "\\end{tabular}\n"
        "\\end{adjustbox}\n"
        "\\end{table}\n"
    )

    assert "\\footnotesize" in prepared
    assert "\\tiny" not in prepared
    assert prepared.count("\\setlength{\\tabcolsep}{2pt}") == 1
