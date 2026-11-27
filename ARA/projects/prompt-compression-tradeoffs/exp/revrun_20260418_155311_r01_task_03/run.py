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


import importlib
import importlib.metadata as md
import inspect
import json
import math
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_OK = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_OK
    if not PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def detect_package_versions(names: Sequence[str]) -> Dict[str, Optional[str]]:
    versions: Dict[str, Optional[str]] = {}
    for name in names:
        try:
            versions[name] = md.version(name)
        except md.PackageNotFoundError:
            versions[name] = None
    return versions


def import_required_modules() -> Dict[str, Any]:
    modules: Dict[str, Any] = {}
    for name in ["numpy", "pandas", "matplotlib"]:
        modules[name] = importlib.import_module(name)
    matplotlib = modules["matplotlib"]
    use_sig = inspect.signature(matplotlib.use)
    if "force" in use_sig.parameters:
        matplotlib.use("Agg", force=True)
    else:
        matplotlib.use("Agg")
    pyplot = importlib.import_module("matplotlib.pyplot")
    savefig_sig = inspect.signature(pyplot.savefig)
    modules["pyplot"] = pyplot
    modules["savefig_supports_bbox_inches"] = "bbox_inches" in savefig_sig.parameters
    return modules


def normalize_method_name(value: Any) -> str:
    text = str(value).strip()
    aliases = {
        "score_control": "score_control",
        "score_baseline": "score_control",
        "saliency_budgeted": "saliency_budgeted",
        "select_first": "select_first",
        "truncation": "truncation",
    }
    return aliases.get(text, text)


def maybe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def maybe_bool(value: Any) -> Optional[bool]:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def safe_write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=json_default), encoding="utf-8")


def find_project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here.parent] + list(here.parents):
        if parent.name == "prompt-compression-tradeoffs":
            return parent
        if (parent / "exp").exists() and parent.name.endswith("prompt-compression-tradeoffs"):
            return parent
    return here.parent


def build_input_paths() -> Dict[str, Path]:
    script_dir = Path(__file__).resolve().parent
    exp_dir = script_dir.parent
    task_01 = exp_dir / "revrun_20260418_155311_r01_task_01"
    task_02 = exp_dir / "revrun_20260418_155311_r01_task_02"
    return {
        "project_root": find_project_root(),
        "script_dir": script_dir,
        "exp_dir": exp_dir,
        "task_01_dir": task_01,
        "task_02_dir": task_02,
        "provenance_table": task_01 / "provenance_table.csv",
        "reconciled_main_results": task_01 / "reconciled_main_results.csv",
        "baseline_summary": task_02 / "baseline_summary.csv",
        "baseline_eval_results": task_02 / "baseline_eval_results.jsonl",
    }


def check_required_inputs(paths: Dict[str, Path]) -> List[str]:
    missing: List[str] = []
    for key in ["provenance_table", "reconciled_main_results", "baseline_summary", "baseline_eval_results"]:
        if not paths[key].exists():
            missing.append(f"{key}: {paths[key]}")
    return missing


def inspect_dataframe_schema(df: Any) -> Dict[str, Any]:
    families = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        matches = sorted([column for column in df.columns if str(column).startswith(prefix)])
        if matches:
            families[prefix] = matches
    return {
        "columns": [str(column) for column in df.columns],
        "shape": [int(df.shape[0]), int(df.shape[1])],
        "metric_families": families,
    }


def select_first_available(columns: Iterable[str], candidates: Sequence[str]) -> Optional[str]:
    available = set(columns)
    for candidate in candidates:
        if candidate in available:
            return candidate
    return None


def choose_nearest_ratio(target_ratio: Any, candidates: Sequence[float]) -> Optional[float]:
    target = maybe_float(target_ratio)
    cleaned = [float(candidate) for candidate in candidates if candidate is not None and not math.isnan(float(candidate))]
    if target is None or not cleaned:
        return None
    return min(cleaned, key=lambda item: (abs(item - target), item))


