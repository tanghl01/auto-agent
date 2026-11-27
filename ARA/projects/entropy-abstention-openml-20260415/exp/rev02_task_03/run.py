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
ROBUST_METRICS = ["delta_ece", "delta_nll", "delta_aurc", "delta_eaurc", "delta_risk_at_cov_0.90", "delta_error_auprc"]
BASELINE_METRICS = ["aurc", "eaurc"]
LOWER_IS_BETTER = {"aurc", "eaurc"}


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


def bootstrap_dataset_cluster_ci(
    frame: pd.DataFrame,
    value_col: str,
    reps: int = 5000,
    seed: int = 0,
) -> Dict[str, Any]:
    if frame.empty:
        return {"mean": None, "ci95_low": None, "ci95_high": None}
    dataset_means = frame.groupby("dataset_slug")[value_col].mean()
    datasets = dataset_means.index.to_numpy()
    values = dataset_means.to_numpy(dtype=np.float64)
    if values.size == 1:
        val = float(values[0])
        return {"mean": val, "ci95_low": val, "ci95_high": val}
    rng = np.random.default_rng(seed)
    boot_means = []
    for _ in range(reps):
        sampled = rng.choice(datasets, size=len(datasets), replace=True)
        boot_means.append(float(np.mean([float(dataset_means.loc[item]) for item in sampled])))
    return {
        "mean": float(values.mean()),
        "ci95_low": float(np.quantile(boot_means, 0.025)),
        "ci95_high": float(np.quantile(boot_means, 0.975)),
    }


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


