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

import csv
import json
import math
import sys
import traceback
from dataclasses import dataclass
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
EXP_DIR = SCRIPT_PATH.parents[1]
PROJECT_ROOT = SCRIPT_PATH.parents[2]
TASK01_DIR = EXP_DIR / "task_01"
TASK02_DIR = EXP_DIR / "task_02"
TASK03_DIR = EXP_DIR / "task_03"
TASK04_DIR = EXP_DIR / "task_04"
TASK05_DIR = EXP_DIR / "task_05"
FIG_DIR = TASK_DIR / "figures"
TABLE_DIR = TASK_DIR / "tables"

BASELINE_METHOD = "global_temperature_scaling"
CLASSWISE_METHODS = ["classwise_temperature_scaling"]
REGULARIZED_METHODS = ["shrinkage_classwise_scaling", "frequency_aware_shrinkage"]
METHOD_ORDER = [
    "raw_confidence",
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
]
METHOD_LABELS = {
    "raw_confidence": "Raw",
    "global_temperature_scaling": "Global",
    "classwise_temperature_scaling": "Classwise",
    "shrinkage_classwise_scaling": "Shrinkage",
    "frequency_aware_shrinkage": "Freq-aware",
}
METHOD_COLORS = {
    "raw_confidence": "#4E79A7",
    "global_temperature_scaling": "#9C755F",
    "classwise_temperature_scaling": "#59A14F",
    "shrinkage_classwise_scaling": "#E15759",
    "frequency_aware_shrinkage": "#F28E2B",
}


def ensure_dirs() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    TABLE_DIR.mkdir(parents=True, exist_ok=True)


