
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


#!/usr/bin/env python3
import json
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


_ORIG_PRINT = print
_PRINT_DISABLED = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_DISABLED
    if _PRINT_DISABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_DISABLED = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_DISABLED = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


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
        x = float(value)
        if not math.isfinite(x):
            return None
        return x
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if pd.isna(value):
        return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(to_builtin(payload), handle, indent=2, ensure_ascii=False)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def infer_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx > 0:
            return Path(*parts[:idx])
    return resolved.parent.parent.parent


def normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def rankdata_average(values: Sequence[float]) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    order = np.argsort(arr, kind="mergesort")
    ranks = np.empty(arr.size, dtype=float)
    i = 0
    while i < arr.size:
        j = i + 1
        while j < arr.size and arr[order[j]] == arr[order[i]]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        ranks[order[i:j]] = avg_rank
        i = j
    return ranks


def wilcoxon_signed_rank(x: Sequence[float], y: Sequence[float]) -> Dict[str, Any]:
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    mask = np.isfinite(x_arr) & np.isfinite(y_arr)
    if not mask.any():
        return {
            "n": 0,
            "statistic": None,
            "p_value": None,
            "z_score": None,
            "mean_difference": None,
            "median_difference": None,
            "wins_x": 0,
            "wins_y": 0,
            "ties": 0,
        }
    diffs_full = x_arr[mask] - y_arr[mask]
    diffs = diffs_full[np.abs(diffs_full) > 0]
    n = int(diffs.size)
    ties = int(diffs_full.size - diffs.size)
    if n == 0:
        return {
            "n": 0,
            "statistic": 0.0,
            "p_value": 1.0,
            "z_score": 0.0,
            "mean_difference": float(np.mean(diffs_full)) if diffs_full.size else None,
            "median_difference": float(np.median(diffs_full)) if diffs_full.size else None,
            "wins_x": 0,
            "wins_y": 0,
            "ties": ties,
        }
    abs_diffs = np.abs(diffs)
    ranks = rankdata_average(abs_diffs)
    w_pos = float(ranks[diffs > 0].sum())
    w_neg = float(ranks[diffs < 0].sum())
    statistic = min(w_pos, w_neg)
    mean_w = n * (n + 1.0) / 4.0
    tie_counts = pd.Series(abs_diffs).value_counts().to_numpy(dtype=float)
    tie_term = float(np.sum(tie_counts * (tie_counts + 1.0) * (2.0 * tie_counts + 1.0)))
    var_w = (n * (n + 1.0) * (2.0 * n + 1.0) - tie_term) / 24.0
    if var_w <= 0:
        z_score = 0.0
        p_value = 1.0
    else:
        cc = 0.5 if w_pos != mean_w else 0.0
        z_score = (w_pos - mean_w - math.copysign(cc, w_pos - mean_w)) / math.sqrt(var_w)
        p_value = 2.0 * (1.0 - normal_cdf(abs(z_score)))
        p_value = max(0.0, min(1.0, p_value))
    return {
        "n": n,
        "statistic": statistic,
        "p_value": p_value,
        "z_score": z_score,
        "mean_difference": float(np.mean(diffs_full)),
        "median_difference": float(np.median(diffs_full)),
        "wins_x": int(np.sum(diffs_full > 0)),
        "wins_y": int(np.sum(diffs_full < 0)),
        "ties": ties,
    }


def mean_ci(values: Sequence[float]) -> Dict[str, Optional[float]]:
    arr = np.asarray([float(v) for v in values if pd.notna(v)], dtype=float)
    if arr.size == 0:
        return {
            "n": 0,
            "mean": None,
            "std": None,
            "sem": None,
            "ci95_low": None,
            "ci95_high": None,
            "median": None,
        }
    mean = float(arr.mean())
    std = float(arr.std(ddof=1)) if arr.size > 1 else 0.0
    sem = float(std / math.sqrt(arr.size)) if arr.size > 1 else 0.0
    margin = 1.96 * sem
    return {
        "n": int(arr.size),
        "mean": mean,
        "std": std,
        "sem": sem,
        "ci95_low": mean - margin,
        "ci95_high": mean + margin,
        "median": float(np.median(arr)),
    }


