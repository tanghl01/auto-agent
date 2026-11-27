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
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


_PRINT_ENABLED = True
_ORIG_PRINT = print


def print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def to_builtin(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return to_builtin(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(to_builtin(payload), indent=2, sort_keys=True), encoding="utf-8")


def write_csv(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(path, index=False)


def discover_files(root: Path) -> List[Path]:
    candidates: List[Path] = []
    for pattern in [
        "task_02/outputs/*/*/validation_scores.npz",
        "task_02/outputs/*/*/test_scores.npz",
        "task_03/*/neural_tabular/validation_scores.npz",
        "task_03/*/neural_tabular/test_scores.npz",
    ]:
        candidates.extend(root.glob(pattern))
    return sorted({p.resolve() for p in candidates if p.is_file()})


def load_npz(path: Path) -> Dict[str, np.ndarray]:
    with np.load(path, allow_pickle=True) as z:
        return {k: z[k] for k in z.files}


def _ensure_2d(arr: np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(arr)
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2D, got {arr.shape}")
    return arr


def softmax(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    logits = logits - np.max(logits, axis=1, keepdims=True)
    exp = np.exp(logits)
    denom = np.sum(exp, axis=1, keepdims=True)
    denom = np.where(denom <= 0, 1.0, denom)
    return exp / denom


def infer_probs(artifact: Dict[str, np.ndarray]) -> Tuple[np.ndarray, str]:
    preferred = ["probabilities", "probs", "scores", "softmax"]
    for key in preferred:
        if key in artifact:
            arr = _ensure_2d(artifact[key], key).astype(np.float64)
            row_sums = np.sum(arr, axis=1)
            if np.all(np.isfinite(arr)) and np.allclose(row_sums, 1.0, atol=1e-4):
                arr = np.clip(arr, 1e-12, 1.0)
                arr = arr / np.sum(arr, axis=1, keepdims=True)
                return arr, key
    for key in ["logits", "logit", "raw_logits"]:
        if key in artifact:
            arr = _ensure_2d(artifact[key], key).astype(np.float64)
            return softmax(arr), key
    for key, val in artifact.items():
        arr = np.asarray(val)
        if arr.ndim == 2:
            arr = arr.astype(np.float64)
            row_sums = np.sum(arr, axis=1)
            if np.all(np.isfinite(arr)) and np.allclose(row_sums, 1.0, atol=1e-4):
                arr = np.clip(arr, 1e-12, 1.0)
                arr = arr / np.sum(arr, axis=1, keepdims=True)
                return arr, key
    raise ValueError(f"Unable to infer probability matrix from keys={sorted(artifact.keys())}")


def infer_labels(artifact: Dict[str, np.ndarray], probs: np.ndarray) -> np.ndarray:
    for key in ["labels", "y", "targets", "target", "true_labels"]:
        if key in artifact:
            labels = np.asarray(artifact[key])
            if labels.ndim != 1:
                labels = labels.reshape(-1)
            return labels.astype(int)
    if "predicted_labels" in artifact:
        return np.asarray(artifact["predicted_labels"]).astype(int)
    if "predictions" in artifact:
        return np.asarray(artifact["predictions"]).astype(int)
    return np.argmax(probs, axis=1).astype(int)


def infer_indices(artifact: Dict[str, np.ndarray], n_rows: int) -> np.ndarray:
    for key in ["indices", "index", "row_indices"]:
        if key in artifact:
            arr = np.asarray(artifact[key]).reshape(-1)
            if len(arr) == n_rows:
                return arr.astype(int)
    return np.arange(n_rows, dtype=int)


def infer_classes(artifact: Dict[str, np.ndarray], n_classes: int) -> np.ndarray:
    for key in ["classes", "class_names", "class_ids"]:
        if key in artifact:
            arr = np.asarray(artifact[key])
            if arr.ndim == 1 and len(arr) == n_classes:
                return arr
    return np.arange(n_classes)


def parse_dataset_model(path: Path, root: Path) -> Tuple[str, str, str]:
    rel = path.resolve().relative_to(root.resolve())
    parts = rel.parts
    if len(parts) >= 5 and parts[0] == "task_02":
        return parts[2], parts[3], "baseline"
    if len(parts) >= 4 and parts[0] == "task_03":
        return parts[1], parts[2], "neural"
    raise ValueError(f"Unrecognized artifact path layout: {path}")


def compute_curve(y_true: np.ndarray, probs: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true).astype(int).reshape(-1)
    probs = np.asarray(probs, dtype=np.float64)
    if probs.shape[0] != len(y_true):
        raise ValueError("labels and probabilities length mismatch")
    pred = np.argmax(probs, axis=1)
    conf = np.max(probs, axis=1)
    correct = (pred == y_true).astype(np.float64)
    order = np.lexsort((np.arange(len(conf)), -conf))
    conf = conf[order]
    correct = correct[order]
    errors = 1.0 - correct
    n = len(conf)
    cum_err = np.cumsum(errors)
    k = np.arange(1, n + 1, dtype=np.float64)
    coverage = k / float(n)
    risk = cum_err / k
    aurc = float(np.sum(risk) / float(n))
    risk_at_full = float(risk[-1]) if n else float("nan")
    return {
        "sorted_confidence": conf,
        "sorted_correct": correct,
        "coverage": coverage,
        "risk": risk,
        "aurc": aurc,
        "predicted_labels": pred,
        "confidence": np.max(probs, axis=1),
        "correct": correct,
        "risk_at_full_coverage": risk_at_full,
    }


def interpolate_step(x: np.ndarray, y: np.ndarray, target: float) -> float:
    if len(x) == 0:
        return float("nan")
    idx = int(np.searchsorted(x, target, side="left"))
    idx = min(max(idx, 0), len(y) - 1)
    return float(y[idx])


def threshold_at_target_coverage(confidence: np.ndarray, target: float) -> Dict[str, float]:
    confidence = np.asarray(confidence, dtype=np.float64).reshape(-1)
    n = len(confidence)
    if n == 0:
        return {"threshold": float("nan"), "coverage": float("nan"), "deviation": float("nan")}
    q = np.clip(1.0 - target, 0.0, 1.0)
    threshold = float(np.quantile(confidence, q, method="higher"))
    selected = confidence >= threshold
    coverage = float(np.mean(selected))
    return {"threshold": threshold, "coverage": coverage, "deviation": coverage - target}


def bootstrap_ci(values: np.ndarray, n_boot: int = 2000, alpha: float = 0.05, rng: Optional[np.random.Generator] = None) -> Dict[str, float]:
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if len(values) == 0:
        return {"mean": float("nan"), "se": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")}
    mean = float(np.mean(values))
    if len(values) == 1:
        return {"mean": mean, "se": 0.0, "ci_low": mean, "ci_high": mean}
    se = float(np.std(values, ddof=1) / math.sqrt(len(values)))
    rng = rng or np.random.default_rng(0)
    boot = []
    for _ in range(n_boot):
        sample = rng.choice(values, size=len(values), replace=True)
        boot.append(float(np.mean(sample)))
    lo = float(np.quantile(boot, alpha / 2.0))
    hi = float(np.quantile(boot, 1.0 - alpha / 2.0))
    return {"mean": mean, "se": se, "ci_low": lo, "ci_high": hi}


def bootstrap_unit_table(df: pd.DataFrame, group_cols: Sequence[str], metric_cols: Sequence[str], n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    rng = np.random.default_rng(seed)
    groups = list(df.groupby(list(group_cols), dropna=False))
    if not groups:
        return pd.DataFrame(rows)
    for key, gdf in groups:
        key_vals = key if isinstance(key, tuple) else (key,)
        out: Dict[str, Any] = {col: val for col, val in zip(group_cols, key_vals)}
        for metric in metric_cols:
            vals = gdf[metric].to_numpy(dtype=np.float64)
            vals = vals[np.isfinite(vals)]
            stats = bootstrap_ci(vals, n_boot=n_boot, rng=rng)
            out[f"{metric}_mean"] = stats["mean"]
            out[f"{metric}_se"] = stats["se"]
            out[f"{metric}_ci_low"] = stats["ci_low"]
            out[f"{metric}_ci_high"] = stats["ci_high"]
        rows.append(out)
    return pd.DataFrame(rows)


def resample_dataset_level(df: pd.DataFrame, metric_cols: Sequence[str], n_boot: int = 5000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    datasets = sorted(df["dataset_slug"].unique().tolist())
    rows: List[Dict[str, Any]] = []
    for metric in metric_cols:
        base = float(df[metric].mean()) if len(df) else float("nan")
        boots = []
        for _ in range(n_boot):
            sampled = rng.choice(datasets, size=len(datasets), replace=True)
            vals = []
            for ds in sampled:
                vals.append(float(df.loc[df["dataset_slug"] == ds, metric].mean()))
            boots.append(float(np.mean(vals)))
        arr = np.asarray(boots, dtype=np.float64)
        rows.append(
            {
                "metric": metric,
                "mean": base,
                "se": float(np.std(arr, ddof=1)),
                "ci_low": float(np.quantile(arr, 0.025)),
                "ci_high": float(np.quantile(arr, 0.975)),
            }
        )
    return pd.DataFrame(rows)


def summarize_metric_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    prefixes = ["risk_at_cov_", "coverage_at_risk_", "threshold_at_cov_", "threshold_at_risk_", "delta_", "coverage_deviation_"]
    out: Dict[str, List[str]] = {}
    for prefix in prefixes:
        out[prefix] = sorted([c for c in columns if str(c).startswith(prefix)])
    return out


def main() -> None:
    project_root = Path(__file__).resolve().parent
    scan_root = project_root.parent
    out_dir = project_root
    safe_print(f"Scanning artifacts under {scan_root}")
    files = discover_files(scan_root)
    if not files:
        raise FileNotFoundError("No score artifacts found under task_02/task_03.")

    records: List[Dict[str, Any]] = []
    curve_records: List[Dict[str, Any]] = []
    log_records: List[Dict[str, Any]] = []
    target_coverages = [0.90, 0.95, 0.99]
    errors: List[Dict[str, Any]] = []

    for i, path in enumerate(files, 1):
        try:
            dataset_slug, model_name, model_family = parse_dataset_model(path, scan_root)
            split = "validation" if "validation" in path.name else "test"
            artifact = load_npz(path)
            probs, source_key = infer_probs(artifact)
            y_true = infer_labels(artifact, probs)
            indices = infer_indices(artifact, len(y_true))
            classes = infer_classes(artifact, probs.shape[1])
            curve = compute_curve(y_true, probs)
            row: Dict[str, Any] = {
                "dataset_slug": dataset_slug,
                "model_name": model_name,
                "model_family": model_family,
                "split": split,
                "path": str(path),
                "source_key": source_key,
                "n_rows": int(len(y_true)),
                "n_classes": int(probs.shape[1]),
                "aurc": float(curve["aurc"]),
                "error_rate": float(np.mean(1.0 - curve["correct"])),
                "accuracy": float(np.mean(curve["correct"])),
            }
            for cov in target_coverages:
                row[f"risk_at_cov_{cov:.2f}"] = interpolate_step(curve["coverage"], curve["risk"], cov)
                tc = threshold_at_target_coverage(curve["confidence"], cov)
                row[f"threshold_at_cov_{cov:.2f}"] = tc["threshold"]
                row[f"achieved_coverage_at_cov_{cov:.2f}"] = tc["coverage"]
                row[f"coverage_deviation_at_cov_{cov:.2f}"] = tc["deviation"]
            records.append(row)
            curve_records.append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "split": split,
                    "path": str(path),
                    "coverage": curve["coverage"].tolist(),
                    "risk": curve["risk"].tolist(),
                    "confidence_sorted": curve["sorted_confidence"].tolist(),
                    "correct_sorted": curve["sorted_correct"].tolist(),
                    "n_rows": int(len(y_true)),
                }
            )
            log_records.append(
                {
                    "path": str(path),
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "split": split,
                    "keys": sorted(list(artifact.keys())),
                    "n_rows": int(len(y_true)),
                    "n_classes": int(probs.shape[1]),
                    "index_preview": indices[:5].tolist() if len(indices) else [],
                    "class_preview": to_builtin(classes[:5]) if len(np.asarray(classes)) else [],
                }
            )
            if i % 10 == 0:
                safe_print(f"Processed {i}/{len(files)} artifacts")
        except Exception as exc:
            errors.append(
                {
                    "path": str(path),
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(limit=2),
                }
            )

    if not records:
        raise RuntimeError("No metrics could be computed.")

    metric_df = pd.DataFrame(records)
    metric_df = metric_df.sort_values(["dataset_slug", "model_name", "split"]).reset_index(drop=True)

    metric_cols = [c for c in metric_df.columns if c in {"aurc", "accuracy", "error_rate"} or c.startswith("risk_at_cov_") or c.startswith("threshold_at_cov_") or c.startswith("achieved_coverage_at_cov_") or c.startswith("coverage_deviation_at_cov_")]
    prefix_summary = summarize_metric_columns(metric_df.columns.tolist())

    per_dataset_stats = bootstrap_unit_table(metric_df, ["dataset_slug", "model_name", "split"], metric_cols=["aurc", "accuracy", "error_rate"], n_boot=2000, seed=1)
    coverage_cols = [c for c in metric_df.columns if c.startswith("coverage_deviation_at_cov_")]
    coverage_summary = bootstrap_unit_table(metric_df, ["dataset_slug", "model_name", "split"], metric_cols=coverage_cols, n_boot=2000, seed=2) if coverage_cols else pd.DataFrame()

    main_split = metric_df[metric_df["split"] == "test"].copy()
    overall_dataset_boot = resample_dataset_level(main_split, ["aurc", "accuracy", "error_rate"], n_boot=5000, seed=3)

    by_method = (
        main_split.groupby(["model_family", "model_name"], dropna=False)
        .agg(
            n_datasets=("dataset_slug", "nunique"),
            aurc_mean=("aurc", "mean"),
            accuracy_mean=("accuracy", "mean"),
            error_rate_mean=("error_rate", "mean"),
        )
        .reset_index()
    )
    method_boot_rows: List[Dict[str, Any]] = []
    for (model_family, model_name), gdf in main_split.groupby(["model_family", "model_name"], dropna=False):
        row: Dict[str, Any] = {"model_family": model_family, "model_name": model_name, "n_datasets": int(gdf["dataset_slug"].nunique())}
        for metric in ["aurc", "accuracy", "error_rate"]:
            vals = gdf.groupby("dataset_slug")[metric].mean().to_numpy(dtype=np.float64)
            stats = bootstrap_ci(vals, n_boot=3000, rng=np.random.default_rng(4))
            row[f"{metric}_mean"] = stats["mean"]
            row[f"{metric}_se"] = stats["se"]
            row[f"{metric}_ci_low"] = stats["ci_low"]
            row[f"{metric}_ci_high"] = stats["ci_high"]
        method_boot_rows.append(row)
    method_boot_df = pd.DataFrame(method_boot_rows)

    target_summary_rows: List[Dict[str, Any]] = []
    for cov in target_coverages:
        rcol = f"risk_at_cov_{cov:.2f}"
        dcol = f"coverage_deviation_at_cov_{cov:.2f}"
        acol = f"achieved_coverage_at_cov_{cov:.2f}"
        if rcol in main_split.columns:
            target_summary_rows.append(
                {
                    "target_coverage": cov,
                    "risk_mean": float(main_split[rcol].mean()),
                    "risk_se": float(main_split[rcol].std(ddof=1) / math.sqrt(max(len(main_split), 1))),
                    "coverage_deviation_mean": float(main_split[dcol].mean()) if dcol in main_split.columns else None,
                    "achieved_coverage_mean": float(main_split[acol].mean()) if acol in main_split.columns else None,
                    "n": int(len(main_split)),
                }
            )

    research_seeds: List[Dict[str, Any]] = []
    if len(by_method) >= 2:
        best = by_method.sort_values("aurc_mean").iloc[0]
        second = by_method.sort_values("aurc_mean").iloc[1]
        if float(second["aurc_mean"]) - float(best["aurc_mean"]) < 0.002:
            research_seeds.append(
                {
                    "title": "Selective-ranking gains are small relative to dataset-level uncertainty",
                    "summary": "The best method's mean AURC is separated from the runner-up by less than 0.002 across test datasets, which suggests the apparent advantage may be mostly descriptive rather than stable.",
                    "seed_type": "stability_warning",
                    "trigger": "Small cross-dataset gap in mean AURC after dataset-level bootstrap.",
                    "follow_up_questions": [
                        "Does the ranking persist under repeated train/validation split resampling?",
                        "Are gains concentrated in a few datasets rather than broad-based?",
                    ],
                    "tags": ["selective-prediction", "AURC", "bootstrap", "stability"],
                    "confidence": 0.54,
                    "evidence_paths": [str(out_dir / "method_summary.csv"), str(out_dir / "results.json")],
                }
            )

    metric_df_out = out_dir / "recomputed_metrics.csv"
    per_dataset_stats_out = out_dir / "per_dataset_metric_table.csv"
    coverage_summary_out = out_dir / "coverage_deviation_summary.csv"
    curve_out = out_dir / "risk_coverage_curves.jsonl"
    audit_out = out_dir / "audit_log.jsonl"
    audit_csv_out = out_dir / "audit_log.csv"
    method_summary_out = out_dir / "method_summary.csv"
    method_boot_out = out_dir / "method_level_summary.csv"
    overall_summary_out = out_dir / "overall_summary.csv"

    write_csv(metric_df, metric_df_out)
    write_csv(per_dataset_stats, per_dataset_stats_out)
    if not coverage_summary.empty:
        write_csv(coverage_summary, coverage_summary_out)
    pd.DataFrame(curve_records).to_json(curve_out, orient="records", lines=True)
    pd.DataFrame(log_records).to_json(audit_out, orient="records", lines=True)
    write_csv(pd.DataFrame(log_records), audit_csv_out)
    write_csv(by_method, method_summary_out)
    write_csv(method_boot_df, method_boot_out)
    write_csv(overall_dataset_boot, overall_summary_out)

    manifest = {
        "protocol": {
            "aurc_definition": "Discrete right-after-selection risk-coverage area on the test curve, computed as mean(risk_k) over k=1..n where risk_k is cumulative error / selected count for the top-k confidence-ranked examples.",
            "integration_rule": "Left-constant step approximation over coverage intervals of width 1/n using the post-selection risk at each rank.",
            "coverage_selection_rule": "For target coverage c, choose threshold t as the higher quantile of confidence at 1-c, then select examples with confidence >= t.",
            "target_coverages": target_coverages,
            "bootstrap": "Dataset-level bootstrap resampling for aggregate inference; within-dataset bootstrap over examples for per-dataset uncertainty.",
        },
        "artifact_roots": [str(scan_root / "task_02/outputs"), str(scan_root / "task_03")],
        "discovered_files": len(files),
        "processed_files": len(records),
        "errors": errors,
        "available_metric_prefix_columns": prefix_summary,
    }

    results = {
        "manifest": manifest,
        "metric_table_path": str(metric_df_out),
        "per_dataset_metric_table_path": str(per_dataset_stats_out),
        "coverage_deviation_summary_path": str(coverage_summary_out) if coverage_cols else None,
        "method_summary_path": str(method_summary_out),
        "method_level_summary_path": str(method_boot_out),
        "overall_summary_path": str(overall_summary_out),
        "audit_log_path": str(audit_out),
        "recomputed_metrics_path": str(metric_df_out),
        "target_coverage_summary": target_summary_rows,
        "errors": errors,
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
        write_json(out_dir / "research_seeds.json", research_seeds)

    write_json(out_dir / "results.json", results)
    safe_print(f"Saved results to {out_dir}")
    safe_print(f"Processed {len(records)} artifacts with {len(errors)} errors")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except Exception as exc:
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        raise