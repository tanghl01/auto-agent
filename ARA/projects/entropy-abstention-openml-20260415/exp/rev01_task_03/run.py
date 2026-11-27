#!/usr/bin/env python3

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

import csv
import json
import math
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
except Exception as exc:  # pragma: no cover
    raise RuntimeError(f"Required scientific packages are unavailable: {exc}") from exc

_ORIG_PRINT = print
_PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIG_PRINT(*args, **kwargs)
    except (BrokenPipeError, OSError):
        _PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
        return value if math.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (set, tuple)):
        return list(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def find_repo_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    if "projects" in resolved.parts:
        idx = resolved.parts.index("projects")
        if idx > 0:
            return Path(*resolved.parts[:idx])
    return resolved.parent


def find_task_dir(base_root: Path, preferred_names: Sequence[str]) -> Path:
    for name in preferred_names:
        candidate = base_root / name
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Could not find any of: {', '.join(preferred_names)} under {base_root}")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def normalize_key(value: Any) -> str:
    return str(value).strip()


def select_numeric_metric(df: pd.DataFrame, preferred: Optional[str], candidates: Sequence[str]) -> Optional[str]:
    if preferred and preferred in df.columns:
        return preferred
    for candidate in candidates:
        if candidate in df.columns:
            return candidate
    return None


def columns_by_prefix(df: pd.DataFrame, prefix: str) -> List[str]:
    cols = [c for c in df.columns if c.startswith(prefix)]
    def sort_key(name: str) -> Tuple[float, str]:
        tail = name[len(prefix):]
        try:
            return (float(tail.split("_")[-1]), name)
        except Exception:
            try:
                return (float(tail), name)
            except Exception:
                return (math.inf, name)
    return sorted(cols, key=sort_key)


def wilcoxon_signed_rank(values: Sequence[float]) -> Dict[str, Any]:
    x = np.asarray([float(v) for v in values if pd.notna(v) and abs(float(v)) > 1e-12], dtype=float)
    n = int(x.size)
    if n == 0:
        return {"n": 0, "w_plus": None, "w_minus": None, "w_stat": None, "z": None, "p_value": None, "effect_size_r": None, "rank_biserial": None, "median_delta": None, "mean_delta": None, "improvement_rate": None}
    abs_x = np.abs(x)
    order = np.argsort(abs_x, kind="mergesort")
    ranks = np.zeros(n, dtype=float)
    i = 0
    rank = 1.0
    while i < n:
        j = i
        while j + 1 < n and abs_x[order[j + 1]] == abs_x[order[i]]:
            j += 1
        avg_rank = (rank + rank + (j - i)) / 2.0
        ranks[order[i : j + 1]] = avg_rank
        rank += (j - i + 1)
        i = j + 1
    w_plus = float(ranks[x > 0].sum())
    w_minus = float(ranks[x < 0].sum())
    w_stat = min(w_plus, w_minus)
    mu = n * (n + 1) / 4.0
    sigma = math.sqrt(n * (n + 1) * (2 * n + 1) / 24.0) or 1.0
    z = (abs(w_plus - mu) - 0.5) / sigma
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    effect_size_r = abs(z) / math.sqrt(n)
    denom = n * (n + 1) / 2.0
    rank_biserial = (w_plus - w_minus) / denom if denom else None
    return {
        "n": n,
        "w_plus": w_plus,
        "w_minus": w_minus,
        "w_stat": w_stat,
        "z": float(z),
        "p_value": float(p_value),
        "effect_size_r": float(effect_size_r),
        "rank_biserial": float(rank_biserial) if rank_biserial is not None else None,
        "median_delta": float(np.median(x)),
        "mean_delta": float(np.mean(x)),
        "improvement_rate": float((x > 0).mean()),
    }


def holm_correction(rows: List[Dict[str, Any]], p_key: str = "p_value") -> List[Dict[str, Any]]:
    valid = [(i, float(r[p_key])) for i, r in enumerate(rows) if r.get(p_key) is not None and pd.notna(r.get(p_key))]
    m = len(valid)
    if m == 0:
        for row in rows:
            row["p_value_holm"] = None
            row["reject_holm_0.05"] = None
        return rows
    ordered = sorted(valid, key=lambda t: t[1])
    adjusted = [None] * m
    running_max = 0.0
    for rank, (idx, p) in enumerate(ordered, start=1):
        adj = min(1.0, (m - rank + 1) * p)
        running_max = max(running_max, adj)
        adjusted[rank - 1] = (idx, running_max)
    mapped = {idx: adj for idx, adj in adjusted}
    for i, row in enumerate(rows):
        adj = mapped.get(i)
        row["p_value_holm"] = adj
        row["reject_holm_0.05"] = bool(adj is not None and adj < 0.05)
    return rows


def safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def save_table(df: pd.DataFrame, csv_path: Path, tex_path: Path) -> None:
    df.to_csv(csv_path, index=False)
    if df.empty:
        tex_path.write_text("", encoding="utf-8")
    else:
        tex_path.write_text(df.to_latex(index=False, float_format=lambda x: f"{x:.6g}" if pd.notna(x) else ""), encoding="utf-8")


def plot_grouped_bar(df: pd.DataFrame, metric: str, title: str, out: Path, value_col: str = "mean_delta_aurc") -> None:
    pivot = df.pivot(index="dataset_slug", columns="calibration_method", values=value_col).sort_index()
    if pivot.empty:
        return
    ax = pivot.plot(kind="bar", figsize=(12, 5), width=0.85)
    ax.axhline(0, color="black", lw=1)
    ax.set_title(title)
    ax.set_xlabel("Dataset")
    ax.set_ylabel(metric)
    ax.legend(frameon=False, ncol=min(3, len(pivot.columns)))
    plt.tight_layout()
    plt.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()


def plot_forest(summary: pd.DataFrame, out: Path) -> None:
    if summary.empty:
        return
    fig, ax = plt.subplots(figsize=(9, max(4, 0.28 * len(summary))))
    methods = list(summary["calibration_method"])
    means = summary["mean_delta_aurc"].astype(float).to_numpy()
    err = summary.get("ci95_half_width", pd.Series([0.0] * len(summary))).astype(float).to_numpy()
    y = np.arange(len(summary))
    ax.errorbar(means, y, xerr=err, fmt="o", color="#1f77b4", ecolor="#9aa0a6", capsize=3)
    ax.axvline(0, color="black", lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels(methods)
    ax.set_xlabel("Mean delta AURC")
    ax.set_title("Forest plot: calibration methods")
    plt.tight_layout()
    plt.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()


def plot_sensitivity(curve_df: pd.DataFrame, out: Path) -> None:
    if curve_df.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 5))
    for method, g in curve_df.groupby("calibration_method"):
        g = g.sort_values("coverage")
        ax.plot(g["coverage"], g["risk"], marker="o", label=method)
    ax.set_xlabel("Coverage")
    ax.set_ylabel("Selective risk")
    ax.set_title("Risk-coverage sensitivity")
    ax.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()