def normalize_slug(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text.replace("_", "-").lower()


def parse_target_key(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        x = float(value)
    else:
        text = str(value).strip().replace("%", "")
        if not text:
            return None
        try:
            x = float(text)
        except ValueError:
            return None
    if x > 1.0 and x <= 100.0:
        x /= 100.0
    return x


def maybe_relpath(path: Path, start: Path) -> str:
    try:
        return str(path.resolve().relative_to(start.resolve()))
    except Exception:
        return str(path.resolve())


def load_metadata(exp_root: Path) -> pd.DataFrame:
    manifest_candidates = [
        exp_root / "task_01" / "benchmark_outputs" / "manifest.csv",
        exp_root / "task_01" / "outputs" / "manifest.csv",
    ]
    qc_candidates = [
        exp_root / "task_01" / "benchmark_outputs" / "quality_control_report.json",
        exp_root / "task_01" / "outputs" / "reports" / "qc_report.json",
    ]
    manifest_path = next((p for p in manifest_candidates if p.exists()), None)
    if manifest_path is None:
        raise FileNotFoundError("Missing task_01 manifest.csv")
    manifest = pd.read_csv(manifest_path)
    manifest["dataset_slug"] = manifest["dataset_slug"].map(normalize_slug)
    manifest["dataset_name"] = manifest["dataset_name"].astype(str)

    qc_path = next((p for p in qc_candidates if p.exists()), None)
    qc_df = pd.DataFrame()
    if qc_path is not None:
        qc_obj = load_json(qc_path)
        if isinstance(qc_obj, list):
            qc_df = pd.DataFrame(qc_obj)
        elif isinstance(qc_obj, dict):
            qc_df = pd.DataFrame(list(qc_obj.values()))
        if not qc_df.empty:
            if "data_id" in qc_df.columns:
                qc_df["data_id"] = pd.to_numeric(qc_df["data_id"], errors="coerce")
            if "dataset_name" in qc_df.columns:
                qc_df["dataset_name"] = qc_df["dataset_name"].astype(str)

    meta = manifest.copy()
    if not qc_df.empty:
        merge_cols = [c for c in ["dataset_name", "data_id"] if c in qc_df.columns and c in meta.columns]
        qc_keep = [c for c in qc_df.columns if c not in meta.columns or c in merge_cols]
        meta = meta.merge(qc_df[qc_keep], on=merge_cols, how="left")

    def minority_fraction(class_balance: Any) -> Optional[float]:
        if not isinstance(class_balance, dict) or not class_balance:
            return None
        fracs = []
        for info in class_balance.values():
            if isinstance(info, dict):
                frac = info.get("fraction")
                if frac is not None:
                    try:
                        fracs.append(float(frac))
                    except Exception:
                        pass
        if not fracs:
            return None
        return float(min(fracs))

    if "class_balance" in meta.columns:
        meta["minority_fraction"] = meta["class_balance"].map(minority_fraction)
    else:
        meta["minority_fraction"] = np.nan

    meta["rows"] = pd.to_numeric(meta.get("rows"), errors="coerce")
    meta["class_count"] = pd.to_numeric(meta.get("class_count"), errors="coerce")
    meta["feature_count"] = pd.to_numeric(meta.get("feature_count"), errors="coerce")
    meta["numeric_feature_count"] = pd.to_numeric(meta.get("numeric_feature_count"), errors="coerce")
    meta["categorical_feature_count"] = pd.to_numeric(meta.get("categorical_feature_count"), errors="coerce")

    def size_regime(rows: Any) -> str:
        if pd.isna(rows):
            return "unknown"
        rows = float(rows)
        if rows < 5000:
            return "small"
        if rows < 20000:
            return "medium"
        return "large"

    def class_regime(class_count: Any) -> str:
        if pd.isna(class_count):
            return "unknown"
        class_count = int(class_count)
        if class_count <= 2:
            return "binary"
        if class_count <= 5:
            return "multiclass_3_5"
        return "multiclass_6_plus"

    def imbalance_regime(x: Any) -> str:
        if pd.isna(x):
            return "unknown"
        x = float(x)
        if x >= 0.4:
            return "balanced"
        if x >= 0.2:
            return "moderately_imbalanced"
        return "highly_imbalanced"

    def feature_mix(row: pd.Series) -> str:
        num = row.get("numeric_feature_count")
        cat = row.get("categorical_feature_count")
        if pd.isna(num) or pd.isna(cat):
            return "unknown"
        num = float(num)
        cat = float(cat)
        if num > 0 and cat == 0:
            return "numeric_only"
        if cat > 0 and num == 0:
            return "categorical_only"
        if num > cat:
            return "mixed_numeric_heavy"
        if cat > num:
            return "mixed_categorical_heavy"
        return "mixed_balanced"

    meta["size_regime"] = meta["rows"].map(size_regime)
    meta["class_regime"] = meta["class_count"].map(class_regime)
    meta["imbalance_regime"] = meta["minority_fraction"].map(imbalance_regime)
    meta["feature_mix"] = meta.apply(feature_mix, axis=1)
    return meta


def extract_task02_task03_rows(results_path: Path, source_task: str) -> List[Dict[str, Any]]:
    if not results_path.exists():
        return []
    obj = load_json(results_path)
    rows: List[Dict[str, Any]] = []
    for run in obj.get("successful_runs", []):
        base = {
            "source_task": source_task,
            "dataset_slug": normalize_slug(run.get("dataset_slug")),
            "dataset_name": run.get("dataset_name"),
            "data_id": run.get("data_id"),
            "model_name": run.get("model_name"),
            "seed": run.get("seed"),
            "class_count": run.get("class_count"),
            "feature_count_after_preprocessing": run.get("feature_count_after_preprocessing"),
            "calibration": "none",
        }
        for split in ("validation", "test"):
            split_obj = run.get(split, {})
            if not isinstance(split_obj, dict):
                continue
            selective = split_obj.get("selective", {})
            for method_name, method_metrics in selective.items():
                if not isinstance(method_metrics, dict):
                    continue
                rows.append({
                    **base,
                    "split": split,
                    "method": method_name,
                    "metric_kind": "overall",
                    "target_coverage": np.nan,
                    "risk_target": np.nan,
                    "accuracy": split_obj.get("accuracy"),
                    "nll": split_obj.get("nll"),
                    "ece": split_obj.get("ece"),
                    "brier": split_obj.get("brier"),
                    "aurc": method_metrics.get("aurc"),
                    "coverage": np.nan,
                    "accepted_count": np.nan,
                    "threshold": np.nan,
                    "selective_risk": np.nan,
                    "selective_accuracy": np.nan,
                    "curve_coverage": None,
                    "curve_risk": None,
                })
                for target_key, target_metrics in method_metrics.get("targets", {}).items():
                    if not isinstance(target_metrics, dict):
                        continue
                    rows.append({
                        **base,
                        "split": split,
                        "method": method_name,
                        "metric_kind": "coverage_target",
                        "target_coverage": parse_target_key(target_metrics.get("target_coverage", target_key)),
                        "risk_target": np.nan,
                        "accuracy": split_obj.get("accuracy"),
                        "nll": split_obj.get("nll"),
                        "ece": split_obj.get("ece"),
                        "brier": split_obj.get("brier"),
                        "aurc": method_metrics.get("aurc"),
                        "coverage": target_metrics.get("coverage"),
                        "accepted_count": target_metrics.get("accepted_count"),
                        "threshold": target_metrics.get("threshold"),
                        "selective_risk": target_metrics.get("selective_risk"),
                        "selective_accuracy": target_metrics.get("selective_accuracy"),
                        "curve_coverage": None,
                        "curve_risk": None,
                    })
    return rows


def extract_task04_rows(metrics_dir: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not metrics_dir.exists():
        return rows
    for path in sorted(metrics_dir.rglob("*_metrics.json")):
        try:
            obj = load_json(path)
        except Exception:
            continue
        dataset_slug = normalize_slug(path.parent.name)
        file_name = path.stem
        seed = None
        calibration = obj.get("calibration")
        if file_name.startswith("seed_"):
            parts = file_name.split("_")
            if len(parts) >= 3:
                try:
                    seed = int(parts[1])
                except Exception:
                    seed = obj.get("seed")
                calibration = "_".join(parts[2:-1]) if len(parts) > 3 else parts[2]
        if calibration is None:
            calibration = "unknown"
        base = {
            "source_task": "task_04",
            "dataset_slug": dataset_slug,
            "dataset_name": dataset_slug.rsplit("-", 1)[0] if dataset_slug else None,
            "data_id": None,
            "model_name": "tabular_mlp",
            "seed": seed if seed is not None else obj.get("seed"),
            "class_count": None,
            "feature_count_after_preprocessing": None,
            "calibration": calibration,
        }
        for split_key in ("validation_metrics", "test_metrics"):
            split = "validation" if split_key.startswith("validation") else "test"
            split_obj = obj.get(split_key, {})
            if not isinstance(split_obj, dict):
                continue
            for method_name, method_metrics in split_obj.items():
                if not isinstance(method_metrics, dict):
                    continue
                overall = method_metrics.get("overall", {})
                curve = method_metrics.get("curve", {})
                rows.append({
                    **base,
                    "split": split,
                    "method": method_name,
                    "metric_kind": "overall",
                    "target_coverage": np.nan,
                    "risk_target": np.nan,
                    "accuracy": overall.get("accuracy"),
                    "nll": overall.get("nll"),
                    "ece": overall.get("ece"),
                    "brier": overall.get("brier"),
                    "aurc": method_metrics.get("aurc") if method_metrics.get("aurc") is not None else curve.get("aurc"),
                    "coverage": np.nan,
                    "accepted_count": np.nan,
                    "threshold": np.nan,
                    "selective_risk": np.nan,
                    "selective_accuracy": np.nan,
                    "curve_coverage": json.dumps(curve.get("coverage", [])) if isinstance(curve.get("coverage"), list) else None,
                    "curve_risk": json.dumps(curve.get("risk", [])) if isinstance(curve.get("risk"), list) else None,
                })
                for target_key, target_metrics in method_metrics.get("selective_risk_at_coverage", {}).items():
                    if not isinstance(target_metrics, dict):
                        continue
                    rows.append({
                        **base,
                        "split": split,
                        "method": method_name,
                        "metric_kind": "coverage_target",
                        "target_coverage": parse_target_key(target_metrics.get("target_coverage", target_key)),
                        "risk_target": np.nan,
                        "accuracy": overall.get("accuracy"),
                        "nll": overall.get("nll"),
                        "ece": overall.get("ece"),
                        "brier": overall.get("brier"),
                        "aurc": method_metrics.get("aurc") if method_metrics.get("aurc") is not None else curve.get("aurc"),
                        "coverage": target_metrics.get("coverage"),
                        "accepted_count": target_metrics.get("accepted_count"),
                        "threshold": target_metrics.get("threshold"),
                        "selective_risk": target_metrics.get("selective_risk"),
                        "selective_accuracy": target_metrics.get("selective_accuracy"),
                        "curve_coverage": None,
                        "curve_risk": None,
                    })
                for risk_key, risk_metrics in method_metrics.get("coverage_at_fixed_risk", {}).items():
                    if not isinstance(risk_metrics, dict):
                        continue
                    rows.append({
                        **base,
                        "split": split,
                        "method": method_name,
                        "metric_kind": "risk_target",
                        "target_coverage": np.nan,
                        "risk_target": parse_target_key(risk_metrics.get("target_risk", risk_key)),
                        "accuracy": overall.get("accuracy"),
                        "nll": overall.get("nll"),
                        "ece": overall.get("ece"),
                        "brier": overall.get("brier"),
                        "aurc": method_metrics.get("aurc") if method_metrics.get("aurc") is not None else curve.get("aurc"),
                        "coverage": risk_metrics.get("coverage"),
                        "accepted_count": risk_metrics.get("accepted_count"),
                        "threshold": risk_metrics.get("threshold"),
                        "selective_risk": risk_metrics.get("selective_risk"),
                        "selective_accuracy": risk_metrics.get("selective_accuracy"),
                        "curve_coverage": None,
                        "curve_risk": None,
                    })
    return rows


def extract_task05_rows(task05_dir: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    results_path = task05_dir / "results.json"
    reference_seed = 42
    if results_path.exists():
        try:
            reference_seed = int(load_json(results_path).get("reference_seed", 42))
        except Exception:
            reference_seed = 42

    heavy_path = task05_dir / "outputs" / "tables" / "heavy_baseline_metrics.csv"
    if heavy_path.exists():
        heavy = pd.read_csv(heavy_path)
        for _, rec in heavy.iterrows():
            rows.append({
                "source_task": "task_05",
                "dataset_slug": normalize_slug(rec.get("dataset_slug")),
                "dataset_name": normalize_slug(rec.get("dataset_slug")).rsplit("-", 1)[0] if normalize_slug(rec.get("dataset_slug")) else None,
                "data_id": None,
                "model_name": rec.get("baseline"),
                "seed": reference_seed,
                "class_count": None,
                "feature_count_after_preprocessing": None,
                "calibration": "none",
                "split": "test",
                "method": rec.get("baseline"),
                "metric_kind": "coverage_target",
                "target_coverage": parse_target_key(rec.get("target_coverage")),
                "risk_target": np.nan,
                "accuracy": rec.get("overall_accuracy"),
                "nll": rec.get("overall_nll"),
                "ece": rec.get("overall_ece"),
                "brier": rec.get("overall_brier"),
                "aurc": rec.get("aurc"),
                "coverage": rec.get("acceptance_rate"),
                "accepted_count": rec.get("accepted_count"),
                "threshold": rec.get("threshold"),
                "selective_risk": rec.get("selective_risk"),
                "selective_accuracy": rec.get("selective_accuracy"),
                "curve_coverage": None,
                "curve_risk": None,
            })
    conformal_path = task05_dir / "outputs" / "tables" / "conformal_rejection_metrics.csv"
    if conformal_path.exists():
        conformal = pd.read_csv(conformal_path)
        for _, rec in conformal.iterrows():
            baseline = str(rec.get("baseline"))
            rows.append({
                "source_task": "task_05",
                "dataset_slug": normalize_slug(rec.get("dataset_slug")),
                "dataset_name": normalize_slug(rec.get("dataset_slug")).rsplit("-", 1)[0] if normalize_slug(rec.get("dataset_slug")) else None,
                "data_id": None,
                "model_name": baseline,
                "seed": reference_seed,
                "class_count": None,
                "feature_count_after_preprocessing": None,
                "calibration": "none",
                "split": "test",
                "method": f"conformal_{baseline}",
                "metric_kind": "coverage_target",
                "target_coverage": parse_target_key(rec.get("target_coverage")),
                "risk_target": np.nan,
                "accuracy": np.nan,
                "nll": np.nan,
                "ece": np.nan,
                "brier": np.nan,
                "aurc": np.nan,
                "coverage": rec.get("acceptance_rate"),
                "accepted_count": rec.get("accepted_count"),
                "threshold": rec.get("qhat"),
                "selective_risk": rec.get("selective_risk"),
                "selective_accuracy": rec.get("selective_accuracy"),
                "curve_coverage": None,
                "curve_risk": None,
            })
    return rows


def build_merged_tables(long_df: pd.DataFrame) -> pd.DataFrame:
    overall = long_df[long_df["metric_kind"] == "overall"].copy()
    coverage = long_df[long_df["metric_kind"] == "coverage_target"].copy()

    wide = overall[[
        "source_task", "dataset_slug", "dataset_name", "data_id", "model_name", "seed", "class_count",
        "feature_count_after_preprocessing", "calibration", "split", "method", "accuracy", "nll", "ece", "brier", "aurc"
    ]].drop_duplicates()

    if not coverage.empty:
        cov = coverage.copy()
        cov["coverage_key"] = cov["target_coverage"].map(lambda x: f"{float(x):.2f}" if pd.notna(x) else None)
        for field, prefix in [
            ("selective_risk", "srisk"),
            ("coverage", "cov"),
            ("selective_accuracy", "sacc"),
            ("threshold", "thr"),
        ]:
            pivot = cov.pivot_table(
                index=["dataset_slug", "model_name", "seed", "split", "method", "calibration", "source_task"],
                columns="coverage_key",
                values=field,
                aggfunc="mean",
            )
            pivot.columns = [f"{prefix}_at_{col}" for col in pivot.columns]
            pivot = pivot.reset_index()
            wide = wide.merge(
                pivot,
                on=["dataset_slug", "model_name", "seed", "split", "method", "calibration", "source_task"],
                how="left",
            )
    return wide


def compute_average_ranks(summary_df: pd.DataFrame) -> pd.DataFrame:
    eval_df = summary_df[summary_df["split"] == "test"].copy()
    eval_df = eval_df[pd.notna(eval_df["aurc"])]
    if eval_df.empty:
        return pd.DataFrame(columns=["method", "average_rank", "n"])
    eval_df["unit_id"] = (
        eval_df["dataset_slug"].astype(str)
        + "||" + eval_df["model_name"].astype(str)
        + "||" + eval_df["seed"].astype(str)
    )
    rank_rows = []
    for _, group in eval_df.groupby("unit_id"):
        if group["method"].nunique() < 2:
            continue
        ordered = group[["method", "aurc"]].dropna().copy()
        if len(ordered) < 2:
            continue
        ranks = rankdata_average(ordered["aurc"].to_numpy(dtype=float))
        for method, rank in zip(ordered["method"], ranks):
            rank_rows.append({"method": method, "rank": float(rank)})
    if not rank_rows:
        return pd.DataFrame(columns=["method", "average_rank", "n"])
    rank_df = pd.DataFrame(rank_rows)
    out = rank_df.groupby("method", as_index=False).agg(
        average_rank=("rank", "mean"),
        n=("rank", "size"),
    ).sort_values(["average_rank", "method"])
    return out


def paired_test_table(
    df: pd.DataFrame,
    left_method: str,
    right_method: str,
    value_col: str,
    id_cols: List[str],
    metric_label: str,
) -> Dict[str, Any]:
    left = df[df["method"] == left_method][id_cols + [value_col]].rename(columns={value_col: "left_value"})
    right = df[df["method"] == right_method][id_cols + [value_col]].rename(columns={value_col: "right_value"})
    merged = left.merge(right, on=id_cols, how="inner")
    merged = merged[pd.notna(merged["left_value"]) & pd.notna(merged["right_value"])]
    if merged.empty:
        return {
            "left_method": left_method,
            "right_method": right_method,
            "metric": metric_label,
            "n_pairs": 0,
            "left_mean": None,
            "right_mean": None,
            "mean_delta_left_minus_right": None,
            "median_delta_left_minus_right": None,
            "left_better_count": 0,
            "right_better_count": 0,
            "tie_count": 0,
            "wilcoxon_n": 0,
            "wilcoxon_statistic": None,
            "wilcoxon_p_value": None,
            "wilcoxon_z_score": None,
            "p_value": None,
            "supports_left_better": False,
        }
    left_values = merged["left_value"].to_numpy(dtype=float)
    right_values = merged["right_value"].to_numpy(dtype=float)
    stats = wilcoxon_signed_rank(left_values, right_values)
    delta = left_values - right_values
    return {
        "left_method": left_method,
        "right_method": right_method,
        "metric": metric_label,
        "n_pairs": int(len(merged)),
        "left_mean": float(np.mean(left_values)),
        "right_mean": float(np.mean(right_values)),
        "mean_delta_left_minus_right": float(np.mean(delta)),
        "median_delta_left_minus_right": float(np.median(delta)),
        "left_better_count": int(np.sum(delta < 0)),
        "right_better_count": int(np.sum(delta > 0)),
        "tie_count": int(np.sum(delta == 0)),
        "wilcoxon_n": stats["n"],
        "wilcoxon_statistic": stats["statistic"],
        "wilcoxon_p_value": stats["p_value"],
        "wilcoxon_z_score": stats["z_score"],
        "p_value": stats["p_value"],
        "supports_left_better": bool(
            stats["p_value"] is not None
            and stats["p_value"] <= 0.05
            and float(np.mean(delta)) < 0.0
        ),
    }


def build_paired_tests(summary_df: pd.DataFrame, long_df: pd.DataFrame) -> pd.DataFrame:
    tests: List[Dict[str, Any]] = []
    aurc_df = summary_df[summary_df["split"] == "test"].copy()
    aurc_pairs = [
        ("calibrated_margin", "raw_margin"),
        ("calibrated_margin", "max_probability"),
        ("calibrated_margin", "deep_ensemble"),
        ("calibrated_margin", "mc_dropout"),
    ]
    for left_method, right_method in aurc_pairs:
        tests.append(paired_test_table(
            aurc_df,
            left_method,
            right_method,
            "aurc",
            ["dataset_slug", "seed"],
            "aurc",
        ))

    cov_df = long_df[(long_df["split"] == "test") & (long_df["metric_kind"] == "coverage_target")].copy()
    risk_pairs = [
        ("calibrated_margin", "raw_margin"),
        ("calibrated_margin", "max_probability"),
        ("calibrated_margin", "deep_ensemble"),
        ("calibrated_margin", "mc_dropout"),
        ("calibrated_margin", "conformal_tabular_mlp"),
    ]
    for left_method, right_method in risk_pairs:
        tests.append(paired_test_table(
            cov_df,
            left_method,
            right_method,
            "selective_risk",
            ["dataset_slug", "seed", "target_coverage"],
            "selective_risk",
        ))
    out = pd.DataFrame(tests)
    if not out.empty:
        out = out.sort_values(["metric", "left_method", "right_method"]).reset_index(drop=True)
    return out


def make_method_summary(summary_df: pd.DataFrame) -> pd.DataFrame:
    test_df = summary_df[summary_df["split"] == "test"].copy()
    rows = []
    for method, group in test_df.groupby("method"):
        aurc_ci = mean_ci(group["aurc"].dropna().tolist())
        ece_ci = mean_ci(group["ece"].dropna().tolist())
        rows.append({
            "method": method,
            "n": int(len(group)),
            "aurc_mean": aurc_ci["mean"],
            "aurc_ci95_low": aurc_ci["ci95_low"],
            "aurc_ci95_high": aurc_ci["ci95_high"],
            "ece_mean": ece_ci["mean"],
            "ece_ci95_low": ece_ci["ci95_low"],
            "ece_ci95_high": ece_ci["ci95_high"],
        })
    return pd.DataFrame(rows).sort_values("aurc_mean", na_position="last")


def build_heavy_best_frames(summary_df: pd.DataFrame, long_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    heavy_methods_aurc = ["deep_ensemble", "mc_dropout"]
    heavy_methods_cov = ["deep_ensemble", "mc_dropout", "conformal_tabular_mlp"]

    cal_aurc = summary_df[
        (summary_df["split"] == "test")
        & (summary_df["method"] == "calibrated_margin")
        & (summary_df["seed"] == 42)
        & pd.notna(summary_df["aurc"])
    ][["dataset_slug", "seed", "aurc", "ece", "nll"]].rename(columns={
        "aurc": "calibrated_aurc",
        "ece": "calibrated_ece",
        "nll": "calibrated_nll",
    })

    heavy_aurc = summary_df[
        (summary_df["split"] == "test")
        & (summary_df["seed"] == 42)
        & (summary_df["method"].isin(heavy_methods_aurc))
        & pd.notna(summary_df["aurc"])
    ][["dataset_slug", "method", "aurc"]].copy()
    if heavy_aurc.empty:
        aurc_match = pd.DataFrame(columns=["dataset_slug"])
    else:
        heavy_best_aurc = heavy_aurc.groupby("dataset_slug", as_index=False).agg(
            heavy_best_aurc=("aurc", "min")
        )
        heavy_best_method = heavy_aurc.sort_values("aurc").groupby("dataset_slug", as_index=False).first()
        heavy_best_method = heavy_best_method.rename(columns={"method": "heavy_best_aurc_method"})
        aurc_match = cal_aurc.merge(heavy_best_aurc, on="dataset_slug", how="inner").merge(
            heavy_best_method[["dataset_slug", "heavy_best_aurc_method"]], on="dataset_slug", how="left"
        )
        aurc_match["delta_aurc"] = aurc_match["calibrated_aurc"] - aurc_match["heavy_best_aurc"]

    cal_cov = long_df[
        (long_df["split"] == "test")
        & (long_df["metric_kind"] == "coverage_target")
        & (long_df["method"] == "calibrated_margin")
        & (long_df["seed"] == 42)
        & pd.notna(long_df["selective_risk"])
    ][["dataset_slug", "seed", "target_coverage", "selective_risk"]].rename(columns={"selective_risk": "calibrated_selective_risk"})

    heavy_cov = long_df[
        (long_df["split"] == "test")
        & (long_df["metric_kind"] == "coverage_target")
        & (long_df["seed"] == 42)
        & (long_df["method"].isin(heavy_methods_cov))
        & pd.notna(long_df["selective_risk"])
    ][["dataset_slug", "target_coverage", "method", "selective_risk"]].copy()

    if heavy_cov.empty:
        cov_match = pd.DataFrame(columns=["dataset_slug"])
    else:
        heavy_best_cov = heavy_cov.groupby(["dataset_slug", "target_coverage"], as_index=False).agg(
            heavy_best_selective_risk=("selective_risk", "min")
        )
        heavy_best_cov_method = heavy_cov.sort_values("selective_risk").groupby(
            ["dataset_slug", "target_coverage"], as_index=False
        ).first().rename(columns={"method": "heavy_best_selective_method"})
        cov_match = cal_cov.merge(heavy_best_cov, on=["dataset_slug", "target_coverage"], how="inner").merge(
            heavy_best_cov_method[["dataset_slug", "target_coverage", "heavy_best_selective_method"]],
            on=["dataset_slug", "target_coverage"],
            how="left",
        )
        cov_match["delta_selective_risk"] = cov_match["calibrated_selective_risk"] - cov_match["heavy_best_selective_risk"]

    return aurc_match, cov_match


def stratified_delta_summary(df: pd.DataFrame, delta_col: str, metadata: pd.DataFrame, tolerance: float) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=[
            "grouping", "subgroup", "n", "mean_delta", "ci95_low", "ci95_high",
            "median_delta", "match_or_better_fraction", "within_tolerance_fraction", "supported"
        ])
    meta_cols = ["dataset_slug", "size_regime", "class_regime", "imbalance_regime", "feature_mix"]
    merged = df.merge(metadata[meta_cols].drop_duplicates(), on="dataset_slug", how="left")
    rows = []

    def summarize(grouping: str, subgroup: str, values: pd.Series) -> None:
        arr = values.dropna().to_numpy(dtype=float)
        stats = mean_ci(arr.tolist())
        if arr.size == 0:
            rows.append({
                "grouping": grouping,
                "subgroup": subgroup,
                "n": 0,
                "mean_delta": None,
                "ci95_low": None,
                "ci95_high": None,
                "median_delta": None,
                "match_or_better_fraction": None,
                "within_tolerance_fraction": None,
                "supported": False,
            })
            return
        match_or_better = float(np.mean(arr <= 0.0))
        within_tol = float(np.mean(np.abs(arr) <= tolerance))
        rows.append({
            "grouping": grouping,
            "subgroup": subgroup,
            "n": int(arr.size),
            "mean_delta": stats["mean"],
            "ci95_low": stats["ci95_low"],
            "ci95_high": stats["ci95_high"],
            "median_delta": stats["median"],
            "match_or_better_fraction": match_or_better,
            "within_tolerance_fraction": within_tol,
            "supported": bool(stats["mean"] is not None and stats["mean"] <= tolerance and within_tol >= 0.75),
        })

    summarize("overall", "__all__", merged[delta_col])
    for grouping in ["size_regime", "class_regime", "imbalance_regime", "feature_mix"]:
        for subgroup, group in merged.groupby(grouping):
            summarize(grouping, str(subgroup), group[delta_col])
    out = pd.DataFrame(rows)
    return out.sort_values(["grouping", "subgroup"]).reset_index(drop=True)


def combine_hypothesis_summary(aurc_strat: pd.DataFrame, risk_strat: pd.DataFrame) -> pd.DataFrame:
    aurc_part = aurc_strat.rename(columns={
        "n": "n_aurc",
        "mean_delta": "mean_delta_aurc",
        "ci95_low": "aurc_ci95_low",
        "ci95_high": "aurc_ci95_high",
        "median_delta": "median_delta_aurc",
        "match_or_better_fraction": "aurc_match_or_better_fraction",
        "within_tolerance_fraction": "aurc_within_tol_fraction",
        "supported": "aurc_supported",
    })
    risk_part = risk_strat.rename(columns={
        "n": "n_risk",
        "mean_delta": "mean_delta_selective_risk",
        "ci95_low": "risk_ci95_low",
        "ci95_high": "risk_ci95_high",
        "median_delta": "median_delta_selective_risk",
        "match_or_better_fraction": "risk_match_or_better_fraction",
        "within_tolerance_fraction": "risk_within_tol_fraction",
        "supported": "risk_supported",
    })
    merged = aurc_part.merge(risk_part, on=["grouping", "subgroup"], how="outer")
    merged["hypothesis_supported"] = (
        merged["aurc_supported"].fillna(False) | merged["risk_supported"].fillna(False)
    )
    return merged.sort_values(["grouping", "subgroup"]).reset_index(drop=True)


def style_axes(ax: plt.Axes) -> None:
    ax.grid(True, linestyle="--", linewidth=0.6, alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_risk_coverage_curves(long_df: pd.DataFrame, out_path: Path) -> None:
    methods = ["raw_margin", "calibrated_margin", "max_probability", "deep_ensemble", "mc_dropout", "conformal_tabular_mlp"]
    df = long_df[
        (long_df["split"] == "test")
        & (long_df["metric_kind"] == "coverage_target")
        & (long_df["method"].isin(methods))
        & pd.notna(long_df["target_coverage"])
        & pd.notna(long_df["selective_risk"])
    ].copy()
    if df.empty:
        return
    plt.figure(figsize=(9, 6))
    ax = plt.gca()
    palette = {
        "raw_margin": "#7a7a7a",
        "calibrated_margin": "#d1495b",
        "max_probability": "#2e86ab",
        "deep_ensemble": "#3f8f00",
        "mc_dropout": "#7b2cbf",
        "conformal_tabular_mlp": "#f4a259",
    }
    for method in methods:
        sub = df[df["method"] == method]
        if sub.empty:
            continue
        agg = sub.groupby("target_coverage", as_index=False).agg(
            mean_risk=("selective_risk", "mean"),
            sem=("selective_risk", lambda s: float(pd.Series(s).std(ddof=1) / math.sqrt(len(s))) if len(s) > 1 else 0.0),
        ).sort_values("target_coverage")
        ax.plot(agg["target_coverage"], agg["mean_risk"], marker="o", label=method, color=palette.get(method))
        ax.fill_between(
            agg["target_coverage"],
            agg["mean_risk"] - 1.96 * agg["sem"],
            agg["mean_risk"] + 1.96 * agg["sem"],
            color=palette.get(method),
            alpha=0.12,
        )
    ax.set_title("Selective Risk vs Coverage")
    ax.set_xlabel("Target coverage")
    ax.set_ylabel("Selective risk")
    style_axes(ax)
    ax.legend(frameon=False, fontsize=9)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def plot_aurc_comparison(summary_df: pd.DataFrame, out_path: Path) -> None:
    methods = ["raw_margin", "calibrated_margin", "max_probability", "deep_ensemble", "mc_dropout"]
    df = summary_df[
        (summary_df["split"] == "test")
        & (summary_df["method"].isin(methods))
        & pd.notna(summary_df["aurc"])
    ].copy()
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(9, 6))
    positions = np.arange(len(methods))
    box_data = [df[df["method"] == method]["aurc"].to_numpy(dtype=float) for method in methods]
    valid_positions = [i for i, vals in enumerate(box_data) if len(vals) > 0]
    valid_data = [vals for vals in box_data if len(vals) > 0]
    valid_labels = [methods[i] for i in valid_positions]
    bp = ax.boxplot(valid_data, positions=np.arange(len(valid_data)), patch_artist=True, widths=0.6, showfliers=False)
    colors = ["#7a7a7a", "#d1495b", "#2e86ab", "#3f8f00", "#7b2cbf"]
    for patch, color in zip(bp["boxes"], colors[:len(valid_data)]):
        patch.set_facecolor(color)
        patch.set_alpha(0.35)
        patch.set_edgecolor(color)
    for idx, method in enumerate(valid_labels):
        vals = df[df["method"] == method]["aurc"].to_numpy(dtype=float)
        jitter = np.linspace(-0.08, 0.08, len(vals)) if len(vals) > 1 else np.array([0.0])
        ax.scatter(np.full_like(vals, idx, dtype=float) + jitter, vals, s=16, alpha=0.75, color=colors[idx % len(colors)])
    ax.set_xticks(np.arange(len(valid_labels)))
    ax.set_xticklabels(valid_labels, rotation=20, ha="right")
    ax.set_ylabel("AURC")
    ax.set_title("AURC Comparison Across Methods")
    style_axes(ax)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def plot_calibration_before_after(summary_df: pd.DataFrame, out_path: Path) -> None:
    test_df = summary_df[summary_df["split"] == "test"].copy()
    raw = test_df[test_df["method"] == "raw_margin"][["dataset_slug", "seed", "aurc", "ece"]].rename(columns={
        "aurc": "raw_aurc",
        "ece": "raw_ece",
    })
    cal = test_df[test_df["method"] == "calibrated_margin"][["dataset_slug", "seed", "aurc", "ece"]].rename(columns={
        "aurc": "cal_aurc",
        "ece": "cal_ece",
    })
    merged = raw.merge(cal, on=["dataset_slug", "seed"], how="inner")
    if merged.empty:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.5))
    pairs = [
        ("raw_aurc", "cal_aurc", "AURC"),
        ("raw_ece", "cal_ece", "ECE"),
    ]
    colors = "#d1495b"
    for ax, (xcol, ycol, label) in zip(axes, pairs):
        vals = merged[[xcol, ycol]].dropna()
        if vals.empty:
            continue
        ax.scatter(vals[xcol], vals[ycol], color=colors, alpha=0.8, s=26)
        lo = float(min(vals[xcol].min(), vals[ycol].min()))
        hi = float(max(vals[xcol].max(), vals[ycol].max()))
        pad = (hi - lo) * 0.05 if hi > lo else 0.01
        ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], linestyle="--", color="#444444", linewidth=1.0)
        ax.set_xlabel(f"Before calibration ({label})")
        ax.set_ylabel(f"After calibration ({label})")
        ax.set_title(f"{label}: Raw vs Calibrated Margin")
        style_axes(ax)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def plot_stratified_summary(hypothesis_df: pd.DataFrame, out_path: Path) -> None:
    df = hypothesis_df[hypothesis_df["grouping"] != "overall"].copy()
    if df.empty:
        return
    df["label"] = df["grouping"].astype(str) + ":" + df["subgroup"].astype(str)
    df = df.sort_values("mean_delta_aurc", na_position="last").tail(12)
    fig, axes = plt.subplots(1, 2, figsize=(13, max(5, 0.45 * len(df))))
    colors = ["#3f8f00" if bool(x) else "#d1495b" for x in df["hypothesis_supported"].fillna(False)]
    axes[0].barh(df["label"], df["mean_delta_aurc"].fillna(0.0), color=colors, alpha=0.8)
    axes[0].axvline(0.0, color="#333333", linewidth=1.0)
    axes[0].set_title("Calibrated Margin - Heavy Best (AURC)")
    axes[0].set_xlabel("Mean delta AURC")
    style_axes(axes[0])

    axes[1].barh(df["label"], df["risk_within_tol_fraction"].fillna(0.0), color=colors, alpha=0.8)
    axes[1].axvline(0.75, color="#333333", linestyle="--", linewidth=1.0)
    axes[1].set_xlim(0.0, 1.0)
    axes[1].set_title("Within-Tolerance Fraction")
    axes[1].set_xlabel("Fraction")
    style_axes(axes[1])

    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


