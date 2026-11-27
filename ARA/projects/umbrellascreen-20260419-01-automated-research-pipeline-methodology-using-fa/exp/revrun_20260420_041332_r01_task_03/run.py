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

import json
import math
import os
import site
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def bootstrap_user_site() -> None:
    candidates: list[Path] = []
    home_candidates = [Path.home()]
    env_home = os.environ.get("HOME")
    if env_home:
        home_candidates.append(Path(env_home))
    home_candidates.append(Path("/home/biostar"))
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for home in home_candidates:
        candidates.extend(
            [
                home / ".local" / "lib" / version / "site-packages",
                home / ".codex" / "memories" / "ara-runtime-home" / ".local" / "lib" / version / "site-packages",
            ]
        )
    try:
        usersite = Path(site.getusersitepackages())
        candidates.append(usersite)
    except Exception:
        pass
    seen: set[str] = set()
    for candidate in candidates:
        candidate_str = str(candidate)
        if candidate.exists() and candidate_str not in seen and candidate_str not in sys.path:
            sys.path.insert(0, candidate_str)
            seen.add(candidate_str)


bootstrap_user_site()
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    import seaborn as sns
except Exception:
    sns = None


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
EXP_DIR = TASK_DIR.parent
TASK01_DIR = EXP_DIR / "revrun_20260420_041332_r01_task_01"
TASK02_DIR = EXP_DIR / "revrun_20260420_041332_r01_task_02"
TASK07_DIR = EXP_DIR / "task_07"
TASK08_DIR = EXP_DIR / "task_08"
ROOT_SUMMARY_PATH = EXP_DIR / "results_summary.json"


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def discover_metric_columns(columns: list[str]) -> dict[str, list[str]]:
    families = ["risk_at_cov_", "coverage_", "threshold_", "delta_", "utility_"]
    discovered: dict[str, list[str]] = {}
    for prefix in families:
        matches = sorted([col for col in columns if col.startswith(prefix)])
        discovered[prefix] = matches
    return discovered


