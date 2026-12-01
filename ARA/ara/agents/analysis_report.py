"""Experiment Analysis Report Agent.

This stage produces immutable, timestamped reports that explain the experiment
data in detail. It is separate from the writing stage: writing keeps one
human-in-the-loop scaffold, while analysis reports preserve immutable snapshots
after each experiment set.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.agents.reporting_support import NON_EVIDENCE_TASK_STATES, ReportingSupportAgent, is_experiment_evidence_path
from ara.reproduction.metrics import dataset_identity, metric_checks, verify_task_metrics
from ara.shared_fs import file_digest
from ara.tools.latex_compiler import LaTeXCompiler


SYSTEM_PROMPT = """\
You are a meticulous research analyst writing an internal experiment analysis report.
The report is not a submission paper. It should explain what was run, what data and
artifacts were produced, what the quantitative results mean, what failed, and what
follow-up experiments should happen next. Be concrete, conservative, and evidence-bound."""


ALLOWED_TABLE_FONT_SIZES = {"tiny", "scriptsize", "footnotesize", "small"}


REPORT_LATEX_TEMPLATE = r"""\documentclass[11pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[margin=1in]{geometry}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{array}
\usepackage{adjustbox}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{float}
\usepackage{longtable}
\usepackage{ragged2e}
\usepackage{tabularx}
\usepackage{enumitem}
\usepackage[strings]{underscore}
\usepackage{xurl}
\usepackage[hidelinks]{hyperref}

\setlength{\parskip}{0.65em}
\setlength{\parindent}{0pt}
\setlist{nosep,leftmargin=*}
\sloppy
\emergencystretch=2em
\newcolumntype{L}[1]{>{\RaggedRight\arraybackslash}p{#1}}

\title{%s}
\author{ARA Experiment Analysis Report}
\date{%s}

\begin{document}
\maketitle
\tableofcontents
\clearpage

%s

%s

\end{document}
"""


class AnalysisReportAgent(ReportingSupportAgent):
    """Generate immutable experiment analysis report snapshots."""

    name = "analysis_report"
    REQUIRED_REPORT_SECTIONS = (
        "Executive Summary",
        "Experiment Set Covered",
        "Data and Artifact Inventory",
        "Task-by-Task Results",
        "Quantitative Analysis",
        "Robustness, Failures, and Caveats",
        "Evidence Gaps and Follow-up Experiments",
    )
    SYSTEM_INSERTED_SECTIONS = (
        "Report Metadata",
        "Key Artifact Paths",
        "Artifact Figure Previews",
        "System-Generated Metric Tables",
        "Data Figures",
    )
    GENERATION_MECHANIC_PATTERNS = (
        r"\bprompt\b",
        r"\bprompt excerpt\b",
        r"\binput truncat",
        r"\bprovided excerpt\b",
        r"\bsupplied excerpt\b",
        r"\btext snippet\b",
        r"\btask-detail snippet\b",
        r"\btask digests?\b",
        r"\bstructured digest\b",
    )

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.latex = LaTeXCompiler(self.cfg)
        report_cfg = self.cfg.get("analysis_report", {})
        self.enabled = bool(report_cfg.get("enabled", True))
        self.output_dir_name = str(report_cfg.get("output_dir", "analysis_reports") or "analysis_reports")
        self.max_task_details_chars = int(report_cfg.get("max_task_details_chars", 12000))
        self.max_artifact_inventory_chars = int(report_cfg.get("max_artifact_inventory_chars", 6000))
        self.max_results_summary_chars = int(report_cfg.get("max_results_summary_chars", 8000))
        self.max_structured_digest_chars = int(report_cfg.get("max_structured_digest_chars", 30000))
        self.max_structured_task_digest_chars = int(report_cfg.get("max_structured_task_digest_chars", 8000))
        self.report_repair_attempts = int(report_cfg.get("repair_attempts", 1))
        self.min_report_figures = int(report_cfg.get("min_report_figures", 0))
        self.max_report_figures = int(report_cfg.get("max_report_figures", 4))
        table_font_size = str(report_cfg.get("table_font_size", "footnotesize") or "footnotesize").lstrip("\\")
        if table_font_size not in ALLOWED_TABLE_FONT_SIZES:
            self.logger.warning(
                "Unsupported analysis_report.table_font_size=%s; using footnotesize",
                table_font_size,
            )
            table_font_size = "footnotesize"
        self.table_font_command = "\\" + table_font_size
        self.reasoning_effort_override = report_cfg.get("reasoning_effort_override")
        self.timeout_schedule_override = report_cfg.get("timeout_schedule_override")

    def run(self, **kwargs: Any) -> dict[str, Any]:
        """Generate a new report directory without overwriting earlier reports."""
        self.logger.info("Starting analysis report agent")
        self.update_status("running", "start", "Analysis report agent started")

        if not self.enabled:
            result = {"status": "skipped", "reason": "analysis_report.enabled=false"}
            self.update_status("completed", "skipped", "Analysis report generation disabled", **result)
            return result

        report_dir = self._new_report_dir()
        rel_report_dir = report_dir.relative_to(self.project.root)

        try:
            self.update_status(
                "running",
                "collect_inputs",
                "Collecting experiment outputs and artifact inventory",
                report_dir=str(report_dir),
            )
            payload = self._collect_report_payload()
            report_figures = self._ensure_report_figures(payload, report_dir)
            self._validate_report_figures(report_figures)

            self.update_status("running", "generate_report", "Generating experiment analysis report LaTeX")
            report_latex = self._generate_report_latex(payload, report_dir, report_figures)
            tex_path = self.project.write_text(str(rel_report_dir / "analysis_report.tex"), report_latex)

            self.update_status("running", "compile_pdf", "Compiling experiment analysis report PDF")
            pdf_path = self._compile_report_pdf(tex_path, report_dir)

            metadata = self._build_report_metadata(
                payload,
                tex_path,
                report_dir,
                pdf_path=pdf_path,
                report_figures=report_figures,
            )
            metadata_path = self.project.write_json(str(rel_report_dir / "metadata.json"), metadata)
            self._update_report_index(metadata)

            result = {
                "status": "completed",
                "report_dir": str(report_dir),
                "report_path": str(pdf_path),
                "tex_path": str(tex_path),
                "pdf_path": str(pdf_path),
                "metadata_path": str(metadata_path),
                "artifact_count": len(payload["artifact_paths"]),
                "report_figure_count": len(report_figures),
            }
            self.update_status("completed", "complete", "Analysis report generated", **result)
            return result
        except Exception as exc:
            self.update_status("error", "failed", str(exc)[:500], error=str(exc)[:500])
            raise

    def _report_chat(self, prompt: str) -> str:
        return self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            reasoning_effort_override=self.reasoning_effort_override,
            timeout_schedule_override=self.timeout_schedule_override,
            sandbox_override="read-only",
        )

    def _new_report_dir(self) -> Path:
        root = self.project.root / self.output_dir_name
        root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        for attempt in range(20):
            suffix = uuid.uuid4().hex[:8]
            name = f"report_{stamp}_{suffix}" if attempt else f"report_{stamp}"
            candidate = root / name
            try:
                candidate.mkdir(parents=False, exist_ok=False)
                return candidate
            except FileExistsError:
                continue
        candidate = root / f"report_{stamp}_{uuid.uuid4().hex}"
        candidate.mkdir(parents=False, exist_ok=False)
        return candidate

    def _collect_report_payload(self) -> dict[str, Any]:
        proposal = self._read_project_text_if_exists("idea/proposal.md")
        task_plan = self._read_project_json_if_exists("exp/task_plan.json")
        results_summary = self._read_project_json_if_exists("exp/results_summary.json")
        execution_report = self._read_project_json_if_exists("exp/execution_report.json")
        verified_metrics = self._recompute_report_metrics(results_summary, task_plan)
        task_details = self._collect_task_details(
            max_tasks=None,
            max_results_chars=1800,
            max_stdout_chars=700,
            total_chars=self.max_task_details_chars,
        )
        artifact_paths = self._collect_report_artifacts()
        artifact_inventory = self._truncate_for_prompt(
            self._format_artifact_inventory(artifact_paths),
            self.max_artifact_inventory_chars,
        )
        structured_result_digest = self._format_structured_result_digest()
        return {
            "proposal": proposal,
            "task_plan": task_plan,
            "results_summary": results_summary,
            "execution_report": execution_report,
            "verified_metrics": verified_metrics,
            "task_details": task_details,
            "artifact_paths": artifact_paths,
            "artifact_inventory": artifact_inventory,
            "structured_result_digest": structured_result_digest,
        }

    def _recompute_report_metrics(self, summary: dict, plan: dict) -> list[dict[str, Any]]:
        planned = {task["id"]: task.get("metric_checks", []) for task in plan.get("tasks", []) if "id" in task}
        verified = []
        for task_id, results in summary.get("tasks", {}).items():
            if not re.fullmatch(r"[\w-][\w.-]{0,119}", task_id):
                raise ValueError(f"Invalid report task ID: {task_id!r}")
            receipt = self._read_project_json_if_exists(f"exp/.ara-cache/{task_id}.json")
            committed = receipt.get("verified_metrics", [])
            if not committed and not planned.get(task_id):
                continue
            if receipt.get("version") != 2 or receipt.get("returncode") != 0:
                raise ValueError(f"Missing committed metric evidence for {task_id}.")
            checks = metric_checks(planned.get(task_id) or committed)
            task_dir = self.project.exp_dir / task_id
            results_path = task_dir / "results.json"
            if results_path.is_symlink() or not results_path.is_file() or (
                file_digest(results_path) != receipt["artifacts"].get("results.json")
            ):
                raise ValueError(f"Committed experiment results changed for {task_id}.")
            split = receipt.get("dataset_split")
            if split is not None and dataset_identity(self.project.root, split) != split:
                raise ValueError(f"Committed dataset split changed for {task_id}.")
            recomputed = verify_task_metrics(
                task_dir, checks, results, project_root=self.project.root, split=split,
            )
            if recomputed != committed:
                raise ValueError(f"Committed metric evidence changed for {task_id}.")
            verified.extend({"task_id": task_id, **item} for item in recomputed)
        return verified

    def _collect_report_artifacts(self) -> list[Path]:
        """Collect data and figure artifacts relevant to an experiment report."""
        candidates: list[Path] = []
        seen: set[Path] = set()

        def add_candidate(path: Path, *, allowed_suffixes: set[str]) -> None:
            if not is_experiment_evidence_path(path, self.project.exp_dir, blocked):
                return
            if not path.is_file() or path.suffix.lower() not in allowed_suffixes:
                return
            try:
                resolved = path.resolve()
                size = path.stat().st_size
            except OSError:
                return
            if size == 0 or resolved in seen:
                return
            candidates.append(path)
            seen.add(resolved)

        structured_suffixes = {".json", ".jsonl", ".csv", ".tsv"}
        report_suffixes = {".png", ".jpg", ".jpeg", ".svg", ".pdf"}
        if not self.project.exp_dir.exists():
            return candidates
        blocked = self._non_evidence_task_dirs()

        priority_names = {
            "metrics_by_split.csv",
            "summary_by_model_and_split.csv",
            "calibration_summary.csv",
            "paired_reliability_deltas.csv",
            "threshold_stability_summary.csv",
            "calibrator_summary.csv",
            "final_model_split_summary.csv",
            "auroc_reliability_divergence_cases.csv",
            "calibration_delta_summary.csv",
            "rarecal_report_digest.json",
            "final_summary.json",
        }
        for path in sorted(self.project.exp_dir.rglob("*")):
            if path.name in priority_names:
                add_candidate(path, allowed_suffixes=structured_suffixes)

        for path in self._collect_experiment_artifacts():
            add_candidate(path, allowed_suffixes=structured_suffixes)

        for path in sorted(self.project.exp_dir.rglob("*")):
            add_candidate(path, allowed_suffixes=report_suffixes)
        return candidates[:120]

    def _ensure_report_figures(self, payload: dict[str, Any], report_dir: Path) -> list[Path]:
        """Generate standard data figures for the report body from structured artifacts."""
        figures_dir = report_dir / "figures"
        generated: list[Path] = []
        artifact_by_name = {
            path.name: path
            for path in payload.get("artifact_paths", [])
            if isinstance(path, Path)
        }
        regime_path = artifact_by_name.get("regime_summary.csv")
        boundary_path = artifact_by_name.get("boundary_count_summary.csv")

        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import pandas as pd
        except Exception as exc:
            self.logger.warning("Could not import plotting libraries for report figures: %s", exc)
            return generated

        figures_dir.mkdir(parents=True, exist_ok=True)

        if regime_path and regime_path.exists():
            try:
                regime = pd.read_csv(regime_path)
                needed = {"n", "true_risk", "wilson_violation_rate", "bootstrap_violation_rate"}
                if needed.issubset(regime.columns):
                    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=180, constrained_layout=True)
                    for true_risk, group in regime.groupby("true_risk"):
                        group = group.sort_values("n")
                        alpha = 0.35 + min(float(true_risk), 0.2) * 2.5
                        ax.plot(group["n"], group["wilson_violation_rate"], marker="o", color="#1f77b4", alpha=alpha)
                        ax.plot(
                            group["n"],
                            group["bootstrap_violation_rate"],
                            marker="s",
                            linestyle="--",
                            color="#d62728",
                            alpha=alpha,
                        )
                    ax.axhline(0.05, color="#555555", linewidth=1, linestyle=":", label="nominal alpha=0.05")
                    ax.set_title("Empirical violation rate by accepted-set size")
                    ax.set_xlabel("accepted-set size n")
                    ax.set_ylabel("violation rate")
                    ax.set_ylim(-0.03, 1.03)
                    ax.grid(True, color="#e6e6e6")
                    ax.legend(frameon=False, loc="upper right")
                    out = figures_dir / "regime_violation_rates.png"
                    fig.savefig(out, bbox_inches="tight")
                    plt.close(fig)
                    generated.append(out)

                width_cols = {"n", "wilson_mean_excess_width", "bootstrap_mean_excess_width"}
                if width_cols.issubset(regime.columns):
                    summary = regime.groupby("n", as_index=False).agg(
                        wilson_width=("wilson_mean_excess_width", "mean"),
                        bootstrap_width=("bootstrap_mean_excess_width", "mean"),
                    )
                    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=180, constrained_layout=True)
                    bar_width = 1.6
                    ax.bar(
                        summary["n"] - bar_width / 2,
                        summary["wilson_width"],
                        width=bar_width,
                        color="#1f77b4",
                        label="Wilson",
                    )
                    ax.bar(
                        summary["n"] + bar_width / 2,
                        summary["bootstrap_width"],
                        width=bar_width,
                        color="#d62728",
                        label="Bootstrap",
                    )
                    ax.set_title("Mean excess width over true risk")
                    ax.set_xlabel("accepted-set size n")
                    ax.set_ylabel("upper bound minus true risk")
                    ax.grid(True, axis="y", color="#e6e6e6")
                    ax.legend(frameon=False)
                    out = figures_dir / "regime_excess_widths.png"
                    fig.savefig(out, bbox_inches="tight")
                    plt.close(fig)
                    generated.append(out)
            except Exception as exc:
                self.logger.warning("Could not generate regime report figures: %s", exc)

        if boundary_path and boundary_path.exists():
            try:
                boundary = pd.read_csv(boundary_path)
                needed = {"n", "true_risk", "error_count", "wilson_violation_rate", "bootstrap_violation_rate"}
                if needed.issubset(boundary.columns):
                    zero = boundary[boundary["error_count"] == 0].copy()
                    if not zero.empty:
                        zero["regime"] = zero["n"].astype(str) + "/" + zero["true_risk"].astype(str)
                        zero = zero.sort_values(["n", "true_risk"])
                        fig, ax = plt.subplots(figsize=(8.4, 4.4), dpi=180, constrained_layout=True)
                        x = list(range(len(zero)))
                        ax.plot(x, zero["wilson_violation_rate"], marker="o", color="#1f77b4", label="Wilson")
                        ax.plot(x, zero["bootstrap_violation_rate"], marker="s", color="#d62728", label="Bootstrap")
                        ax.set_title("Zero-error boundary violation rates")
                        ax.set_xlabel("regime n / true risk")
                        ax.set_ylabel("violation rate")
                        ax.set_ylim(-0.03, 1.03)
                        ax.set_xticks(x)
                        ax.set_xticklabels(zero["regime"], rotation=45, ha="right", fontsize=8)
                        ax.grid(True, color="#e6e6e6")
                        ax.legend(frameon=False)
                        out = figures_dir / "zero_error_boundary_violations.png"
                        fig.savefig(out, bbox_inches="tight")
                        plt.close(fig)
                        generated.append(out)
            except Exception as exc:
                self.logger.warning("Could not generate boundary report figures: %s", exc)

        generated.extend(
            self._generate_tabular_diagnostic_figures(
                artifact_by_name,
                figures_dir,
                plt=plt,
                pd=pd,
                limit=max(0, self.max_report_figures - len(generated)),
            )
        )

        generated.extend(
            self._copy_existing_report_figures(
                payload,
                figures_dir,
                limit=max(0, self.max_report_figures - len(generated)),
                existing=generated,
            )
        )
        return generated[: self.max_report_figures]

    def _generate_tabular_diagnostic_figures(
        self,
        artifact_by_name: dict[str, Path],
        figures_dir: Path,
        *,
        plt: Any,
        pd: Any,
        limit: int,
    ) -> list[Path]:
        """Create richer report-native figures from structured CSV tables."""
        if limit <= 0:
            return []

        generated: list[Path] = []

        def remaining() -> int:
            return max(0, limit - len(generated))

        def add(path: Path | None) -> None:
            if path and path.exists() and path.stat().st_size > 0 and remaining() > 0:
                generated.append(path)

        final_summary = artifact_by_name.get("final_model_split_summary.csv")
        if final_summary and final_summary.exists() and remaining() > 0:
            try:
                summary = pd.read_csv(final_summary)
                add(self._plot_model_split_tradeoff(summary, figures_dir, plt))
                if remaining() > 0:
                    add(self._plot_model_split_fdp_heatmap(summary, figures_dir, plt, pd))
            except Exception as exc:
                self.logger.warning("Could not generate final-summary report figures: %s", exc)

        divergence = artifact_by_name.get("auroc_reliability_divergence_cases.csv")
        if divergence and divergence.exists() and remaining() > 0:
            try:
                cases = pd.read_csv(divergence)
                add(self._plot_divergence_gap_distribution(cases, figures_dir, plt, pd))
            except Exception as exc:
                self.logger.warning("Could not generate divergence report figure: %s", exc)

        paired = artifact_by_name.get("paired_reliability_deltas.csv")
        if paired and paired.exists() and remaining() > 0:
            try:
                deltas = pd.read_csv(paired)
                add(self._plot_calibration_delta_distribution(deltas, figures_dir, plt, pd))
            except Exception as exc:
                self.logger.warning("Could not generate calibration delta report figure: %s", exc)

        return generated

    def _plot_model_split_tradeoff(self, df: Any, figures_dir: Path, plt: Any) -> Path | None:
        needed = {"model", "eval_split", "auroc_mean", "fdp_alert_1pct_mean"}
        if not needed.issubset(df.columns):
            return None
        plot_df = df.dropna(subset=["model", "auroc_mean", "fdp_alert_1pct_mean"]).copy()
        if plot_df.empty:
            return None

        fig, ax = plt.subplots(figsize=(7.8, 4.8), dpi=180, constrained_layout=True)
        palette = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#8c564b", "#17becf"]
        for idx, (model, group) in enumerate(plot_df.groupby("model")):
            ax.scatter(
                group["auroc_mean"],
                group["fdp_alert_1pct_mean"],
                s=68,
                alpha=0.82,
                color=palette[idx % len(palette)],
                edgecolor="white",
                linewidth=0.5,
                label=str(model),
            )
        ax.set_title("Mean AUROC versus realized FDP by model and split")
        ax.set_xlabel("mean AUROC")
        ax.set_ylabel("mean FDP at 1% alert budget")
        ax.set_xlim(max(0.0, float(plot_df["auroc_mean"].min()) - 0.04), 1.01)
        ax.set_ylim(max(0.0, float(plot_df["fdp_alert_1pct_mean"].min()) - 0.04), 1.01)
        ax.grid(True, color="#e6e6e6")
        ax.legend(frameon=False, fontsize=8, loc="lower left")
        out = figures_dir / "model_split_auroc_fdp_tradeoff.png"
        fig.savefig(out, bbox_inches="tight")
        plt.close(fig)
        return out

    def _plot_model_split_fdp_heatmap(self, df: Any, figures_dir: Path, plt: Any, pd: Any) -> Path | None:
        needed = {"model", "eval_split", "fdp_alert_1pct_mean"}
        if not needed.issubset(df.columns):
            return None
        plot_df = df.dropna(subset=["model", "eval_split", "fdp_alert_1pct_mean"]).copy()
        if plot_df.empty:
            return None
        plot_df["split_label"] = plot_df["eval_split"].map(self._short_split_label)
        heat = plot_df.pivot_table(
            index="model",
            columns="split_label",
            values="fdp_alert_1pct_mean",
            aggfunc="mean",
        )
        if heat.empty:
            return None
        preferred = ["test", "none", "mean_drift", "cov_rotate", "unseen_comp", "weight_shift"]
        cols = [col for col in preferred if col in heat.columns] + [col for col in heat.columns if col not in preferred]
        heat = heat.loc[sorted(heat.index), cols]

        fig_width = max(7.2, 0.82 * len(heat.columns) + 2.6)
        fig_height = max(3.8, 0.48 * len(heat.index) + 2.4)
        fig, ax = plt.subplots(figsize=(fig_width, fig_height), dpi=180, constrained_layout=True)
        im = ax.imshow(heat.values, cmap="YlOrRd", vmin=0.0, vmax=1.0, aspect="auto")
        ax.set_title("Mean realized FDP at 1% alert budget")
        ax.set_xticks(range(len(heat.columns)))
        ax.set_xticklabels(heat.columns, rotation=35, ha="right")
        ax.set_yticks(range(len(heat.index)))
        ax.set_yticklabels(heat.index)
        for row_idx, row in enumerate(heat.index):
            for col_idx, col in enumerate(heat.columns):
                value = heat.loc[row, col]
                if pd.isna(value):
                    continue
                ax.text(
                    col_idx,
                    row_idx,
                    f"{float(value):.2f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if float(value) > 0.55 else "black",
                )
        cbar = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
        cbar.set_label("mean FDP")
        out = figures_dir / "model_split_fdp_heatmap.png"
        fig.savefig(out, bbox_inches="tight")
        plt.close(fig)
        return out

    def _plot_divergence_gap_distribution(self, df: Any, figures_dir: Path, plt: Any, pd: Any) -> Path | None:
        needed = {"eval_split", "fdp_gap_alert_1pct"}
        if not needed.issubset(df.columns):
            return None
        plot_df = df.dropna(subset=["eval_split", "fdp_gap_alert_1pct"]).copy()
        if plot_df.empty:
            return None
        plot_df["split_label"] = plot_df["eval_split"].map(self._short_split_label)

        fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.2), dpi=180, constrained_layout=True)
        axes[0].hist(plot_df["fdp_gap_alert_1pct"], bins=min(14, max(5, len(plot_df) // 8)), color="#1f77b4", alpha=0.82)
        axes[0].axvline(0.10, color="#555555", linestyle=":", linewidth=1.2, label="gap threshold")
        axes[0].set_title("FDP gap distribution")
        axes[0].set_xlabel("FDP gap at 1% alert budget")
        axes[0].set_ylabel("case count")
        axes[0].grid(True, axis="y", color="#e6e6e6")
        axes[0].legend(frameon=False, fontsize=8)

        counts = plot_df["split_label"].value_counts().sort_values(ascending=False)
        axes[1].bar(range(len(counts)), counts.values, color="#d62728", alpha=0.82)
        axes[1].set_title("Divergence cases by split")
        axes[1].set_ylabel("case count")
        axes[1].set_xticks(range(len(counts)))
        axes[1].set_xticklabels(counts.index, rotation=35, ha="right")
        axes[1].grid(True, axis="y", color="#e6e6e6")

        out = figures_dir / "divergence_gap_distribution.png"
        fig.savefig(out, bbox_inches="tight")
        plt.close(fig)
        return out

    def _plot_calibration_delta_distribution(self, df: Any, figures_dir: Path, plt: Any, pd: Any) -> Path | None:
        needed = {"method", "split", "threshold_policy", "delta_fdp_vs_identity"}
        if not needed.issubset(df.columns):
            return None
        plot_df = df.copy()
        plot_df = plot_df[
            (plot_df["method"].astype(str) != "identity")
            & (plot_df["threshold_policy"].astype(str) == "alert_budget_1pct")
        ].copy()
        plot_df["delta_fdp_vs_identity"] = pd.to_numeric(plot_df["delta_fdp_vs_identity"], errors="coerce")
        plot_df = plot_df.dropna(subset=["split", "delta_fdp_vs_identity"])
        if plot_df.empty:
            return None
        plot_df["split_label"] = plot_df["split"].map(self._short_split_label)
        preferred = ["test", "none", "mean_drift", "cov_rotate", "unseen_comp", "weight_shift"]
        labels = [label for label in preferred if label in set(plot_df["split_label"])]
        labels.extend(sorted(label for label in set(plot_df["split_label"]) if label not in labels))
        pairs = [
            (label, plot_df.loc[plot_df["split_label"] == label, "delta_fdp_vs_identity"].to_numpy())
            for label in labels
        ]
        pairs = [(label, values) for label, values in pairs if len(values)]
        labels = [label for label, _values in pairs]
        data = [values for _label, values in pairs]
        if not data:
            return None

        fig, ax = plt.subplots(figsize=(8.8, 4.6), dpi=180, constrained_layout=True)
        bp = ax.boxplot(data, tick_labels=labels, patch_artist=True, showmeans=True, widths=0.58)
        for patch in bp["boxes"]:
            patch.set_facecolor("#9ecae1")
            patch.set_edgecolor("#1f77b4")
        for median in bp["medians"]:
            median.set_color("#d62728")
            median.set_linewidth(1.4)
        ax.axhline(0.0, color="#555555", linestyle=":", linewidth=1.2)
        ax.set_title("Distribution of calibration delta versus identity")
        ax.set_ylabel("Delta FDP at 1% alert budget")
        ax.set_xticklabels(labels, rotation=35, ha="right")
        ax.grid(True, axis="y", color="#e6e6e6")
        out = figures_dir / "calibration_delta_fdp_distribution.png"
        fig.savefig(out, bbox_inches="tight")
        plt.close(fig)
        return out

    @staticmethod
    def _short_split_label(value: Any) -> str:
        text = str(value)
        text = text.replace("shifted_test__", "")
        text = text.replace("shifted_test", "")
        text = text.strip("_") or "test"
        replacements = {
            "cov_inflate_rotate": "cov_rotate",
            "unseen_component": "unseen_comp",
            "id_test": "test",
        }
        return replacements.get(text, text)

    def _copy_existing_report_figures(
        self,
        payload: dict[str, Any],
        figures_dir: Path,
        *,
        limit: int,
        existing: list[Path],
    ) -> list[Path]:
        """Copy existing experiment figures into the report directory for stable LaTeX inclusion."""
        if limit <= 0:
            return []

        supported_suffixes = {".png", ".jpg", ".jpeg", ".pdf"}
        copied: list[Path] = []
        seen_sources: set[Path] = set()
        try:
            seen_sources.update(path.resolve() for path in existing if isinstance(path, Path))
        except OSError:
            pass

        candidates: list[Path] = []
        for path in payload.get("artifact_paths", []):
            if not isinstance(path, Path) or path.suffix.lower() not in supported_suffixes:
                continue
            try:
                resolved = path.resolve()
                if resolved in seen_sources or not path.exists() or path.stat().st_size == 0:
                    continue
            except OSError:
                continue
            candidates.append(path)
            seen_sources.add(resolved)

        def score(path: Path) -> tuple[int, int, str]:
            try:
                rel = path.relative_to(self.project.root).as_posix()
            except ValueError:
                rel = path.as_posix()
            lowered = rel.lower()
            if "/artifacts/figures/" in lowered:
                group = 0
            elif "/figures/" in lowered:
                group = 1
            else:
                group = 2
            task_match = re.search(r"exp/task_(\d+)", lowered)
            task_order = -int(task_match.group(1)) if task_match else 0
            return (group, task_order, rel)

        for source in sorted(candidates, key=score):
            if len(copied) >= limit:
                break
            dest = self._unique_report_figure_path(source, figures_dir)
            try:
                shutil.copy2(source, dest)
            except OSError as exc:
                self.logger.warning("Could not copy report figure %s: %s", source, exc)
                continue
            copied.append(dest)

        return copied

    @staticmethod
    def _unique_report_figure_path(source: Path, figures_dir: Path) -> Path:
        candidate = figures_dir / source.name
        if not candidate.exists():
            return candidate
        for idx in range(2, 100):
            candidate = figures_dir / f"{source.stem}_{idx}{source.suffix}"
            if not candidate.exists():
                return candidate
        return figures_dir / f"{source.stem}_{uuid.uuid4().hex[:8]}{source.suffix}"

    def _generate_report_latex(
        self,
        payload: dict[str, Any],
        report_dir: Path,
        report_figures: list[Path],
    ) -> str:
        prompt = f"""Write the BODY ONLY of a detailed experiment analysis report in LaTeX.

{self.stage_skill_context()}

REPORT FORMAT REQUIREMENTS:
- Output LaTeX body content only. Do not include \\documentclass, preamble, \\begin{{document}}, \\end{{document}}, \\maketitle, or Markdown fences.
- Do not write a Report Metadata section and do not write an appendix; the system inserts those with fixed safe layout.
- Use these top-level sections exactly:
  - \\section{{Executive Summary}}
  - \\section{{Experiment Set Covered}}
  - \\section{{Data and Artifact Inventory}}
  - \\section{{Task-by-Task Results}}
  - \\section{{Quantitative Analysis}}
  - \\section{{Robustness, Failures, and Caveats}}
  - \\section{{Evidence Gaps and Follow-up Experiments}}
- This is an internal technical report, not a submission paper. Do not write a paper abstract, introduction, related work, or conclusion.
- Use LaTeX tables where they clarify task status, metrics, artifact files, or failure modes.
- Keep every table within the text block: use p{{...}} columns, tabularx, longtable, or short numeric tables; never use a bare ll table for long text.
- Be explicit about missing data, failed tasks, schema limitations, and unsupported claims.
- Do not invent numeric results. Only use numbers present in the inputs.
- Describe metrics as independently recomputed only when they appear in VERIFIED METRICS.
- Treat STRUCTURED RESULT DIGEST as the preferred source for task-level numeric metrics. Do not describe fields as unavailable merely because TASK DETAILS snippets are truncated.
- Never mention prompts, prompt excerpts, text snippets, or input truncation in the report. The report should discuss experiment artifacts and data limitations, not generation mechanics.
- Mention artifact paths exactly as provided when making claims.
- Escape LaTeX special characters in plain text, especially %, #, &, and paths with underscores.
- Wrap paths and code-like identifiers in \\texttt{{\\detokenize{{...}}}}.
- Use ASCII LaTeX commands instead of Unicode math symbols; write \\(n \\in \\{{8,12,20,30\\}}\\), not Unicode set notation.

PROJECT PROPOSAL:
{self._truncate_for_prompt(payload["proposal"], 5000) or "(missing)"}

TASK PLAN JSON:
{self._truncate_for_prompt(json.dumps(payload["task_plan"], ensure_ascii=False, indent=2), 12000)}

RESULTS SUMMARY JSON:
{self._truncate_for_prompt(json.dumps(payload["results_summary"], ensure_ascii=False, indent=2), self.max_results_summary_chars)}

VERIFIED METRICS:
{self._truncate_for_prompt(json.dumps(payload.get("verified_metrics", []), ensure_ascii=False), 5000)}

EXECUTION REPORT JSON:
{self._truncate_for_prompt(json.dumps(payload["execution_report"], ensure_ascii=False, indent=2), 5000)}

STRUCTURED RESULT DIGEST:
{payload["structured_result_digest"] or "(missing)"}

TASK DETAILS:
{payload["task_details"]}

ARTIFACT INVENTORY:
{payload["artifact_inventory"] or "(no structured artifacts found)"}

Output only the LaTeX body."""
        raw_body = self._report_chat(prompt).strip()
        body = ""
        issues: list[str] = []
        attempts = max(1, self.report_repair_attempts + 1)
        for attempt in range(attempts):
            body = self._prepare_report_body(raw_body)
            report_body = self._insert_report_system_sections(body, payload, report_figures, report_dir)
            issues = self._validate_report_body(report_body, payload, report_figures)
            if not issues:
                body = report_body
                break
            if attempt == attempts - 1:
                raise RuntimeError("Experiment analysis report validation failed: " + "; ".join(issues[:8]))
            self.logger.warning("Analysis report validation failed on attempt %d: %s", attempt + 1, issues)
            raw_body = self._repair_report_body(body, issues, payload)

        metadata_section = self._format_metadata_section(payload)
        artifact_appendix = self._format_artifact_appendix(payload["artifact_paths"])
        title = self._report_title(payload)
        generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        return REPORT_LATEX_TEMPLATE % (
            self._sanitize_plain_latex_text(title),
            self._sanitize_plain_latex_text(generated_at),
            metadata_section + "\n\n" + body,
            artifact_appendix,
        )

    def _prepare_report_body(self, raw_body: str) -> str:
        body = self._strip_latex_document_wrapper(raw_body)
        body = self._latex_normalize_unicode(self._clean_latex(body))
        body = self._normalize_path_macros(body)
        body = self._relativize_project_paths(body)
        body = self._protect_moving_argument_paths(body)
        body = self._remove_system_owned_sections(body)
        return self._fit_tabular_tables(body)

    def _repair_report_body(self, body: str, issues: list[str], payload: dict[str, Any]) -> str:
        prompt = f"""Repair this LaTeX experiment analysis report body.

VALIDATION ISSUES TO FIX:
{json.dumps(issues, ensure_ascii=False, indent=2)}

REQUIRED TOP-LEVEL SECTIONS:
{json.dumps(list(self.REQUIRED_REPORT_SECTIONS), ensure_ascii=False, indent=2)}

STRUCTURED RESULT DIGEST:
{payload["structured_result_digest"] or "(missing)"}

EXECUTION REPORT JSON:
{self._truncate_for_prompt(json.dumps(payload["execution_report"], ensure_ascii=False, indent=2), 5000)}

CURRENT REPORT BODY:
{body[:24000]}

REPAIR RULES:
- Output LaTeX body content only.
- Preserve correct numeric claims and artifact paths.
- Ensure every completed task is mentioned explicitly by task id.
- Do not write Report Metadata, Data Figures, System-Generated Metric Tables, or appendix sections; the system inserts those.
- Remove all discussion of prompts, excerpts, snippets, structured digests, and input truncation.
- Keep tables within the text block using p{{...}}, tabularx, longtable, or short numeric tables.
"""
        repaired = self._report_chat(prompt).strip()
        return repaired or body

    def _validate_report_body(
        self,
        body: str,
        payload: dict[str, Any],
        report_figures: list[Path],
    ) -> list[str]:
        issues: list[str] = []

        if "\\documentclass" in body or "\\begin{document}" in body or "\\end{document}" in body:
            issues.append("Report body must not include document wrapper commands")
        if "```" in body:
            issues.append("Report body must not include Markdown code fences")

        for section in self.REQUIRED_REPORT_SECTIONS:
            if f"\\section{{{section}}}" not in body:
                issues.append(f"Missing required section: {section}")

        for section in self.SYSTEM_INSERTED_SECTIONS:
            if section in {"System-Generated Metric Tables", "Data Figures"}:
                continue
            if f"\\section{{{section}}}" in body:
                issues.append(f"Report body includes system-owned section: {section}")

        for pattern in self.GENERATION_MECHANIC_PATTERNS:
            if re.search(pattern, body, flags=re.IGNORECASE):
                issues.append(f"Report body mentions generation mechanics matching pattern: {pattern}")

        forbidden_sections = ("Abstract", "Introduction", "Related Work", "Conclusion")
        for section in forbidden_sections:
            if f"\\section{{{section}}}" in body:
                issues.append(f"Report body includes paper-style section: {section}")

        for task_id in self._expected_report_task_ids(payload):
            if not self._body_mentions_identifier(body, task_id):
                issues.append(f"Completed task is not discussed in report body: {task_id}")

        for idx, figure in enumerate(report_figures[: self.max_report_figures], start=1):
            label = f"fig:analysis-report-{idx}"
            if label not in body:
                issues.append(f"Generated report figure is not inserted in body: {figure.name}")

        return issues

    def _validate_report_figures(self, report_figures: list[Path]) -> None:
        if len(report_figures) < self.min_report_figures:
            raise RuntimeError(
                f"Experiment analysis report requires at least {self.min_report_figures} figures; "
                f"generated {len(report_figures)}"
            )
        missing = []
        for figure_path in report_figures:
            try:
                if not figure_path.exists() or figure_path.stat().st_size == 0:
                    missing.append(str(figure_path))
            except OSError:
                missing.append(str(figure_path))
        if missing:
            raise RuntimeError("Generated report figures are missing or empty: " + ", ".join(missing))

    def _expected_report_task_ids(self, payload: dict[str, Any]) -> list[str]:
        task_ids: set[str] = set()
        execution = payload.get("execution_report") if isinstance(payload.get("execution_report"), dict) else {}
        for key in ("completed_tasks", "failed_tasks"):
            values = execution.get(key)
            if isinstance(values, list):
                task_ids.update(str(value) for value in values if value)

        task_plan = payload.get("task_plan") if isinstance(payload.get("task_plan"), dict) else {}
        for task in task_plan.get("tasks", []) or []:
            if isinstance(task, dict) and task.get("id"):
                task_ids.add(str(task["id"]))

        for task_dir in self._prioritized_experiment_task_dirs():
            if (task_dir / "results.json").exists() or (task_dir / "status.json").exists():
                task_ids.add(task_dir.name)
        return sorted(task_ids)

    @staticmethod
    def _body_mentions_identifier(body: str, identifier: str) -> bool:
        variants = {
            identifier,
            identifier.replace("_", r"\_"),
            rf"\detokenize{{{identifier}}}",
        }
        return any(variant in body for variant in variants)

    def _compile_report_pdf(self, tex_path: Path, report_dir: Path) -> Path:
        if not self.latex.is_available():
            raise RuntimeError("LaTeX is not installed; cannot produce the required experiment report PDF")
        pdf_path = self.latex.compile(str(tex_path), output_dir=str(report_dir))
        if not pdf_path:
            raise RuntimeError("Experiment analysis report PDF compilation failed")
        return Path(pdf_path)

    def _report_title(self, payload: dict[str, Any]) -> str:
        task_plan = payload.get("task_plan")
        if isinstance(task_plan, dict):
            title = str(task_plan.get("project_title") or "").strip()
            if title:
                return f"Experiment Analysis Report: {title}"
        return f"Experiment Analysis Report: {self.project.root.name}"

    @staticmethod
    def _strip_latex_document_wrapper(text: str) -> str:
        if "\\begin{document}" in text:
            text = text.split("\\begin{document}", 1)[1]
        if "\\end{document}" in text:
            text = text.split("\\end{document}", 1)[0]
        lines = []
        skip_prefixes = (
            "\\documentclass",
            "\\usepackage",
            "\\title",
            "\\author",
            "\\date",
            "\\maketitle",
            "\\tableofcontents",
        )
        for line in text.splitlines():
            if line.strip().startswith(skip_prefixes):
                continue
            lines.append(line)
        return "\n".join(lines).strip()

    @staticmethod
    def _latex_normalize_unicode(text: str) -> str:
        replacements = {
            "≤": r"$\leq$",
            "≥": r"$\geq$",
            "≠": r"$\neq$",
            "±": r"$\pm$",
            "×": r"$\times$",
            "∈": r"$\in$",
            "∉": r"$\notin$",
            "→": r"$\to$",
            "←": r"$\leftarrow$",
            "−": "-",
            "–": "--",
            "—": "---",
            "“": "``",
            "”": "''",
            "‘": "`",
            "’": "'",
            "…": r"\ldots{}",
            "α": r"$\alpha$",
            "β": r"$\beta$",
            "γ": r"$\gamma$",
            "δ": r"$\delta$",
            "μ": r"$\mu$",
            "σ": r"$\sigma$",
        }
        for raw, replacement in replacements.items():
            text = text.replace(raw, replacement)
        return text.replace("∅", r"$\emptyset$")

    def _format_metadata_section(self, payload: dict[str, Any]) -> str:
        task_plan = payload.get("task_plan") if isinstance(payload.get("task_plan"), dict) else {}
        execution = payload.get("execution_report") if isinstance(payload.get("execution_report"), dict) else {}
        results = payload.get("results_summary") if isinstance(payload.get("results_summary"), dict) else {}
        task_payloads = results.get("tasks", {}) if isinstance(results.get("tasks"), dict) else {}
        first_task = next((value for value in task_payloads.values() if isinstance(value, dict)), {})
        config = first_task.get("config", {}) if isinstance(first_task, dict) else {}

        rows = [
            ("Project title", str(task_plan.get("project_title") or self.project.root.name)),
            ("Execution project name", self.project.root.name),
            ("Research question", str(task_plan.get("research_question") or "")),
            ("Tasks planned", str(len(task_plan.get("tasks", []) or []))),
            ("Tasks completed", str(execution.get("completed_task_count", len(execution.get("completed_tasks", []) or [])))),
            ("Tasks failed", str(execution.get("failed_task_count", len(execution.get("failed_tasks", []) or [])))),
            ("Run start", str(execution.get("started_at") or "")),
            ("Run end", str(execution.get("completed_at") or "")),
            ("Confidence level", str(config.get("confidence_level") or "")),
            ("Alpha", str(config.get("alpha") or "")),
            ("Trials per regime", str(config.get("trials_per_regime") or "")),
            ("Bootstrap reps", str(config.get("bootstrap_reps") or "")),
            ("Master seed", str(config.get("master_seed") or "")),
            ("Results summary", "exp/results_summary.json"),
            ("Execution report", "exp/execution_report.json"),
        ]
        body = []
        for key, value in rows:
            if not value:
                continue
            rendered = self._latex_path(value) if self._looks_like_path(value) else self._escape_latex_text(value)
            body.append(f"{self._escape_latex_text(key)} & {rendered} \\\\")
        return "\n".join(
            [
                "\\section{Report Metadata}",
                "\\begingroup",
                self.table_font_command,
                "\\setlength{\\tabcolsep}{2pt}",
                "\\begin{longtable}{@{}L{0.26\\linewidth}L{0.68\\linewidth}@{}}",
                "\\toprule",
                "Field & Value \\\\",
                "\\midrule",
                *body,
                "\\bottomrule",
                "\\end{longtable}",
                "\\endgroup",
            ]
        )

    def _format_artifact_appendix(self, artifact_paths: list[Path]) -> str:
        rows = []
        for path in artifact_paths:
            if not isinstance(path, Path):
                continue
            rel = path.relative_to(self.project.root).as_posix()
            rows.append(f"{self._escape_latex_text(path.name)} & {self._latex_path(rel)} \\\\")
        return "\n".join(
            [
                "\\appendix",
                "\\section{Key Artifact Paths}",
                "\\begingroup",
                self.table_font_command,
                "\\setlength{\\tabcolsep}{2pt}",
                "\\begin{longtable}{@{}L{0.22\\linewidth}L{0.70\\linewidth}@{}}",
                "\\toprule",
                "Artifact & Project-relative path \\\\",
                "\\midrule",
                *rows,
                "\\bottomrule",
                "\\end{longtable}",
                "\\endgroup",
            ]
        )

    def _insert_report_system_sections(
        self,
        body: str,
        payload: dict[str, Any],
        report_figures: list[Path],
        report_dir: Path,
    ) -> str:
        sections = []
        metric_section = self._format_system_metric_section(payload)
        if metric_section:
            sections.append(metric_section)
        if report_figures:
            sections.append(self._format_body_figure_section(report_figures, report_dir))
        if not sections:
            return body

        inserted = "\n\n".join(sections)
        pattern = r"(\\section\{Quantitative Analysis\})"
        if re.search(pattern, body):
            return re.sub(
                pattern,
                lambda match: match.group(1) + "\n\n" + inserted,
                body,
                count=1,
            )
        return body + "\n\n\\section{Quantitative Analysis}\n\n" + inserted

    def _format_system_metric_section(self, payload: dict[str, Any]) -> str:
        parts: list[str] = [
            "\\subsection*{System-Generated Metric Tables}",
            "\\addcontentsline{toc}{subsection}{System-Generated Metric Tables}",
            (
                "The following tables are generated deterministically from task "
                "result files before the analyst narrative is assembled."
            ),
        ]

        task_status_table = self._format_task_status_table(payload)
        if task_status_table:
            parts.append(task_status_table)

        verified_metrics = payload.get("verified_metrics", [])
        if verified_metrics:
            parts.append(self._format_rows_table(
                "Independently Recomputed Metrics",
                ["Task / Metric", "Reported", "Recomputed", "Rows"],
                [
                    [
                        self._escape_latex_text(f"{item['task_id']} / {item['result_key']}"),
                        self._format_latex_metric_value(item["reported"]),
                        self._format_latex_metric_value(item["computed"]),
                        str(item["rows"]),
                    ]
                    for item in verified_metrics
                ],
                [0.43, 0.16, 0.16, 0.12],
            ))

        for task_dir in sorted(self._prioritized_experiment_task_dirs(), key=lambda path: path.name):
            if self._read_experiment_task_status(task_dir) in NON_EVIDENCE_TASK_STATES:
                continue
            results_path = task_dir / "results.json"
            if not results_path.exists():
                continue
            try:
                result = json.loads(results_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            task_tables = self._format_task_metric_tables(task_dir.name, result)
            if task_tables:
                parts.extend(task_tables)

        return "\n\n".join(parts) if len(parts) > 3 else ""

    def _format_task_status_table(self, payload: dict[str, Any]) -> str:
        task_plan = payload.get("task_plan") if isinstance(payload.get("task_plan"), dict) else {}
        execution = payload.get("execution_report") if isinstance(payload.get("execution_report"), dict) else {}
        completed = {str(item) for item in execution.get("completed_tasks", []) or []}
        failed = {str(item) for item in execution.get("failed_tasks", []) or []}
        reused = {str(item) for item in execution.get("reused_tasks", []) or []}
        executed = {str(item) for item in execution.get("executed_tasks", []) or []}

        rows = []
        for task in task_plan.get("tasks", []) or []:
            if not isinstance(task, dict):
                continue
            task_id = str(task.get("id") or "").strip()
            if not task_id:
                continue
            if task_id in failed:
                status = "failed"
            elif task_id in completed:
                status = "completed"
            else:
                status = "planned"
            source = "reused" if task_id in reused else ("executed" if task_id in executed else "")
            rows.append(
                (
                    task_id,
                    str(task.get("name") or task.get("title") or ""),
                    status,
                    source,
                )
            )

        if not rows:
            return ""
        body = [
            "\\subsubsection*{Task Execution Status}",
            "\\begingroup",
            self.table_font_command,
            "\\setlength{\\tabcolsep}{2pt}",
            "\\begin{longtable}{@{}L{0.14\\linewidth}L{0.48\\linewidth}L{0.16\\linewidth}L{0.14\\linewidth}@{}}",
            "\\toprule",
            "Task & Name & Status & Source \\\\",
            "\\midrule",
        ]
        for task_id, name, status, source in rows:
            body.append(
                f"{self._escape_latex_text(task_id)} & "
                f"{self._escape_latex_text(name)} & "
                f"{self._escape_latex_text(status)} & "
                f"{self._escape_latex_text(source)} \\\\"
            )
        body.extend(["\\bottomrule", "\\end{longtable}", "\\endgroup"])
        return "\n".join(body)

    def _format_task_metric_tables(self, task_id: str, result: Any) -> list[str]:
        if not isinstance(result, dict):
            return []

        tables: list[str] = []
        if isinstance(result.get("method_overview"), dict):
            tables.append(
                self._format_metric_mapping_table(
                    f"{task_id} Method Overview",
                    result["method_overview"],
                    [
                        "mean_upper_bound_across_regimes",
                        "mean_violation_rate_across_regimes",
                        "mean_zero_upper_rate_across_regimes",
                    ],
                    key_header="Method",
                )
            )

        if isinstance(result.get("overall_by_variant"), dict):
            tables.append(
                self._format_metric_mapping_table(
                    f"{task_id} Bootstrap Variant Overview",
                    result["overall_by_variant"],
                    [
                        "coverage_rate",
                        "violation_rate",
                        "upper_violation_rate",
                        "lower_violation_rate",
                        "zero_collapse_rate",
                        "mean_ci_width",
                    ],
                    key_header="Variant",
                )
            )

        if isinstance(result.get("global_summary"), dict):
            tables.append(
                self._format_key_value_metric_table(
                    f"{task_id} Global Summary",
                    result["global_summary"],
                    max_rows=12,
                )
            )

        if isinstance(result.get("summary"), dict):
            tables.append(
                self._format_key_value_metric_table(
                    f"{task_id} Summary",
                    result["summary"],
                    max_rows=10,
                )
            )

        if isinstance(result.get("headline"), dict):
            tables.append(
                self._format_key_value_metric_table(
                    f"{task_id} Headline Metrics",
                    result["headline"],
                    max_rows=12,
                )
            )

        if isinstance(result.get("hypothesis_checks"), dict):
            tables.append(
                self._format_key_value_metric_table(
                    f"{task_id} Hypothesis Checks",
                    result["hypothesis_checks"],
                    max_rows=12,
                )
            )

        transition = result.get("bootstrap_transition_summary")
        if isinstance(transition, list) and transition:
            rows = []
            for item in transition[:12]:
                if isinstance(item, dict):
                    rows.append(
                        [
                            self._format_latex_metric_value(item.get("true_risk")),
                            self._format_latex_metric_value(item.get("min_n_reaching_nominal_bootstrap_coverage")),
                        ]
                    )
            if rows:
                tables.append(
                    self._format_rows_table(
                        f"{task_id} Bootstrap Coverage Transition",
                        ["True risk", "Minimum n reaching nominal bootstrap coverage"],
                        rows,
                        [0.22, 0.66],
                    )
                )

        zero_error = result.get("zero_error_summary")
        if isinstance(zero_error, dict):
            rows = []
            for variant, by_reps in zero_error.items():
                if not isinstance(by_reps, dict):
                    continue
                for reps, metrics in by_reps.items():
                    if not isinstance(metrics, dict):
                        continue
                    rows.append(
                        [
                            self._escape_latex_text(str(variant)),
                            self._escape_latex_text(str(reps)),
                            self._format_latex_metric_value(metrics.get("coverage_rate")),
                            self._format_latex_metric_value(metrics.get("violation_rate")),
                            self._format_latex_metric_value(metrics.get("zero_collapse_rate")),
                            self._format_latex_metric_value(metrics.get("mean_ci_width")),
                        ]
                    )
            if rows:
                tables.append(
                    self._format_rows_table(
                        f"{task_id} Zero-Error Variant Summary",
                        ["Variant", "Reps", "Coverage", "Violation", "Zero collapse", "Mean width"],
                        rows[:18],
                        [0.18, 0.10, 0.14, 0.14, 0.16, 0.16],
                    )
                )

        return [table for table in tables if table]

    def _format_metric_mapping_table(
        self,
        title: str,
        mapping: dict[str, Any],
        metric_keys: list[str],
        *,
        key_header: str,
    ) -> str:
        rows = []
        for name, metrics in mapping.items():
            if not isinstance(metrics, dict):
                continue
            rows.append(
                [self._escape_latex_text(str(name))]
                + [self._format_latex_metric_value(metrics.get(key)) for key in metric_keys]
            )
        if not rows:
            return ""
        headers = [key_header] + [self._metric_label(key) for key in metric_keys]
        widths = [0.20] + [0.70 / len(metric_keys)] * len(metric_keys)
        return self._format_rows_table(title, headers, rows, widths)

    def _format_key_value_metric_table(self, title: str, mapping: dict[str, Any], *, max_rows: int) -> str:
        rows = []
        for key, value in mapping.items():
            if isinstance(value, (dict, list)):
                continue
            rows.append([self._metric_label(str(key)), self._format_latex_metric_value(value)])
            if len(rows) >= max_rows:
                break
        if not rows:
            return ""
        return self._format_rows_table(title, ["Metric", "Value"], rows, [0.48, 0.42])

    def _format_rows_table(
        self,
        title: str,
        headers: list[str],
        rows: list[list[str]],
        widths: list[float],
    ) -> str:
        width_spec = "".join(f"L{{{width:.2f}\\linewidth}}" for width in widths)
        header_row = " & ".join(self._escape_latex_text(header) for header in headers) + r" \\"
        body = [
            f"\\subsubsection*{{{self._escape_latex_text(title)}}}",
            "\\begingroup",
            self.table_font_command,
            "\\setlength{\\tabcolsep}{2pt}",
            f"\\begin{{longtable}}{{@{{}}{width_spec}@{{}}}}",
            "\\toprule",
            header_row,
            "\\midrule",
        ]
        for row in rows:
            body.append(" & ".join(row) + r" \\")
        body.extend(["\\bottomrule", "\\end{longtable}", "\\endgroup"])
        return "\n".join(body)

    def _format_latex_metric_value(self, value: Any) -> str:
        if value is None:
            return "--"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, int):
            return str(value)
        if isinstance(value, float):
            return f"{value:.6g}"
        return self._escape_latex_text(str(value))

    def _metric_label(self, key: str) -> str:
        labels = {
            "mean_upper_bound_across_regimes": "Mean upper",
            "mean_violation_rate_across_regimes": "Mean viol.",
            "mean_zero_upper_rate_across_regimes": "Mean zero upper",
            "coverage_rate": "Coverage",
            "violation_rate": "Violation",
            "upper_violation_rate": "Upper viol.",
            "lower_violation_rate": "Lower viol.",
            "zero_collapse_rate": "Zero collapse",
            "mean_ci_width": "Mean width",
            "bootstrap_zero_error_collapse_detected": "Bootstrap zero-error collapse",
            "exact_and_bayesian_positive_at_zero_error": "Exact/Bayesian positive at zero error",
        }
        return self._escape_latex_text(labels.get(key, key.replace("_", " ")))

    def _insert_body_figures(self, body: str, report_figures: list[Path], report_dir: Path) -> str:
        if not report_figures:
            return body
        figure_section = self._format_body_figure_section(report_figures, report_dir)
        pattern = r"(\\section\{Quantitative Analysis\})"
        if re.search(pattern, body):
            return re.sub(
                pattern,
                lambda match: match.group(1) + "\n\n" + figure_section,
                body,
                count=1,
            )
        return body + "\n\n" + figure_section

    def _format_body_figure_section(self, report_figures: list[Path], report_dir: Path) -> str:
        parts = [
            "\\subsection*{Data Figures}",
            "\\addcontentsline{toc}{subsection}{Data Figures}",
        ]
        for idx, path in enumerate(report_figures[: self.max_report_figures], start=1):
            rel = Path(os.path.relpath(path, report_dir)).as_posix()
            caption = self._escape_latex_text(path.stem.replace("_", " ").title())
            parts.extend(
                [
                    "\\begin{figure}[H]",
                    "\\centering",
                    rf"\includegraphics[width=0.88\linewidth]{{\detokenize{{{rel}}}}}",
                    rf"\caption{{{caption}}}",
                    rf"\label{{fig:analysis-report-{idx}}}",
                    "\\end{figure}",
                ]
            )
        return "\n\n".join(parts)

    def _remove_system_owned_sections(self, body: str) -> str:
        body = body.split("\\appendix", 1)[0]
        for section in ("Report Metadata", "Key Artifact Paths", "Artifact Figure Previews"):
            body = re.sub(
                rf"\\section\{{{re.escape(section)}\}}.*?(?=\\section\{{|\\appendix|\\Z)",
                "",
                body,
                flags=re.DOTALL,
            )
        for section in ("System-Generated Metric Tables", "Data Figures"):
            body = re.sub(
                rf"\\subsection\*?\{{{re.escape(section)}\}}.*?(?=\\section\{{|\\subsection\*?\{{|\\appendix|\\Z)",
                "",
                body,
                flags=re.DOTALL,
            )
        return body.strip()

    def _fit_tabular_tables(self, body: str) -> str:
        def shorten_numbers(block: str) -> str:
            return re.sub(
                r"(?<![\w.])(-?\d+\.\d{7,})(?![\w.])",
                lambda match: f"{float(match.group(1)):.6g}",
                block,
            )

        def normalize_table_font(block: str) -> str:
            return re.sub(
                r"\n\s*\\(?:tiny|scriptsize|footnotesize|small)\b",
                "",
                block,
            )

        def ensure_table_font(block: str) -> str:
            if self.table_font_command in block:
                return block
            spacing = ""
            if "\\setlength{\\tabcolsep}" not in block:
                spacing = "\n\\setlength{\\tabcolsep}{2pt}"
            font_block = f"{self.table_font_command}{spacing}"
            if "\\centering" in block:
                return block.replace("\\centering", f"\\centering\n{font_block}", 1)
            return re.sub(
                r"(\\begin\{table\}(?:\[[^\]]+\])?)",
                lambda match: match.group(1) + "\n" + font_block,
                block,
                count=1,
            )

        def wrap(match: re.Match[str]) -> str:
            block = normalize_table_font(shorten_numbers(match.group(0)))
            if ("\\begin{tabular}" not in block and "\\begin{tabularx}" not in block) or "\\begin{adjustbox}" in block:
                return ensure_table_font(block)
            block = ensure_table_font(block)
            if "\\begin{tabularx}" in block:
                block = block.replace("\\begin{tabularx}", "\\begin{adjustbox}{max width=\\linewidth}\n\\begin{tabularx}", 1)
                block = block.replace("\\end{tabularx}", "\\end{tabularx}\n\\end{adjustbox}", 1)
            else:
                block = block.replace("\\begin{tabular}", "\\begin{adjustbox}{max width=\\linewidth}\n\\begin{tabular}", 1)
                block = block.replace("\\end{tabular}", "\\end{tabular}\n\\end{adjustbox}", 1)
            return block

        body = re.sub(r"\\begin\{table\}.*?\\end\{table\}", wrap, body, flags=re.DOTALL)
        return re.sub(r"\\begin\{longtable\}.*?\\end\{longtable\}", lambda match: shorten_numbers(match.group(0)), body, flags=re.DOTALL)

    def _normalize_path_macros(self, body: str) -> str:
        def replace(match: re.Match[str]) -> str:
            value = match.group(1)
            if "/" in value or "." in value:
                return self._latex_path(value)
            return match.group(0)

        return re.sub(r"\\texttt\{\\detokenize\{([^{}]+)\}\}", replace, body)

    def _relativize_project_paths(self, body: str) -> str:
        root = self.project.root.resolve().as_posix()
        body = body.replace(root + "/", "")
        return body.replace(str(self.project.root) + "/", "")

    @staticmethod
    def _protect_moving_argument_paths(body: str) -> str:
        def protect(match: re.Match[str]) -> str:
            block = match.group(0)
            return re.sub(r"(?<!\\protect)\\path\{", r"\\protect\\path{", block)

        moving_commands = ("caption", "section", "subsection", "subsubsection", "paragraph")
        pattern = r"\\(?:" + "|".join(moving_commands) + r")\*?\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}"
        return re.sub(pattern, protect, body)

    def _format_structured_result_digest(self) -> str:
        """Build a compact per-task metric digest without starving later tasks."""
        parts: list[str] = []
        for task_dir in sorted(self._prioritized_experiment_task_dirs(), key=lambda path: path.name):
            if self._read_experiment_task_status(task_dir) in NON_EVIDENCE_TASK_STATES:
                continue
            results_path = task_dir / "results.json"
            if not results_path.exists():
                continue
            try:
                payload = json.loads(results_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            digest = self._compact_result_payload(payload)
            text = json.dumps(digest, ensure_ascii=False, indent=2)
            text = self._truncate_for_prompt(text, self.max_structured_task_digest_chars)
            parts.append(f"### {task_dir.name}\n```json\n{text}\n```")
        return self._truncate_for_prompt("\n\n".join(parts), self.max_structured_digest_chars)

    def _compact_result_payload(self, payload: Any) -> Any:
        if not isinstance(payload, dict):
            return self._compact_result_value(payload)

        preferred_keys = (
            "summary",
            "method_overview",
            "overall_by_variant",
            "global_summary",
            "headline",
            "hypothesis_checks",
            "interpretation",
            "regime_summary",
            "bootstrap_transition_summary",
            "zero_error_summary",
            "one_error_summary",
            "boundary_regime_worst_cases",
            "zero_error_behavior",
            "research_seed",
            "config",
            "experiment",
            "artifacts",
            "methods",
            "selection",
        )
        digest: dict[str, Any] = {}
        for key in preferred_keys:
            if key in payload:
                digest[key] = self._compact_result_value(payload[key])

        for key, value in payload.items():
            if key in digest or key in {"project_root"}:
                continue
            if self._is_prompt_scalar(value) or (
                isinstance(value, list) and all(self._is_prompt_scalar(item) for item in value)
            ):
                digest[key] = self._compact_result_value(value)
        return digest

    @classmethod
    def _compact_result_value(cls, value: Any, *, depth: int = 0) -> Any:
        if cls._is_prompt_scalar(value):
            return value

        if isinstance(value, dict):
            if depth >= 4:
                return {"__type__": "object", "keys": list(value.keys())[:30], "__key_count__": len(value)}
            compact: dict[str, Any] = {}
            items = list(value.items())
            for key, item in items[:50]:
                compact[str(key)] = cls._compact_result_value(item, depth=depth + 1)
            if len(items) > 50:
                compact["__omitted_key_count__"] = len(items) - 50
            return compact

        if isinstance(value, list):
            if all(cls._is_prompt_scalar(item) for item in value):
                if len(value) <= 40:
                    return value
                return {"__count__": len(value), "first_items": value[:30], "last_items": value[-5:]}
            if len(value) <= 8:
                return [cls._compact_result_value(item, depth=depth + 1) for item in value]
            return {
                "__count__": len(value),
                "first_items": [cls._compact_result_value(item, depth=depth + 1) for item in value[:5]],
                "last_items": [cls._compact_result_value(item, depth=depth + 1) for item in value[-2:]],
            }

        return str(value)

    @staticmethod
    def _is_prompt_scalar(value: Any) -> bool:
        return value is None or isinstance(value, (str, int, float, bool))

    @staticmethod
    def _latex_path(path: str) -> str:
        normalized = str(path).replace("\\", "/")
        return rf"\path{{{normalized}}}"

    @staticmethod
    def _looks_like_path(value: str) -> bool:
        stripped = str(value).strip()
        if not stripped or "\n" in stripped:
            return False
        if stripped.startswith(("/", "./", "../", "~")):
            return True
        if re.match(r"^[A-Za-z]:[\\/]", stripped):
            return True
        if stripped.startswith(("exp/", "data/", "configs/", "reports/", "analysis_reports/")):
            return True
        if "/" in stripped and re.search(r"\.[A-Za-z0-9]{1,8}($|[?#])", stripped):
            return True
        return False

    def _build_report_metadata(
        self,
        payload: dict[str, Any],
        tex_path: Path,
        report_dir: Path,
        *,
        pdf_path: Path,
        report_figures: list[Path] | None = None,
    ) -> dict[str, Any]:
        artifact_paths = [
            str(path.relative_to(self.project.root))
            for path in payload["artifact_paths"]
            if isinstance(path, Path)
        ]
        report_figure_paths = [
            str(path.relative_to(report_dir))
            for path in (report_figures or [])
            if isinstance(path, Path)
        ]
        return {
            "schema": "ara.analysis_report.v1",
            "format": "latex_pdf",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project_name": self.project.root.name,
            "report_dir": str(report_dir.relative_to(self.project.root)),
            "report_path": str(pdf_path.relative_to(self.project.root)),
            "tex_path": str(tex_path.relative_to(self.project.root)),
            "pdf_path": str(pdf_path.relative_to(self.project.root)),
            "source_results_summary": "exp/results_summary.json" if self.project.exists("exp/results_summary.json") else None,
            "source_execution_report": "exp/execution_report.json" if self.project.exists("exp/execution_report.json") else None,
            "verified_metrics": payload.get("verified_metrics", []),
            "artifact_count": len(artifact_paths),
            "artifact_paths": artifact_paths,
            "report_figure_count": len(report_figure_paths),
            "report_figure_paths": report_figure_paths,
        }

    def _update_report_index(self, metadata: dict[str, Any]) -> None:
        index_rel = f"{self.output_dir_name}/index.json"
        if self.project.exists(index_rel):
            try:
                index = self.project.read_json(index_rel)
                if not isinstance(index, list):
                    index = []
            except Exception:
                index = []
        else:
            index = []
        index.append(metadata)
        self.project.write_json(index_rel, index)

    def _read_project_text_if_exists(self, rel_path: str) -> str:
        if not self.project.exists(rel_path):
            return ""
        try:
            return self.project.read_text(rel_path)
        except Exception:
            return ""

    def _read_project_json_if_exists(self, rel_path: str) -> Any:
        if not self.project.exists(rel_path):
            return {}
        try:
            return self.project.read_json(rel_path)
        except Exception:
            return {}