def main() -> int:
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    cwd = Path.cwd().resolve()
    project_root = infer_project_root(script_path)
    project_dir = script_dir.parent.parent
    exp_root = project_dir / "exp"

    safe_print(f"[info] script_dir={script_dir}")
    safe_print(f"[info] cwd={cwd}")
    safe_print(f"[info] project_root={project_root}")
    safe_print(f"[info] project_dir={project_dir}")

    output_dir = cwd
    tables_dir = output_dir / "tables"
    figures_dir = output_dir / "figures"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    metadata = load_metadata(exp_root)
    safe_print(f"[info] loaded metadata for {len(metadata)} datasets")

    rows: List[Dict[str, Any]] = []
    rows.extend(extract_task02_task03_rows(exp_root / "task_02" / "results.json", "task_02"))
    rows.extend(extract_task02_task03_rows(exp_root / "task_03" / "results.json", "task_03"))
    rows.extend(extract_task04_rows(exp_root / "task_04" / "outputs" / "metrics"))
    rows.extend(extract_task05_rows(exp_root / "task_05"))
    if not rows:
        raise RuntimeError("No result rows were loaded from tasks 02-05")

    long_df = pd.DataFrame(rows)
    long_df["dataset_slug"] = long_df["dataset_slug"].map(normalize_slug)
    long_df["target_coverage"] = pd.to_numeric(long_df["target_coverage"], errors="coerce")
    long_df["risk_target"] = pd.to_numeric(long_df["risk_target"], errors="coerce")
    long_df["aurc"] = pd.to_numeric(long_df["aurc"], errors="coerce")
    long_df["ece"] = pd.to_numeric(long_df["ece"], errors="coerce")
    long_df["nll"] = pd.to_numeric(long_df["nll"], errors="coerce")
    long_df["accuracy"] = pd.to_numeric(long_df["accuracy"], errors="coerce")
    long_df["selective_risk"] = pd.to_numeric(long_df["selective_risk"], errors="coerce")
    long_df["coverage"] = pd.to_numeric(long_df["coverage"], errors="coerce")
    long_df["seed"] = pd.to_numeric(long_df["seed"], errors="coerce").astype("Int64")

    meta_keep = [
        "dataset_slug", "dataset_name", "rows", "feature_count", "numeric_feature_count",
        "categorical_feature_count", "class_count", "minority_fraction",
        "size_regime", "class_regime", "imbalance_regime", "feature_mix",
    ]
    long_df = long_df.merge(metadata[meta_keep].drop_duplicates(), on="dataset_slug", how="left", suffixes=("", "_meta"))
    if "dataset_name_meta" in long_df.columns:
        long_df["dataset_name"] = long_df["dataset_name"].fillna(long_df["dataset_name_meta"])
        long_df = long_df.drop(columns=["dataset_name_meta"])

    long_output_path = output_dir / "merged_results_long.csv"
    long_df.to_csv(long_output_path, index=False)
    safe_print(f"[info] wrote {long_output_path.name} with {len(long_df)} rows")

    summary_df = build_merged_tables(long_df)
    summary_df = summary_df.merge(metadata[meta_keep].drop_duplicates(), on="dataset_slug", how="left", suffixes=("", "_meta"))
    if "dataset_name_meta" in summary_df.columns:
        summary_df["dataset_name"] = summary_df["dataset_name"].fillna(summary_df["dataset_name_meta"])
        summary_df = summary_df.drop(columns=["dataset_name_meta"])
    summary_output_path = output_dir / "merged_results.csv"
    summary_df.to_csv(summary_output_path, index=False)
    safe_print(f"[info] wrote {summary_output_path.name} with {len(summary_df)} rows")

    method_summary = make_method_summary(summary_df)
    method_summary_path = tables_dir / "method_summary.csv"
    method_summary.to_csv(method_summary_path, index=False)

    average_ranks = compute_average_ranks(summary_df)
    average_ranks_path = output_dir / "average_ranks.csv"
    average_ranks.to_csv(average_ranks_path, index=False)

    paired_tests = build_paired_tests(summary_df, long_df)
    paired_tests_path = output_dir / "paired_tests.csv"
    paired_tests.to_csv(paired_tests_path, index=False)

    aurc_match, cov_match = build_heavy_best_frames(summary_df, long_df)
    aurc_strat = stratified_delta_summary(aurc_match, "delta_aurc", metadata, tolerance=0.002)
    aurc_strat = aurc_strat.rename(columns={
        "mean_delta": "mean_delta_aurc",
        "ci95_low": "ci95_low",
        "ci95_high": "ci95_high",
        "median_delta": "median_delta_aurc",
        "match_or_better_fraction": "match_or_better_fraction",
        "within_tolerance_fraction": "within_margin_fraction_0p002",
    })
    risk_strat = stratified_delta_summary(cov_match, "delta_selective_risk", metadata, tolerance=0.01)
    risk_strat = risk_strat.rename(columns={
        "mean_delta": "mean_delta_selective_risk",
        "ci95_low": "ci95_low",
        "ci95_high": "ci95_high",
        "median_delta": "median_delta_selective_risk",
        "match_or_better_fraction": "match_or_better_fraction",
        "within_tolerance_fraction": "within_margin_fraction_0p01",
    })

    stratified_summary = combine_hypothesis_summary(
        stratified_delta_summary(aurc_match, "delta_aurc", metadata, tolerance=0.002),
        stratified_delta_summary(cov_match, "delta_selective_risk", metadata, tolerance=0.01),
    )
    stratified_path = output_dir / "stratified_summary.csv"
    stratified_summary.to_csv(stratified_path, index=False)

    hypothesis_summary = stratified_summary.copy()
    hypothesis_path = output_dir / "hypothesis_summary.csv"
    hypothesis_summary.to_csv(hypothesis_path, index=False)

    safe_print("[info] rendering figures")
    plot_risk_coverage_curves(long_df, figures_dir / "risk_coverage_curves.png")
    plot_aurc_comparison(summary_df, figures_dir / "aurc_comparison.png")
    plot_calibration_before_after(summary_df, figures_dir / "calibration_before_vs_after.png")
    plot_stratified_summary(hypothesis_summary, figures_dir / "stratified_subgroup_chart.png")

    overall_row = hypothesis_summary[
        (hypothesis_summary["grouping"] == "overall") & (hypothesis_summary["subgroup"] == "__all__")
    ]
    overall_summary = overall_row.iloc[0].to_dict() if not overall_row.empty else {}

    support_row = paired_tests[
        (paired_tests["metric"] == "aurc")
        & (paired_tests["left_method"] == "calibrated_margin")
        & (paired_tests["right_method"] == "raw_margin")
    ]
    support_raw = support_row.iloc[0].to_dict() if not support_row.empty else {}

    results = {
        "status": "success",
        "script_dir": str(script_dir),
        "cwd": str(cwd),
        "project_root": str(project_root),
        "project_dir": str(project_dir),
        "input_summary": {
            "metadata_datasets": int(metadata["dataset_slug"].nunique()),
            "merged_long_rows": int(len(long_df)),
            "merged_summary_rows": int(len(summary_df)),
            "methods": sorted([str(x) for x in long_df["method"].dropna().unique().tolist()]),
            "datasets": int(long_df["dataset_slug"].dropna().nunique()),
            "seeds": sorted([int(x) for x in pd.Series(long_df["seed"].dropna().unique()).astype(int).tolist()]),
        },
        "outputs": {
            "merged_results_csv": maybe_relpath(summary_output_path, output_dir),
            "merged_results_long_csv": maybe_relpath(long_output_path, output_dir),
            "average_ranks_csv": maybe_relpath(average_ranks_path, output_dir),
            "paired_tests_csv": maybe_relpath(paired_tests_path, output_dir),
            "stratified_summary_csv": maybe_relpath(stratified_path, output_dir),
            "hypothesis_summary_csv": maybe_relpath(hypothesis_path, output_dir),
            "method_summary_csv": maybe_relpath(method_summary_path, output_dir),
            "risk_coverage_curves_png": maybe_relpath(figures_dir / "risk_coverage_curves.png", output_dir),
            "aurc_comparison_png": maybe_relpath(figures_dir / "aurc_comparison.png", output_dir),
            "calibration_before_vs_after_png": maybe_relpath(figures_dir / "calibration_before_vs_after.png", output_dir),
            "stratified_subgroup_chart_png": maybe_relpath(figures_dir / "stratified_subgroup_chart.png", output_dir),
        },
        "headline_results": {
            "overall_hypothesis_summary": overall_summary,
            "calibrated_vs_raw_margin_aurc_test": support_raw,
            "best_average_rank_method": average_ranks.iloc[0].to_dict() if not average_ranks.empty else None,
            "calibrated_margin_vs_heavy_best_aurc": mean_ci(aurc_match.get("delta_aurc", pd.Series(dtype=float)).dropna().tolist()),
            "calibrated_margin_vs_heavy_best_selective_risk": mean_ci(cov_match.get("delta_selective_risk", pd.Series(dtype=float)).dropna().tolist()),
        },
    }
    write_json(output_dir / "results.json", results)
    safe_print("[info] analysis bundle complete")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
            "script_dir": str(Path(__file__).resolve().parent),
            "cwd": str(Path.cwd().resolve()),
        }
        try:
            write_json(Path.cwd().resolve() / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise SystemExit(1)