def json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): json_ready(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_ready(v) for v in value]
    if isinstance(value, tuple):
        return [json_ready(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None
        return float(value)
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if pd.isna(value):
        return None
    return value


def round_frame(df: pd.DataFrame, digits: int = 3) -> pd.DataFrame:
    result = df.copy()
    for col in result.columns:
        if pd.api.types.is_numeric_dtype(result[col]):
            result[col] = result[col].round(digits)
    return result


def style_setup() -> None:
    if sns is not None:
        sns.set_theme(style="whitegrid", context="talk")
        sns.set_palette("deep")
    else:
        plt.style.use("ggplot")
    plt.rcParams["figure.dpi"] = 160
    plt.rcParams["savefig.dpi"] = 200


def save_figure(fig: plt.Figure, stem: str) -> dict[str, str]:
    png_name = f"{stem}.png"
    pdf_name = f"{stem}.pdf"
    fig.tight_layout()
    fig.savefig(TASK_DIR / png_name, bbox_inches="tight")
    fig.savefig(TASK_DIR / pdf_name, bbox_inches="tight")
    plt.close(fig)
    return {"png": png_name, "pdf": pdf_name}


def make_final_comparison_table(
    aggregate_metrics: pd.DataFrame,
    comparison_artifact: pd.DataFrame,
    calibration_summary: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    safe_print("Building final comparison table")
    agg = aggregate_metrics.copy()
    comp = comparison_artifact.copy()
    calib = calibration_summary.copy()

    agg_key = ["view_name", "subset_name", "model"]
    comp_key = ["view_name", "subset_name"]
    calib_key = ["view_name", "subset_name", "model"]

    comp = comp.rename(
        columns={
            "best_model": "comparison_best_model",
            "best_project_avg_macro_f1": "comparison_best_project_avg_macro_f1",
            "best_learned_model": "comparison_best_learned_model",
            "best_learned_project_avg_macro_f1": "comparison_best_learned_project_avg_macro_f1",
        }
    )

    merged = agg.merge(comp, on=comp_key, how="left", suffixes=("", "_comparison"))
    merged = merged.merge(calib, on=calib_key, how="left", suffixes=("", "_calibration"))

    merged["model_role"] = np.where(
        merged["model"].eq(merged.get("comparison_best_model")),
        "overall_best",
        np.where(
            merged["model"].eq(merged.get("comparison_best_learned_model")),
            "best_learned",
            np.where(merged["model"].eq("score_threshold"), "score_threshold", "other"),
        ),
    )

    preferred_view_order = {
        "trace_main": 0,
        "latest_original": 1,
        "earliest_actionable_original": 2,
        "best_score_original": 3,
        "latest_alt_revision": 4,
        "latest_alt_evidence": 5,
    }
    merged["view_sort"] = merged["view_name"].map(preferred_view_order).fillna(99)
    merged["role_sort"] = merged["model_role"].map(
        {"overall_best": 0, "best_learned": 1, "score_threshold": 2, "other": 3}
    ).fillna(4)

    keep_columns = [
        "view_name",
        "subset_name",
        "model",
        "model_role",
        "n_rows",
        "n_projects",
        "row_accuracy",
        "row_macro_f1",
        "project_avg_accuracy",
        "project_avg_macro_f1",
        "project_avg_continue_recall",
        "project_avg_stop_precision",
        "feature_count",
        "brier_promising",
        "log_loss_promising",
        "ece_promising",
        "mean_predicted_promising",
        "observed_promising_rate",
        "comparison_best_model",
        "comparison_best_project_avg_macro_f1",
        "comparison_best_learned_model",
        "comparison_best_learned_project_avg_macro_f1",
        "score_threshold_project_avg_macro_f1",
        "sequential_project_avg_macro_f1",
        "ranking",
    ]
    keep_columns = [col for col in keep_columns if col in merged.columns]

    final_table = merged.sort_values(
        ["view_sort", "subset_name", "role_sort", "project_avg_macro_f1", "model"],
        ascending=[True, True, True, False, True],
    )[keep_columns].reset_index(drop=True)
    final_table = round_frame(final_table, 3)
    final_table.to_csv(TASK_DIR / "final_comparison_table.csv", index=False)

    main_trace = final_table[
        (final_table["view_name"] == "trace_main") & (final_table["subset_name"] == "all")
    ].copy()
    main_best = {}
    if not main_trace.empty:
        best_row = main_trace.sort_values("project_avg_macro_f1", ascending=False).iloc[0].to_dict()
        main_best = json_ready(best_row)
    return final_table, {"main_trace_best": main_best}


def make_utility_outputs(utility_sweep: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any], dict[str, str]]:
    safe_print("Building utility curve and cost sweep")
    df = utility_sweep.copy()
    utility_cols = discover_metric_columns(df.columns.tolist()).get("utility_", [])
    focus = df[(df["view_name"] == "trace_main") & (df["subset_name"] == "all")].copy()
    if focus.empty:
        raise ValueError("No utility sweep rows found for trace_main/all")

    default_utility = "utility_miss2_save1" if "utility_miss2_save1" in utility_cols else (utility_cols[0] if utility_cols else None)
    if default_utility is None:
        raise ValueError("No utility_* columns found in utility_sweep.csv")

    summary_rows: list[dict[str, Any]] = []
    for model, model_df in focus.groupby("model", sort=False):
        row: dict[str, Any] = {"model": model}
        for utility_col in utility_cols:
            idx = model_df[utility_col].idxmax()
            best = model_df.loc[idx]
            row[f"{utility_col}_best"] = best[utility_col]
            row[f"{utility_col}_threshold"] = best["threshold"]
            row[f"{utility_col}_missed_promising_rate"] = best["missed_promising_rate"]
            row[f"{utility_col}_avg_saved_effort"] = best["avg_saved_effort"]
            row[f"{utility_col}_stop_rate"] = best["stop_rate"]
        summary_rows.append(row)
    utility_summary = pd.DataFrame(summary_rows)
    utility_summary = round_frame(utility_summary, 3)
    utility_summary.to_csv(TASK_DIR / "utility_cost_sweep_table.csv", index=False)

    order_series = utility_summary.set_index("model")[f"{default_utility}_best"].sort_values(ascending=False)
    top_models = order_series.head(min(4, len(order_series))).index.tolist()
    plot_df = focus[focus["model"].isin(top_models)].copy()

    fig, ax = plt.subplots(figsize=(10, 7))
    if sns is not None:
        sns.lineplot(
            data=plot_df,
            x="missed_promising_rate",
            y="avg_saved_effort",
            hue="model",
            style="model",
            markers=False,
            linewidth=2.5,
            ax=ax,
        )
    else:
        for model in top_models:
            model_df = plot_df[plot_df["model"] == model].sort_values("missed_promising_rate")
            ax.plot(model_df["missed_promising_rate"], model_df["avg_saved_effort"], label=model, linewidth=2.5)

    best_points = (
        plot_df.sort_values(default_utility, ascending=False)
        .groupby("model", as_index=False)
        .head(1)
        .copy()
    )
    for _, row in best_points.iterrows():
        ax.scatter(row["missed_promising_rate"], row["avg_saved_effort"], s=80, zorder=5)
        ax.annotate(
            f"{row['model']}\nτ={row['threshold']:.3g}",
            (row["missed_promising_rate"], row["avg_saved_effort"]),
            textcoords="offset points",
            xytext=(6, 6),
            fontsize=9,
        )

    ax.set_title("Utility Curve on Repaired Main Trace Benchmark")
    ax.set_xlabel("Missed Promising Rate")
    ax.set_ylabel("Average Saved Effort")
    ax.legend(frameon=True, fontsize=9)
    figure_paths = save_figure(fig, "utility_curve")

    best_model = order_series.index[0]
    best_row = utility_summary[utility_summary["model"] == best_model].iloc[0].to_dict()
    return utility_summary, {"utility_metric_used": default_utility, "best_model": best_model, "best_row": json_ready(best_row)}, figure_paths


def make_label_sensitivity_table(label_sensitivity: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    safe_print("Building label sensitivity table")
    df = label_sensitivity.copy()
    required = ["variant", "policy", "macro_f1"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"label_sensitivity_summary.csv missing required columns: {missing}")

    best_per_variant = (
        df.sort_values(["variant", "macro_f1", "accuracy"], ascending=[True, False, False])
        .groupby("variant", as_index=False)
        .head(1)
        .copy()
    )
    main_best = best_per_variant.loc[best_per_variant["variant"] == "main_6p0", "policy"]
    main_policy = main_best.iloc[0] if not main_best.empty else None

    if main_policy is not None:
        main_scores = (
            df[df["policy"] == main_policy][["variant", "macro_f1"]]
            .rename(columns={"macro_f1": "main_policy_macro_f1"})
            .copy()
        )
        best_per_variant = best_per_variant.merge(main_scores, on="variant", how="left", suffixes=("", "_main_policy"))
        best_per_variant["delta_vs_main_policy"] = best_per_variant["macro_f1"] - best_per_variant["main_policy_macro_f1"]
        best_per_variant["headline_policy_matches_main"] = best_per_variant["policy"].eq(main_policy)
    else:
        best_per_variant["main_policy_macro_f1"] = np.nan
        best_per_variant["delta_vs_main_policy"] = np.nan
        best_per_variant["headline_policy_matches_main"] = False

    best_per_variant = round_frame(best_per_variant, 3)
    best_per_variant.to_csv(TASK_DIR / "label_sensitivity_table.csv", index=False)

    summary = {
        "main_policy": main_policy,
        "variant_count": int(df["variant"].nunique()),
        "policy_count": int(df["policy"].nunique()),
        "matches_main_count": int(best_per_variant["headline_policy_matches_main"].fillna(False).sum()),
        "variant_winners": json_ready(best_per_variant[["variant", "policy", "macro_f1", "headline_policy_matches_main"]].to_dict(orient="records")),
    }
    return best_per_variant, summary


def make_project_robustness_outputs(
    per_project_metrics: pd.DataFrame,
    paired_project_comparison: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any], dict[str, str]]:
    safe_print("Building project-level robustness figure")
    per_project = per_project_metrics.copy()
    paired = paired_project_comparison.copy()
    focus = per_project[(per_project["view_name"] == "trace_main") & (per_project["subset_name"] == "all")].copy()
    if focus.empty:
        raise ValueError("No per-project metrics for trace_main/all")

    model_summary = (
        focus.groupby("model", as_index=False)["macro_f1"]
        .agg(["mean", "median", "std", "min", "max"])
        .reset_index()
        .rename(columns={"mean": "mean_macro_f1", "median": "median_macro_f1", "std": "std_macro_f1", "min": "min_macro_f1", "max": "max_macro_f1"})
    )
    count_summary = (
        focus.groupby("model", as_index=False)
        .agg(
            projects=("project", "nunique"),
            zero_macro_f1_projects=("macro_f1", lambda s: int((s <= 0).sum())),
            strong_macro_f1_projects=("macro_f1", lambda s: int((s >= 0.3).sum())),
        )
    )
    robustness_summary = model_summary.merge(count_summary, on="model", how="left")
    robustness_summary = robustness_summary.sort_values("mean_macro_f1", ascending=False).reset_index(drop=True)
    robustness_summary = round_frame(robustness_summary, 3)
    robustness_summary.to_csv(TASK_DIR / "project_level_robustness_summary.csv", index=False)

    selected_models = robustness_summary["model"].head(min(4, len(robustness_summary))).tolist()
    plot_df = focus[focus["model"].isin(selected_models)].copy()
    fig, ax = plt.subplots(figsize=(11, 7))
    if sns is not None:
        sns.boxplot(data=plot_df, x="model", y="macro_f1", ax=ax, showfliers=False)
        sns.stripplot(data=plot_df, x="model", y="macro_f1", hue="project", dodge=False, size=6, alpha=0.75, ax=ax)
        legend = ax.get_legend()
        if legend is not None:
            legend.remove()
    else:
        grouped = [plot_df.loc[plot_df["model"] == model, "macro_f1"].tolist() for model in selected_models]
        ax.boxplot(grouped, labels=selected_models, showfliers=False)
        for x_idx, model in enumerate(selected_models, start=1):
            values = plot_df.loc[plot_df["model"] == model, "macro_f1"].to_numpy()
            jitter = np.linspace(-0.08, 0.08, num=len(values)) if len(values) else np.array([])
            ax.scatter(np.full_like(values, x_idx, dtype=float) + jitter, values, s=25, alpha=0.75)

    ax.set_title("Project-Level Robustness Across Held-Out Projects")
    ax.set_xlabel("Model")
    ax.set_ylabel("Project Macro-F1")
    ax.tick_params(axis="x", rotation=25)
    figure_paths = save_figure(fig, "project_level_robustness")

    paired_records = json_ready(paired.to_dict(orient="records"))
    return robustness_summary, {"selected_models": selected_models, "paired_project_comparison": paired_records}, figure_paths


def build_claim_summary(
    final_comparison: pd.DataFrame,
    utility_summary: pd.DataFrame,
    label_sensitivity_table: pd.DataFrame,
    robustness_summary: pd.DataFrame,
    label_agreement: dict[str, Any],
    paired_project_comparison: pd.DataFrame,
) -> dict[str, Any]:
    safe_print("Building claim-discipline summary")
    main_trace = final_comparison[
        (final_comparison["view_name"] == "trace_main") & (final_comparison["subset_name"] == "all")
    ].copy()
    main_trace = main_trace.sort_values("project_avg_macro_f1", ascending=False)
    main_best_model = main_trace.iloc[0]["model"] if not main_trace.empty else None
    main_best_score = float(main_trace.iloc[0]["project_avg_macro_f1"]) if not main_trace.empty else None
    threshold_row = main_trace.loc[main_trace["model"] == "score_threshold"]
    threshold_score = float(threshold_row.iloc[0]["project_avg_macro_f1"]) if not threshold_row.empty else None

    main_policy = None
    matching_rows = label_sensitivity_table[label_sensitivity_table["variant"] == "main_6p0"]
    if not matching_rows.empty:
        main_policy = matching_rows.iloc[0]["policy"]
    family_stable = bool(label_sensitivity_table.get("headline_policy_matches_main", pd.Series(dtype=bool)).fillna(False).mean() >= 0.75) if "headline_policy_matches_main" in label_sensitivity_table.columns else False

    signflip_p = None
    if not paired_project_comparison.empty and "exact_sign_flip_pvalue" in paired_project_comparison.columns:
        signflip_p = float(paired_project_comparison["exact_sign_flip_pvalue"].min())

    agreement_revision = label_agreement.get("original_vs_alternative_revision", {}).get("agreement_rate")
    agreement_evidence = label_agreement.get("original_vs_alternative_evidence", {}).get("agreement_rate")

    confirmatory: list[dict[str, Any]] = []
    conditional: list[dict[str, Any]] = []
    descriptive: list[dict[str, Any]] = []

    if main_best_model is not None and main_best_score is not None:
        confirmatory.append(
            {
                "claim": "A simple repaired benchmark supports non-trivial triage signal on the main trace benchmark.",
                "status": "supported",
                "evidence": {
                    "benchmark": "trace_main/all",
                    "best_model": main_best_model,
                    "best_project_avg_macro_f1": main_best_score,
                },
            }
        )

    if main_policy is not None:
        conditional.append(
            {
                "claim": "The headline model superiority claim is only supported conditionally under benchmark and label choices close to the main definition.",
                "status": "supported_conditionally",
                "conditions": {
                    "main_label_variant": "main_6p0",
                    "headline_policy": main_policy,
                    "family_stable_across_variants": family_stable,
                    "best_trace_model": main_best_model,
                },
            }
        )

    if threshold_score is not None and main_best_score is not None:
        descriptive.append(
            {
                "claim": "Broad superiority over simple score-threshold baselines is not decisively established.",
                "status": "downgraded_to_descriptive",
                "reason": {
                    "best_trace_project_avg_macro_f1": main_best_score,
                    "score_threshold_project_avg_macro_f1": threshold_score,
                    "paired_project_signflip_pvalue_min": signflip_p,
                },
            }
        )

    descriptive.append(
        {
            "claim": "Alternative repaired labels materially change the task and should be treated as sensitivity analyses rather than interchangeable benchmarks.",
            "status": "descriptive_only",
            "reason": {
                "original_vs_alt_revision_agreement": agreement_revision,
                "original_vs_alt_evidence_agreement": agreement_evidence,
            },
        }
    )

    utility_metric_cols = [col for col in utility_summary.columns if col.endswith("_best")]
    utility_highlights = []
    for col in utility_metric_cols:
        ranked = utility_summary.sort_values(col, ascending=False)[["model", col]].head(3)
        utility_highlights.append({"utility_column": col, "leaders": json_ready(ranked.to_dict(orient="records"))})

    robustness_head = robustness_summary.head(4).to_dict(orient="records")

    headline = {
        "recommended_paper_claim": "The revision supports a narrower benchmark-conditional claim: simple score/progression policies are competitive and often strongest on this repaired case-study benchmark, but broad superiority claims over baseline heuristics should be softened to descriptive evidence.",
        "narrowed_from": "broad general superiority claim",
        "narrowed_to": "repaired case-study benchmark conditional claim",
    }

    supported_conditionally = [
        {
            "claim_id": "benchmark_conditional_superiority",
            "claim": "A simple learned score/progression policy is strongest under the main label definition and most nearby sensitivity variants.",
            "conditions": {
                "main_trace_best_model": main_best_model,
                "main_label_policy": main_policy,
                "label_family_stability": family_stable,
                "paired_project_evidence_is_suggestive_not_definitive": signflip_p is None or signflip_p >= 0.05,
            },
        }
    ]

    downgraded = [
        {
            "claim_id": "broad_model_superiority",
            "claim": "The model broadly and decisively outperforms simpler baselines across projects and label definitions.",
            "downgraded_to": "descriptive_only",
            "why": {
                "paired_project_signflip_pvalue_min": signflip_p,
                "label_disagreement_revision": agreement_revision,
                "label_disagreement_evidence": agreement_evidence,
            },
        }
    ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "headline": headline,
        "confirmatory_findings": confirmatory,
        "supported_conditionally": supported_conditionally,
        "downgraded_descriptive_only": downgraded,
        "narrative_buckets": {
            "confirmatory": confirmatory,
            "conditional": conditional,
            "descriptive": descriptive,
        },
        "utility_highlights": utility_highlights,
        "robustness_highlights": json_ready(robustness_head),
    }


def build_artifact_index(
    comparison_artifact_name: str,
    utility_artifacts: dict[str, str],
    robustness_artifacts: dict[str, str],
) -> dict[str, Any]:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "reviewer_blockers": [
            {
                "blocker_id": "review_blocker_1_final_comparison",
                "question": "Is there a paper-ready comparison table built from the repaired evidence?",
                "produced_evidence": [
                    comparison_artifact_name,
                    "claim_narrowing_summary.json",
                ],
            },
            {
                "blocker_id": "review_blocker_2_utility_tradeoff",
                "question": "Is the utility and cost trade-off shown clearly enough for reviewer inspection?",
                "produced_evidence": [
                    "utility_cost_sweep_table.csv",
                    utility_artifacts["png"],
                    utility_artifacts["pdf"],
                ],
            },
            {
                "blocker_id": "review_blocker_3_label_sensitivity",
                "question": "Does the revision separate main-label conclusions from label-definition sensitivity?",
                "produced_evidence": [
                    "label_sensitivity_table.csv",
                    "claim_narrowing_summary.json",
                ],
            },
            {
                "blocker_id": "review_blocker_4_project_robustness",
                "question": "Is project-level robustness shown rather than only pooled averages?",
                "produced_evidence": [
                    "project_level_robustness_summary.csv",
                    robustness_artifacts["png"],
                    robustness_artifacts["pdf"],
                ],
            },
        ],
    }


def maybe_make_research_seed(
    label_agreement: dict[str, Any],
    paired_project_comparison: pd.DataFrame,
    label_sensitivity_table: pd.DataFrame,
) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    revision_agreement = label_agreement.get("original_vs_alternative_revision", {}).get("agreement_rate")
    evidence_agreement = label_agreement.get("original_vs_alternative_evidence", {}).get("agreement_rate")
    if revision_agreement is not None and evidence_agreement is not None and revision_agreement < 0.5:
        seeds.append(
            {
                "title": "Label repair can invert benchmark conclusions in small review-trace triage datasets",
                "summary": "The repaired revision labels agree with the original score-derived labels only weakly, suggesting that benchmark repair itself may be a dominant source of apparent model wins.",
                "seed_type": "contradiction",
                "trigger": {
                    "original_vs_alternative_revision_agreement": revision_agreement,
                    "original_vs_alternative_evidence_agreement": evidence_agreement,
                },
                "follow_up_questions": [
                    "How often do model rankings flip when label repairs are adjudicated by external reviewers?",
                    "Can uncertainty-aware evaluation separate benchmark instability from real model gains?",
                ],
                "tags": ["benchmarking", "label-noise", "peer-review-triage"],
                "confidence": "medium",
                "evidence_paths": [
                    "../revrun_20260420_041332_r01_task_01/label_agreement_summary.json",
                    "label_sensitivity_table.csv",
                    "claim_narrowing_summary.json",
                ],
            }
        )

    if not paired_project_comparison.empty:
        min_p = paired_project_comparison["exact_sign_flip_pvalue"].min()
        mean_diff = paired_project_comparison["mean_macro_f1_diff"].max()
        if pd.notna(min_p) and float(min_p) >= 0.2 and float(mean_diff) > 0.05:
            seeds.append(
                {
                    "title": "Pooled triage gains may overstate cross-project robustness",
                    "summary": "A positive mean project-level macro-F1 gain remains statistically suggestive rather than decisive, pointing to heterogeneity across projects that may deserve meta-learning or domain-adaptation study.",
                    "seed_type": "subgroup_reversal",
                    "trigger": {
                        "best_mean_project_diff": float(mean_diff),
                        "min_exact_sign_flip_pvalue": float(min_p),
                    },
                    "follow_up_questions": [
                        "Which project characteristics predict when the learned policy beats the threshold baseline?",
                        "Would hierarchical or project-adaptive calibration improve robustness?",
                    ],
                    "tags": ["robustness", "heterogeneity", "small-sample-evaluation"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "../task_08/paired_project_comparison.csv",
                        "project_level_robustness_summary.csv",
                    ],
                }
            )

    return seeds


def main() -> int:
    style_setup()
    safe_print(f"Running remediation pack from {TASK_DIR}")

    aggregate_metrics = read_csv(TASK02_DIR / "aggregate_metrics.csv")
    all_predictions = read_csv(TASK02_DIR / "all_predictions.csv")
    calibration_summary = read_csv(TASK02_DIR / "calibration_summary.csv")
    comparison_artifact = read_csv(TASK02_DIR / "comparison_artifact.csv")
    per_project_metrics = read_csv(TASK02_DIR / "per_project_metrics.csv")
    utility_sweep = read_csv(TASK02_DIR / "utility_sweep.csv")
    label_sensitivity = read_csv(TASK07_DIR / "label_sensitivity_summary.csv")
    paired_project_comparison = read_csv(TASK08_DIR / "paired_project_comparison.csv")
    label_agreement = read_json(TASK01_DIR / "label_agreement_summary.json")
    task01_results = read_json(TASK01_DIR / "results.json")
    task02_results = read_json(TASK02_DIR / "results.json")
    task07_results = read_json(TASK07_DIR / "results.json")
    task08_results = read_json(TASK08_DIR / "results.json")
    root_summary = read_json(ROOT_SUMMARY_PATH) if ROOT_SUMMARY_PATH.exists() else {}

    schemas = {
        "aggregate_metrics": aggregate_metrics.columns.tolist(),
        "all_predictions": all_predictions.columns.tolist(),
        "calibration_summary": calibration_summary.columns.tolist(),
        "comparison_artifact": comparison_artifact.columns.tolist(),
        "per_project_metrics": per_project_metrics.columns.tolist(),
        "utility_sweep": utility_sweep.columns.tolist(),
        "label_sensitivity": label_sensitivity.columns.tolist(),
        "paired_project_comparison": paired_project_comparison.columns.tolist(),
    }

    metric_families = {
        name: discover_metric_columns(cols)
        for name, cols in schemas.items()
    }

    final_comparison, comparison_meta = make_final_comparison_table(
        aggregate_metrics=aggregate_metrics,
        comparison_artifact=comparison_artifact,
        calibration_summary=calibration_summary,
    )
    utility_summary, utility_meta, utility_figures = make_utility_outputs(utility_sweep)
    label_sensitivity_table, label_meta = make_label_sensitivity_table(label_sensitivity)
    robustness_summary, robustness_meta, robustness_figures = make_project_robustness_outputs(
        per_project_metrics=per_project_metrics,
        paired_project_comparison=paired_project_comparison,
    )

    claim_summary = build_claim_summary(
        final_comparison=final_comparison,
        utility_summary=utility_summary,
        label_sensitivity_table=label_sensitivity_table,
        robustness_summary=robustness_summary,
        label_agreement=label_agreement,
        paired_project_comparison=paired_project_comparison,
    )
    with (TASK_DIR / "claim_narrowing_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(json_ready(claim_summary), handle, indent=2)

    artifact_index = build_artifact_index(
        comparison_artifact_name="final_comparison_table.csv",
        utility_artifacts=utility_figures,
        robustness_artifacts=robustness_figures,
    )
    with (TASK_DIR / "artifact_index.json").open("w", encoding="utf-8") as handle:
        json.dump(json_ready(artifact_index), handle, indent=2)

    research_seeds = maybe_make_research_seed(
        label_agreement=label_agreement,
        paired_project_comparison=paired_project_comparison,
        label_sensitivity_table=label_sensitivity_table,
    )
    if research_seeds:
        seed_path = TASK_DIR / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
        payload: Any = research_seeds[0] if len(research_seeds) == 1 else research_seeds
        with seed_path.open("w", encoding="utf-8") as handle:
            json.dump(json_ready(payload), handle, indent=2)

    results = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "script_path": str(SCRIPT_PATH),
        "task_dir": str(TASK_DIR),
        "inputs": {
            "task01_dir": str(TASK01_DIR),
            "task02_dir": str(TASK02_DIR),
            "task07_dir": str(TASK07_DIR),
            "task08_dir": str(TASK08_DIR),
        },
        "schemas": schemas,
        "metric_families": metric_families,
        "key_metrics": {
            "comparison": comparison_meta,
            "utility": utility_meta,
            "label_sensitivity": label_meta,
            "robustness": robustness_meta,
        },
        "artifacts": {
            "final_comparison_table_csv": "final_comparison_table.csv",
            "utility_cost_sweep_table_csv": "utility_cost_sweep_table.csv",
            "utility_curve_png": utility_figures["png"],
            "utility_curve_pdf": utility_figures["pdf"],
            "label_sensitivity_table_csv": "label_sensitivity_table.csv",
            "project_level_robustness_summary_csv": "project_level_robustness_summary.csv",
            "project_level_robustness_png": robustness_figures["png"],
            "project_level_robustness_pdf": robustness_figures["pdf"],
            "claim_narrowing_summary_json": "claim_narrowing_summary.json",
            "artifact_index_json": "artifact_index.json",
        },
        "source_context": {
            "task01_results": task01_results,
            "task02_results_excerpt_keys": list(task02_results.keys())[:20],
            "task07_results": task07_results,
            "task08_results": task08_results,
            "root_summary_excerpt_keys": list(root_summary.keys())[:20] if isinstance(root_summary, dict) else None,
        },
        "research_seeds": research_seeds,
    }

    with (TASK_DIR / "results.json").open("w", encoding="utf-8") as handle:
        json.dump(json_ready(results), handle, indent=2)

    safe_print("Wrote final_comparison_table.csv")
    safe_print("Wrote utility_cost_sweep_table.csv and utility_curve.{png,pdf}")
    safe_print("Wrote label_sensitivity_table.csv")
    safe_print("Wrote project_level_robustness_summary.csv and project_level_robustness.{png,pdf}")
    safe_print("Wrote claim_narrowing_summary.json, artifact_index.json, and results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "script_path": str(SCRIPT_PATH),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            with (TASK_DIR / "results.json").open("w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise SystemExit(1)