def to_builtin(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_builtin(v) for v in value]
    if isinstance(value, tuple):
        return [to_builtin(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, (np.integer,)):
        value = int(value)
    if isinstance(value, (np.bool_,)):
        value = bool(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(to_builtin(data), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def maybe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def discover_metric_columns(columns: Iterable[str]) -> dict[str, list[str]]:
    prefixes = [
        "test_risk_at_cov_",
        "test_accuracy_at_cov_",
        "test_minority_risk_at_cov_",
        "test_macro_selective_risk_at_cov_",
        "test_coverage_at_risk_",
        "delta_vs_global__",
        "delta_vs_full_calibration__",
        "per_class_coverage_",
        "per_class_selective_recall_",
    ]
    discovered: dict[str, list[str]] = {}
    all_columns = list(columns)
    for prefix in prefixes:
        matches = sorted([col for col in all_columns if col.startswith(prefix)])
        if matches:
            discovered[prefix] = matches
    return discovered


def numeric_columns(df: pd.DataFrame, exclude: Iterable[str] = ()) -> list[str]:
    exclude_set = set(exclude)
    cols = []
    for col in df.columns:
        if col in exclude_set:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            cols.append(col)
    return cols


def bootstrap_ci(values: Iterable[float], n_boot: int = 2000, seed: int = 0) -> dict[str, float | int | None]:
    arr = np.asarray([float(v) for v in values if pd.notna(v)], dtype=float)
    if arr.size == 0:
        return {"n": 0, "mean": None, "ci_low": None, "ci_high": None}
    rng = np.random.default_rng(seed)
    if arr.size == 1:
        val = float(arr[0])
        return {"n": 1, "mean": val, "ci_low": val, "ci_high": val}
    samples = rng.choice(arr, size=(n_boot, arr.size), replace=True).mean(axis=1)
    return {
        "n": int(arr.size),
        "mean": float(arr.mean()),
        "ci_low": float(np.quantile(samples, 0.025)),
        "ci_high": float(np.quantile(samples, 0.975)),
    }


def paired_bootstrap_summary(
    wide_df: pd.DataFrame,
    baseline_col: str,
    candidate_col: str,
    lower_is_better: bool,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict[str, Any]:
    subset = wide_df[[baseline_col, candidate_col]].dropna()
    if subset.empty:
        return {
            "n": 0,
            "candidate": candidate_col,
            "baseline": baseline_col,
            "mean_improvement": None,
            "ci_low": None,
            "ci_high": None,
            "wins": 0,
            "losses": 0,
            "ties": 0,
            "win_rate": None,
        }
    base = subset[baseline_col].to_numpy(dtype=float)
    cand = subset[candidate_col].to_numpy(dtype=float)
    improvement = base - cand if lower_is_better else cand - base
    tol = max(1e-8, float(np.nanmedian(np.abs(improvement))) * 0.01)
    wins = int(np.sum(improvement > tol))
    losses = int(np.sum(improvement < -tol))
    ties = int(improvement.size - wins - losses)
    ci = bootstrap_ci(improvement, n_boot=n_boot, seed=seed)
    return {
        "n": int(improvement.size),
        "candidate": candidate_col,
        "baseline": baseline_col,
        "mean_improvement": ci["mean"],
        "ci_low": ci["ci_low"],
        "ci_high": ci["ci_high"],
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "win_rate": None if improvement.size == 0 else float(wins / improvement.size),
    }


def safe_mean(series: pd.Series) -> float | None:
    clean = series.dropna()
    if clean.empty:
        return None
    return float(clean.mean())


def parse_list_like(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if pd.isna(value):
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, list) else [parsed]
        except Exception:
            if text.startswith("[") and text.endswith("]"):
                inner = text[1:-1].strip()
                if not inner:
                    return []
                return [item.strip().strip("'").strip('"') for item in inner.split(",")]
            return [text]
    return [value]


def select_metric_column(columns: Iterable[str], candidates: list[str]) -> str | None:
    available = set(columns)
    for candidate in candidates:
        if candidate in available:
            return candidate
    return None


def best_available_cov_metric(columns: Iterable[str], prefix: str) -> str | None:
    matches = []
    for col in columns:
        if col.startswith(prefix):
            tail = col[len(prefix) :]
            try:
                cov = float(tail)
            except ValueError:
                continue
            matches.append((cov, col))
    if not matches:
        return None
    matches.sort()
    return matches[-1][1]


def classify_imbalance_ratio(ratio: float | None) -> str:
    if ratio is None or not np.isfinite(ratio):
        return "unknown"
    if ratio < 2:
        return "balanced"
    if ratio < 5:
        return "moderate"
    if ratio < 10:
        return "high"
    return "extreme"


def collect_dataset_metadata() -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    dataset_root = TASK01_DIR / "datasets"
    for metadata_path in sorted(dataset_root.glob("*/metadata.json")):
        try:
            payload = read_json(metadata_path)
            split_sizes = payload.get("split_sizes", {})
            quality_stats = payload.get("quality_stats", {})
            records.append(
                {
                    "dataset_slug": payload.get("dataset_slug"),
                    "dataset_name_meta": payload.get("dataset_name"),
                    "data_id_meta": payload.get("data_id"),
                    "n_rows_meta": payload.get("n_rows"),
                    "n_features_meta": payload.get("n_features_used"),
                    "n_classes_meta": payload.get("n_classes"),
                    "train_size_meta": split_sizes.get("train"),
                    "calibration_size_meta": split_sizes.get("calibration"),
                    "test_size_meta": split_sizes.get("test"),
                    "missing_fraction_meta": quality_stats.get("missing_fraction"),
                    "metadata_path": metadata_path.relative_to(EXP_DIR),
                }
            )
        except Exception as exc:
            safe_print(f"[warn] failed reading dataset metadata {metadata_path}: {exc}")
    return pd.DataFrame(records)


def collect_training_summaries() -> pd.DataFrame:
    records: list[dict[str, Any]] = []

    for path in sorted((TASK02_DIR / "artifacts").glob("*/*/metadata.json")):
        try:
            payload = read_json(path)
            metrics = payload.get("metrics", {})
            row = {
                "dataset_slug": payload.get("dataset_slug"),
                "model_name": payload.get("model_name"),
                "seed": 0,
                "source_training_task": "task_02",
                "training_runtime_sec": payload.get("runtime_sec"),
                "train_test_accuracy": metrics.get("test", {}).get("accuracy"),
                "train_test_log_loss": metrics.get("test", {}).get("log_loss"),
                "training_summary_path": path.relative_to(EXP_DIR),
            }
            records.append(row)
        except Exception as exc:
            safe_print(f"[warn] failed reading task_02 summary {path}: {exc}")

    for path in sorted((TASK03_DIR / "artifacts").glob("*/summary.json")):
        try:
            payload = read_json(path)
            split_metrics = payload.get("split_metrics", {})
            records.append(
                {
                    "dataset_slug": payload.get("dataset_slug"),
                    "model_name": payload.get("model_name"),
                    "seed": payload.get("seed"),
                    "source_training_task": "task_03",
                    "training_runtime_sec": payload.get("runtime_seconds"),
                    "train_test_accuracy": split_metrics.get("test", {}).get("accuracy"),
                    "train_test_log_loss": split_metrics.get("test", {}).get("nll"),
                    "training_summary_path": path.relative_to(EXP_DIR),
                }
            )
        except Exception as exc:
            safe_print(f"[warn] failed reading task_03 summary {path}: {exc}")

    frame = pd.DataFrame(records)
    if frame.empty:
        return frame
    return frame.sort_values(["dataset_slug", "model_name", "seed", "source_training_task"]).drop_duplicates(
        subset=["dataset_slug", "model_name", "seed"], keep="last"
    )


def collect_run_metadata_from_task04() -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    preferred_methods = [
        "global_temperature_scaling",
        "raw_confidence",
        "classwise_temperature_scaling",
        "shrinkage_classwise_scaling",
        "frequency_aware_shrinkage",
    ]
    for run_dir in sorted((TASK04_DIR / "artifacts").glob("*")):
        if not run_dir.is_dir():
            continue
        payload = None
        source_path = None
        for method in preferred_methods:
            candidate = run_dir / method / "metrics.json"
            if candidate.exists():
                try:
                    payload = read_json(candidate)
                    source_path = candidate
                    break
                except Exception:
                    continue
        if payload is None:
            continue
        try:
            run_name = run_dir.name
            dataset_slug, model_name, seed_token = run_name.rsplit("__", 2)
            seed = int(seed_token.replace("seed", ""))
            class_counts_test = payload.get("class_counts_test", []) or []
            minority_classes = [int(x) for x in payload.get("minority_classes", [])]
            minority_count = len(minority_classes)
            test_min_count = min(class_counts_test) if class_counts_test else None
            test_max_count = max(class_counts_test) if class_counts_test else None
            imbalance_ratio = None
            if class_counts_test and test_min_count and test_min_count > 0:
                imbalance_ratio = float(test_max_count / test_min_count)
            minority_mass = None
            if class_counts_test and minority_classes:
                total = float(sum(class_counts_test))
                if total > 0:
                    minority_mass = float(sum(class_counts_test[idx] for idx in minority_classes if idx < len(class_counts_test)) / total)
            records.append(
                {
                    "run_name": run_name,
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "seed": seed,
                    "class_counts_test": json.dumps(class_counts_test),
                    "minority_classes": json.dumps(minority_classes),
                    "minority_class_count": minority_count,
                    "test_min_count": test_min_count,
                    "test_max_count": test_max_count,
                    "imbalance_ratio": imbalance_ratio,
                    "imbalance_stratum": classify_imbalance_ratio(imbalance_ratio),
                    "minority_mass": minority_mass,
                    "task04_metadata_path": source_path.relative_to(EXP_DIR) if source_path else None,
                }
            )
        except Exception as exc:
            safe_print(f"[warn] failed parsing task_04 metadata for {run_dir}: {exc}")
    return pd.DataFrame(records)


def load_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    full_df = pd.read_csv(TASK04_DIR / "tables" / "summary_metrics.csv")
    ablation_df = pd.read_csv(TASK05_DIR / "tables" / "ablation_metrics.csv")
    stability_df = pd.read_csv(TASK05_DIR / "tables" / "stability_summary.csv")
    prior_regime_df = pd.read_csv(TASK05_DIR / "tables" / "regime_map.csv")
    return full_df, ablation_df, stability_df, prior_regime_df


def enrich_full_metrics(
    full_df: pd.DataFrame,
    dataset_meta: pd.DataFrame,
    training_meta: pd.DataFrame,
    run_meta: pd.DataFrame,
) -> pd.DataFrame:
    merged = full_df.copy()
    if not dataset_meta.empty:
        merged = merged.merge(dataset_meta, on="dataset_slug", how="left", suffixes=("", "_dataset"))
    if not training_meta.empty:
        merged = merged.merge(
            training_meta,
            on=["dataset_slug", "model_name", "seed"],
            how="left",
            suffixes=("", "_training"),
        )
    if not run_meta.empty:
        merged = merged.merge(run_meta, on=["run_name", "dataset_slug", "model_name", "seed"], how="left")
    return merged


def metric_direction_map(columns: Iterable[str]) -> dict[str, bool]:
    lower_is_better_map: dict[str, bool] = {}
    for col in columns:
        if "accuracy" in col or "coverage_at_risk" in col:
            lower_is_better_map[col] = False
        else:
            lower_is_better_map[col] = True
    return lower_is_better_map


def aggregate_method_metrics(df: pd.DataFrame, metric_cols: list[str], group_cols: list[str]) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    grouped = df.groupby(group_cols, dropna=False)
    for keys, group in grouped:
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {col: key for col, key in zip(group_cols, keys)}
        row["n_units"] = int(group["run_name"].nunique()) if "run_name" in group.columns else int(len(group))
        for metric in metric_cols:
            ci = bootstrap_ci(group[metric].dropna().tolist(), seed=17)
            row[f"{metric}_mean"] = ci["mean"]
            row[f"{metric}_ci_low"] = ci["ci_low"]
            row[f"{metric}_ci_high"] = ci["ci_high"]
        records.append(row)
    return pd.DataFrame(records)


def paired_comparison_table(df: pd.DataFrame, metrics: list[str]) -> pd.DataFrame:
    results: list[dict[str, Any]] = []
    index_cols = ["run_name", "dataset_slug", "model_name", "seed"]
    direction_map = metric_direction_map(metrics)
    for metric in metrics:
        pivot = df.pivot_table(index=index_cols, columns="method", values=metric, aggfunc="first")
        if BASELINE_METHOD not in pivot.columns:
            continue
        for method in METHOD_ORDER:
            if method == BASELINE_METHOD or method not in pivot.columns:
                continue
            summary = paired_bootstrap_summary(
                pivot,
                baseline_col=BASELINE_METHOD,
                candidate_col=method,
                lower_is_better=direction_map.get(metric, True),
                seed=11,
            )
            summary["metric"] = metric
            results.append(summary)
    return pd.DataFrame(results)


def choose_regime(
    row: pd.Series,
    primary_metric: str,
    minority_metric: str | None,
    primary_tolerance: float,
    minority_tolerance: float,
) -> str:
    def value(method: str, metric: str) -> float | None:
        key = f"{metric}__{method}"
        val = row.get(key)
        if pd.isna(val):
            return None
        return float(val)

    global_primary = value(BASELINE_METHOD, primary_metric)
    if global_primary is None:
        return "insufficient_data"

    def improvement(method: str, metric: str) -> float | None:
        cand = value(method, metric)
        if cand is None:
            return None
        return float(global_primary - cand) if metric == primary_metric else float(value(BASELINE_METHOD, metric) - cand)  # type: ignore[arg-type]

    best_classwise_improvement = max(
        [imp for method in CLASSWISE_METHODS if (imp := improvement(method, primary_metric)) is not None] or [0.0]
    )
    best_regularized_improvement = max(
        [imp for method in REGULARIZED_METHODS if (imp := improvement(method, primary_metric)) is not None] or [0.0]
    )
    minority_classwise = 0.0
    minority_regularized = 0.0
    if minority_metric:
        base_minority = value(BASELINE_METHOD, minority_metric)
        if base_minority is not None:
            minority_classwise = max(
                [
                    float(base_minority - value(method, minority_metric))
                    for method in CLASSWISE_METHODS
                    if value(method, minority_metric) is not None
                ]
                or [0.0]
            )
            minority_regularized = max(
                [
                    float(base_minority - value(method, minority_metric))
                    for method in REGULARIZED_METHODS
                    if value(method, minority_metric) is not None
                ]
                or [0.0]
            )

    classwise_signal = (best_classwise_improvement > primary_tolerance) or (minority_classwise > minority_tolerance)
    regularized_signal = (best_regularized_improvement > primary_tolerance) or (minority_regularized > minority_tolerance)

    if not classwise_signal and not regularized_signal:
        return "global_sufficient"
    if regularized_signal and (best_regularized_improvement >= best_classwise_improvement - primary_tolerance / 2):
        return "regularization_necessary"
    if classwise_signal:
        return "classwise_helps"
    return "global_sufficient"


def build_regime_assignments(full_df: pd.DataFrame, primary_metric: str, minority_metric: str | None) -> pd.DataFrame:
    unit_cols = ["run_name", "dataset_slug", "model_name", "seed", "imbalance_ratio", "imbalance_stratum", "minority_class_count", "test_min_count", "test_max_count", "minority_mass"]
    present_unit_cols = [col for col in unit_cols if col in full_df.columns]
    metrics = [primary_metric]
    if minority_metric:
        metrics.append(minority_metric)
    wide = full_df.pivot_table(index=present_unit_cols, columns="method", values=metrics, aggfunc="first")
    if wide.empty:
        return pd.DataFrame()
    wide.columns = [f"{metric}__{method}" for metric, method in wide.columns]
    wide = wide.reset_index()

    primary_values = full_df[primary_metric].dropna().to_numpy(dtype=float)
    primary_tolerance = max(1e-5, float(np.nanmedian(np.abs(primary_values))) * 0.02) if primary_values.size else 1e-5
    minority_tolerance = 0.005
    if minority_metric and minority_metric in full_df.columns:
        minority_values = full_df[minority_metric].dropna().to_numpy(dtype=float)
        if minority_values.size:
            minority_tolerance = max(0.0025, float(np.nanmedian(np.abs(minority_values))) * 0.05)

    wide["regime"] = wide.apply(
        lambda row: choose_regime(row, primary_metric, minority_metric, primary_tolerance, minority_tolerance), axis=1
    )
    wide["primary_metric"] = primary_metric
    wide["minority_metric"] = minority_metric
    wide["primary_tolerance"] = primary_tolerance
    wide["minority_tolerance"] = minority_tolerance
    return wide


def summarize_regimes(regime_df: pd.DataFrame) -> pd.DataFrame:
    if regime_df.empty:
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for stratum, group in regime_df.groupby("imbalance_stratum", dropna=False):
        counts = group["regime"].value_counts().to_dict()
        row = {
            "imbalance_stratum": stratum,
            "n_units": int(len(group)),
            "global_sufficient": int(counts.get("global_sufficient", 0)),
            "classwise_helps": int(counts.get("classwise_helps", 0)),
            "regularization_necessary": int(counts.get("regularization_necessary", 0)),
            "dominant_regime": max(counts, key=counts.get) if counts else None,
            "mean_imbalance_ratio": safe_mean(group["imbalance_ratio"]) if "imbalance_ratio" in group else None,
            "mean_minority_class_count": safe_mean(group["minority_class_count"]) if "minority_class_count" in group else None,
        }
        rows.append(row)
    return pd.DataFrame(rows)


def collect_full_curve_records() -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for curve_path in sorted((TASK04_DIR / "artifacts").glob("*/*/risk_coverage_curve.csv")):
        try:
            run_name = curve_path.parent.parent.name
            method = curve_path.parent.name
            dataset_slug, model_name, seed_token = run_name.rsplit("__", 2)
            seed = int(seed_token.replace("seed", ""))
            records.append(
                {
                    "run_name": run_name,
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "seed": seed,
                    "method": method,
                    "curve_path": curve_path,
                }
            )
        except Exception as exc:
            safe_print(f"[warn] failed parsing curve path {curve_path}: {exc}")
    return pd.DataFrame(records)


def load_curve(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "coverage" not in df.columns or "risk" not in df.columns:
        return pd.DataFrame()
    subset_cols = ["coverage", "risk"]
    if "minority_risk" in df.columns:
        subset_cols.append("minority_risk")
    if "macro_selective_risk" in df.columns:
        subset_cols.append("macro_selective_risk")
    curve = df[subset_cols].copy()
    curve = curve.dropna(subset=["coverage"]).sort_values("coverage")
    curve = curve.drop_duplicates(subset=["coverage"], keep="last")
    return curve


def interpolate_curve(curve_df: pd.DataFrame, grid: np.ndarray, value_col: str) -> np.ndarray | None:
    if curve_df.empty or value_col not in curve_df.columns:
        return None
    data = curve_df.dropna(subset=["coverage", value_col])
    if data.empty:
        return None
    x = data["coverage"].to_numpy(dtype=float)
    y = data[value_col].to_numpy(dtype=float)
    order = np.argsort(x)
    x = x[order]
    y = y[order]
    if np.unique(x).size < 2:
        return None
    return np.interp(grid, x, y, left=np.nan, right=y[-1])


def build_curve_aggregate(curve_records: pd.DataFrame) -> pd.DataFrame:
    grid = np.linspace(0.05, 1.0, 50)
    rows: list[dict[str, Any]] = []
    for method, group in curve_records.groupby("method"):
        risk_stack: list[np.ndarray] = []
        minority_stack: list[np.ndarray] = []
        for path in group["curve_path"]:
            curve = load_curve(Path(path))
            risk_vec = interpolate_curve(curve, grid, "risk")
            if risk_vec is not None:
                risk_stack.append(risk_vec)
            minority_vec = interpolate_curve(curve, grid, "minority_risk")
            if minority_vec is not None:
                minority_stack.append(minority_vec)
        if not risk_stack:
            continue
        risk_arr = np.vstack(risk_stack)
        minority_arr = np.vstack(minority_stack) if minority_stack else None
        for idx, coverage in enumerate(grid):
            row = {
                "method": method,
                "coverage": float(coverage),
                "risk_mean": float(np.nanmean(risk_arr[:, idx])),
                "risk_ci_low": float(np.nanquantile(risk_arr[:, idx], 0.025)),
                "risk_ci_high": float(np.nanquantile(risk_arr[:, idx], 0.975)),
                "n_curves": int(risk_arr.shape[0]),
            }
            if minority_arr is not None:
                row["minority_risk_mean"] = float(np.nanmean(minority_arr[:, idx]))
                row["minority_risk_ci_low"] = float(np.nanquantile(minority_arr[:, idx], 0.025))
                row["minority_risk_ci_high"] = float(np.nanquantile(minority_arr[:, idx], 0.975))
            rows.append(row)
    return pd.DataFrame(rows)


def plot_risk_coverage(curve_df: pd.DataFrame) -> Path | None:
    if curve_df.empty:
        return None
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
    for ax, value_col, title, ylabel in [
        (axes[0], "risk_mean", "Risk-Coverage", "Risk"),
        (axes[1], "minority_risk_mean", "Minority Risk-Coverage", "Minority Risk"),
    ]:
        plotted = False
        for method in METHOD_ORDER:
            subset = curve_df[curve_df["method"] == method].sort_values("coverage")
            if subset.empty or value_col not in subset.columns:
                continue
            color = METHOD_COLORS.get(method, "#333333")
            ax.plot(subset["coverage"], subset[value_col], label=METHOD_LABELS.get(method, method), color=color, linewidth=2)
            low = subset.get(value_col.replace("_mean", "_ci_low"))
            high = subset.get(value_col.replace("_mean", "_ci_high"))
            if low is not None and high is not None:
                ax.fill_between(subset["coverage"], low, high, color=color, alpha=0.15)
            plotted = True
        ax.set_title(title)
        ax.set_xlabel("Coverage")
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.25, linestyle=":")
        if plotted:
            ax.legend(frameon=False)
    path = FIG_DIR / "risk_coverage_curves.png"
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def plot_aurc_comparison(paired_df: pd.DataFrame) -> Path | None:
    if paired_df.empty or "metric" not in paired_df.columns:
        return None
    subset = paired_df[paired_df["metric"] == "test_aurc"].copy()
    if subset.empty:
        return None
    subset = subset.sort_values("mean_improvement", ascending=True)
    fig, ax = plt.subplots(figsize=(8, 4.8), constrained_layout=True)
    y = np.arange(len(subset))
    ax.barh(
        y,
        subset["mean_improvement"],
        color=[METHOD_COLORS.get(m, "#777777") for m in subset["candidate"]],
        alpha=0.85,
    )
    left_err = subset["mean_improvement"] - subset["ci_low"]
    right_err = subset["ci_high"] - subset["mean_improvement"]
    ax.errorbar(
        subset["mean_improvement"],
        y,
        xerr=[left_err, right_err],
        fmt="none",
        ecolor="#222222",
        capsize=3,
        linewidth=1.2,
    )
    ax.set_yticks(y, [METHOD_LABELS.get(m, m) for m in subset["candidate"]])
    ax.axvline(0.0, color="#222222", linewidth=1, linestyle="--")
    ax.set_xlabel("Improvement vs Global (AURC, positive is better)")
    ax.set_title("Paired AURC Comparison Against Global Scaling")
    ax.grid(axis="x", alpha=0.25, linestyle=":")
    path = FIG_DIR / "aurc_comparisons.png"
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def plot_calibration_sensitivity(ablation_df: pd.DataFrame, delta_metric: str) -> Path | None:
    if ablation_df.empty or delta_metric not in ablation_df.columns:
        return None
    subset = ablation_df[ablation_df["method"].isin(CLASSWISE_METHODS + REGULARIZED_METHODS)].copy()
    if subset.empty:
        return None
    summary = (
        subset.groupby(["fraction", "method"], dropna=False)[delta_metric]
        .agg(["mean", "std", "count"])
        .reset_index()
        .rename(columns={"mean": "metric_mean", "std": "metric_std", "count": "n"})
    )
    summary["sem"] = summary["metric_std"] / np.sqrt(summary["n"].clip(lower=1))
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    for method in METHOD_ORDER:
        method_df = summary[summary["method"] == method].sort_values("fraction")
        if method_df.empty:
            continue
        color = METHOD_COLORS.get(method, "#777777")
        ax.plot(method_df["fraction"], method_df["metric_mean"], marker="o", linewidth=2, color=color, label=METHOD_LABELS.get(method, method))
        ax.fill_between(
            method_df["fraction"],
            method_df["metric_mean"] - 1.96 * method_df["sem"].fillna(0.0),
            method_df["metric_mean"] + 1.96 * method_df["sem"].fillna(0.0),
            color=color,
            alpha=0.12,
        )
    ax.axhline(0.0, color="#222222", linewidth=1, linestyle="--")
    ax.set_xlabel("Calibration Fraction")
    ax.set_ylabel(delta_metric.replace("delta_vs_global__", "").replace("_", " "))
    ax.set_title("Calibration-Size Sensitivity vs Global Scaling")
    ax.grid(alpha=0.25, linestyle=":")
    ax.legend(frameon=False)
    path = FIG_DIR / "calibration_size_sensitivity.png"
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def plot_minority_diagnostics(full_df: pd.DataFrame, minority_metric: str | None, primary_metric: str) -> Path | None:
    if full_df.empty or minority_metric is None or minority_metric not in full_df.columns:
        return None
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
    delta_frames = []
    for method in CLASSWISE_METHODS + REGULARIZED_METHODS:
        subset = full_df[full_df["method"].isin([BASELINE_METHOD, method])].copy()
        wide = subset.pivot_table(
            index=["run_name", "imbalance_ratio", "imbalance_stratum"],
            columns="method",
            values=[minority_metric, primary_metric],
            aggfunc="first",
        )
        if wide.empty:
            continue
        wide.columns = [f"{metric}__{meth}" for metric, meth in wide.columns]
        wide = wide.reset_index()
        min_base = f"{minority_metric}__{BASELINE_METHOD}"
        min_cand = f"{minority_metric}__{method}"
        pri_base = f"{primary_metric}__{BASELINE_METHOD}"
        pri_cand = f"{primary_metric}__{method}"
        if not {min_base, min_cand, pri_base, pri_cand}.issubset(wide.columns):
            continue
        wide["delta_minority"] = wide[min_base] - wide[min_cand]
        wide["delta_primary"] = wide[pri_base] - wide[pri_cand]
        wide["method"] = method
        delta_frames.append(wide)
    if not delta_frames:
        plt.close(fig)
        return None
    delta_df = pd.concat(delta_frames, ignore_index=True)
    for method in METHOD_ORDER:
        subset = delta_df[delta_df["method"] == method]
        if subset.empty:
            continue
        axes[0].scatter(
            subset["imbalance_ratio"],
            subset["delta_minority"],
            label=METHOD_LABELS.get(method, method),
            color=METHOD_COLORS.get(method, "#777777"),
            alpha=0.8,
        )
    axes[0].axhline(0.0, color="#222222", linestyle="--", linewidth=1)
    axes[0].set_xlabel("Imbalance Ratio")
    axes[0].set_ylabel("Minority-Risk Improvement vs Global")
    axes[0].set_title("Minority Diagnostics by Imbalance")
    axes[0].grid(alpha=0.25, linestyle=":")
    axes[0].legend(frameon=False)

    summary = (
        delta_df.groupby(["imbalance_stratum", "method"], dropna=False)[["delta_minority", "delta_primary"]]
        .mean()
        .reset_index()
    )
    strata = [s for s in ["balanced", "moderate", "high", "extreme", "unknown"] if s in set(summary["imbalance_stratum"])]
    x = np.arange(len(strata))
    width = 0.35
    methods = [m for m in CLASSWISE_METHODS + REGULARIZED_METHODS if m in set(summary["method"])]
    offsets = np.linspace(-width, width, num=max(len(methods), 1))
    for offset, method in zip(offsets, methods):
        vals = []
        for stratum in strata:
            cell = summary[(summary["imbalance_stratum"] == stratum) & (summary["method"] == method)]
            vals.append(float(cell["delta_minority"].iloc[0]) if not cell.empty else 0.0)
        axes[1].bar(x + offset, vals, width=0.25, color=METHOD_COLORS.get(method, "#777777"), alpha=0.85, label=METHOD_LABELS.get(method, method))
    axes[1].axhline(0.0, color="#222222", linestyle="--", linewidth=1)
    axes[1].set_xticks(x, strata)
    axes[1].set_ylabel("Mean Minority-Risk Improvement")
    axes[1].set_title("Minority Improvement by Imbalance Stratum")
    axes[1].grid(axis="y", alpha=0.25, linestyle=":")
    path = FIG_DIR / "minority_class_diagnostics.png"
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def plot_regime_map(regime_df: pd.DataFrame) -> Path | None:
    if regime_df.empty or "imbalance_ratio" not in regime_df.columns:
        return None
    regime_palette = {
        "global_sufficient": "#9C755F",
        "classwise_helps": "#59A14F",
        "regularization_necessary": "#E15759",
        "insufficient_data": "#BAB0AC",
    }
    fig, ax = plt.subplots(figsize=(8, 5.5), constrained_layout=True)
    for regime, group in regime_df.groupby("regime", dropna=False):
        ax.scatter(
            group["imbalance_ratio"],
            group["test_min_count"],
            s=65,
            color=regime_palette.get(regime, "#777777"),
            alpha=0.85,
            label=regime.replace("_", " "),
            edgecolors="white",
            linewidths=0.5,
        )
    ax.set_xscale("log")
    ax.set_xlabel("Imbalance Ratio (max/min class count)")
    ax.set_ylabel("Minority Class Test Count")
    ax.set_title("Imbalance-Stratified Regime Map")
    ax.grid(alpha=0.25, linestyle=":")
    ax.legend(frameon=False)
    path = FIG_DIR / "regime_map.png"
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def detect_research_seeds(full_df: pd.DataFrame, paired_df: pd.DataFrame, primary_metric: str) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    if full_df.empty or paired_df.empty:
        return seeds

    aurc_raw = paired_df[(paired_df["metric"] == primary_metric) & (paired_df["candidate"] == "raw_confidence")]
    if not aurc_raw.empty:
        row = aurc_raw.iloc[0]
        if row["wins"] >= 4 and (row["win_rate"] or 0.0) >= 0.25 and (row["mean_improvement"] or 0.0) > 0:
            seeds.append(
                {
                    "title": "Raw confidence beats global scaling on selective risk in a non-trivial subset",
                    "summary": "Across full-calibration dataset-model-seed units, raw confidence outperformed global scaling on the primary selective-risk metric often enough to suggest a calibration-vs-selection tradeoff rather than a universal benefit from temperature scaling.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "metric": primary_metric,
                        "wins_vs_global": int(row["wins"]),
                        "losses_vs_global": int(row["losses"]),
                        "mean_improvement": row["mean_improvement"],
                        "ci_low": row["ci_low"],
                        "ci_high": row["ci_high"],
                    },
                    "follow_up_questions": [
                        "When does temperature scaling improve NLL but worsen ranking for selective prediction?",
                        "Is the effect concentrated in near-separable datasets or in models with already sharp logits?",
                        "Can rank-preserving regularizers recover calibration gains without hurting AURC?",
                    ],
                    "tags": ["selective_prediction", "calibration", "negative_result", "ranking"],
                    "confidence": "medium",
                    "evidence_paths": [
                        str((TASK_DIR / "tables" / "paired_method_comparisons.csv").relative_to(TASK_DIR)),
                        str((FIG_DIR / "aurc_comparisons.png").relative_to(TASK_DIR)),
                    ],
                }
            )
    return seeds


def build_report(
    full_df: pd.DataFrame,
    paired_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    regime_summary_df: pd.DataFrame,
    primary_metric: str,
    minority_metric: str | None,
) -> str:
    lines: list[str] = []
    n_units = int(full_df["run_name"].nunique()) if "run_name" in full_df.columns else 0
    n_datasets = int(full_df["dataset_slug"].nunique()) if "dataset_slug" in full_df.columns else 0
    n_methods = int(full_df["method"].nunique()) if "method" in full_df.columns else 0
    lines.append("# Cross-Dataset Calibration Summary")
    lines.append("")
    lines.append(
        f"Benchmark coverage: {n_datasets} datasets, {n_units} dataset-model-seed units, {n_methods} calibration methods. "
        f"Primary comparison metric: `{primary_metric}`."
    )
    if minority_metric:
        lines.append(f"Minority diagnostic metric: `{minority_metric}`.")
    lines.append("")

    lines.append("## Main Findings")
    if not regime_df.empty:
        counts = regime_df["regime"].value_counts().to_dict()
        lines.append(
            f"- Global scaling is sufficient in {counts.get('global_sufficient', 0)} of {len(regime_df)} full-calibration units."
        )
        lines.append(
            f"- Unregularized classwise scaling helps in {counts.get('classwise_helps', 0)} units."
        )
        lines.append(
            f"- Regularization is necessary in {counts.get('regularization_necessary', 0)} units."
        )
    else:
        lines.append("- Regime assignment could not be computed because the required paired metrics were not available.")

    lines.append("")
    lines.append("## Paired Results vs Global Scaling")
    if paired_df.empty:
        lines.append("- No paired comparison table could be produced.")
    else:
        focus = paired_df[paired_df["metric"] == primary_metric].sort_values("mean_improvement", ascending=False)
        for _, row in focus.iterrows():
            lines.append(
                f"- {METHOD_LABELS.get(row['candidate'], row['candidate'])}: "
                f"mean improvement {row['mean_improvement']:.6f} "
                f"(95% CI {row['ci_low']:.6f}, {row['ci_high']:.6f}); "
                f"wins/losses/ties = {int(row['wins'])}/{int(row['losses'])}/{int(row['ties'])}."
            )

    if not regime_summary_df.empty:
        lines.append("")
        lines.append("## Regime by Imbalance Stratum")
        for _, row in regime_summary_df.iterrows():
            lines.append(
                f"- {row['imbalance_stratum']}: dominant regime `{row['dominant_regime']}` over {int(row['n_units'])} units "
                f"(global={int(row['global_sufficient'])}, classwise={int(row['classwise_helps'])}, regularized={int(row['regularization_necessary'])})."
            )

    lines.append("")
    lines.append("## Output Files")
    lines.append("- `results.json` for the machine-readable summary.")
    lines.append("- `tables/aggregate_method_metrics.csv` for bootstrapped method-level aggregates.")
    lines.append("- `tables/paired_method_comparisons.csv` for paired win/loss and CI summaries.")
    lines.append("- `tables/regime_assignments.csv` and `figures/regime_map.png` for the final regime map.")
    return "\n".join(lines) + "\n"


def collect_results_summary(
    full_df: pd.DataFrame,
    ablation_df: pd.DataFrame,
    paired_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    regime_summary_df: pd.DataFrame,
    primary_metric: str,
    minority_metric: str | None,
    discovered_columns: dict[str, Any],
    output_paths: dict[str, Any],
    research_seeds: list[dict[str, Any]],
) -> dict[str, Any]:
    regime_counts = regime_df["regime"].value_counts().to_dict() if not regime_df.empty else {}
    paired_focus = paired_df[paired_df["metric"] == primary_metric] if not paired_df.empty else pd.DataFrame()
    paired_focus_records = paired_focus.sort_values("mean_improvement", ascending=False).to_dict(orient="records") if not paired_focus.empty else []
    return {
        "project_root": str(PROJECT_ROOT),
        "exp_root": str(EXP_DIR),
        "task_dir": str(TASK_DIR),
        "inputs": {
            "task_04_summary_metrics": str((TASK04_DIR / "tables" / "summary_metrics.csv").relative_to(EXP_DIR)),
            "task_05_ablation_metrics": str((TASK05_DIR / "tables" / "ablation_metrics.csv").relative_to(EXP_DIR)),
            "task_05_stability_summary": str((TASK05_DIR / "tables" / "stability_summary.csv").relative_to(EXP_DIR)),
            "task_05_regime_map": str((TASK05_DIR / "tables" / "regime_map.csv").relative_to(EXP_DIR)),
        },
        "counts": {
            "full_rows": int(len(full_df)),
            "ablation_rows": int(len(ablation_df)),
            "n_full_units": int(full_df["run_name"].nunique()) if "run_name" in full_df.columns else 0,
            "n_datasets": int(full_df["dataset_slug"].nunique()) if "dataset_slug" in full_df.columns else 0,
            "n_models": int(full_df["model_name"].nunique()) if "model_name" in full_df.columns else 0,
        },
        "primary_metric": primary_metric,
        "minority_metric": minority_metric,
        "discovered_columns": discovered_columns,
        "regime_counts": regime_counts,
        "regime_by_stratum": regime_summary_df.to_dict(orient="records"),
        "paired_results_primary_metric": paired_focus_records,
        "outputs": output_paths,
        "research_seeds": research_seeds or None,
    }


def save_dataframe(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(path, index=False)


def runtime_versions() -> dict[str, str | None]:
    versions = {}
    for pkg in ["numpy", "pandas", "matplotlib", "scikit-learn", "torch", "transformers", "datasets", "accelerate", "peft"]:
        try:
            versions[pkg] = importlib_metadata.version(pkg)
        except Exception:
            versions[pkg] = None
    return versions


def main() -> int:
    ensure_dirs()
    safe_print("[info] deriving project paths from script location")
    safe_print(f"[info] project_root={PROJECT_ROOT}")
    safe_print("[info] loading summary tables")

    dataset_meta = collect_dataset_metadata()
    training_meta = collect_training_summaries()
    run_meta = collect_run_metadata_from_task04()
    full_df, ablation_df, stability_df, prior_regime_df = load_tables()

    discovered = {
        "full_metric_columns": discover_metric_columns(full_df.columns),
        "ablation_metric_columns": discover_metric_columns(ablation_df.columns),
        "stability_metric_columns": discover_metric_columns(stability_df.columns),
    }

    full_df = enrich_full_metrics(full_df, dataset_meta, training_meta, run_meta)
    if "fraction" not in ablation_df.columns:
        ablation_df["fraction"] = np.nan

    primary_metric = select_metric_column(
        full_df.columns,
        ["test_aurc", "test_nll", "test_ece", "test_brier"],
    )
    if primary_metric is None:
        raise RuntimeError("No suitable primary metric found in task_04 summary table.")

    minority_metric = best_available_cov_metric(full_df.columns, "test_minority_risk_at_cov_")
    if minority_metric is None:
        minority_metric = select_metric_column(full_df.columns, ["test_class_conditional_ece_macro"])

    safe_print(f"[info] primary_metric={primary_metric}")
    safe_print(f"[info] minority_metric={minority_metric}")

    aggregate_metric_candidates = [
        metric
        for metric in [
            "test_accuracy",
            "test_nll",
            "test_ece",
            "test_brier",
            "test_aurc",
            best_available_cov_metric(full_df.columns, "test_risk_at_cov_"),
            best_available_cov_metric(full_df.columns, "test_accuracy_at_cov_"),
            minority_metric,
        ]
        if metric is not None and metric in full_df.columns
    ]
    aggregate_metrics = list(dict.fromkeys(aggregate_metric_candidates))
    method_aggregate_df = aggregate_method_metrics(full_df, aggregate_metrics, ["method"])
    method_dataset_aggregate_df = aggregate_method_metrics(full_df, aggregate_metrics, ["imbalance_stratum", "method"])

    safe_print("[info] computing paired comparisons")
    paired_df = paired_comparison_table(full_df, aggregate_metrics)

    safe_print("[info] assigning regimes")
    regime_df = build_regime_assignments(full_df, primary_metric=primary_metric, minority_metric=minority_metric)
    regime_summary_df = summarize_regimes(regime_df)

    safe_print("[info] aggregating full-calibration risk-coverage curves")
    curve_records = collect_full_curve_records()
    curve_aggregate_df = build_curve_aggregate(curve_records)

    safe_print("[info] preparing ablation summaries")
    ablation_delta_metric = select_metric_column(
        ablation_df.columns,
        [
            "delta_vs_global__test_aurc",
            "delta_vs_global__test_nll",
            "delta_vs_global__test_ece",
            "delta_vs_global__test_brier",
        ],
    )
    ablation_summary_df = pd.DataFrame()
    if ablation_delta_metric is not None:
        ablation_summary_df = (
            ablation_df[ablation_df["method"].isin(CLASSWISE_METHODS + REGULARIZED_METHODS)]
            .groupby(["fraction", "method"], dropna=False)[ablation_delta_metric]
            .agg(["mean", "std", "count"])
            .reset_index()
            .rename(columns={"mean": "delta_mean", "std": "delta_std", "count": "n"})
        )

    safe_print("[info] writing tables")
    save_dataframe(method_aggregate_df, TABLE_DIR / "aggregate_method_metrics.csv")
    save_dataframe(method_dataset_aggregate_df, TABLE_DIR / "aggregate_method_metrics_by_imbalance.csv")
    save_dataframe(paired_df, TABLE_DIR / "paired_method_comparisons.csv")
    save_dataframe(regime_df, TABLE_DIR / "regime_assignments.csv")
    save_dataframe(regime_summary_df, TABLE_DIR / "regime_summary.csv")
    save_dataframe(curve_aggregate_df, TABLE_DIR / "curve_aggregate.csv")
    save_dataframe(ablation_summary_df, TABLE_DIR / "ablation_sensitivity_summary.csv")
    save_dataframe(stability_df, TABLE_DIR / "stability_summary_copy.csv")
    save_dataframe(prior_regime_df, TABLE_DIR / "prior_regime_map_copy.csv")

    safe_print("[info] rendering figures")
    output_paths: dict[str, Any] = {
        "tables": {
            "aggregate_method_metrics": "tables/aggregate_method_metrics.csv",
            "aggregate_method_metrics_by_imbalance": "tables/aggregate_method_metrics_by_imbalance.csv",
            "paired_method_comparisons": "tables/paired_method_comparisons.csv",
            "regime_assignments": "tables/regime_assignments.csv",
            "regime_summary": "tables/regime_summary.csv",
            "curve_aggregate": "tables/curve_aggregate.csv",
            "ablation_sensitivity_summary": "tables/ablation_sensitivity_summary.csv",
        },
        "figures": {},
    }
    for key, path in [
        ("risk_coverage_curves", plot_risk_coverage(curve_aggregate_df)),
        ("aurc_comparisons", plot_aurc_comparison(paired_df)),
        ("minority_class_diagnostics", plot_minority_diagnostics(full_df, minority_metric, primary_metric)),
        (
            "calibration_size_sensitivity",
            plot_calibration_sensitivity(ablation_df, ablation_delta_metric) if ablation_delta_metric else None,
        ),
        ("regime_map", plot_regime_map(regime_df)),
    ]:
        if path is not None:
            output_paths["figures"][key] = str(path.relative_to(TASK_DIR))

    research_seeds = detect_research_seeds(full_df, paired_df, primary_metric)
    if research_seeds:
        if len(research_seeds) == 1:
            write_json(TASK_DIR / "research_seed.json", research_seeds[0])
            output_paths["research_seed"] = "research_seed.json"
        else:
            write_json(TASK_DIR / "research_seeds.json", research_seeds)
            output_paths["research_seeds"] = "research_seeds.json"

    safe_print("[info] writing markdown report and results.json")
    report = build_report(full_df, paired_df, regime_df, regime_summary_df, primary_metric, minority_metric)
    (TASK_DIR / "report.md").write_text(report, encoding="utf-8")
    output_paths["report"] = "report.md"

    results = collect_results_summary(
        full_df=full_df,
        ablation_df=ablation_df,
        paired_df=paired_df,
        regime_df=regime_df,
        regime_summary_df=regime_summary_df,
        primary_metric=primary_metric,
        minority_metric=minority_metric,
        discovered_columns=discovered,
        output_paths=output_paths,
        research_seeds=research_seeds,
    )
    results["runtime"] = {
        "python": sys.version,
        "package_versions": runtime_versions(),
    }
    write_json(TASK_DIR / "results.json", results)
    safe_print("[info] done")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        safe_print(f"[error] {exc}")
        safe_print(traceback.format_exc())
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "project_root": str(PROJECT_ROOT),
            "task_dir": str(TASK_DIR),
        }
        try:
            write_json(TASK_DIR / "results.json", error_payload)
        except Exception:
            pass
        raise