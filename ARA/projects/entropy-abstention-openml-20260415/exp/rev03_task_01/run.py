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
ROBUST_METRICS = [
    "delta_ece",
    "delta_nll",
    "delta_aurc",
    "delta_eaurc",
    "delta_risk_at_cov_0.90",
    "delta_error_auprc",
]
BASELINE_METRICS = ["aurc", "eaurc", "risk_at_cov_0.90", "error_auprc"]
LOWER_IS_BETTER = {"aurc", "eaurc", "risk_at_cov_0.90"}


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


def median(values: Iterable[float]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(np.median(np.asarray(clean, dtype=np.float64)))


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


def bootstrap_dataset_ci(values: Sequence[float], reps: int = 5000, seed: int = 0) -> Dict[str, Any]:
    arr = np.asarray([float(v) for v in values if v is not None and math.isfinite(float(v))], dtype=np.float64)
    if arr.size == 0:
        return {"mean": None, "ci95_low": None, "ci95_high": None}
    if arr.size == 1:
        value = float(arr[0])
        return {"mean": value, "ci95_low": value, "ci95_high": value}
    rng = np.random.default_rng(seed)
    boot = rng.choice(arr, size=(reps, arr.size), replace=True).mean(axis=1)
    return {
        "mean": float(arr.mean()),
        "ci95_low": float(np.quantile(boot, 0.025)),
        "ci95_high": float(np.quantile(boot, 0.975)),
    }


def load_inputs(script_dir: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    pair_path = script_dir.parent / "rev02_task_01" / "effect_sizes_by_seed.csv"
    normalized_path = script_dir.parent / "rev02_task_02" / "normalized_selective_metrics.csv"
    if not pair_path.exists():
        raise FileNotFoundError(pair_path)
    if not normalized_path.exists():
        raise FileNotFoundError(normalized_path)
    pair_df = pd.read_csv(pair_path)
    normalized_df = pd.read_csv(normalized_path)
    if pair_df.empty or normalized_df.empty:
        raise RuntimeError("Expected non-empty rev02 outputs.")
    return pair_df, normalized_df


def build_model_effect_grid(pair_df: pd.DataFrame) -> pd.DataFrame:
    return (
        pair_df.groupby(["calibration_method", "model_name", "model_family", "dataset_slug", "dataset_name"], as_index=False)[ROBUST_METRICS]
        .mean()
        .sort_values(["calibration_method", "model_name", "dataset_slug"])
        .reset_index(drop=True)
    )


def build_model_stratified_tests(effect_grid: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (model_name, model_family, method), group in effect_grid.groupby(
        ["model_name", "model_family", "calibration_method"], sort=True
    ):
        for metric in ROBUST_METRICS:
            values = group[metric].astype(float).tolist()
            stats = wilcoxon_test(values)
            boot = bootstrap_dataset_ci(values, seed=hash((model_name, method, metric)) % (2**32))
            rows.append(
                {
                    "model_name": model_name,
                    "model_family": model_family,
                    "calibration_method": method,
                    "metric": metric,
                    "n_datasets": int(group["dataset_slug"].nunique()),
                    "mean": float(group[metric].mean()),
                    "median": median(values),
                    "dataset_ci95_low": boot["ci95_low"],
                    "dataset_ci95_high": boot["ci95_high"],
                    "statistic": stats["statistic"],
                    "p_value": stats["p_value"],
                    "positive_share": float((group[metric] > 0.0).mean()),
                    "negative_share": float((group[metric] < 0.0).mean()),
                }
            )
    return pd.DataFrame(rows).sort_values(["metric", "calibration_method", "model_name"]).reset_index(drop=True)


def build_baseline_model_tests(normalized_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    base = normalized_df[normalized_df["split"] == "test"].copy()
    index_cols = ["dataset_slug", "dataset_name", "model_name", "model_family", "seed", "calibration_method"]
    entropy = base[base["score_name"] == "entropy"][index_cols + BASELINE_METRICS]
    for comparator in ["max_probability", "top2_margin"]:
        other = base[base["score_name"] == comparator][index_cols + BASELINE_METRICS]
        merged = entropy.merge(other, on=index_cols, how="inner", suffixes=("_entropy", "_baseline"))
        for metric in BASELINE_METRICS:
            merged[f"gap_{metric}"] = merged[f"{metric}_entropy"] - merged[f"{metric}_baseline"]
        dataset_model = (
            merged.groupby(["calibration_method", "model_name", "model_family", "dataset_slug", "dataset_name"], as_index=False)
            [[f"gap_{metric}" for metric in BASELINE_METRICS]]
            .mean()
        )
        for (model_name, model_family, method), group in dataset_model.groupby(
            ["model_name", "model_family", "calibration_method"], sort=True
        ):
            for metric in BASELINE_METRICS:
                col = f"gap_{metric}"
                values = group[col].astype(float).tolist()
                stats = wilcoxon_test(values)
                boot = bootstrap_dataset_ci(values, seed=hash((comparator, model_name, method, metric)) % (2**32))
                rows.append(
                    {
                        "comparison": f"entropy_vs_{comparator}",
                        "model_name": model_name,
                        "model_family": model_family,
                        "calibration_method": method,
                        "metric": metric,
                        "n_datasets": int(group["dataset_slug"].nunique()),
                        "mean_entropy_minus_baseline": float(group[col].mean()),
                        "median_entropy_minus_baseline": median(values),
                        "dataset_ci95_low": boot["ci95_low"],
                        "dataset_ci95_high": boot["ci95_high"],
                        "statistic": stats["statistic"],
                        "p_value": stats["p_value"],
                    }
                )
    return pd.DataFrame(rows).sort_values(["metric", "calibration_method", "comparison", "model_name"]).reset_index(drop=True)


def build_dataset_level_inputs(pair_df: pd.DataFrame, normalized_df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    dataset_effects = (
        pair_df.groupby(["calibration_method", "dataset_slug", "dataset_name"], as_index=False)[ROBUST_METRICS]
        .mean()
        .sort_values(["calibration_method", "dataset_slug"])
        .reset_index(drop=True)
    )

    base = normalized_df[normalized_df["split"] == "test"].copy()
    index_cols = ["dataset_slug", "dataset_name", "model_name", "seed", "calibration_method"]
    entropy = base[base["score_name"] == "entropy"][index_cols + BASELINE_METRICS]
    gap_frames: List[pd.DataFrame] = []
    for comparator in ["max_probability", "top2_margin"]:
        other = base[base["score_name"] == comparator][index_cols + BASELINE_METRICS]
        merged = entropy.merge(other, on=index_cols, how="inner", suffixes=("_entropy", "_baseline"))
        rows: List[Dict[str, Any]] = []
        for metric in BASELINE_METRICS:
            merged[f"gap_{metric}"] = merged[f"{metric}_entropy"] - merged[f"{metric}_baseline"]
        grouped = (
            merged.groupby(["calibration_method", "dataset_slug", "dataset_name"], as_index=False)
            [[f"gap_{metric}" for metric in BASELINE_METRICS]]
            .mean()
        )
        for metric in BASELINE_METRICS:
            frame = grouped[["calibration_method", "dataset_slug", "dataset_name", f"gap_{metric}"]].copy()
            frame = frame.rename(columns={f"gap_{metric}": "value"})
            frame["analysis_name"] = f"entropy_vs_{comparator}_{metric}"
            gap_frames.append(frame)
    baseline_gaps = pd.concat(gap_frames, ignore_index=True)
    return {"dataset_effects": dataset_effects, "baseline_gaps": baseline_gaps}


def build_leave_one_out_rows(dataset_effects: pd.DataFrame, baseline_gaps: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for method, group in dataset_effects.groupby("calibration_method", sort=True):
        for metric in ROBUST_METRICS:
            full_values = group[metric].astype(float).tolist()
            full_stats = wilcoxon_test(full_values)
            full_mean = float(group[metric].mean())
            for omitted_slug in sorted(group["dataset_slug"].unique().tolist()):
                subset = group[group["dataset_slug"] != omitted_slug]
                values = subset[metric].astype(float).tolist()
                stats = wilcoxon_test(values)
                rows.append(
                    {
                        "analysis_group": "calibration_delta",
                        "analysis_name": metric,
                        "calibration_method": method,
                        "omitted_dataset_slug": omitted_slug,
                        "remaining_datasets": int(subset["dataset_slug"].nunique()),
                        "mean_without_dataset": float(subset[metric].mean()),
                        "median_without_dataset": median(values),
                        "p_value_without_dataset": stats["p_value"],
                        "full_mean": full_mean,
                        "full_p_value": full_stats["p_value"],
                    }
                )
    for (method, analysis_name), group in baseline_gaps.groupby(["calibration_method", "analysis_name"], sort=True):
        full_values = group["value"].astype(float).tolist()
        full_stats = wilcoxon_test(full_values)
        full_mean = float(group["value"].mean())
        for omitted_slug in sorted(group["dataset_slug"].unique().tolist()):
            subset = group[group["dataset_slug"] != omitted_slug]
            values = subset["value"].astype(float).tolist()
            stats = wilcoxon_test(values)
            rows.append(
                {
                    "analysis_group": "entropy_gap",
                    "analysis_name": analysis_name,
                    "calibration_method": method,
                    "omitted_dataset_slug": omitted_slug,
                    "remaining_datasets": int(subset["dataset_slug"].nunique()),
                    "mean_without_dataset": float(subset["value"].mean()),
                    "median_without_dataset": median(values),
                    "p_value_without_dataset": stats["p_value"],
                    "full_mean": full_mean,
                    "full_p_value": full_stats["p_value"],
                }
            )
    return pd.DataFrame(rows).sort_values(["analysis_group", "analysis_name", "calibration_method", "omitted_dataset_slug"]).reset_index(drop=True)


def sign_label(value: Optional[float], tol: float = 1e-12) -> str:
    if value is None or not math.isfinite(float(value)):
        return "nan"
    numeric = float(value)
    if numeric > tol:
        return "positive"
    if numeric < -tol:
        return "negative"
    return "zero"


def build_leave_one_out_summary(loo_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    group_cols = ["analysis_group", "analysis_name", "calibration_method"]
    for keys, group in loo_df.groupby(group_cols, sort=True):
        analysis_group, analysis_name, calibration_method = keys
        mean_values = group["mean_without_dataset"].astype(float)
        full_mean = float(group["full_mean"].iloc[0])
        full_p_value = group["full_p_value"].iloc[0]
        rows.append(
            {
                "analysis_group": analysis_group,
                "analysis_name": analysis_name,
                "calibration_method": calibration_method,
                "n_omissions": int(len(group)),
                "full_mean": full_mean,
                "full_sign": sign_label(full_mean),
                "full_p_value": full_p_value,
                "loo_min_mean": float(mean_values.min()),
                "loo_max_mean": float(mean_values.max()),
                "loo_sign_stable": bool((group["mean_without_dataset"].apply(sign_label) == sign_label(full_mean)).all()),
                "loo_share_same_sign": float((group["mean_without_dataset"].apply(sign_label) == sign_label(full_mean)).mean()),
                "loo_share_p_below_0_05": float((group["p_value_without_dataset"] < 0.05).mean()),
                "worst_case_abs_shift": float(np.max(np.abs(mean_values - full_mean))),
                "argmin_dataset": str(group.loc[mean_values.idxmin(), "omitted_dataset_slug"]),
                "argmax_dataset": str(group.loc[mean_values.idxmax(), "omitted_dataset_slug"]),
            }
        )
    return pd.DataFrame(rows).sort_values(["analysis_group", "analysis_name", "calibration_method"]).reset_index(drop=True)


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    results_path = script_dir / "results.json"
    model_grid_path = script_dir / "model_effect_grid.csv"
    model_tests_path = script_dir / "model_stratified_tests.csv"
    baseline_model_tests_path = script_dir / "baseline_model_stratified_tests.csv"
    loo_path = script_dir / "leave_one_dataset_out.csv"
    loo_summary_path = script_dir / "leave_one_dataset_out_summary.csv"

    summary: Dict[str, Any] = {"status": "running", "script_dir": str(script_dir)}
    try:
        pair_df, normalized_df = load_inputs(script_dir)
        effect_grid = build_model_effect_grid(pair_df)
        model_tests_df = build_model_stratified_tests(effect_grid)
        baseline_model_tests_df = build_baseline_model_tests(normalized_df)
        dataset_inputs = build_dataset_level_inputs(pair_df, normalized_df)
        loo_df = build_leave_one_out_rows(dataset_inputs["dataset_effects"], dataset_inputs["baseline_gaps"])
        loo_summary_df = build_leave_one_out_summary(loo_df)

        effect_grid.to_csv(model_grid_path, index=False)
        model_tests_df.to_csv(model_tests_path, index=False)
        baseline_model_tests_df.to_csv(baseline_model_tests_path, index=False)
        loo_df.to_csv(loo_path, index=False)
        loo_summary_df.to_csv(loo_summary_path, index=False)

        def pick(df: pd.DataFrame, **filters: Any) -> Optional[Dict[str, Any]]:
            out = df.copy()
            for key, value in filters.items():
                out = out[out[key] == value]
            if out.empty:
                return None
            return out.iloc[0].to_dict()

        summary["status"] = "success"
        summary["artifacts"] = {
            "model_effect_grid_csv": str(model_grid_path),
            "model_stratified_tests_csv": str(model_tests_path),
            "baseline_model_stratified_tests_csv": str(baseline_model_tests_path),
            "leave_one_dataset_out_csv": str(loo_path),
            "leave_one_dataset_out_summary_csv": str(loo_summary_path),
        }
        summary["key_findings"] = {
            "temperature_by_model_delta_aurc": [
                row
                for row in model_tests_df[(model_tests_df["calibration_method"] == "temperature") & (model_tests_df["metric"] == "delta_aurc")]
                .sort_values("mean")
                .to_dict(orient="records")
            ],
            "vector_scaling_by_model_delta_error_auprc": [
                row
                for row in model_tests_df[(model_tests_df["calibration_method"] == "vector_scaling") & (model_tests_df["metric"] == "delta_error_auprc")]
                .sort_values("mean", ascending=False)
                .to_dict(orient="records")
            ],
            "leave_one_out_temperature_delta_aurc": pick(
                loo_summary_df,
                analysis_group="calibration_delta",
                analysis_name="delta_aurc",
                calibration_method="temperature",
            ),
            "leave_one_out_entropy_gap_vs_max_probability_temperature": pick(
                loo_summary_df,
                analysis_group="entropy_gap",
                analysis_name="entropy_vs_max_probability_aurc",
                calibration_method="temperature",
            ),
        }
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
