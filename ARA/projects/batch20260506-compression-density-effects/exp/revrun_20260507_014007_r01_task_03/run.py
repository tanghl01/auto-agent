from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import ast
import json
import math
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


@dataclass
class ArtifactBundle:
    task_dir: Path
    exp_dir: Path
    project_root: Path
    audit_path: Path
    control_path: Path
    method_budget_summary_path: Path
    model_comparison_path: Path
    analysis_table_path: Path


def derive_paths() -> ArtifactBundle:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    project_root = exp_dir.parent
    return ArtifactBundle(
        task_dir=task_dir,
        exp_dir=exp_dir,
        project_root=project_root,
        audit_path=exp_dir / "revrun_20260507_014007_r01_task_01" / "audit_table.csv",
        control_path=exp_dir / "revrun_20260507_014007_r01_task_02" / "control_table.csv",
        method_budget_summary_path=exp_dir / "revrun_20260507_014007_r01_task_02" / "method_budget_summary.csv",
        model_comparison_path=exp_dir / "task_05" / "model_comparison.csv",
        analysis_table_path=exp_dir / "task_05" / "analysis_table.csv",
    )


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def inspect_and_load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact missing: {path}")
    df = pd.read_csv(path)
    safe_print(f"[load] {path.name}: {len(df)} rows, columns={list(df.columns)}")
    return df


def numeric_series(df: pd.DataFrame, candidates: list[str]) -> pd.Series | None:
    for column in candidates:
        if column in df.columns:
            return pd.to_numeric(df[column], errors="coerce")
    return None


def discover_metric_columns(df: pd.DataFrame, prefixes: list[str]) -> list[str]:
    matched = [c for c in df.columns if any(c.startswith(prefix) for prefix in prefixes)]
    return sorted(matched)


def bootstrap_mean_ci(values: pd.Series | np.ndarray, rng: np.random.Generator, n_boot: int = 2000) -> dict[str, float | int | None]:
    arr = np.asarray(pd.Series(values).dropna(), dtype=float)
    if arr.size == 0:
        return {"n": 0, "mean": None, "ci_low": None, "ci_high": None, "std": None}
    if arr.size == 1:
        value = float(arr[0])
        return {"n": 1, "mean": value, "ci_low": value, "ci_high": value, "std": 0.0}
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    means = arr[idx].mean(axis=1)
    return {
        "n": int(arr.size),
        "mean": float(arr.mean()),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
        "std": float(arr.std(ddof=1)),
    }


def format_ci(mean: float | None, low: float | None, high: float | None, digits: int = 3) -> str:
    if mean is None or low is None or high is None:
        return ""
    return f"{mean:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def parse_fold_summaries(value: Any) -> list[dict[str, Any]]:
    if pd.isna(value):
        return []
    if isinstance(value, list):
        return value
    try:
        parsed = ast.literal_eval(str(value))
    except (ValueError, SyntaxError):
        return []
    return parsed if isinstance(parsed, list) else []