def percent_text(value: Any, digits: int = 1) -> str:
    number = maybe_float(value)
    if number is None:
        return "NA"
    return f"{100.0 * number:.{digits}f}%"


def score_text(mean_value: Any, low_value: Any = None, high_value: Any = None, digits: int = 3) -> str:
    mean_number = maybe_float(mean_value)
    if mean_number is None:
        return "NA"
    low_number = maybe_float(low_value)
    high_number = maybe_float(high_value)
    if low_number is None or high_number is None:
        return f"{mean_number:.{digits}f}"
    return f"{mean_number:.{digits}f} [{low_number:.{digits}f}, {high_number:.{digits}f}]"


def ratio_text(mean_value: Any, low_value: Any = None, high_value: Any = None, digits: int = 3) -> str:
    mean_number = maybe_float(mean_value)
    if mean_number is None:
        return "NA"
    low_number = maybe_float(low_value)
    high_number = maybe_float(high_value)
    if low_number is None or high_number is None:
        return f"{mean_number:.{digits}f}"
    return f"{mean_number:.{digits}f} [{low_number:.{digits}f}, {high_number:.{digits}f}]"


def token_budget_text(input_tokens: Any, output_tokens: Any, total_tokens: Any) -> str:
    values = [maybe_float(input_tokens), maybe_float(output_tokens), maybe_float(total_tokens)]
    if all(value is None for value in values):
        return "NA"
    return " / ".join("NA" if value is None else f"{value:.1f}" for value in values)


