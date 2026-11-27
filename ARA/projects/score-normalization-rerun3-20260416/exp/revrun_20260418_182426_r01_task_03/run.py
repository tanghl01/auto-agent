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
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def to_builtin(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        val = float(value)
        return val if math.isfinite(val) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if pd.isna(value):
        return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(to_builtin(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def safe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        df = pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    except Exception as exc:
        safe_print(f"[warn] failed to read CSV {path}: {exc}")
        return pd.DataFrame()
    df.columns = [str(col) for col in df.columns]
    return df


def numeric_columns(df: pd.DataFrame, exclude: Iterable[str] = ()) -> list[str]:
    excluded = set(exclude)
    cols: list[str] = []
    for col in df.columns:
        if col in excluded:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            cols.append(col)
    return cols


def find_columns_by_prefix(df: pd.DataFrame, prefixes: Iterable[str]) -> dict[str, list[str]]:
    cols = list(df.columns)
    return {prefix: sorted([col for col in cols if col.startswith(prefix)]) for prefix in prefixes}


def parse_numeric_suffix(column_name: str, prefix: str) -> tuple[int, float, str]:
    suffix = column_name[len(prefix):]
    try:
        return (0, float(suffix), suffix)
    except Exception:
        return (1, float("inf"), suffix)


def sorted_family_columns(df: pd.DataFrame, prefix: str) -> list[str]:
    cols = [col for col in df.columns if col.startswith(prefix)]
    return sorted(cols, key=lambda c: parse_numeric_suffix(c, prefix))


def bootstrap_ci(values: pd.Series, n_boot: int = 2000, seed: int = 13) -> tuple[float | None, float | None]:
    series = pd.to_numeric(values, errors="coerce").dropna()
    if series.empty:
        return None, None
    arr = series.to_numpy(dtype=float)
    if arr.size == 1:
        val = float(arr[0])
        return val, val
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    n = arr.size
    for i in range(n_boot):
        means[i] = float(np.mean(rng.choice(arr, size=n, replace=True)))
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def summarise_numeric(series: pd.Series) -> dict[str, Any]:
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        return {"n": 0, "mean": None, "median": None, "std": None, "ci_low": None, "ci_high": None}
    ci_low, ci_high = bootstrap_ci(numeric)
    return {
        "n": int(numeric.size),
        "mean": float(numeric.mean()),
        "median": float(numeric.median()),
        "std": float(numeric.std(ddof=1)) if numeric.size > 1 else 0.0,
        "ci_low": ci_low,
        "ci_high": ci_high,
    }


def rename_with_prefix(df: pd.DataFrame, prefix: str, preserve: Iterable[str]) -> pd.DataFrame:
    keep = set(preserve)
    mapping = {col: col if col in keep else f"{prefix}{col}" for col in df.columns}
    return df.rename(columns=mapping)


def ensure_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def format_num(value: Any, digits: int = 4) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "NA"
    try:
        return f"{float(value):.{digits}f}"
    except Exception:
        return str(value)


def dataframe_to_latex(df: pd.DataFrame, path: Path, caption: str, label: str) -> None:
    latex = df.to_latex(index=False, escape=True, float_format=lambda x: f"{x:.4f}" if pd.notna(x) else "NA", caption=caption, label=label)
    path.write_text(latex, encoding="utf-8")


def choose_metric_column(df: pd.DataFrame, preferred: list[str], prefixes: list[str] | None = None) -> str | None:
    for col in preferred:
        if col in df.columns:
            return col
    if prefixes:
        for prefix in prefixes:
            matches = sorted_family_columns(df, prefix)
            if matches:
                return matches[0]
    return None


def make_dataset_accounting_table(
    recomputed_metrics: pd.DataFrame,
    threshold_transfer: pd.DataFrame,
    strong_baselines: pd.DataFrame,
    sensitivity_non_neural: pd.DataFrame,
) -> pd.DataFrame:
    id_cols = [col for col in ["dataset_slug", "model_name", "model_family"] if col in recomputed_metrics.columns]
    if id_cols:
        units = recomputed_metrics[id_cols].drop_duplicates()
    else:
        units = pd.DataFrame(columns=["dataset_slug", "model_name", "model_family"])
    if not units.empty:
        units["included_task01"] = True
    if not threshold_transfer.empty:
        tt_keys = [col for col in ["dataset_slug", "model_name", "model_family"] if col in threshold_transfer.columns]
        if tt_keys:
            threshold_units = threshold_transfer[tt_keys].drop_duplicates()
            threshold_units["included_task02_threshold_transfer"] = True
            units = units.merge(threshold_units, on=tt_keys, how="outer")
    if not strong_baselines.empty:
        sb_keys = [col for col in ["dataset_slug", "model_name", "model_family"] if col in strong_baselines.columns]
        if sb_keys:
            sb_units = strong_baselines[sb_keys + [col for col in ["contaminated_calibration_split"] if col in strong_baselines.columns]].drop_duplicates()
            sb_units["included_strong_baseline"] = True
            units = units.merge(sb_units, on=sb_keys, how="outer")
    if "model_family" in units.columns:
        units["neural_family"] = units["model_family"].astype(str).str.contains("neural", case=False, na=False)
    else:
        units["neural_family"] = False
    units["included_non_neural_sensitivity"] = ~units["neural_family"]
    units["exclusion_note"] = np.where(
        units["included_non_neural_sensitivity"],
        "",
        "Excluded from non-neural-only sensitivity summary",
    )
    if not sensitivity_non_neural.empty:
        units["non_neural_sensitivity_available"] = bool(len(sensitivity_non_neural))
    else:
        units["non_neural_sensitivity_available"] = False
    sort_cols = [col for col in ["dataset_slug", "model_name", "model_family"] if col in units.columns]
    if sort_cols:
        units = units.sort_values(sort_cols).reset_index(drop=True)
    return units


def build_primary_summary_table(
    recomputed_metrics: pd.DataFrame,
    strong_baselines: pd.DataFrame,
    threshold_transfer: pd.DataFrame,
    paired_summary: pd.DataFrame,
) -> pd.DataFrame:
    method_rows: list[dict[str, Any]] = []
    if not recomputed_metrics.empty and "method" in recomputed_metrics.columns:
        method_cols = ["method"]
        value_map = {
            "units": None,
            "tie_aware_aurc_mean": choose_metric_column(recomputed_metrics, ["tie_aware_aurc"]),
            "row_sensitive_aurc_mean": choose_metric_column(recomputed_metrics, ["row_sensitive_aurc"]),
            "aurc_delta_tie_minus_row_mean": choose_metric_column(recomputed_metrics, ["aurc_delta_tie_minus_row"]),
            "overall_accuracy_mean": choose_metric_column(recomputed_metrics, ["overall_accuracy"]),
            "tie_fraction_mean": choose_metric_column(recomputed_metrics, ["tie_example_fraction"]),
            "max_tie_group_mean": choose_metric_column(recomputed_metrics, ["max_tie_group_size"]),
        }
        grouped = recomputed_metrics.groupby("method", dropna=False)
        for method, group in grouped:
            row: dict[str, Any] = {"method": method, "source": "task_01"}
            row["units"] = int(len(group))
            for output_name, source_col in value_map.items():
                if output_name == "units":
                    continue
                row[output_name] = float(pd.to_numeric(group[source_col], errors="coerce").mean()) if source_col else None
            ci_low, ci_high = bootstrap_ci(pd.to_numeric(group[value_map["tie_aware_aurc_mean"]], errors="coerce")) if value_map["tie_aware_aurc_mean"] else (None, None)
            row["tie_aware_aurc_ci_low"] = ci_low
            row["tie_aware_aurc_ci_high"] = ci_high
            method_rows.append(row)
    if not strong_baselines.empty and "method" in strong_baselines.columns:
        strong_group = strong_baselines.groupby("method", dropna=False)
        for method, group in strong_group:
            row = {
                "method": method,
                "source": "task_02_strong_baseline",
                "units": int(len(group)),
                "tie_aware_aurc_mean": None,
                "row_sensitive_aurc_mean": None,
                "aurc_delta_tie_minus_row_mean": None,
                "overall_accuracy_mean": None,
                "tie_fraction_mean": None,
                "max_tie_group_mean": None,
                "tie_aware_aurc_ci_low": None,
                "tie_aware_aurc_ci_high": None,
                "fallback_rate": float(pd.to_numeric(group["fallback_used"], errors="coerce").fillna(0).mean()) if "fallback_used" in group.columns else None,
                "contaminated_split_rate": float(pd.to_numeric(group["contaminated_calibration_split"], errors="coerce").fillna(0).mean()) if "contaminated_calibration_split" in group.columns else None,
            }
            method_rows.append(row)
    table = pd.DataFrame(method_rows)
    if table.empty:
        return table
    if not threshold_transfer.empty and "method" in threshold_transfer.columns:
        tt_group = threshold_transfer.groupby("method", dropna=False)
        tt_rows = []
        for method, group in tt_group:
            tt_rows.append(
                {
                    "method": method,
                    "threshold_transfer_mean_abs_cov_error": float(pd.to_numeric(group["absolute_coverage_error"], errors="coerce").mean()) if "absolute_coverage_error" in group.columns else None,
                    "threshold_transfer_mean_test_risk": float(pd.to_numeric(group["test_selective_risk"], errors="coerce").mean()) if "test_selective_risk" in group.columns else None,
                    "threshold_transfer_units": int(len(group)),
                }
            )
        table = table.merge(pd.DataFrame(tt_rows), on="method", how="left")
    if not paired_summary.empty and "method" in paired_summary.columns:
        ps_group = paired_summary.groupby("method", dropna=False).agg(
            paired_rows=("rows", "sum"),
            mean_delta_abs_cov_error=("mean_delta_absolute_coverage_error", "mean"),
            mean_delta_test_selective_risk=("mean_delta_test_selective_risk", "mean"),
        ).reset_index()
        table = table.merge(ps_group, on="method", how="left")
    preferred_order = [
        "method",
        "source",
        "units",
        "tie_aware_aurc_mean",
        "tie_aware_aurc_ci_low",
        "tie_aware_aurc_ci_high",
        "row_sensitive_aurc_mean",
        "aurc_delta_tie_minus_row_mean",
        "overall_accuracy_mean",
        "tie_fraction_mean",
        "max_tie_group_mean",
        "threshold_transfer_mean_abs_cov_error",
        "threshold_transfer_mean_test_risk",
        "paired_rows",
        "mean_delta_abs_cov_error",
        "mean_delta_test_selective_risk",
        "fallback_rate",
        "contaminated_split_rate",
    ]
    existing = [col for col in preferred_order if col in table.columns]
    others = [col for col in table.columns if col not in existing]
    return table[existing + others].sort_values(["source", "method"]).reset_index(drop=True)


def build_paired_aurc_delta_table(recomputed_metrics: pd.DataFrame) -> pd.DataFrame:
    if recomputed_metrics.empty:
        return pd.DataFrame()
    keys = [col for col in ["dataset_slug", "model_name", "model_family"] if col in recomputed_metrics.columns]
    value_col = choose_metric_column(recomputed_metrics, ["tie_aware_aurc", "row_sensitive_aurc", "aurc_delta_tie_minus_row"])
    if not keys or "method" not in recomputed_metrics.columns or "aurc_delta_tie_minus_row" not in recomputed_metrics.columns:
        return pd.DataFrame()
    per_method = []
    for method, group in recomputed_metrics.groupby("method", dropna=False):
        stats = summarise_numeric(group["aurc_delta_tie_minus_row"])
        per_method.append(
            {
                "method": method,
                "units": int(len(group)),
                "mean_aurc_delta_tie_minus_row": stats["mean"],
                "median_aurc_delta_tie_minus_row": stats["median"],
                "ci_low": stats["ci_low"],
                "ci_high": stats["ci_high"],
            }
        )
    return pd.DataFrame(per_method).sort_values("mean_aurc_delta_tie_minus_row", na_position="last").reset_index(drop=True)


def build_claim_summary(
    recomputed_metrics: pd.DataFrame,
    threshold_transfer: pd.DataFrame,
    paired_summary: pd.DataFrame,
    sensitivity_non_neural: pd.DataFrame,
    accounting_table: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []

    tie_delta = summarise_numeric(recomputed_metrics["aurc_delta_tie_minus_row"]) if "aurc_delta_tie_minus_row" in recomputed_metrics.columns else {}
    rows.append(
        {
            "claim_id": "tie_aware_survival",
            "claim_type": "confirmatory",
            "claim_text": "Class-conditional normalization remains competitive after replacing row-sensitive AURC with tie-aware AURC.",
            "supported": bool(
                tie_delta
                and tie_delta.get("mean") is not None
                and abs(tie_delta["mean"]) <= 0.01
                and tie_delta.get("ci_high") is not None
                and abs(tie_delta["ci_high"]) <= 0.02
            ),
            "evidence_metric": "aurc_delta_tie_minus_row",
            "estimate": tie_delta.get("mean"),
            "ci_low": tie_delta.get("ci_low"),
            "ci_high": tie_delta.get("ci_high"),
            "units": tie_delta.get("n", 0),
            "notes": "Support requires small tie-aware minus row-sensitive AURC shift across available dataset-model-method units.",
        }
    )

    tt_error = summarise_numeric(threshold_transfer["absolute_coverage_error"]) if "absolute_coverage_error" in threshold_transfer.columns else {}
    rows.append(
        {
            "claim_id": "threshold_transfer_coverage",
            "claim_type": "confirmatory",
            "claim_text": "Threshold transfer preserves target coverage closely enough to support practical transferability.",
            "supported": bool(
                tt_error
                and tt_error.get("mean") is not None
                and tt_error["mean"] <= 0.03
                and tt_error.get("ci_high") is not None
                and tt_error["ci_high"] <= 0.05
            ),
            "evidence_metric": "absolute_coverage_error",
            "estimate": tt_error.get("mean"),
            "ci_low": tt_error.get("ci_low"),
            "ci_high": tt_error.get("ci_high"),
            "units": tt_error.get("n", 0),
            "notes": "Support is based on absolute deviation between target and achieved test coverage under threshold transfer.",
        }
    )

    paired_delta = summarise_numeric(paired_summary["mean_delta_absolute_coverage_error"]) if "mean_delta_absolute_coverage_error" in paired_summary.columns else {}
    rows.append(
        {
            "claim_id": "threshold_transfer_vs_vector_scaling",
            "claim_type": "descriptive",
            "claim_text": "Coverage-transfer error relative to vector scaling varies by method and target coverage.",
            "supported": paired_delta.get("n", 0) > 0,
            "evidence_metric": "mean_delta_absolute_coverage_error",
            "estimate": paired_delta.get("mean"),
            "ci_low": paired_delta.get("ci_low"),
            "ci_high": paired_delta.get("ci_high"),
            "units": paired_delta.get("n", 0),
            "notes": "Descriptive because the sign differs across methods and targets in the available aggregate summaries.",
        }
    )

    non_neural_rows = int(pd.to_numeric(sensitivity_non_neural.get("rows", pd.Series(dtype=float)), errors="coerce").fillna(0).sum()) if not sensitivity_non_neural.empty else 0
    excluded_neural = int(accounting_table["neural_family"].fillna(False).sum()) if "neural_family" in accounting_table.columns else 0
    rows.append(
        {
            "claim_id": "non_neural_sensitivity_scope",
            "claim_type": "descriptive",
            "claim_text": "Sensitivity-only summaries exclude neural-family conditions.",
            "supported": non_neural_rows > 0 or excluded_neural > 0,
            "evidence_metric": "dataset_accounting",
            "estimate": excluded_neural,
            "ci_low": None,
            "ci_high": None,
            "units": int(len(accounting_table)),
            "notes": "This is a scope statement, not a performance claim.",
        }
    )

    return pd.DataFrame(rows)


def plot_tie_frequency_comparison(tie_frequency: pd.DataFrame, output_path: Path) -> dict[str, Any]:
    if tie_frequency.empty or "method" not in tie_frequency.columns:
        return {"created": False, "reason": "missing tie_frequency_summary or method column"}
    metric_col = choose_metric_column(tie_frequency, ["tie_example_fraction", "unique_score_fraction", "tied_example_count"])
    if metric_col is None:
        return {"created": False, "reason": "no tie-frequency metric column found"}
    summary = tie_frequency.groupby("method", dropna=False)[metric_col].mean().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(10, max(4, 0.35 * len(summary))))
    ax.barh(summary.index.astype(str), summary.values, color="#4C78A8")
    ax.set_xlabel(metric_col.replace("_", " "))
    ax.set_ylabel("Method")
    ax.set_title(f"Tie-Frequency Comparison ({metric_col})")
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)
    return {"created": True, "metric_col": metric_col, "n_methods": int(len(summary))}


def plot_threshold_transfer_coverage_deviation(threshold_transfer: pd.DataFrame, output_path: Path) -> dict[str, Any]:
    if threshold_transfer.empty or "method" not in threshold_transfer.columns:
        return {"created": False, "reason": "missing threshold_transfer_table or method column"}
    target_col = choose_metric_column(threshold_transfer, ["target_coverage"])
    error_col = choose_metric_column(threshold_transfer, ["absolute_coverage_error", "coverage_error"])
    if target_col is None or error_col is None:
        return {"created": False, "reason": "required threshold-transfer columns unavailable"}
    grouped = (
        threshold_transfer.groupby(["method", target_col], dropna=False)[error_col]
        .mean()
        .reset_index()
        .sort_values(["method", target_col])
    )
    fig, ax = plt.subplots(figsize=(9, 5))
    for method, group in grouped.groupby("method", dropna=False):
        ax.plot(group[target_col], group[error_col], marker="o", linewidth=1.8, label=str(method))
    ax.axhline(0.0, color="black", linewidth=1.0, linestyle="--")
    ax.set_xlabel(target_col.replace("_", " "))
    ax.set_ylabel(error_col.replace("_", " "))
    ax.set_title("Threshold-Transfer Coverage Deviation")
    ax.legend(loc="best", fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)
    return {"created": True, "target_col": target_col, "error_col": error_col, "rows": int(len(grouped))}


def plot_paired_aurc_deltas(recomputed_metrics: pd.DataFrame, output_path: Path) -> dict[str, Any]:
    if recomputed_metrics.empty or "method" not in recomputed_metrics.columns or "aurc_delta_tie_minus_row" not in recomputed_metrics.columns:
        return {"created": False, "reason": "missing recomputed_metrics aurc delta columns"}
    grouped = recomputed_metrics.groupby("method", dropna=False)["aurc_delta_tie_minus_row"].agg(["mean", "count"]).reset_index()
    ci_lows: list[float | None] = []
    ci_highs: list[float | None] = []
    for method in grouped["method"]:
        vals = recomputed_metrics.loc[recomputed_metrics["method"] == method, "aurc_delta_tie_minus_row"]
        ci_low, ci_high = bootstrap_ci(vals)
        ci_lows.append(ci_low)
        ci_highs.append(ci_high)
    grouped["ci_low"] = ci_lows
    grouped["ci_high"] = ci_highs
    grouped = grouped.sort_values("mean")
    fig, ax = plt.subplots(figsize=(10, max(4, 0.35 * len(grouped))))
    ypos = np.arange(len(grouped))
    means = grouped["mean"].to_numpy(dtype=float)
    lower = means - grouped["ci_low"].fillna(grouped["mean"]).to_numpy(dtype=float)
    upper = grouped["ci_high"].fillna(grouped["mean"]).to_numpy(dtype=float) - means
    ax.errorbar(means, ypos, xerr=np.vstack([lower, upper]), fmt="o", color="#F58518", ecolor="#666666", capsize=3)
    ax.axvline(0.0, color="black", linestyle="--", linewidth=1.0)
    ax.set_yticks(ypos)
    ax.set_yticklabels(grouped["method"].astype(str))
    ax.set_xlabel("AURC delta: tie-aware minus row-sensitive")
    ax.set_title("Paired AURC Deltas")
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)
    return {"created": True, "methods": int(len(grouped))}


@dataclass
class ArtifactSet:
    project_root: Path
    task_dir: Path
    task01_dir: Path
    task02_dir: Path
    output_dir: Path
    figures_dir: Path


def discover_artifacts() -> ArtifactSet:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    project_root = exp_dir.parent
    task01_dir = exp_dir / "revrun_20260418_182426_r01_task_01"
    task02_dir = exp_dir / "revrun_20260418_182426_r01_task_02"
    figures_dir = task_dir / "figures"
    ensure_directory(figures_dir)
    return ArtifactSet(
        project_root=project_root,
        task_dir=task_dir,
        task01_dir=task01_dir,
        task02_dir=task02_dir,
        output_dir=task_dir,
        figures_dir=figures_dir,
    )


def save_outputs(
    artifacts: ArtifactSet,
    primary_summary: pd.DataFrame,
    aurc_delta_table: pd.DataFrame,
    claim_summary: pd.DataFrame,
    accounting_table: pd.DataFrame,
) -> None:
    primary_csv = artifacts.output_dir / "primary_metrics_summary.csv"
    primary_tex = artifacts.output_dir / "primary_metrics_summary.tex"
    primary_summary.to_csv(primary_csv, index=False)
    dataframe_to_latex(primary_summary, primary_tex, "Primary metrics across methods", "tab:primary-metrics")

    aurc_csv = artifacts.output_dir / "paired_aurc_delta_summary.csv"
    aurc_tex = artifacts.output_dir / "paired_aurc_delta_summary.tex"
    aurc_delta_table.to_csv(aurc_csv, index=False)
    dataframe_to_latex(aurc_delta_table, aurc_tex, "Paired AURC deltas by method", "tab:paired-aurc")

    claim_csv = artifacts.output_dir / "manuscript_claim_summary.csv"
    claim_json = artifacts.output_dir / "manuscript_claim_summary.json"
    claim_summary.to_csv(claim_csv, index=False)
    write_json(claim_json, claim_summary.to_dict(orient="records"))

    accounting_csv = artifacts.output_dir / "dataset_accounting_table.csv"
    accounting_tex = artifacts.output_dir / "dataset_accounting_table.tex"
    accounting_table.to_csv(accounting_csv, index=False)
    dataframe_to_latex(accounting_table, accounting_tex, "Dataset-model accounting and exclusions", "tab:dataset-accounting")


def main() -> None:
    artifacts = discover_artifacts()
    safe_print(f"[info] task_dir={artifacts.task_dir}")
    safe_print(f"[info] project_root={artifacts.project_root}")

    task01_files = {
        "recomputed_metrics": artifacts.task01_dir / "recomputed_metrics.csv",
        "method_summary": artifacts.task01_dir / "method_summary.csv",
        "tie_frequency_summary": artifacts.task01_dir / "tie_frequency_summary.csv",
        "tie_aware_threshold_metrics": artifacts.task01_dir / "tie_aware_threshold_metrics.csv",
        "mechanism_diagnostics": artifacts.task01_dir / "mechanism_diagnostics.csv",
    }
    task02_files = {
        "strong_baseline_results": artifacts.task02_dir / "strong_baseline_results.csv",
        "threshold_transfer_table": artifacts.task02_dir / "threshold_transfer_table.csv",
        "paired_comparison_table": artifacts.task02_dir / "paired_comparison_table.csv",
        "paired_comparison_summary": artifacts.task02_dir / "paired_comparison_summary.csv",
        "calibration_failures": artifacts.task02_dir / "calibration_failures.csv",
        "sensitivity_non_neural_summary": artifacts.task02_dir / "sensitivity_non_neural_summary.csv",
        "artifact_schema_summary": artifacts.task02_dir / "artifact_schema_summary.csv",
    }

    safe_print("[info] loading artifacts")
    recomputed_metrics = safe_read_csv(task01_files["recomputed_metrics"])
    method_summary = safe_read_csv(task01_files["method_summary"])
    tie_frequency_summary = safe_read_csv(task01_files["tie_frequency_summary"])
    tie_threshold_metrics = safe_read_csv(task01_files["tie_aware_threshold_metrics"])
    mechanism_diagnostics = safe_read_csv(task01_files["mechanism_diagnostics"])
    strong_baseline_results = safe_read_csv(task02_files["strong_baseline_results"])
    threshold_transfer_table = safe_read_csv(task02_files["threshold_transfer_table"])
    paired_comparison_table = safe_read_csv(task02_files["paired_comparison_table"])
    paired_comparison_summary = safe_read_csv(task02_files["paired_comparison_summary"])
    calibration_failures = safe_read_csv(task02_files["calibration_failures"])
    sensitivity_non_neural_summary = safe_read_csv(task02_files["sensitivity_non_neural_summary"])
    task02_schema = safe_read_csv(task02_files["artifact_schema_summary"])

    safe_print("[info] discovering metric families")
    schema_report = {
        "recomputed_metrics_columns": list(recomputed_metrics.columns),
        "method_summary_columns": list(method_summary.columns),
        "threshold_transfer_columns": list(threshold_transfer_table.columns),
        "paired_summary_columns": list(paired_comparison_summary.columns),
        "recomputed_metric_families": find_columns_by_prefix(
            recomputed_metrics,
            ["risk_at_cov_", "coverage_at_cov_", "threshold_at_cov_", "coverage_at_risk_", "risk_at_risk_", "threshold_at_risk_"],
        ),
        "method_summary_metric_families": find_columns_by_prefix(
            method_summary,
            ["mean_risk_at_cov_", "mean_coverage_at_cov_", "mean_threshold_at_cov_", "mean_coverage_at_risk_", "mean_risk_at_risk_", "mean_threshold_at_risk_"],
        ),
    }
    write_json(artifacts.output_dir / "schema_report.json", schema_report)

    safe_print("[info] building publication tables")
    primary_summary = build_primary_summary_table(
        recomputed_metrics=recomputed_metrics,
        strong_baselines=strong_baseline_results,
        threshold_transfer=threshold_transfer_table,
        paired_summary=paired_comparison_summary,
    )
    aurc_delta_table = build_paired_aurc_delta_table(recomputed_metrics)
    accounting_table = make_dataset_accounting_table(
        recomputed_metrics=recomputed_metrics,
        threshold_transfer=threshold_transfer_table,
        strong_baselines=strong_baseline_results,
        sensitivity_non_neural=sensitivity_non_neural_summary,
    )
    claim_summary = build_claim_summary(
        recomputed_metrics=recomputed_metrics,
        threshold_transfer=threshold_transfer_table,
        paired_summary=paired_comparison_summary,
        sensitivity_non_neural=sensitivity_non_neural_summary,
        accounting_table=accounting_table,
    )

    save_outputs(artifacts, primary_summary, aurc_delta_table, claim_summary, accounting_table)

    safe_print("[info] rendering figures")
    figures = {
        "tie_frequency_comparison": plot_tie_frequency_comparison(
            tie_frequency_summary, artifacts.figures_dir / "tie_frequency_comparison.png"
        ),
        "threshold_transfer_coverage_deviation": plot_threshold_transfer_coverage_deviation(
            threshold_transfer_table, artifacts.figures_dir / "threshold_transfer_coverage_deviation.png"
        ),
        "paired_aurc_deltas": plot_paired_aurc_deltas(
            recomputed_metrics, artifacts.figures_dir / "paired_aurc_deltas.png"
        ),
    }

    key_metrics = {
        "tie_aware_aurc_mean": float(pd.to_numeric(recomputed_metrics["tie_aware_aurc"], errors="coerce").mean()) if "tie_aware_aurc" in recomputed_metrics.columns else None,
        "row_sensitive_aurc_mean": float(pd.to_numeric(recomputed_metrics["row_sensitive_aurc"], errors="coerce").mean()) if "row_sensitive_aurc" in recomputed_metrics.columns else None,
        "aurc_delta_tie_minus_row_mean": float(pd.to_numeric(recomputed_metrics["aurc_delta_tie_minus_row"], errors="coerce").mean()) if "aurc_delta_tie_minus_row" in recomputed_metrics.columns else None,
        "threshold_transfer_mean_abs_coverage_error": float(pd.to_numeric(threshold_transfer_table["absolute_coverage_error"], errors="coerce").mean()) if "absolute_coverage_error" in threshold_transfer_table.columns else None,
        "threshold_transfer_mean_test_selective_risk": float(pd.to_numeric(threshold_transfer_table["test_selective_risk"], errors="coerce").mean()) if "test_selective_risk" in threshold_transfer_table.columns else None,
        "calibration_failures_rows": int(len(calibration_failures)),
        "dataset_model_units": int(len(accounting_table)),
        "confirmatory_supported_count": int(pd.to_numeric(claim_summary["supported"], errors="coerce").fillna(False).astype(bool)[claim_summary["claim_type"] == "confirmatory"].sum()) if not claim_summary.empty else 0,
        "confirmatory_total_count": int((claim_summary["claim_type"] == "confirmatory").sum()) if "claim_type" in claim_summary.columns else 0,
    }

    results = {
        "status": "ok",
        "timestamp_utc": utc_now(),
        "task_dir": str(artifacts.task_dir),
        "project_root": str(artifacts.project_root),
        "inputs": {
            "task01_dir": str(artifacts.task01_dir),
            "task02_dir": str(artifacts.task02_dir),
        },
        "row_counts": {
            "recomputed_metrics": int(len(recomputed_metrics)),
            "method_summary": int(len(method_summary)),
            "tie_frequency_summary": int(len(tie_frequency_summary)),
            "tie_aware_threshold_metrics": int(len(tie_threshold_metrics)),
            "mechanism_diagnostics": int(len(mechanism_diagnostics)),
            "strong_baseline_results": int(len(strong_baseline_results)),
            "threshold_transfer_table": int(len(threshold_transfer_table)),
            "paired_comparison_table": int(len(paired_comparison_table)),
            "paired_comparison_summary": int(len(paired_comparison_summary)),
            "calibration_failures": int(len(calibration_failures)),
            "sensitivity_non_neural_summary": int(len(sensitivity_non_neural_summary)),
            "task02_schema": int(len(task02_schema)),
        },
        "key_metrics": key_metrics,
        "outputs": {
            "primary_metrics_summary_csv": str(artifacts.output_dir / "primary_metrics_summary.csv"),
            "primary_metrics_summary_tex": str(artifacts.output_dir / "primary_metrics_summary.tex"),
            "paired_aurc_delta_summary_csv": str(artifacts.output_dir / "paired_aurc_delta_summary.csv"),
            "paired_aurc_delta_summary_tex": str(artifacts.output_dir / "paired_aurc_delta_summary.tex"),
            "manuscript_claim_summary_csv": str(artifacts.output_dir / "manuscript_claim_summary.csv"),
            "manuscript_claim_summary_json": str(artifacts.output_dir / "manuscript_claim_summary.json"),
            "dataset_accounting_table_csv": str(artifacts.output_dir / "dataset_accounting_table.csv"),
            "dataset_accounting_table_tex": str(artifacts.output_dir / "dataset_accounting_table.tex"),
            "schema_report_json": str(artifacts.output_dir / "schema_report.json"),
            "figures": {name: str(artifacts.figures_dir / f"{name}.png") for name in figures},
        },
        "figure_status": figures,
        "supported_claims": claim_summary.to_dict(orient="records"),
    }
    write_json(artifacts.output_dir / "results.json", results)
    safe_print("[done] wrote results.json and publication artifacts")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "timestamp_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise