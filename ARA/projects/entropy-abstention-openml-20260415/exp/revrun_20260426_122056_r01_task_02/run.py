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
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, log_loss


PRINT_ENABLED = True


def safe_print(*args: object, **kwargs: object) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        PRINT_ENABLED = False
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
    if isinstance(value, (np.floating, float)):
        if np.isnan(value):
            return None
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, dict):
        return {str(k): json_default(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_default(v) for v in value]
    return value


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True, default=json_default)
        f.write("\n")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def safe_float(x: Any) -> Optional[float]:
    try:
        if x is None or x == "":
            return None
        v = float(x)
        return v if np.isfinite(v) else None
    except Exception:
        return None


def load_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_csv_header(path: Path) -> List[str]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        try:
            return next(reader)
        except StopIteration:
            return []


def discover_project_root(script_dir: Path) -> Path:
    return script_dir.parent.parent


def discover_artifact_roots(project_root: Path) -> List[Path]:
    candidates = [
        project_root / "exp" / "task_02" / "outputs",
        project_root / "exp" / "task_01" / "outputs",
        project_root / "projects" / "entropy-abstention-openml-20260415" / "exp" / "task_02" / "outputs",
    ]
    return [p for p in candidates if p.exists()]


def find_prediction_csvs(artifact_roots: Sequence[Path]) -> List[Path]:
    paths: List[Path] = []
    for root in artifact_roots:
        paths.extend(sorted(root.rglob("test_predictions.csv")))
    return sorted(set(paths))


def parse_prob_cols(header: Sequence[str]) -> List[str]:
    prob_cols = [c for c in header if c.startswith("prob_")]
    def key(name: str) -> Tuple[int, str]:
        suffix = name.split("prob_", 1)[1]
        try:
            return (int(suffix), name)
        except Exception:
            return (10**9, name)
    return sorted(prob_cols, key=key)


def read_prediction_frame(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    header = list(df.columns)
    prob_cols = parse_prob_cols(header)
    if not prob_cols:
        raise ValueError(f"No probability columns found in {path}")
    if "row_index" not in df.columns:
        df["row_index"] = np.arange(len(df))
    label_col = None
    for cand in ["true_label_index", "true_label", "y_true", "label"]:
        if cand in df.columns:
            label_col = cand
            break
    if label_col is None:
        raise ValueError(f"No label column found in {path}")
    y = df[label_col].to_numpy()
    if y.dtype.kind not in "iu":
        y = pd.Categorical(y).codes
    y = y.astype(int)
    probs = df[prob_cols].to_numpy(dtype=float)
    probs = np.clip(probs, 1e-15, 1.0)
    probs = probs / probs.sum(axis=1, keepdims=True)
    row_index = df["row_index"].to_numpy()
    return pd.DataFrame({"row_index": row_index, "y": y}), probs


def entropy(probs: np.ndarray) -> np.ndarray:
    p = np.clip(probs, 1e-15, 1.0)
    return -(p * np.log(p)).sum(axis=1)


def max_probability(probs: np.ndarray) -> np.ndarray:
    return probs.max(axis=1)


def ece_score(y_true: np.ndarray, probs: np.ndarray, bins: int = 15) -> float:
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    correct = (pred == y_true).astype(float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (conf >= lo) & (conf <= hi if i == bins - 1 else conf < hi)
        if not np.any(mask):
            continue
        ece += abs(correct[mask].mean() - conf[mask].mean()) * (mask.mean())
    return float(ece)


def multiclass_nll(y_true: np.ndarray, probs: np.ndarray) -> float:
    labels = np.arange(probs.shape[1])
    return float(log_loss(y_true, probs, labels=labels))


def selective_metrics_from_probs(y_true: np.ndarray, probs: np.ndarray, score_name: str, coverage_grid: Sequence[float]) -> Dict[str, Any]:
    pred = probs.argmax(axis=1)
    correct = (pred == y_true).astype(float)
    if score_name == "entropy":
        scores = entropy(probs)
        higher_is_better = False
    elif score_name == "max_probability":
        scores = max_probability(probs)
        higher_is_better = True
    else:
        raise ValueError(score_name)
    order = np.argsort(-scores if higher_is_better else scores, kind="mergesort")
    sorted_correct = correct[order]
    n = len(y_true)
    coverage = np.array([1.0] + [float(k) / n for k in range(1, n + 1)], dtype=float)
    risk = np.empty(n + 1, dtype=float)
    risk[0] = 0.0
    cum_correct = np.cumsum(sorted_correct)
    for k in range(1, n + 1):
        risk[k] = 1.0 - cum_correct[k - 1] / float(k)
    aurc = float(np.trapezoid(risk, coverage)) if hasattr(np, "trapezoid") else float(np.trapz(risk, coverage))
    eaurc = float(aurc - (1.0 - correct.mean()) * 0.5)
    out: Dict[str, Any] = {
        "aurc": aurc,
        "eaurc": eaurc,
        "risk_at_full_coverage": float(1.0 - correct.mean()),
        "error_auroc": None,
        "error_auprc": None,
    }
    try:
        error = 1.0 - correct
        if len(np.unique(error)) > 1:
            out["error_auroc"] = float(roc_auc_score(error, scores if score_name == "entropy" else -scores))
            out["error_auprc"] = float(average_precision_score(error, scores if score_name == "entropy" else -scores))
    except Exception:
        pass
    for cov in coverage_grid:
        k = max(1, min(n, int(math.ceil(cov * n))))
        out[f"risk_at_cov_{cov:.2f}"] = float(risk[k])
        out[f"coverage_at_cov_{cov:.2f}"] = float(k / n)
    return out


def fixed_risk_coverage(y_true: np.ndarray, probs: np.ndarray, risk_target: float = 0.10) -> Dict[str, float]:
    pred = probs.argmax(axis=1)
    correct = (pred == y_true).astype(float)
    scores = entropy(probs)
    order = np.argsort(scores, kind="mergesort")
    sorted_correct = correct[order]
    cum_correct = np.cumsum(sorted_correct)
    n = len(y_true)
    best_cov = 0.0
    for k in range(1, n + 1):
        risk = 1.0 - cum_correct[k - 1] / float(k)
        if risk <= risk_target:
            best_cov = k / float(n)
    return {"coverage_at_risk_target": float(best_cov), "risk_target": float(risk_target)}


def temperature_scale(logits: np.ndarray, y: np.ndarray, init_temp: float = 1.0) -> float:
    temps = np.logspace(-2, 2, 50)
    best_temp = init_temp
    best_nll = math.inf
    for t in temps:
        probs = softmax(logits / t)
        nll = multiclass_nll(y, probs)
        if nll < best_nll:
            best_nll = nll
            best_temp = float(t)
    return best_temp


def softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def probs_to_logits(probs: np.ndarray) -> np.ndarray:
    p = np.clip(probs, 1e-15, 1.0)
    return np.log(p)


def vector_scaling_fit(logits: np.ndarray, y: np.ndarray) -> LogisticRegression:
    clf = LogisticRegression(
        solver="lbfgs",
        C=1.0,
        max_iter=200,
    )
    clf.fit(logits, y)
    return clf


def apply_vector_scaling(clf: LogisticRegression, logits: np.ndarray) -> np.ndarray:
    probs = clf.predict_proba(logits)
    return probs / probs.sum(axis=1, keepdims=True)


def fit_calibrators(raw_probs: np.ndarray, y: np.ndarray) -> Dict[str, Any]:
    logits = probs_to_logits(raw_probs)
    temp = temperature_scale(logits, y)
    temp_probs = softmax(logits / temp)
    vec = vector_scaling_fit(logits, y)
    vec_probs = apply_vector_scaling(vec, logits)
    return {
        "temperature": {"temperature": temp, "probs": temp_probs},
        "vector_scaling": {"model": vec, "probs": vec_probs},
    }


def stratified_subset_indices(y: np.ndarray, fraction: float, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    idxs: List[int] = []
    for cls in np.unique(y):
        cls_idx = np.where(y == cls)[0]
        rng.shuffle(cls_idx)
        take = max(1, int(round(len(cls_idx) * fraction)))
        idxs.extend(cls_idx[:take].tolist())
    idxs = sorted(set(idxs))
    return np.asarray(idxs, dtype=int)


def detect_current_calibrator() -> str:
    return "temperature"


def compute_summary_rows(
    dataset_slug: str,
    dataset_name: str,
    k: int,
    n_cal: int,
    split_name: str,
    method_name: str,
    y_true: np.ndarray,
    probs: np.ndarray,
    coverage_grid: Sequence[float],
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "dataset_slug": dataset_slug,
        "dataset_name": dataset_name,
        "k_classes": int(k),
        "calibration_size": int(n_cal),
        "split_name": split_name,
        "method_name": method_name,
        "n_samples": int(len(y_true)),
        "ece": ece_score(y_true, probs),
        "nll": multiclass_nll(y_true, probs),
        "risk_at_90": None,
        "coverage_at_fixed_risk": None,
    }
    sel_entropy = selective_metrics_from_probs(y_true, probs, "entropy", coverage_grid)
    sel_maxprob = selective_metrics_from_probs(y_true, probs, "max_probability", coverage_grid)
    row.update({f"entropy_{k2}": v for k2, v in sel_entropy.items()})
    row.update({f"max_probability_{k2}": v for k2, v in sel_maxprob.items()})
    row["risk_at_90"] = sel_entropy.get("risk_at_cov_0.90")
    row["coverage_at_fixed_risk"] = fixed_risk_coverage(y_true, probs, 0.10)["coverage_at_risk_target"]
    return row


def paired_calibration_csv(test_csv: Path) -> Path:
    return test_csv.parent / "calibration_predictions.csv"


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    project_root = discover_project_root(script_dir)
    artifact_roots = discover_artifact_roots(project_root)
    if not artifact_roots:
        raise FileNotFoundError("Could not find artifact roots under task_01 or task_02")

    coverage_grid = [0.10, 0.20, 0.30, 0.50, 0.70, 0.90]
    calibration_fracs = [0.10, 0.20, 0.30]
    current_calibrator = detect_current_calibrator()
    stronger_baseline = "vector_scaling"
    all_csvs = find_prediction_csvs(artifact_roots)
    if not all_csvs:
        raise FileNotFoundError("No *_predictions.csv files found in artifact roots")

    safe_print(f"Found {len(all_csvs)} prediction files")
    rows: List[Dict[str, Any]] = []
    sensitivity_rows: List[Dict[str, Any]] = []
    k_rows: List[Dict[str, Any]] = []
    seeds: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    start_time = time.time()
    for i, pred_path in enumerate(all_csvs, start=1):
        try:
            safe_print(f"[{i}/{len(all_csvs)}] {pred_path.parent.parent.parent.name}")
            cal_path = paired_calibration_csv(pred_path)
            if not cal_path.exists():
                raise FileNotFoundError(f"Missing paired calibration file: {cal_path}")
            test_meta, test_probs = read_prediction_frame(pred_path)
            cal_meta, cal_probs = read_prediction_frame(cal_path)
            test_df = pd.read_csv(pred_path)
            cal_df = pd.read_csv(cal_path)
            dataset_slug = str(test_df["dataset_slug"].iloc[0]) if "dataset_slug" in test_df.columns else pred_path.parents[2].name
            dataset_name = str(test_df["dataset_name"].iloc[0]) if "dataset_name" in test_df.columns else dataset_slug.split("-", 1)[-1]
            model_name = str(test_df["model_name"].iloc[0]) if "model_name" in test_df.columns else pred_path.parents[1].name
            split_name = "test"
            k = test_probs.shape[1]
            y_test = test_meta["y"].to_numpy()
            y_cal = cal_meta["y"].to_numpy()
            rows.append(compute_summary_rows(dataset_slug, dataset_name, k, len(y_test), split_name, f"{model_name}:raw", y_test, test_probs, coverage_grid))
            if not any(r.get("dataset_slug") == dataset_slug and r.get("k_classes") == k for r in k_rows):
                k_rows.append({"dataset_slug": dataset_slug, "dataset_name": dataset_name, "k_classes": k})
            if len(np.unique(y_cal)) < 2 or len(np.unique(y_test)) < 2:
                continue
            for frac in calibration_fracs:
                cal_subset = stratified_subset_indices(y_cal, frac, seed=42)
                if len(cal_subset) < 2:
                    continue
                cal_raw = cal_probs[cal_subset]
                cal_y = y_cal[cal_subset]
                calators = fit_calibrators(cal_raw, cal_y)
                # apply calibrators to the paired test set
                logits_test = probs_to_logits(test_probs)
                temp = calators[current_calibrator]["temperature"]
                curr_test_probs = softmax(logits_test / temp)
                vec = calators[stronger_baseline]["model"]
                strong_test_probs = apply_vector_scaling(vec, logits_test)
                sensitivity_rows.append(
                    compute_summary_rows(dataset_slug, dataset_name, k, len(cal_subset), split_name, f"{model_name}:{current_calibrator}", y_test, curr_test_probs, coverage_grid)
                )
                sensitivity_rows.append(
                    compute_summary_rows(dataset_slug, dataset_name, k, len(cal_subset), split_name, f"{model_name}:{stronger_baseline}", y_test, strong_test_probs, coverage_grid)
                )
                rows.append(compute_summary_rows(dataset_slug, dataset_name, k, len(cal_subset), split_name, f"{model_name}:{current_calibrator}", y_test, curr_test_probs, coverage_grid))
                rows.append(compute_summary_rows(dataset_slug, dataset_name, k, len(cal_subset), split_name, f"{model_name}:{stronger_baseline}", y_test, strong_test_probs, coverage_grid))
            if len(np.unique(y_cal)) > 1:
                cal_subset = stratified_subset_indices(y_cal, 0.20, seed=42)
                if len(cal_subset) >= 2:
                    cal_raw = cal_probs[cal_subset]
                    cal_y = y_cal[cal_subset]
                    calators = fit_calibrators(cal_raw, cal_y)
                    logits_test = probs_to_logits(test_probs)
                    curr = softmax(logits_test / calators[current_calibrator]["temperature"])
                    strong = apply_vector_scaling(calators[stronger_baseline]["model"], logits_test)
                    curr_metrics = selective_metrics_from_probs(y_test, curr, "entropy", coverage_grid)
                    strong_metrics = selective_metrics_from_probs(y_test, strong, "entropy", coverage_grid)
                    if (strong_metrics.get("aurc", math.inf) < curr_metrics.get("aurc", math.inf)) and (strong_metrics.get("nll", math.inf) < curr_metrics.get("nll", math.inf)):
                        seeds.append(
                            {
                                "title": "Stronger calibrator improves entropy ranking only on smaller calibration budgets",
                                "summary": "Vector scaling can dominate temperature scaling at 20% calibration but this may reverse when calibration is tighter or looser.",
                                "seed_type": "subgroup_reversal",
                                "trigger": f"{dataset_slug} at 20% calibration",
                                "follow_up_questions": [
                                    "Does vector scaling keep its advantage at 10% and 30% calibration?",
                                    "Is the gain concentrated in higher-K datasets?",
                                ],
                                "tags": ["calibration-size", "vector-scaling", "entropy", "AURC"],
                                "confidence": 0.49,
                                "evidence_paths": [str(pred_path)],
                            }
                        )
        except Exception as exc:
            errors.append({"path": str(pred_path), "error": str(exc), "traceback": traceback.format_exc()})
            safe_print(f"  failed: {exc}")

    rows_df = pd.DataFrame(rows)
    sens_df = pd.DataFrame(sensitivity_rows)
    k_df = pd.DataFrame(k_rows)

    def sort_cols(frame: pd.DataFrame) -> pd.DataFrame:
        cols = list(frame.columns)
        return frame.reindex(columns=sorted(cols))

    if not rows_df.empty:
        rows_df = sort_cols(rows_df)
    if not sens_df.empty:
        sens_df = sort_cols(sens_df)
    if not k_df.empty:
        k_df = sort_cols(k_df)

    rows_df.to_csv(script_dir / "per_run_metrics.csv", index=False)
    sens_df.to_csv(script_dir / "calibration_size_sensitivity.csv", index=False)
    k_df.to_csv(script_dir / "k_stratified_summary.csv", index=False)

    result = {
        "status": "success" if not errors else "partial_success",
        "script_dir": str(script_dir),
        "project_root": str(project_root),
        "artifact_roots": [str(p) for p in artifact_roots],
        "current_calibrator": current_calibrator,
        "stronger_baseline": stronger_baseline,
        "coverage_grid": coverage_grid,
        "calibration_fracs": calibration_fracs,
        "n_artifacts": int(len(all_csvs)),
        "n_rows": int(len(rows_df)),
        "n_sensitivity_rows": int(len(sens_df)),
        "errors": errors[:20],
        "elapsed_seconds": round(time.time() - start_time, 3),
    }
    if seeds:
        write_json(script_dir / "research_seeds.json", seeds)
        result["research_seeds"] = seeds
    write_json(script_dir / "results.json", result)
    safe_print("Wrote results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())