def ci95_half_width(values: Sequence[float]) -> float:
    x = np.asarray([float(v) for v in values if pd.notna(v)], dtype=float)
    if x.size <= 1:
        return 0.0
    return 1.96 * float(x.std(ddof=1)) / math.sqrt(float(x.size))


def main() -> None:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    repo_root = find_repo_root(script_path)
    safe_print(f"Script directory: {out_dir}")
    safe_print(f"Derived repo root: {repo_root}")

    task_02_dir = find_task_dir(out_dir.parent, ["task_02", "rev01_task_02"])
    task_01_dir = find_task_dir(out_dir.parent, ["task_01", "rev01_task_01"])
    task_06_dir = out_dir.parent / "task_06"

    safe_print(f"Using task_01: {task_01_dir}")
    safe_print(f"Using task_02: {task_02_dir}")
    if task_06_dir.exists():
        safe_print(f"Using task_06 for reference: {task_06_dir}")

    manifest = load_json(task_01_dir / "datasets" / "manifest.json")
    task02_results = load_json(task_02_dir / "results.json")
    task06_results = load_json(task_06_dir / "results.json") if (task_06_dir / "results.json").exists() else {}

    paired_path = task_06_dir / "tables" / "paired_entropy_deltas.csv"
    if not paired_path.exists():
        raise FileNotFoundError(f"Missing paired metrics table: {paired_path}")
    paired = read_csv(paired_path)
    if paired.empty:
        raise RuntimeError("paired_entropy_deltas.csv is empty")

    key_cols = [c for c in ["dataset_slug", "model_name", "calibration_method", "model_family"] if c in paired.columns]
    missing = [c for c in ["dataset_slug", "model_name", "calibration_method"] if c not in paired.columns]
    if missing:
        raise KeyError(f"Required key columns missing from paired table: {missing}")

    risk_cols = columns_by_prefix(paired, "risk_at_cov_")
    cov_cols = columns_by_prefix(paired, "coverage_at_risk_")
    delta_cols = columns_by_prefix(paired, "delta_")

    selected_risk_col = select_numeric_metric(paired, "risk_at_cov_0.90", risk_cols)
    if selected_risk_col is None:
        selected_risk_col = select_numeric_metric(paired, None, risk_cols)
    if selected_risk_col:
        safe_print(f"Selected risk column: {selected_risk_col}")
    else:
        safe_print("No risk_at_cov_* column found; risk-target analyses will be skipped")

    # Per-dataset, per-method summary.
    method_metrics = ["delta_aurc", "delta_ece", "delta_nll", "delta_error_auroc", "delta_error_auprc"]
    if selected_risk_col and f"delta_{selected_risk_col}" in paired.columns:
        method_metrics.append(f"delta_{selected_risk_col}")
    dataset_rows: List[Dict[str, Any]] = []
    for (dataset_slug, method), g in paired.groupby(["dataset_slug", "calibration_method"], sort=True):
        row: Dict[str, Any] = {
            "dataset_slug": dataset_slug,
            "calibration_method": method,
            "n_pairs": int(len(g)),
            "n_models": int(g["model_name"].nunique()) if "model_name" in g.columns else None,
            "n_families": int(g["model_family"].nunique()) if "model_family" in g.columns else None,
        }
        for metric in method_metrics:
            if metric in g.columns:
                row[f"mean_{metric}"] = float(g[metric].mean())
                row[f"median_{metric}"] = float(g[metric].median())
        row["share_selective_improved"] = float(g["selective_improved"].mean()) if "selective_improved" in g.columns else None
        row["share_calibration_only_signature"] = float(g["calibration_only_signature"].mean()) if "calibration_only_signature" in g.columns else None
        row["share_ranking_driven_signature"] = float(g["ranking_driven_signature"].mean()) if "ranking_driven_signature" in g.columns else None
        dataset_rows.append(row)
    dataset_summary = pd.DataFrame(dataset_rows).sort_values(["dataset_slug", "calibration_method"]).reset_index(drop=True)

    # Per-model, per-method summary.
    model_rows: List[Dict[str, Any]] = []
    for (model_name, method), g in paired.groupby(["model_name", "calibration_method"], sort=True):
        row = {
            "model_name": model_name,
            "calibration_method": method,
            "n_pairs": int(len(g)),
            "n_datasets": int(g["dataset_slug"].nunique()) if "dataset_slug" in g.columns else None,
            "n_families": int(g["model_family"].nunique()) if "model_family" in g.columns else None,
        }
        for metric in method_metrics:
            if metric in g.columns:
                row[f"mean_{metric}"] = float(g[metric].mean())
                row[f"median_{metric}"] = float(g[metric].median())
        row["share_selective_improved"] = float(g["selective_improved"].mean()) if "selective_improved" in g.columns else None
        model_rows.append(row)
    model_summary = pd.DataFrame(model_rows).sort_values(["model_name", "calibration_method"]).reset_index(drop=True)

    # Overall summaries from available metric families.
    overall_rows: List[Dict[str, Any]] = []
    for method, g in paired.groupby("calibration_method", sort=True):
        row = {"calibration_method": method, "n_pairs": int(len(g)), "n_datasets": int(g["dataset_slug"].nunique()), "n_models": int(g["model_name"].nunique())}
        for metric in method_metrics:
            if metric in g.columns:
                row[f"mean_{metric}"] = float(g[metric].mean())
                row[f"median_{metric}"] = float(g[metric].median())
        row["share_selective_improved"] = float(g["selective_improved"].mean()) if "selective_improved" in g.columns else None
        row["share_calibration_only_signature"] = float(g["calibration_only_signature"].mean()) if "calibration_only_signature" in g.columns else None
        row["share_ranking_driven_signature"] = float(g["ranking_driven_signature"].mean()) if "ranking_driven_signature" in g.columns else None
        row["ci95_half_width_delta_aurc"] = ci95_half_width(g["delta_aurc"]) if "delta_aurc" in g.columns else None
        overall_rows.append(row)
    overall_summary = pd.DataFrame(overall_rows)
    if not overall_summary.empty and "mean_delta_aurc" in overall_summary.columns:
        overall_summary = overall_summary.sort_values("mean_delta_aurc").reset_index(drop=True)
    elif not overall_summary.empty:
        overall_summary = overall_summary.sort_values("calibration_method").reset_index(drop=True)

    # Statistical tests: method vs raw on available delta metrics, plus method-vs-method paired comparisons on delta_aurc.
    stat_rows: List[Dict[str, Any]] = []
    for method, g in paired.groupby("calibration_method", sort=True):
        for metric in [m for m in ["delta_aurc", "delta_ece", "delta_nll", "delta_error_auroc", "delta_error_auprc"] if m in g.columns]:
            test = wilcoxon_signed_rank(g[metric].tolist())
            stat_rows.append({
                "comparison_type": "method_vs_raw",
                "group_name": method,
                "metric": metric,
                **test,
            })

    # Pairwise method comparisons on delta_aurc.
    if "delta_aurc" in paired.columns:
        pivot = paired.pivot_table(index=["dataset_slug", "model_name"], columns="calibration_method", values="delta_aurc", aggfunc="mean")
        methods = [c for c in pivot.columns if c in paired["calibration_method"].unique()]
        for i in range(len(methods)):
            for j in range(i + 1, len(methods)):
                a, b = methods[i], methods[j]
                diff = (pivot[a] - pivot[b]).dropna().tolist()
                test = wilcoxon_signed_rank(diff)
                stat_rows.append({
                    "comparison_type": "method_vs_method",
                    "group_name": f"{a} - {b}",
                    "metric": "delta_aurc",
                    **test,
                })

    corrected = holm_correction(stat_rows, "p_value")
    stat_df = pd.DataFrame(corrected)
    if not stat_df.empty:
        stat_df = stat_df.sort_values(["comparison_type", "metric", "p_value"], na_position="last").reset_index(drop=True)

    # Sensitivity curves, discovered dynamically by coverage/risk prefix.
    sensitivity_rows: List[Dict[str, Any]] = []
    if risk_cols and cov_cols:
        for method, g in paired.groupby("calibration_method", sort=True):
            for risk_col in risk_cols:
                suffix = risk_col[len("risk_at_cov_"):]
                cov_col = f"achieved_cov_{suffix}"
                if cov_col not in g.columns:
                    continue
                val = float(g[risk_col].mean())
                cov_val = float(suffix)
                sensitivity_rows.append({"calibration_method": method, "coverage": cov_val, "risk": val, "metric": risk_col})
        sensitivity_df = pd.DataFrame(sensitivity_rows)
    else:
        sensitivity_df = pd.DataFrame()

    # LaTeX-ready exports.
    safe_mkdir(out_dir / "tables")
    safe_mkdir(out_dir / "figures")

    dataset_csv = out_dir / "final_dataset_summary.csv"
    dataset_tex = out_dir / "final_dataset_summary.tex"
    model_csv = out_dir / "final_model_summary.csv"
    model_tex = out_dir / "final_model_summary.tex"
    overall_csv = out_dir / "final_method_summary.csv"
    overall_tex = out_dir / "final_method_summary.tex"
    stat_csv = out_dir / "final_statistical_tests.csv"
    stat_tex = out_dir / "final_statistical_tests.tex"
    sensitivity_csv = out_dir / "final_sensitivity_curves.csv"
    sensitivity_tex = out_dir / "final_sensitivity_curves.tex"

    save_table(dataset_summary, dataset_csv, dataset_tex)
    save_table(model_summary, model_csv, model_tex)
    save_table(overall_summary, overall_csv, overall_tex)
    save_table(stat_df, stat_csv, stat_tex)
    if not sensitivity_df.empty:
        save_table(sensitivity_df, sensitivity_csv, sensitivity_tex)
    else:
        sensitivity_csv.write_text("", encoding="utf-8")
        sensitivity_tex.write_text("", encoding="utf-8")

    # Consistent plots.
    if not dataset_summary.empty and "mean_delta_aurc" in dataset_summary.columns:
        plot_grouped_bar(dataset_summary, "Mean delta AURC", "Per-dataset mean delta AURC", out_dir / "figure_dataset_grouped_bars.png")
    if not overall_summary.empty:
        plot_forest(overall_summary, out_dir / "figure_method_forest.png")
    if not sensitivity_df.empty:
        plot_sensitivity(sensitivity_df, out_dir / "figure_sensitivity_curves.png")

    # Short machine-readable conclusion summary.
    best_method = None
    if "mean_delta_aurc" in overall_summary.columns and not overall_summary.empty:
        best_method = str(overall_summary.sort_values("mean_delta_aurc").iloc[0]["calibration_method"])
    best_stat = None
    if not stat_df.empty:
        method_vs_raw = stat_df[stat_df["comparison_type"] == "method_vs_raw"]
        if not method_vs_raw.empty:
            best_stat = method_vs_raw.sort_values("p_value_holm").iloc[0].to_dict()

    conclusion = {
        "robustness": {
            "best_method_by_mean_delta_aurc": best_method,
            "overall_method_summary": overall_summary.to_dict("records"),
        },
        "mechanism": {
            "calibration_only_share": float(task06_results.get("operational_signature", {}).get("calibration_only_share_of_selective_improvements")) if task06_results else None,
            "selected_risk_column": selected_risk_col,
        },
        "heterogeneity": {
            "dataset_count": int(dataset_summary["dataset_slug"].nunique()) if not dataset_summary.empty else 0,
            "model_count": int(model_summary["model_name"].nunique()) if not model_summary.empty else 0,
            "model_families": sorted([str(x) for x in paired["model_family"].dropna().unique().tolist()]) if "model_family" in paired.columns else [],
        },
        "best_statistical_test": best_stat,
        "available_metric_columns": {
            "risk_at_cov": risk_cols,
            "coverage_at_risk": cov_cols,
            "delta": delta_cols,
        },
    }

    result = {
        "status": "success",
        "project_root": str(repo_root),
        "task_01_dir": str(task_01_dir),
        "task_02_dir": str(task_02_dir),
        "task_06_dir": str(task_06_dir) if task_06_dir.exists() else None,
        "manifest_datasets": len(manifest.get("datasets", [])) if isinstance(manifest, dict) else None,
        "dataset_summary_csv": str(dataset_csv),
        "model_summary_csv": str(model_csv),
        "method_summary_csv": str(overall_csv),
        "statistical_tests_csv": str(stat_csv),
        "sensitivity_csv": str(sensitivity_csv),
        "figures": {
            "dataset_grouped_bars": str(out_dir / "figure_dataset_grouped_bars.png"),
            "method_forest": str(out_dir / "figure_method_forest.png"),
            "sensitivity_curves": str(out_dir / "figure_sensitivity_curves.png"),
        },
        "conclusion_summary": conclusion,
        "tables": {
            "dataset_summary": dataset_summary.to_dict("records"),
            "model_summary": model_summary.to_dict("records"),
            "method_summary": overall_summary.to_dict("records"),
            "statistical_tests": stat_df.to_dict("records"),
        },
    }
    write_json(out_dir / "results.json", result)
    safe_print(f"Wrote results.json and {len(stat_df)} statistical test rows")
    safe_print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        payload = {"status": "error", "error": str(exc), "traceback": traceback.format_exc()}
        try:
            write_json(Path(__file__).resolve().parent / "results.json", payload)
        except Exception:
            pass
        safe_print(json.dumps(payload, default=json_default))
        sys.exit(1)