def load_inputs(script_dir: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    pair_path = script_dir.parent / "rev02_task_01" / "effect_sizes_by_seed.csv"
    normalized_path = script_dir.parent / "rev02_task_02" / "normalized_selective_metrics.csv"
    manifest_path = script_dir.parent / "task_01" / "datasets" / "manifest.json"
    if not pair_path.exists():
        raise FileNotFoundError(pair_path)
    if not normalized_path.exists():
        raise FileNotFoundError(normalized_path)
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    pair_df = pd.read_csv(pair_path)
    normalized_df = pd.read_csv(normalized_path)
    manifest = pd.DataFrame(json.loads(manifest_path.read_text(encoding="utf-8"))["datasets"])
    split_sizes = manifest["split_sizes"].apply(pd.Series)
    manifest = pd.concat([manifest.drop(columns=["split_sizes"]), split_sizes.add_prefix("split_")], axis=1)
    return pair_df, normalized_df, manifest


def build_cluster_tables(pair_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    dataset_model_df = (
        pair_df.groupby(["calibration_method", "dataset_slug", "dataset_name", "model_name", "model_family"], as_index=False)[ROBUST_METRICS]
        .mean()
        .sort_values(["calibration_method", "dataset_slug", "model_name"])
        .reset_index(drop=True)
    )
    dataset_df = (
        pair_df.groupby(["calibration_method", "dataset_slug", "dataset_name"], as_index=False)[ROBUST_METRICS]
        .mean()
        .sort_values(["calibration_method", "dataset_slug"])
        .reset_index(drop=True)
    )

    test_rows: List[Dict[str, Any]] = []
    bootstrap_summary: Dict[str, Any] = {}
    for level_name, frame in [("dataset_model", dataset_model_df), ("dataset", dataset_df)]:
        group_keys = ["calibration_method"]
        for method, group in frame.groupby(group_keys, sort=True):
            method_name = str(method) if not isinstance(method, tuple) else str(method[0])
            if level_name == "dataset":
                bootstrap_summary.setdefault(method_name, {})
            for metric in ROBUST_METRICS:
                values = group[metric].astype(float).tolist()
                stats = wilcoxon_test(values)
                row = {
                    "aggregation_level": level_name,
                    "calibration_method": method_name,
                    "metric": metric,
                    "n_units": int(len(group)),
                    "mean": float(group[metric].mean()),
                    "median": median(values),
                    "statistic": stats["statistic"],
                    "p_value": stats["p_value"],
                }
                if level_name == "dataset":
                    boot = bootstrap_dataset_cluster_ci(group, metric, seed=hash((method_name, metric)) % (2**32))
                    row["dataset_cluster_ci95_low"] = boot["ci95_low"]
                    row["dataset_cluster_ci95_high"] = boot["ci95_high"]
                    bootstrap_summary[method_name][metric] = boot
                test_rows.append(row)
    tests_df = pd.DataFrame(test_rows).sort_values(["metric", "aggregation_level", "calibration_method"]).reset_index(drop=True)
    return dataset_model_df, dataset_df, tests_df, bootstrap_summary


def build_baseline_cluster_tests(normalized_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    base = normalized_df[normalized_df["split"] == "test"].copy()
    for comparator in ["max_probability", "top2_margin"]:
        entropy = base[base["score_name"] == "entropy"][["dataset_slug", "model_name", "seed", "calibration_method"] + BASELINE_METRICS]
        other = base[base["score_name"] == comparator][["dataset_slug", "model_name", "seed", "calibration_method"] + BASELINE_METRICS]
        merged = entropy.merge(
            other,
            on=["dataset_slug", "model_name", "seed", "calibration_method"],
            suffixes=("_entropy", "_baseline"),
        )
        for metric in BASELINE_METRICS:
            merged[f"gap_{metric}"] = merged[f"{metric}_entropy"] - merged[f"{metric}_baseline"]
        dataset_model = (
            merged.groupby(["calibration_method", "dataset_slug", "model_name"], as_index=False)[[f"gap_{metric}" for metric in BASELINE_METRICS]]
            .mean()
        )
        dataset_only = (
            merged.groupby(["calibration_method", "dataset_slug"], as_index=False)[[f"gap_{metric}" for metric in BASELINE_METRICS]]
            .mean()
        )
        for level_name, frame in [("dataset_model", dataset_model), ("dataset", dataset_only)]:
            for method, group in frame.groupby("calibration_method", sort=True):
                for metric in BASELINE_METRICS:
                    col = f"gap_{metric}"
                    values = group[col].astype(float).tolist()
                    stats = wilcoxon_test(values)
                    rows.append(
                        {
                            "aggregation_level": level_name,
                            "calibration_method": method,
                            "comparison": f"entropy_vs_{comparator}",
                            "metric": metric,
                            "metric_direction": "lower_is_better",
                            "n_units": int(len(group)),
                            "mean_entropy_minus_baseline": float(group[col].mean()),
                            "median_entropy_minus_baseline": median(values),
                            "statistic": stats["statistic"],
                            "p_value": stats["p_value"],
                        }
                    )
    return pd.DataFrame(rows).sort_values(["metric", "aggregation_level", "calibration_method", "comparison"]).reset_index(drop=True)


def build_isotonic_sensitivity(pair_df: pd.DataFrame, manifest_df: pd.DataFrame) -> pd.DataFrame:
    merged = pair_df.merge(
        manifest_df[["dataset_slug", "n_classes", "split_calibration", "n_rows"]],
        on="dataset_slug",
        how="left",
        suffixes=("", "_manifest"),
    )
    isotonic = merged[merged["calibration_method"] == "isotonic_ovr"].copy()
    isotonic["calibration_size_bin"] = pd.cut(
        isotonic["split_calibration"],
        bins=[0, 400, 1200, 100000],
        labels=["small_<=400", "medium_401_1200", "large_>1200"],
        include_lowest=True,
    )
    isotonic["class_count_bin"] = pd.cut(
        isotonic["n_classes_manifest"],
        bins=[0, 3, 10, 100],
        labels=["low_3", "medium_4_10", "high_11_plus"],
        include_lowest=True,
    )
    rows: List[Dict[str, Any]] = []
    for group_name in ["calibration_size_bin", "class_count_bin"]:
        for key, group in isotonic.groupby(group_name, observed=False, sort=True):
            rows.append(
                {
                    "group_type": group_name,
                    "group_value": None if pd.isna(key) else str(key),
                    "n_runs": int(len(group)),
                    "mean_delta_aurc": float(group["delta_aurc"].mean()),
                    "median_delta_aurc": median(group["delta_aurc"].tolist()),
                    "mean_delta_error_auprc": float(group["delta_error_auprc"].mean()),
                    "mean_delta_ece": float(group["delta_ece"].mean()),
                }
            )
    return pd.DataFrame(rows)


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    results_path = script_dir / "results.json"
    dm_path = script_dir / "dataset_model_aggregates.csv"
    d_path = script_dir / "dataset_aggregates.csv"
    tests_path = script_dir / "cluster_aware_tests.csv"
    baseline_path = script_dir / "baseline_cluster_tests.csv"
    sensitivity_path = script_dir / "isotonic_sensitivity.csv"
    bootstrap_path = script_dir / "dataset_cluster_bootstrap.json"

    summary: Dict[str, Any] = {"status": "running", "script_dir": str(script_dir)}
    try:
        pair_df, normalized_df, manifest_df = load_inputs(script_dir)
        dataset_model_df, dataset_df, tests_df, bootstrap_summary = build_cluster_tables(pair_df)
        baseline_tests_df = build_baseline_cluster_tests(normalized_df)
        sensitivity_df = build_isotonic_sensitivity(pair_df, manifest_df)

        dataset_model_df.to_csv(dm_path, index=False)
        dataset_df.to_csv(d_path, index=False)
        tests_df.to_csv(tests_path, index=False)
        baseline_tests_df.to_csv(baseline_path, index=False)
        sensitivity_df.to_csv(sensitivity_path, index=False)
        write_json(bootstrap_path, bootstrap_summary)

        tests_records = tests_df.to_dict(orient="records")
        lookup = {(row["aggregation_level"], row["calibration_method"], row["metric"]): row for row in tests_records}
        summary["status"] = "success"
        summary["artifacts"] = {
            "dataset_model_aggregates_csv": str(dm_path),
            "dataset_aggregates_csv": str(d_path),
            "cluster_aware_tests_csv": str(tests_path),
            "baseline_cluster_tests_csv": str(baseline_path),
            "isotonic_sensitivity_csv": str(sensitivity_path),
            "dataset_cluster_bootstrap_json": str(bootstrap_path),
        }
        summary["cluster_aware_key_findings"] = {
            "temperature_delta_aurc_dataset_model": lookup.get(("dataset_model", "temperature", "delta_aurc")),
            "temperature_delta_aurc_dataset": lookup.get(("dataset", "temperature", "delta_aurc")),
            "vector_scaling_delta_error_auprc_dataset_model": lookup.get(("dataset_model", "vector_scaling", "delta_error_auprc")),
            "isotonic_delta_nll_dataset": lookup.get(("dataset", "isotonic_ovr", "delta_nll")),
        }
        summary["conservative_interpretation"] = {
            "entropy_aurc_temperature": "A small positive entropy AURC signal remains for temperature scaling, but dependence-aware inference makes it clearly modest rather than decisive.",
            "entropy_aurc_vector_scaling": "Vector scaling still helps ranking much more than entropy AURC after aggregation.",
            "isotonic": "Isotonic one-vs-rest remains the least stable option because it improves ECE while degrading NLL and often degrading AURC.",
        }
        summary["benchmark_curation"] = {
            "candidate_pool_size": 18,
            "selected_dataset_count": 15,
            "excluded_or_failed": [
                {"dataset": "nursery", "reason": "At least one class had fewer than 3 rows, preventing the required stratified split."},
                {"dataset": "dry-bean", "reason": "No active OpenML version was available at the time of data collection."},
                {"dataset": "solar-flare", "reason": "Only 315 rows, below the 1,000-row minimum filter."},
            ],
            "note": "The benchmark is a fixed curated candidate pool, not an exhaustive OpenML snapshot query.",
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