def summarize_predictors(audit_df: pd.DataFrame, model_df: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, dict[str, Any]]:
    target = numeric_series(audit_df, ["qa_delta_f1", "qa_drop_f1"])
    regression = numeric_series(audit_df, ["regression_event"])
    predictor_specs = [
        ("nominal_ratio", "Nominal budget ratio"),
        ("realized_reader_visible_length_ratio", "Realized visible-length ratio"),
        ("native_saliency_score", "Native saliency score"),
        ("source_overlap_preservation", "Source-overlap preservation"),
    ]
    rows: list[dict[str, Any]] = []
    for column, label in predictor_specs:
        if column not in audit_df.columns:
            continue
        predictor = pd.to_numeric(audit_df[column], errors="coerce")
        row: dict[str, Any] = {
            "predictor_id": column,
            "predictor_label": label,
            "n_non_null": int(predictor.notna().sum()),
        }
        if target is not None:
            valid = predictor.notna() & target.notna()
            if int(valid.sum()) >= 3:
                row["corr_with_qa_delta_f1"] = float(predictor[valid].corr(target[valid]))
                row["abs_corr_with_qa_delta_f1"] = float(abs(row["corr_with_qa_delta_f1"]))
            else:
                row["corr_with_qa_delta_f1"] = None
                row["abs_corr_with_qa_delta_f1"] = None
        if regression is not None:
            valid = predictor.notna() & regression.notna()
            if int(valid.sum()) >= 3:
                row["corr_with_regression_event"] = float(predictor[valid].corr(regression[valid]))
                row["abs_corr_with_regression_event"] = float(abs(row["corr_with_regression_event"]))
            else:
                row["corr_with_regression_event"] = None
                row["abs_corr_with_regression_event"] = None
        rows.append(row)

    for _, model_row in model_df.iterrows():
        fold_rows = parse_fold_summaries(model_row.get("fold_summaries"))
        rmse_ci = bootstrap_mean_ci(np.array([x.get("rmse") for x in fold_rows], dtype=float), rng, n_boot=4000) if fold_rows else None
        auroc_ci = bootstrap_mean_ci(np.array([x.get("auroc") for x in fold_rows], dtype=float), rng, n_boot=4000) if fold_rows else None
        rows.append(
            {
                "predictor_id": str(model_row.get("model")),
                "predictor_label": str(model_row.get("predictors")),
                "n_non_null": int(model_row.get("n_rows")) if not pd.isna(model_row.get("n_rows")) else None,
                "adjusted_r_squared": model_row.get("adjusted_r_squared"),
                "heldout_rmse": model_row.get("heldout_rmse"),
                "heldout_rmse_ci": format_ci(rmse_ci["mean"], rmse_ci["ci_low"], rmse_ci["ci_high"]) if rmse_ci else "",
                "heldout_mae": model_row.get("heldout_mae"),
                "heldout_auroc": model_row.get("heldout_auroc"),
                "heldout_auroc_ci": format_ci(auroc_ci["mean"], auroc_ci["ci_low"], auroc_ci["ci_high"]) if auroc_ci else "",
                "classification_aic": model_row.get("classification_aic"),
                "regression_aic": model_row.get("regression_aic"),
                "fold_count": len(fold_rows),
            }
        )

    output = pd.DataFrame(rows)
    output = output.sort_values(
        by=["heldout_auroc", "adjusted_r_squared", "abs_corr_with_qa_delta_f1"],
        ascending=[False, False, False],
        na_position="last",
    )

    parsed_folds: dict[str, dict[str, dict[str, float]]] = {}
    for _, row in model_df.iterrows():
        model_name = str(row["model"])
        per_dataset: dict[str, dict[str, float]] = {}
        for fold in parse_fold_summaries(row.get("fold_summaries")):
            held_out_dataset = str(fold.get("held_out_dataset"))
            per_dataset[held_out_dataset] = {
                "rmse": float(fold["rmse"]),
                "mae": float(fold["mae"]),
                "auroc": float(fold["auroc"]),
            }
        parsed_folds[model_name] = per_dataset
    return output, parsed_folds


