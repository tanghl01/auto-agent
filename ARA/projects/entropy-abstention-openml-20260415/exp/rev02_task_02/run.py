#!/usr/bin/env python3
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

PRINT_OK = True
LOWER_IS_BETTER = {"aurc", "eaurc", "risk_at_cov_0.90"}
HIGHER_IS_BETTER = {"error_auprc"}
PAIRWISE_METRICS = ["aurc", "eaurc", "risk_at_cov_0.90", "error_auprc"]
SCORE_ORDER = ["entropy", "max_probability", "top2_margin"]


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_OK
    if not PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): json_default(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_default(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=json_default) + "\n", encoding="utf-8")


def mean(values: Iterable[float]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(sum(clean) / len(clean))


def median(values: Iterable[float]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(np.median(np.asarray(clean, dtype=np.float64)))


def bootstrap_mean_ci(values: Sequence[float], reps: int = 2000, seed: int = 0) -> Dict[str, Any]:
    arr = np.asarray([float(v) for v in values if math.isfinite(float(v))], dtype=np.float64)
    if arr.size == 0:
        return {"mean": None, "ci95_low": None, "ci95_high": None, "ci95_half_width": None}
    if arr.size == 1:
        val = float(arr[0])
        return {"mean": val, "ci95_low": val, "ci95_high": val, "ci95_half_width": 0.0}
    rng = np.random.default_rng(seed)
    samples = rng.choice(arr, size=(reps, arr.size), replace=True)
    means = samples.mean(axis=1)
    low = float(np.quantile(means, 0.025))
    high = float(np.quantile(means, 0.975))
    center = float(arr.mean())
    return {
        "mean": center,
        "ci95_low": low,
        "ci95_high": high,
        "ci95_half_width": float((high - low) / 2.0),
    }


def holm_adjust(records: List[Dict[str, Any]], p_key: str = "p_value", out_key: str = "p_value_holm") -> None:
    indexed: List[Tuple[int, float]] = []
    for idx, row in enumerate(records):
        value = row.get(p_key)
        if value is None:
            continue
        numeric = float(value)
        if math.isfinite(numeric):
            indexed.append((idx, numeric))
    m = len(indexed)
    if m == 0:
        return
    indexed.sort(key=lambda item: item[1])
    adjusted = [0.0] * m
    running = 0.0
    for rank, (_, p_val) in enumerate(indexed):
        candidate = min(1.0, (m - rank) * p_val)
        running = max(running, candidate)
        adjusted[rank] = running
    for rank, (row_idx, _) in enumerate(indexed):
        records[row_idx][out_key] = float(adjusted[rank])


def wilcoxon_test(values: Sequence[float]) -> Dict[str, Any]:
    arr = np.asarray([float(v) for v in values if v is not None and math.isfinite(float(v))], dtype=np.float64)
    if arr.size == 0:
        return {"n": 0, "statistic": None, "p_value": None}
    if np.all(np.abs(arr) <= 1e-12):
        return {"n": int(arr.size), "statistic": 0.0, "p_value": 1.0}
    try:
        stat, p_value = wilcoxon(arr, zero_method="wilcox", correction=False, alternative="two-sided", mode="auto")
        return {"n": int(arr.size), "statistic": float(stat), "p_value": float(p_value)}
    except Exception:
        return {"n": int(arr.size), "statistic": None, "p_value": None}


def display_score_name(score_name: str) -> str:
    mapping = {
        "entropy": "entropy",
        "max_probability": "max_probability",
        "top2_margin": "top2_margin",
    }
    return mapping.get(score_name, score_name)


def load_inputs(script_dir: Path) -> pd.DataFrame:
    source = script_dir.parent / "rev02_task_01" / "score_metrics_by_run.csv"
    if not source.exists():
        raise FileNotFoundError(f"Missing rev02_task_01 output: {source}")
    df = pd.read_csv(source)
    if df.empty:
        raise RuntimeError("rev02_task_01 score_metrics_by_run.csv is empty.")
    return df


def build_normalized_metrics(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    group_cols = ["dataset_slug", "model_name", "seed", "calibration_method"]
    out["aurc_rank_within_run"] = out.groupby(group_cols)["aurc"].rank(method="dense", ascending=True)
    out["eaurc_rank_within_run"] = out.groupby(group_cols)["eaurc"].rank(method="dense", ascending=True)
    out["risk90_rank_within_run"] = out.groupby(group_cols)["risk_at_cov_0.90"].rank(method="dense", ascending=True)
    out["error_auprc_rank_within_run"] = out.groupby(group_cols)["error_auprc"].rank(method="dense", ascending=False)
    return out


def build_baseline_comparison(df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    group_cols = ["calibration_method", "probability_variant", "score_name"]
    for keys, group in df.groupby(group_cols, sort=True):
        calibration_method, probability_variant, score_name = keys
        rows.append(
            {
                "calibration_method": calibration_method,
                "probability_variant": probability_variant,
                "score_name": score_name,
                "display_score_name": display_score_name(score_name),
                "n_pairs": int(len(group)),
                "n_datasets": int(group["dataset_slug"].nunique()),
                "n_models": int(group["model_name"].nunique()),
                "n_seeds": int(group["seed"].nunique()),
                "mean_accuracy": float(group["accuracy"].mean()),
                "mean_nll": float(group["nll"].mean()),
                "mean_brier": float(group["brier"].mean()),
                "mean_ece": float(group["ece"].mean()),
                "mean_adaptive_ece": float(group["adaptive_ece"].mean()),
                "mean_aurc": float(group["aurc"].mean()),
                "mean_eaurc": float(group["eaurc"].mean()),
                "mean_risk_at_cov_0.90": float(group["risk_at_cov_0.90"].mean()),
                "mean_error_auprc": float(group["error_auprc"].mean()),
                "share_best_aurc": float((group["aurc_rank_within_run"] == 1.0).mean()),
                "share_best_eaurc": float((group["eaurc_rank_within_run"] == 1.0).mean()),
                "share_best_risk90": float((group["risk90_rank_within_run"] == 1.0).mean()),
                "share_best_error_auprc": float((group["error_auprc_rank_within_run"] == 1.0).mean()),
            }
        )
    result = pd.DataFrame(rows).sort_values(["calibration_method", "score_name"]).reset_index(drop=True)
    return result


def build_pairwise_tests(df: pd.DataFrame) -> pd.DataFrame:
    index_cols = ["dataset_slug", "model_name", "seed", "calibration_method", "probability_variant"]
    entropy = df[df["score_name"] == "entropy"].copy()
    rows: List[Dict[str, Any]] = []
    for comparator in ["max_probability", "top2_margin"]:
        other = df[df["score_name"] == comparator].copy()
        merged = entropy.merge(other, on=index_cols, how="inner", suffixes=("_entropy", "_baseline"))
        for calibration_method, group in merged.groupby("calibration_method", sort=True):
            for metric in PAIRWISE_METRICS:
                entropy_metric = f"{metric}_entropy"
                baseline_metric = f"{metric}_baseline"
                diffs = (group[entropy_metric] - group[baseline_metric]).astype(float).tolist()
                stats = wilcoxon_test(diffs)
                boot = bootstrap_mean_ci(diffs, seed=hash((calibration_method, comparator, metric)) % (2**32))
                entropy_wins = None
                if metric in LOWER_IS_BETTER:
                    entropy_wins = float((group[entropy_metric] < group[baseline_metric]).mean())
                elif metric in HIGHER_IS_BETTER:
                    entropy_wins = float((group[entropy_metric] > group[baseline_metric]).mean())
                rows.append(
                    {
                        "calibration_method": calibration_method,
                        "comparison": f"entropy_vs_{comparator}",
                        "baseline_score": comparator,
                        "metric": metric,
                        "metric_direction": "lower_is_better" if metric in LOWER_IS_BETTER else "higher_is_better",
                        "n_pairs": int(len(group)),
                        "mean_entropy": float(group[entropy_metric].mean()),
                        "mean_baseline": float(group[baseline_metric].mean()),
                        "mean_difference_entropy_minus_baseline": boot["mean"],
                        "ci95_low_difference": boot["ci95_low"],
                        "ci95_high_difference": boot["ci95_high"],
                        "ci95_half_width_difference": boot["ci95_half_width"],
                        "median_difference_entropy_minus_baseline": median(diffs),
                        "entropy_win_rate": entropy_wins,
                        "statistic": stats["statistic"],
                        "p_value": stats["p_value"],
                    }
                )
    holm_adjust(rows)
    return pd.DataFrame(rows).sort_values(["metric", "calibration_method", "comparison"]).reset_index(drop=True)


def build_baseline_summary(
    comparison_df: pd.DataFrame,
    tests_df: pd.DataFrame,
) -> Dict[str, Any]:
    summary_by_method: Dict[str, Any] = {}
    raw_gap_lookup: Dict[str, float] = {}

    for method, group in comparison_df.groupby("calibration_method", sort=True):
        aurc_best = group.sort_values(["mean_aurc", "score_name"]).iloc[0].to_dict()
        eaurc_best = group.sort_values(["mean_eaurc", "score_name"]).iloc[0].to_dict()
        error_best = group.sort_values(["mean_error_auprc", "score_name"], ascending=[False, True]).iloc[0].to_dict()
        entropy_row = group[group["score_name"] == "entropy"].iloc[0].to_dict()
        maxprob_row = group[group["score_name"] == "max_probability"].iloc[0].to_dict()
        margin_row = group[group["score_name"] == "top2_margin"].iloc[0].to_dict()
        entropy_gap_vs_maxprob = float(entropy_row["mean_aurc"] - maxprob_row["mean_aurc"])
        entropy_gap_vs_margin = float(entropy_row["mean_aurc"] - margin_row["mean_aurc"])
        if method == "raw":
            raw_gap_lookup["max_probability"] = abs(entropy_gap_vs_maxprob)
            raw_gap_lookup["top2_margin"] = abs(entropy_gap_vs_margin)
        summary_by_method[method] = {
            "best_score_by_mean_aurc": aurc_best["score_name"],
            "best_score_by_mean_eaurc": eaurc_best["score_name"],
            "best_score_by_error_auprc": error_best["score_name"],
            "entropy_mean_aurc": entropy_row["mean_aurc"],
            "max_probability_mean_aurc": maxprob_row["mean_aurc"],
            "top2_margin_mean_aurc": margin_row["mean_aurc"],
            "entropy_gap_vs_max_probability_mean_aurc": entropy_gap_vs_maxprob,
            "entropy_gap_vs_top2_margin_mean_aurc": entropy_gap_vs_margin,
            "entropy_share_best_aurc": entropy_row["share_best_aurc"],
            "entropy_share_best_eaurc": entropy_row["share_best_eaurc"],
        }

    gap_shrinkage: Dict[str, Any] = {}
    for method, method_summary in summary_by_method.items():
        if method == "raw":
            continue
        gap_shrinkage[method] = {
            "vs_max_probability_gap_narrowed": abs(method_summary["entropy_gap_vs_max_probability_mean_aurc"]) < raw_gap_lookup.get("max_probability", math.inf),
            "vs_top2_margin_gap_narrowed": abs(method_summary["entropy_gap_vs_top2_margin_mean_aurc"]) < raw_gap_lookup.get("top2_margin", math.inf),
        }

    test_records = tests_df.to_dict(orient="records")
    significant_advantages = []
    for row in test_records:
        p_holm = row.get("p_value_holm")
        if p_holm is None or float(p_holm) >= 0.05:
            continue
        metric = str(row["metric"])
        diff = float(row["mean_difference_entropy_minus_baseline"])
        if metric in LOWER_IS_BETTER and diff < 0.0:
            significant_advantages.append(row)
        if metric in HIGHER_IS_BETTER and diff > 0.0:
            significant_advantages.append(row)

    entropy_best_any_method = any(
        str(method_summary["best_score_by_mean_aurc"]) == "entropy"
        for method_summary in summary_by_method.values()
    )
    framing = (
        "Entropy should be framed as one uncertainty functional among several, not as the default strongest abstention score."
        if not entropy_best_any_method
        else "Entropy can be presented as competitive in some calibrated settings, but the paper should still acknowledge where max probability or margin remains stronger."
    )

    return {
        "summary_by_calibration_method": summary_by_method,
        "gap_shrinkage_vs_raw": gap_shrinkage,
        "significant_entropy_advantages": significant_advantages,
        "answers": {
            "entropy_is_strongest_abstention_score": bool(entropy_best_any_method),
            "calibration_narrows_entropy_gap_to_max_probability_or_margin": bool(
                any(item["vs_max_probability_gap_narrowed"] or item["vs_top2_margin_gap_narrowed"] for item in gap_shrinkage.values())
            ),
            "recommended_reframing": framing,
        },
    }


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    results_path = script_dir / "results.json"
    baseline_comparison_path = script_dir / "baseline_comparison.csv"
    baseline_tests_path = script_dir / "baseline_tests.csv"
    normalized_metrics_path = script_dir / "normalized_selective_metrics.csv"

    summary: Dict[str, Any] = {
        "status": "running",
        "script_dir": str(script_dir),
        "task_input": str(script_dir.parent / "rev02_task_01" / "score_metrics_by_run.csv"),
    }

    try:
        raw_df = load_inputs(script_dir)
        df = raw_df[raw_df["split"] == "test"].copy()
        normalized_df = build_normalized_metrics(df)
        comparison_df = build_baseline_comparison(normalized_df)
        tests_df = build_pairwise_tests(normalized_df)
        baseline_summary = build_baseline_summary(comparison_df, tests_df)

        normalized_df.to_csv(normalized_metrics_path, index=False)
        comparison_df.to_csv(baseline_comparison_path, index=False)
        tests_df.to_csv(baseline_tests_path, index=False)

        summary["status"] = "success"
        summary["counts"] = {
            "rows_in_test_metrics": int(len(df)),
            "dataset_model_seed_calibration_runs": int(
                normalized_df[["dataset_slug", "model_name", "seed", "calibration_method"]].drop_duplicates().shape[0]
            ),
        }
        summary["artifacts"] = {
            "baseline_comparison_csv": str(baseline_comparison_path),
            "baseline_tests_csv": str(baseline_tests_path),
            "normalized_selective_metrics_csv": str(normalized_metrics_path),
        }
        summary.update(baseline_summary)
        write_json(results_path, summary)
        safe_print(json.dumps({"status": "ok", "results": str(results_path)}, ensure_ascii=False))
        return 0
    except Exception as exc:
        summary["status"] = "error"
        summary["error"] = str(exc)
        write_json(results_path, summary)
        safe_print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