def add_baseline_ci_columns(pd: Any, np: Any, baseline_summary: Any, baseline_eval: Any) -> Any:
    group_columns = [column for column in ["task", "method", "target_ratio"] if column in baseline_eval.columns]
    metric_columns = [column for column in baseline_eval.columns if str(column).startswith("total_") or str(column).startswith("realized_")]
    metric_columns.extend([column for column in baseline_eval.columns if str(column) in {"primary_score", "exact_match", "qa_f1", "rouge1", "rougeL"}])
    metric_columns = sorted(dict.fromkeys(metric_columns))
    rows: List[Dict[str, Any]] = []
    for keys, group in baseline_eval.groupby(group_columns, dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {column: value for column, value in zip(group_columns, keys)}
        for metric in metric_columns:
            series = pd.to_numeric(group[metric], errors="coerce").dropna()
            if series.empty:
                continue
            row[f"{metric}_ci_low"] = float(series.quantile(0.025))
            row[f"{metric}_ci_high"] = float(series.quantile(0.975))
            row[f"{metric}_n"] = int(series.shape[0])
        rows.append(row)
    baseline_ci = pd.DataFrame(rows)
    baseline_summary_renamed = baseline_summary.rename(columns={"n_examples": "baseline_n_examples"})
    merged = baseline_summary_renamed.merge(
        baseline_ci,
        on=group_columns,
        how="left",
        suffixes=("", "_jsonl"),
    )
    return merged


def prepare_final_table(pd: Any, np: Any, reconciled: Any, baseline_summary: Any, baseline_eval: Any) -> Tuple[Any, Dict[str, Any]]:
    reconciled = reconciled.copy()
    baseline_summary = baseline_summary.copy()
    baseline_eval = baseline_eval.copy()

    reconciled["method"] = reconciled["method"].map(normalize_method_name)
    baseline_summary["method"] = baseline_summary["method"].map(normalize_method_name)
    baseline_eval["method"] = baseline_eval["method"].map(normalize_method_name)
    baseline_summary = baseline_summary.rename(columns={"task_type": "task"})
    baseline_eval = baseline_eval.rename(columns={"task_type": "task"})

    for frame in [reconciled, baseline_summary, baseline_eval]:
        for column in frame.columns:
            if column in {"task", "density_bucket", "method", "score_metric", "source_file", "benchmark_key", "dataset_name", "dataset_split"}:
                continue
            frame[column] = frame[column].map(lambda value: value if isinstance(value, str) else value)

    baseline_with_ci = add_baseline_ci_columns(pd, np, baseline_summary, baseline_eval)
    candidate_ratios = sorted([value for value in pd.to_numeric(baseline_with_ci["target_ratio"], errors="coerce").dropna().unique().tolist()])
    reconciled["matched_baseline_ratio"] = reconciled["target_ratio"].map(lambda value: choose_nearest_ratio(value, candidate_ratios))

    baseline_metric_column = select_first_available(
        baseline_with_ci.columns,
        ["mean_primary_score", "mean_qa_f1", "mean_rougeL", "mean_rouge1"],
    )
    baseline_ci_low_column = f"{baseline_metric_column}_ci_low" if baseline_metric_column else None
    baseline_ci_high_column = f"{baseline_metric_column}_ci_high" if baseline_metric_column else None

    baseline_merge_columns = {
        "target_ratio": "matched_baseline_ratio",
        "mean_total_token_cost": "baseline_mean_total_token_cost",
        "mean_realized_input_tokens": "baseline_mean_input_tokens",
        "mean_realized_output_tokens": "baseline_mean_output_tokens",
        "mean_realized_retention_ratio": "baseline_mean_realized_retention_ratio",
        "mean_retained_performance_ratio": "baseline_mean_retained_performance_ratio",
        "baseline_n_examples": "baseline_comparison_n",
    }
    if baseline_metric_column:
        baseline_merge_columns[baseline_metric_column] = "baseline_comparison_mean_score"
    if baseline_ci_low_column and baseline_ci_low_column in baseline_with_ci.columns:
        baseline_merge_columns[baseline_ci_low_column] = "baseline_comparison_score_ci_low"
    if baseline_ci_high_column and baseline_ci_high_column in baseline_with_ci.columns:
        baseline_merge_columns[baseline_ci_high_column] = "baseline_comparison_score_ci_high"

    baseline_merge = baseline_with_ci[[column for column in ["task", "method"] + list(baseline_merge_columns.keys()) if column in baseline_with_ci.columns]].rename(
        columns=baseline_merge_columns
    )
    final_table = reconciled.merge(
        baseline_merge,
        on=["task", "method", "matched_baseline_ratio"],
        how="left",
        suffixes=("", "_baseline"),
    )

    numeric_columns = [
        "target_ratio",
        "matched_baseline_ratio",
        "n",
        "mean_score",
        "score_ci_low",
        "score_ci_high",
        "mean_realized_ratio",
        "realized_ratio_ci_low",
        "realized_ratio_ci_high",
        "retained_performance_ratio",
        "retained_ratio_ci_low",
        "retained_ratio_ci_high",
        "baseline_mean_score",
        "baseline_n",
        "mean_latency_sec",
        "mean_total_tokens",
        "baseline_comparison_n",
        "baseline_comparison_mean_score",
        "baseline_comparison_score_ci_low",
        "baseline_comparison_score_ci_high",
        "baseline_mean_total_token_cost",
        "baseline_mean_input_tokens",
        "baseline_mean_output_tokens",
        "baseline_mean_realized_retention_ratio",
        "baseline_mean_retained_performance_ratio",
    ]
    for column in numeric_columns:
        if column in final_table.columns:
            final_table[column] = pd.to_numeric(final_table[column], errors="coerce")

    score_metric_candidates = sorted([str(value) for value in final_table["score_metric"].dropna().unique().tolist()]) if "score_metric" in final_table.columns else []
    final_table["compressed_better_than_baseline_bool"] = final_table["compressed_better_than_baseline"].map(maybe_bool)
    final_table["score_summary"] = final_table.apply(
        lambda row: score_text(row.get("mean_score"), row.get("score_ci_low"), row.get("score_ci_high")),
        axis=1,
    )
    final_table["retained_performance_summary"] = final_table.apply(
        lambda row: ratio_text(row.get("retained_performance_ratio"), row.get("retained_ratio_ci_low"), row.get("retained_ratio_ci_high")),
        axis=1,
    )
    final_table["realized_ratio_summary"] = final_table.apply(
        lambda row: ratio_text(row.get("mean_realized_ratio"), row.get("realized_ratio_ci_low"), row.get("realized_ratio_ci_high")),
        axis=1,
    )
    final_table["realized_input_tokens"] = final_table["mean_total_tokens"] * final_table["mean_realized_ratio"]
    final_table["realized_output_tokens"] = final_table["mean_total_tokens"] - final_table["realized_input_tokens"]
    final_table["realized_budget_summary"] = final_table.apply(
        lambda row: token_budget_text(row.get("realized_input_tokens"), row.get("realized_output_tokens"), row.get("mean_total_tokens")),
        axis=1,
    )
    final_table["baseline_comparison_score_summary"] = final_table.apply(
        lambda row: score_text(
            row.get("baseline_comparison_mean_score"),
            row.get("baseline_comparison_score_ci_low"),
            row.get("baseline_comparison_score_ci_high"),
        ),
        axis=1,
    )
    final_table["baseline_budget_summary"] = final_table.apply(
        lambda row: token_budget_text(
            row.get("baseline_mean_input_tokens"),
            row.get("baseline_mean_output_tokens"),
            row.get("baseline_mean_total_token_cost"),
        ),
        axis=1,
    )
    final_table["delta_vs_baseline_score"] = final_table["mean_score"] - final_table["baseline_comparison_mean_score"]
    final_table["delta_vs_baseline_tokens"] = final_table["mean_total_tokens"] - final_table["baseline_mean_total_token_cost"]
    final_table["retained_performance_percent"] = final_table["retained_performance_ratio"].map(percent_text)
    final_table["realized_ratio_percent"] = final_table["mean_realized_ratio"].map(percent_text)
    final_table["matched_baseline_ratio_percent"] = final_table["matched_baseline_ratio"].map(percent_text)

    preferred_columns = [
        "task",
        "density_bucket",
        "method",
        "target_ratio",
        "matched_baseline_ratio",
        "score_metric",
        "n",
        "score_summary",
        "retained_performance_summary",
        "realized_ratio_summary",
        "realized_budget_summary",
        "baseline_comparison_score_summary",
        "baseline_budget_summary",
        "delta_vs_baseline_score",
        "delta_vs_baseline_tokens",
        "compressed_better_than_baseline",
        "baseline_mean_score",
        "baseline_n",
        "mean_latency_sec",
        "mean_total_tokens",
        "source_file",
    ]
    available_columns = [column for column in preferred_columns if column in final_table.columns]
    remaining_columns = [column for column in final_table.columns if column not in available_columns]
    final_table = final_table[available_columns + remaining_columns]
    final_table = final_table.sort_values(["task", "method", "target_ratio", "density_bucket"], kind="stable").reset_index(drop=True)

    metadata = {
        "score_metric_candidates": score_metric_candidates,
        "baseline_ratio_candidates": candidate_ratios,
        "rows": int(final_table.shape[0]),
        "columns": [str(column) for column in final_table.columns],
        "unmatched_baseline_rows": int(final_table["baseline_comparison_mean_score"].isna().sum()) if "baseline_comparison_mean_score" in final_table.columns else int(final_table.shape[0]),
    }
    return final_table, metadata


def build_provenance_lookup(pd: Any, provenance: Any) -> Dict[str, Dict[str, Any]]:
    lookup: Dict[str, Dict[str, Any]] = {}
    expected_columns = [column for column in ["manuscript_id", "status", "artifact_path", "artifact_field", "notes", "delta"] if column in provenance.columns]
    for row in provenance[expected_columns].to_dict("records"):
        manuscript_id = str(row.get("manuscript_id", "")).strip()
        if manuscript_id:
            lookup[manuscript_id] = row
    return lookup


def claim_status_from_row(row: Any) -> Tuple[str, List[str]]:
    reasons: List[str] = []
    better = row.get("compressed_better_than_baseline_bool")
    delta_score = maybe_float(row.get("delta_vs_baseline_score"))
    baseline_score = maybe_float(row.get("baseline_comparison_mean_score"))
    retained_ratio = maybe_float(row.get("retained_performance_ratio"))
    if baseline_score is None:
        reasons.append("no matched compact-baseline score available")
    if better is True and delta_score is not None and delta_score > 0:
        reasons.append("reconciled results show compressed condition outperforming matched baseline")
        return "confirmatory", reasons
    if better is True and (delta_score is None or delta_score <= 0):
        reasons.append("better-than-baseline flag is not supported by merged score delta")
        return "unsupported", reasons
    if better is False:
        reasons.append("reconciled results do not support stronger-than-baseline wording")
    if retained_ratio is not None:
        reasons.append("retained-performance estimate available for descriptive reporting")
        return "descriptive", reasons
    reasons.append("insufficient evidence for confirmatory or descriptive claim")
    return "unsupported", reasons


def build_claim_ledger(pd: Any, final_table: Any, provenance: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    provenance_lookup = build_provenance_lookup(pd, provenance)
    ledger: List[Dict[str, Any]] = []
    grouped = final_table.groupby(["task", "method"], dropna=False)
    for (task, method), group in grouped:
        best_idx = group["retained_performance_ratio"].fillna(-float("inf")).idxmax()
        best_row = group.loc[best_idx]
        status, reasons = claim_status_from_row(best_row)
        manuscript_key = f"{task}.{method}"
        provenance_match = None
        for candidate_key, record in provenance_lookup.items():
            candidate_lower = candidate_key.lower()
            if str(task).lower() in candidate_lower and str(method).lower() in candidate_lower:
                provenance_match = record
                break
        narrowed_claim = (
            f"For {task}, {method} at the evaluated benchmark settings retained "
            f"{percent_text(best_row.get('retained_performance_ratio'))} of uncompressed performance "
            f"at realized retention {percent_text(best_row.get('mean_realized_ratio'))}."
        )
        if status == "confirmatory":
            narrowed_claim += " This comparison is benchmark-conditional and tied to the matched compact baseline."
        elif status == "descriptive":
            narrowed_claim += " This result should be presented as descriptive rather than as a general superiority claim."
        else:
            narrowed_claim = (
                f"Unsupported stronger claim for {task}/{method} narrowed to descriptive benchmark-conditional reporting only."
            )
        ledger.append(
            {
                "claim_id": manuscript_key,
                "task": task,
                "method": method,
                "status": status,
                "claim_text": narrowed_claim,
                "evidence": {
                    "target_ratio": maybe_float(best_row.get("target_ratio")),
                    "density_bucket": best_row.get("density_bucket"),
                    "n": maybe_float(best_row.get("n")),
                    "score_metric": best_row.get("score_metric"),
                    "mean_score": maybe_float(best_row.get("mean_score")),
                    "score_ci_low": maybe_float(best_row.get("score_ci_low")),
                    "score_ci_high": maybe_float(best_row.get("score_ci_high")),
                    "retained_performance_ratio": maybe_float(best_row.get("retained_performance_ratio")),
                    "retained_ratio_ci_low": maybe_float(best_row.get("retained_ratio_ci_low")),
                    "retained_ratio_ci_high": maybe_float(best_row.get("retained_ratio_ci_high")),
                    "mean_realized_ratio": maybe_float(best_row.get("mean_realized_ratio")),
                    "baseline_comparison_mean_score": maybe_float(best_row.get("baseline_comparison_mean_score")),
                    "delta_vs_baseline_score": maybe_float(best_row.get("delta_vs_baseline_score")),
                    "delta_vs_baseline_tokens": maybe_float(best_row.get("delta_vs_baseline_tokens")),
                    "source_file": best_row.get("source_file"),
                },
                "provenance": provenance_match,
                "reason_codes": reasons,
            }
        )
    status_counts = (
        pd.Series([entry["status"] for entry in ledger]).value_counts().sort_index().to_dict() if ledger else {}
    )
    return ledger, {"status_counts": status_counts, "n_claims": len(ledger)}


def build_claim_status_table(pd: Any, ledger: List[Dict[str, Any]]) -> Any:
    rows = []
    for entry in ledger:
        evidence = entry.get("evidence", {})
        rows.append(
            {
                "task": entry.get("task"),
                "method": entry.get("method"),
                "status": entry.get("status"),
                "best_target_ratio": evidence.get("target_ratio"),
                "retained_performance_ratio": evidence.get("retained_performance_ratio"),
                "mean_realized_ratio": evidence.get("mean_realized_ratio"),
                "delta_vs_baseline_score": evidence.get("delta_vs_baseline_score"),
            }
        )
    return pd.DataFrame(rows)


def render_cost_performance_figure(pd: Any, plt: Any, final_table: Any, output_path: Path, savefig_supports_bbox_inches: bool) -> Dict[str, Any]:
    plot_df = final_table.copy()
    plot_df["token_budget"] = pd.to_numeric(plot_df["mean_total_tokens"], errors="coerce")
    plot_df["performance"] = pd.to_numeric(plot_df["mean_score"], errors="coerce")
    plot_df["retained_ratio"] = pd.to_numeric(plot_df["retained_performance_ratio"], errors="coerce")
    plot_df = plot_df.dropna(subset=["token_budget", "performance"])

    method_order = sorted([str(value) for value in plot_df["method"].dropna().unique().tolist()])
    task_order = sorted([str(value) for value in plot_df["task"].dropna().unique().tolist()])
    colors = {
        method: color
        for method, color in zip(
            method_order,
            ["#1b9e77", "#d95f02", "#7570b3", "#66a61e", "#e7298a", "#e6ab02", "#a6761d", "#666666"],
        )
    }
    markers = {"qa": "o", "summarization": "s"}

    fig, ax = plt.subplots(figsize=(10, 6))
    for task in task_order:
        task_df = plot_df[plot_df["task"] == task]
        for method in method_order:
            subset = task_df[task_df["method"] == method].sort_values("token_budget")
            if subset.empty:
                continue
            ax.plot(
                subset["token_budget"],
                subset["performance"],
                color=colors.get(method, "#333333"),
                linewidth=1.4,
                alpha=0.65,
            )
            ax.scatter(
                subset["token_budget"],
                subset["performance"],
                s=55 + 45 * subset["retained_ratio"].fillna(0.0).clip(lower=0.0, upper=2.0),
                color=colors.get(method, "#333333"),
                marker=markers.get(task, "o"),
                alpha=0.85,
                edgecolor="white",
                linewidth=0.6,
                label=f"{task}:{method}",
            )

    ax.set_title("Cost-Performance Tradeoffs Across Reconciled and Baseline-Aligned Conditions")
    ax.set_xlabel("Mean total token cost")
    ax.set_ylabel("Mean task score")
    ax.grid(alpha=0.25, linestyle="--", linewidth=0.6)
    handles, labels = ax.get_legend_handles_labels()
    unique = {}
    for handle, label in zip(handles, labels):
        if label not in unique:
            unique[label] = handle
    ax.legend(unique.values(), unique.keys(), ncol=2, fontsize=8, frameon=False, loc="best")
    fig.tight_layout()
    if savefig_supports_bbox_inches:
        fig.savefig(output_path, dpi=220, bbox_inches="tight")
    else:
        fig.savefig(output_path, dpi=220)
    plt.close(fig)

    return {
        "points_plotted": int(plot_df.shape[0]),
        "methods": method_order,
        "tasks": task_order,
    }


def render_claim_status_figure(pd: Any, plt: Any, claim_status_df: Any, output_path: Path, savefig_supports_bbox_inches: bool) -> Dict[str, Any]:
    if claim_status_df.empty:
        fig, ax = plt.subplots(figsize=(8, 2.5))
        ax.text(0.5, 0.5, "No claim rows available", ha="center", va="center")
        ax.axis("off")
        fig.tight_layout()
        if savefig_supports_bbox_inches:
            fig.savefig(output_path, dpi=220, bbox_inches="tight")
        else:
            fig.savefig(output_path, dpi=220)
        plt.close(fig)
        return {"rows_plotted": 0}

    claim_status_df = claim_status_df.copy()
    claim_status_df["label"] = claim_status_df["task"].astype(str) + " | " + claim_status_df["method"].astype(str)
    status_order = ["confirmatory", "descriptive", "unsupported"]
    status_to_value = {status: index for index, status in enumerate(status_order)}
    claim_status_df["status_value"] = claim_status_df["status"].map(status_to_value).fillna(len(status_order)).astype(float)
    claim_status_df = claim_status_df.sort_values(["task", "status_value", "method"], kind="stable").reset_index(drop=True)

    fig_height = max(3.5, 0.55 * claim_status_df.shape[0] + 1.4)
    fig, ax = plt.subplots(figsize=(10, fig_height))
    color_map = {"confirmatory": "#1b9e77", "descriptive": "#7570b3", "unsupported": "#d95f02"}
    y_positions = list(range(claim_status_df.shape[0]))
    colors = [color_map.get(status, "#999999") for status in claim_status_df["status"]]
    ax.barh(y_positions, [1.0] * len(y_positions), color=colors, alpha=0.9)
    ax.set_yticks(y_positions)
    ax.set_yticklabels(claim_status_df["label"].tolist())
    ax.set_xticks([])
    ax.set_xlim(0, 1.25)
    ax.set_title("Claim Status Audit: Confirmatory vs Descriptive vs Unsupported")
    for idx, row in claim_status_df.iterrows():
        ax.text(
            0.02,
            idx,
            f"{row['status']} | retained={percent_text(row.get('retained_performance_ratio'))} | realized={percent_text(row.get('mean_realized_ratio'))}",
            va="center",
            ha="left",
            fontsize=9,
            color="white" if row["status"] != "descriptive" else "white",
        )
        delta = maybe_float(row.get("delta_vs_baseline_score"))
        if delta is not None:
            ax.text(1.02, idx, f"Δscore={delta:.3f}", va="center", ha="left", fontsize=9)
    ax.invert_yaxis()
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.tight_layout()
    if savefig_supports_bbox_inches:
        fig.savefig(output_path, dpi=220, bbox_inches="tight")
    else:
        fig.savefig(output_path, dpi=220)
    plt.close(fig)
    status_counts = claim_status_df["status"].value_counts().sort_index().to_dict()
    return {"rows_plotted": int(claim_status_df.shape[0]), "status_counts": status_counts}


def write_outputs(pd: Any, final_table: Any, claim_status_df: Any, ledger: List[Dict[str, Any]], output_dir: Path) -> Dict[str, str]:
    final_table_path = output_dir / "final_table_main.csv"
    claim_status_table_path = output_dir / "claim_status_table.csv"
    ledger_path = output_dir / "claim_ledger.json"
    final_table.to_csv(final_table_path, index=False)
    claim_status_df.to_csv(claim_status_table_path, index=False)
    safe_write_json(ledger_path, ledger)
    return {
        "final_table_main_csv": str(final_table_path),
        "claim_status_table_csv": str(claim_status_table_path),
        "claim_ledger_json": str(ledger_path),
    }


def main() -> int:
    output_dir = Path(__file__).resolve().parent
    results_path = output_dir / "results.json"
    status_payload: Dict[str, Any] = {
        "status": "failed",
        "script": str(Path(__file__).resolve()),
        "outputs": {},
        "errors": [],
    }
    try:
        safe_print("[1/6] Inspecting runtime and locating inputs")
        runtime_versions = detect_package_versions(["numpy", "pandas", "matplotlib", "scikit-learn", "torch", "transformers"])
        modules = import_required_modules()
        np = modules["numpy"]
        pd = modules["pandas"]
        plt = modules["pyplot"]
        paths = build_input_paths()
        missing_inputs = check_required_inputs(paths)
        status_payload["runtime"] = {
            "python_executable": sys.executable,
            "python_version": sys.version.split()[0],
            "package_versions": runtime_versions,
        }
        status_payload["inputs"] = {key: str(value) for key, value in paths.items() if isinstance(value, Path)}
        if missing_inputs:
            raise FileNotFoundError("Missing required inputs: " + "; ".join(missing_inputs))

        safe_print("[2/6] Loading artifacts and inspecting schemas")
        provenance = pd.read_csv(paths["provenance_table"])
        reconciled = pd.read_csv(paths["reconciled_main_results"])
        baseline_summary = pd.read_csv(paths["baseline_summary"])
        baseline_eval = pd.read_json(paths["baseline_eval_results"], lines=True)
        schema = {
            "provenance_table": inspect_dataframe_schema(provenance),
            "reconciled_main_results": inspect_dataframe_schema(reconciled),
            "baseline_summary": inspect_dataframe_schema(baseline_summary),
            "baseline_eval_results": inspect_dataframe_schema(baseline_eval),
        }
        status_payload["schema"] = schema

        safe_print("[3/6] Building final synthesis table")
        final_table, final_table_meta = prepare_final_table(pd, np, reconciled, baseline_summary, baseline_eval)
        status_payload["final_table"] = final_table_meta

        safe_print("[4/6] Deriving claim ledger and claim-status table")
        ledger, ledger_meta = build_claim_ledger(pd, final_table, provenance)
        claim_status_df = build_claim_status_table(pd, ledger)
        status_payload["claim_ledger"] = ledger_meta

        safe_print("[5/6] Writing tables and rendering figures")
        output_files = write_outputs(pd, final_table, claim_status_df, ledger, output_dir)
        cost_figure_path = output_dir / "figure_cost_performance.png"
        claim_figure_path = output_dir / "figure_auditability_or_claim_status.png"
        cost_figure_meta = render_cost_performance_figure(
            pd,
            plt,
            final_table,
            cost_figure_path,
            modules["savefig_supports_bbox_inches"],
        )
        claim_figure_meta = render_claim_status_figure(
            pd,
            plt,
            claim_status_df,
            claim_figure_path,
            modules["savefig_supports_bbox_inches"],
        )
        output_files["figure_cost_performance_png"] = str(cost_figure_path)
        output_files["figure_auditability_or_claim_status_png"] = str(claim_figure_path)

        safe_print("[6/6] Finalizing machine-readable summary")
        status_payload["outputs"] = output_files
        status_payload["figures"] = {
            "cost_performance": cost_figure_meta,
            "claim_status": claim_figure_meta,
        }
        status_payload["summary"] = {
            "n_final_rows": int(final_table.shape[0]),
            "n_claims": int(len(ledger)),
            "tasks": sorted([str(value) for value in final_table["task"].dropna().unique().tolist()]) if "task" in final_table.columns else [],
            "methods": sorted([str(value) for value in final_table["method"].dropna().unique().tolist()]) if "method" in final_table.columns else [],
            "descriptive_note": "Claims are narrowed to benchmark-conditional conclusions; non-supported superiority claims are labeled unsupported.",
        }
        status_payload["status"] = "ok"
        safe_write_json(results_path, status_payload)
        safe_print("Completed successfully.")
        safe_print(f"Wrote: {results_path.name}, final_table_main.csv, figure_cost_performance.png, figure_auditability_or_claim_status.png, claim_ledger.json")
        return 0
    except Exception as exc:
        status_payload["errors"].append({"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()})
        safe_write_json(results_path, status_payload)
        safe_print(f"Failed: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())