def summarize_uncertainty(audit_df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    group_cols = [c for c in ["dataset", "nominal_ratio"] if c in audit_df.columns]
    qa_metric_name = "qa_delta_f1" if "qa_delta_f1" in audit_df.columns else "qa_drop_f1" if "qa_drop_f1" in audit_df.columns else None
    regression_name = "regression_event" if "regression_event" in audit_df.columns else None
    rows: list[dict[str, Any]] = []
    if qa_metric_name is None:
        return pd.DataFrame()
    for keys, group in audit_df.groupby(group_cols, dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {group_cols[i]: keys[i] for i in range(len(group_cols))}
        qa_stats = bootstrap_mean_ci(pd.to_numeric(group[qa_metric_name], errors="coerce"), rng)
        row.update(
            {
                "n_examples": qa_stats["n"],
                "mean_qa_delta_f1": qa_stats["mean"],
                "mean_qa_delta_f1_ci_low": qa_stats["ci_low"],
                "mean_qa_delta_f1_ci_high": qa_stats["ci_high"],
                "mean_qa_delta_f1_ci": format_ci(qa_stats["mean"], qa_stats["ci_low"], qa_stats["ci_high"]),
            }
        )
        if regression_name is not None:
            reg_stats = bootstrap_mean_ci(pd.to_numeric(group[regression_name], errors="coerce"), rng)
            row["regression_event_rate"] = reg_stats["mean"]
            row["regression_event_rate_ci_low"] = reg_stats["ci_low"]
            row["regression_event_rate_ci_high"] = reg_stats["ci_high"]
            row["regression_event_rate_ci"] = format_ci(reg_stats["mean"], reg_stats["ci_low"], reg_stats["ci_high"])
        rows.append(row)
    return pd.DataFrame(rows).sort_values(group_cols)


def summarize_budget(control_df: pd.DataFrame, method_summary_df: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    group_cols = [c for c in ["dataset", "method", "requested_budget_ratio"] if c in control_df.columns]
    for keys, group in control_df.groupby(group_cols, dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {group_cols[i]: keys[i] for i in range(len(group_cols))}
        achieved_stats = bootstrap_mean_ci(pd.to_numeric(group["achieved_ratio"], errors="coerce"), rng)
        error_stats = bootstrap_mean_ci(pd.to_numeric(group["budget_error_abs"], errors="coerce"), rng)
        qa_stats = bootstrap_mean_ci(pd.to_numeric(group["qa_delta_f1"], errors="coerce"), rng)
        row.update(
            {
                "n_examples": achieved_stats["n"],
                "mean_achieved_ratio": achieved_stats["mean"],
                "mean_achieved_ratio_ci_low": achieved_stats["ci_low"],
                "mean_achieved_ratio_ci_high": achieved_stats["ci_high"],
                "mean_achieved_ratio_ci": format_ci(achieved_stats["mean"], achieved_stats["ci_low"], achieved_stats["ci_high"]),
                "mean_budget_error_abs": error_stats["mean"],
                "mean_budget_error_abs_ci_low": error_stats["ci_low"],
                "mean_budget_error_abs_ci_high": error_stats["ci_high"],
                "mean_budget_error_abs_ci": format_ci(error_stats["mean"], error_stats["ci_low"], error_stats["ci_high"], digits=4),
                "mean_qa_delta_f1": qa_stats["mean"],
                "mean_qa_delta_f1_ci_low": qa_stats["ci_low"],
                "mean_qa_delta_f1_ci_high": qa_stats["ci_high"],
                "mean_qa_delta_f1_ci": format_ci(qa_stats["mean"], qa_stats["ci_low"], qa_stats["ci_high"]),
                "share_with_quality": float(pd.to_numeric(group["downstream_quality_available"], errors="coerce").fillna(0).mean())
                if "downstream_quality_available" in group.columns
                else None,
            }
        )
        rows.append(row)
    budget_summary = pd.DataFrame(rows).sort_values(group_cols)

    rename_map = {
        "mean_f1": "downstream_f1_mean",
        "mean_qa_score_delta_f1": "downstream_qa_delta_f1_mean",
        "mean_runtime_seconds": "runtime_seconds_mean",
        "cached_retention_from_task05": "cached_retention_task05",
    }
    baseline_comparison = method_summary_df.rename(columns=rename_map).copy()
    baseline_comparison = baseline_comparison.sort_values(["dataset", "requested_budget_ratio", "downstream_qa_delta_f1_mean"], ascending=[True, True, False])
    return budget_summary, baseline_comparison


def make_budget_figure(control_df: pd.DataFrame, output_prefix: Path) -> list[str]:
    saved: list[str] = []
    methods = list(control_df["method"].dropna().astype(str).unique()) if "method" in control_df.columns else []
    if not methods:
        return saved
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    palette = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#8c564b"]
    for idx, method in enumerate(methods):
        subset = control_df[control_df["method"].astype(str) == method].copy()
        x = pd.to_numeric(subset["requested_budget_ratio"], errors="coerce")
        y = pd.to_numeric(subset["achieved_ratio"], errors="coerce")
        ax.scatter(x, y, s=18, alpha=0.25, color=palette[idx % len(palette)], label=method)
        mean_line = subset.groupby("requested_budget_ratio", dropna=False)["achieved_ratio"].mean().reset_index()
        ax.plot(
            pd.to_numeric(mean_line["requested_budget_ratio"], errors="coerce"),
            pd.to_numeric(mean_line["achieved_ratio"], errors="coerce"),
            color=palette[idx % len(palette)],
            linewidth=2.0,
        )
    ax.plot([0, 1], [0, 1], linestyle="--", color="black", linewidth=1.2, label="perfect adherence")
    ax.set_xlabel("Requested budget ratio")
    ax.set_ylabel("Achieved ratio")
    ax.set_title("Requested vs achieved compression budgets")
    ax.set_xlim(0.15, 0.95)
    ax.set_ylim(0.15, 0.95)
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    for suffix in [".png", ".pdf"]:
        out = output_prefix.with_suffix(suffix)
        fig.savefig(out, dpi=200)
        saved.append(out.name)
    plt.close(fig)
    return saved


def make_predictor_figure(audit_df: pd.DataFrame, output_prefix: Path) -> list[str]:
    saved: list[str] = []
    x_col = "nominal_ratio" if "nominal_ratio" in audit_df.columns else None
    y_col = "realized_reader_visible_length_ratio" if "realized_reader_visible_length_ratio" in audit_df.columns else None
    color_col = "qa_delta_f1" if "qa_delta_f1" in audit_df.columns else None
    if x_col is None or y_col is None or color_col is None:
        return saved
    plot_df = audit_df[[x_col, y_col, color_col]].copy()
    plot_df = plot_df.apply(pd.to_numeric, errors="coerce").dropna()
    if plot_df.empty:
        return saved
    sample = plot_df.sample(min(len(plot_df), 4000), random_state=42)
    fig, ax = plt.subplots(figsize=(6.4, 5.0))
    scatter = ax.scatter(sample[x_col], sample[y_col], c=sample[color_col], cmap="coolwarm", s=12, alpha=0.45)
    ax.plot([0, 1], [0, 1], linestyle="--", color="black", linewidth=1.0)
    ax.set_xlabel("Nominal budget ratio")
    ax.set_ylabel("Realized visible-length ratio")
    ax.set_title("Nominal vs realized retention colored by QA delta")
    ax.grid(alpha=0.2)
    cbar = fig.colorbar(scatter, ax=ax)
    cbar.set_label("QA delta F1")
    fig.tight_layout()
    for suffix in [".png", ".pdf"]:
        out = output_prefix.with_suffix(suffix)
        fig.savefig(out, dpi=200)
        saved.append(out.name)
    plt.close(fig)
    return saved


def determine_claims(model_df: pd.DataFrame, parsed_folds: dict[str, dict[str, dict[str, float]]], budget_summary_df: pd.DataFrame) -> tuple[list[dict[str, Any]], str]:
    model_index = {str(row["model"]): row for _, row in model_df.iterrows()}
    nominal = model_index.get("nominal_only")
    realized = model_index.get("realized_only")
    combined = model_index.get("combined")
    claims: list[dict[str, Any]] = []

    general_status = "unsupported"
    general_reason = "No consistent cross-benchmark predictor advantage was established."
    if nominal is not None and realized is not None:
        nominal_auroc = float(nominal["heldout_auroc"])
        realized_auroc = float(realized["heldout_auroc"])
        realized_folds = parsed_folds.get("realized_only", {})
        nominal_folds = parsed_folds.get("nominal_only", {})
        common_datasets = sorted(set(realized_folds) & set(nominal_folds))
        per_dataset_wins = [
            realized_folds[d]["auroc"] >= nominal_folds[d]["auroc"] and realized_folds[d]["rmse"] <= nominal_folds[d]["rmse"]
            for d in common_datasets
        ]
        if common_datasets and all(per_dataset_wins) and realized_auroc > nominal_auroc:
            general_status = "confirmatory"
            general_reason = "Realized retention beat nominal-only prediction on every available held-out benchmark and in aggregate."
        elif realized_auroc > nominal_auroc:
            general_status = "descriptive"
            general_reason = "Realized retention improved aggregate discrimination, but the gain was not cleanly consistent across every held-out benchmark."
    claims.append(
        {
            "claim_id": "general_predictor_superiority",
            "claim_text": "Predictors beyond nominal budget support a general cross-benchmark performance claim.",
            "status": general_status,
            "evidence": {
                "nominal_only": {
                    "heldout_auroc": None if nominal is None else float(nominal["heldout_auroc"]),
                    "heldout_rmse": None if nominal is None else float(nominal["heldout_rmse"]),
                },
                "realized_only": {
                    "heldout_auroc": None if realized is None else float(realized["heldout_auroc"]),
                    "heldout_rmse": None if realized is None else float(realized["heldout_rmse"]),
                },
                "combined": {
                    "heldout_auroc": None if combined is None else float(combined["heldout_auroc"]),
                    "heldout_rmse": None if combined is None else float(combined["heldout_rmse"]),
                },
                "fold_comparisons": {
                    dataset: {
                        "nominal_only": nominal_folds.get(dataset),
                        "realized_only": parsed_folds.get("realized_only", {}).get(dataset),
                        "combined": parsed_folds.get("combined", {}).get(dataset),
                    }
                    for dataset in sorted(set().union(parsed_folds.get("nominal_only", {}), parsed_folds.get("realized_only", {}), parsed_folds.get("combined", {})))
                },
            },
            "reason": general_reason,
        }
    )

    trivia_status = "unsupported"
    trivia_reason = "No benchmark-conditional win could be verified."
    trivia_realized = parsed_folds.get("realized_only", {}).get("trivia_qa")
    trivia_nominal = parsed_folds.get("nominal_only", {}).get("trivia_qa")
    if trivia_realized and trivia_nominal:
        if trivia_realized["auroc"] > trivia_nominal["auroc"] and trivia_realized["mae"] <= trivia_nominal["mae"]:
            trivia_status = "confirmatory"
            trivia_reason = "On the TriviaQA holdout, realized retention improved AUROC and reduced MAE relative to nominal-only prediction."
        elif trivia_realized["auroc"] > trivia_nominal["auroc"]:
            trivia_status = "descriptive"
            trivia_reason = "On the TriviaQA holdout, realized retention improved AUROC but not every error metric."
    claims.append(
        {
            "claim_id": "benchmark_conditional_guidance",
            "claim_text": "Benchmark-conditional guidance is supported even if the stronger general claim is weakened.",
            "status": trivia_status,
            "evidence": {
                "trivia_qa": {
                    "nominal_only": trivia_nominal,
                    "realized_only": trivia_realized,
                    "combined": parsed_folds.get("combined", {}).get("trivia_qa"),
                }
            },
            "reason": trivia_reason,
        }
    )

    budget_status = "unsupported"
    budget_reason = "Budget adherence evidence was not available."
    if not budget_summary_df.empty and "mean_budget_error_abs" in budget_summary_df.columns:
        best = budget_summary_df.sort_values(["requested_budget_ratio", "mean_budget_error_abs", "mean_qa_delta_f1"], ascending=[True, True, False])
        top_methods = (
            best.groupby(["dataset", "requested_budget_ratio"], dropna=False)
            .first(numeric_only=False)
            .reset_index()[["dataset", "requested_budget_ratio", "method", "mean_budget_error_abs", "mean_qa_delta_f1"]]
        )
        bm25 = budget_summary_df[budget_summary_df["method"].astype(str) == "bm25_extractive"]
        trunc = budget_summary_df[budget_summary_df["method"].astype(str) == "head_truncation"]
        if not bm25.empty and not trunc.empty:
            merged = bm25.merge(
                trunc,
                on=["dataset", "requested_budget_ratio"],
                suffixes=("_bm25", "_trunc"),
            )
            better_quality = (merged["mean_qa_delta_f1_bm25"] > merged["mean_qa_delta_f1_trunc"]).all()
            comparable_budget = (merged["mean_budget_error_abs_bm25"] <= (merged["mean_budget_error_abs_trunc"] + 0.002)).all()
            if better_quality and comparable_budget:
                budget_status = "confirmatory"
                budget_reason = "BM25 extractive retained a QA advantage while staying within a narrow budget-error band of truncation."
            elif better_quality:
                budget_status = "descriptive"
                budget_reason = "BM25 extractive improved QA, but its budget adherence showed heavier tail risk than truncation."
        claims.append(
            {
                "claim_id": "method_budget_adherence",
                "claim_text": "Method comparisons support a practical quality-vs-budget guidance claim.",
                "status": budget_status,
                "evidence": {"leaders_by_budget": top_methods.to_dict(orient="records")},
                "reason": budget_reason,
            }
        )

    headline = (
        "benchmark_conditional_guidance"
        if any(c["claim_id"] == "general_predictor_superiority" and c["status"] != "confirmatory" for c in claims)
        else "general_predictor_superiority"
    )
    return claims, headline


def derive_research_seeds(control_df: pd.DataFrame, budget_summary_df: pd.DataFrame) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    if control_df.empty or "budget_error_abs" not in control_df.columns:
        return seeds
    by_method = control_df.groupby("method", dropna=False)
    for method, group in by_method:
        errors = pd.to_numeric(group["budget_error_abs"], errors="coerce").dropna()
        if errors.empty:
            continue
        q95 = float(errors.quantile(0.95))
        max_error = float(errors.max())
        if max_error > max(0.05, q95 * 5.0):
            offenders = (
                group.assign(_error=pd.to_numeric(group["budget_error_abs"], errors="coerce"))
                .sort_values("_error", ascending=False)
                .head(5)[["dataset", "example_id", "requested_budget_ratio", "achieved_ratio", "budget_error_abs", "qa_delta_f1"]]
            )
            seeds.append(
                {
                    "title": f"Tail-risk budget misses for {method}",
                    "summary": f"{method} has rare but material budget overshoots/undershoots despite a small mean absolute error, suggesting hidden tail-risk not captured by average adherence summaries.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "method": method,
                        "max_budget_error_abs": max_error,
                        "p95_budget_error_abs": q95,
                    },
                    "follow_up_questions": [
                        "Do failures cluster on unusually short or long contexts?",
                        "Are the largest misses associated with subgroup-specific answerability or sentence-structure artifacts?",
                        "Should deployment guidance constrain this method at specific budgets only?",
                    ],
                    "tags": ["budget_adherence", "tail_risk", "compression_control"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "control_table.csv",
                        "budget_adherence_summary.csv",
                    ],
                    "examples": offenders.to_dict(orient="records"),
                }
            )
    return seeds


def main() -> int:
    rng = np.random.default_rng(42)
    paths = derive_paths()
    results_path = paths.task_dir / "results.json"
    try:
        safe_print("[start] remediation synthesis")
        audit_df = inspect_and_load_csv(paths.audit_path)
        control_df = inspect_and_load_csv(paths.control_path)
        method_budget_summary_df = inspect_and_load_csv(paths.method_budget_summary_path)
        model_df = inspect_and_load_csv(paths.model_comparison_path)
        analysis_df = inspect_and_load_csv(paths.analysis_table_path)

        family_columns = {
            "risk_at_cov": discover_metric_columns(analysis_df, ["risk_at_cov_"]),
            "coverage": discover_metric_columns(analysis_df, ["coverage_"]),
            "threshold": discover_metric_columns(analysis_df, ["threshold_"]),
            "delta": discover_metric_columns(analysis_df, ["delta_"]),
        }
        safe_print(f"[schema] discovered metric families: {family_columns}")

        predictor_comparison_df, parsed_folds = summarize_predictors(audit_df, model_df, rng)
        uncertainty_summary_df = summarize_uncertainty(audit_df, rng)
        budget_adherence_summary_df, baseline_comparison_df = summarize_budget(control_df, method_budget_summary_df, rng)

        predictor_comparison_df.to_csv(paths.task_dir / "predictor_comparison.csv", index=False)
        uncertainty_summary_df.to_csv(paths.task_dir / "uncertainty_summary.csv", index=False)
        budget_adherence_summary_df.to_csv(paths.task_dir / "budget_adherence_summary.csv", index=False)
        baseline_comparison_df.to_csv(paths.task_dir / "baseline_comparison.csv", index=False)
        safe_print("[write] csv tables saved")

        figure_files: list[str] = []
        figure_files.extend(make_predictor_figure(audit_df, paths.task_dir / "figure_predictor_calibration"))
        figure_files.extend(make_budget_figure(control_df, paths.task_dir / "figure_budget_requested_vs_achieved"))
        safe_print(f"[write] figures saved: {figure_files}")

        claims, headline_tag = determine_claims(model_df, parsed_folds, budget_adherence_summary_df)
        claim_summary = {
            "recommended_headline_tag": headline_tag,
            "recommended_headline_text": (
                "Use benchmark-conditional guidance as the headline claim."
                if headline_tag == "benchmark_conditional_guidance"
                else "The repaired evidence still supports the broader generalization headline."
            ),
            "claims": claims,
        }
        write_json(paths.task_dir / "claim_summary.json", claim_summary)

        research_seeds = derive_research_seeds(control_df, budget_adherence_summary_df)
        if research_seeds:
            seed_path = paths.task_dir / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
            payload = research_seeds[0] if len(research_seeds) == 1 else research_seeds
            write_json(seed_path, payload)
            safe_print(f"[write] research seeds saved: {seed_path.name}")

        results = {
            "status": "ok",
            "task_dir": str(paths.task_dir),
            "project_root": str(paths.project_root),
            "inputs": {
                "audit_table": str(paths.audit_path),
                "control_table": str(paths.control_path),
                "method_budget_summary": str(paths.method_budget_summary_path),
                "model_comparison": str(paths.model_comparison_path),
                "analysis_table": str(paths.analysis_table_path),
            },
            "outputs": {
                "predictor_comparison_csv": "predictor_comparison.csv",
                "uncertainty_summary_csv": "uncertainty_summary.csv",
                "budget_adherence_summary_csv": "budget_adherence_summary.csv",
                "baseline_comparison_csv": "baseline_comparison.csv",
                "claim_summary_json": "claim_summary.json",
                "figures": figure_files,
            },
            "headline_recommendation": claim_summary["recommended_headline_text"],
            "headline_tag": headline_tag,
            "claim_status_counts": {
                tag: sum(1 for claim in claims if claim["status"] == tag)
                for tag in ["confirmatory", "descriptive", "unsupported"]
            },
            "key_metrics": {
                "best_model_by_auroc": predictor_comparison_df.dropna(subset=["heldout_auroc"]).head(1)[["predictor_id", "heldout_auroc"]].to_dict(orient="records"),
                "best_budget_rows": budget_adherence_summary_df.sort_values(
                    ["requested_budget_ratio", "mean_budget_error_abs", "mean_qa_delta_f1"],
                    ascending=[True, True, False],
                )
                .groupby(["dataset", "requested_budget_ratio"], dropna=False)
                .head(1)
                .to_dict(orient="records"),
            },
            "discovered_metric_families": family_columns,
        }
        if research_seeds:
            results["research_seeds"] = research_seeds

        write_json(results_path, results)
        safe_print("[done] synthesis complete")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_payload)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())