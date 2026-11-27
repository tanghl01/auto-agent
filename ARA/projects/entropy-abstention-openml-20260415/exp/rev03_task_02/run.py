#!/usr/bin/env python3
import importlib.util
import json
import math
import os
import sys
import time
import traceback
import warnings
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

PRINT_OK = True
EPS = 1e-12
CALIBRATION_METHODS = ["temperature", "vector_scaling", "isotonic_ovr", "dirichlet_logistic"]
INTERFACE_METHODS = ["temperature", "vector_scaling"]
SCORE_NAMES = ["entropy", "max_probability", "top2_margin", "learned_error_detector"]
ROBUSTNESS_METRICS = ["delta_ece", "delta_nll", "delta_aurc", "delta_eaurc", "delta_risk_at_cov_0.90", "delta_error_auprc"]
PAIRWISE_METRICS = ["aurc", "eaurc", "risk_at_cov_0.90", "error_auprc"]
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


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load module {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def normalize_probabilities(probs: np.ndarray) -> np.ndarray:
    arr = np.asarray(probs, dtype=np.float64)
    arr = np.clip(arr, EPS, None)
    denom = np.clip(arr.sum(axis=1, keepdims=True), EPS, None)
    return arr / denom


def entropy_score(probs: np.ndarray) -> np.ndarray:
    arr = normalize_probabilities(probs)
    return -np.sum(arr * np.log(np.clip(arr, EPS, 1.0)), axis=1)


def max_probability_score(probs: np.ndarray) -> np.ndarray:
    arr = normalize_probabilities(probs)
    return arr.max(axis=1)


def top2_margin_score(probs: np.ndarray) -> np.ndarray:
    arr = normalize_probabilities(probs)
    top2 = np.partition(arr, kth=arr.shape[1] - 2, axis=1)[:, -2:]
    top2.sort(axis=1)
    return top2[:, 1] - top2[:, 0]


def score_direction(score_name: str) -> str:
    return "uncertainty" if score_name in {"entropy", "learned_error_detector"} else "confidence"


def acceptance_scores(score_name: str, raw_scores: np.ndarray) -> np.ndarray:
    values = np.asarray(raw_scores, dtype=np.float64)
    return -values if score_direction(score_name) == "uncertainty" else values


def uncertainty_scores(score_name: str, raw_scores: np.ndarray) -> np.ndarray:
    values = np.asarray(raw_scores, dtype=np.float64)
    return values if score_direction(score_name) == "uncertainty" else -values


def sorted_probability_features(probs: np.ndarray) -> np.ndarray:
    arr = normalize_probabilities(probs)
    sorted_probs = np.sort(arr, axis=1)[:, ::-1]
    entropy = entropy_score(arr)[:, None]
    max_prob = max_probability_score(arr)[:, None]
    margin = top2_margin_score(arr)[:, None]
    return np.concatenate([sorted_probs, entropy, max_prob, margin], axis=1)


class DirichletLogisticCalibrator:
    def __init__(self) -> None:
        self.scaler = StandardScaler()
        self.model = LogisticRegression(
            solver="lbfgs",
            C=0.5,
            max_iter=300,
            tol=1e-3,
        )

    def fit(self, probs: np.ndarray, targets: np.ndarray) -> Dict[str, Any]:
        x_raw = np.log(np.clip(normalize_probabilities(probs), EPS, 1.0))
        x = self.scaler.fit_transform(x_raw)
        y = np.asarray(targets, dtype=np.int64)
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=ConvergenceWarning)
            self.model.fit(x, y)
        calibrated = self.transform_probabilities(probs)
        return {
            "validation_nll": multiclass_nll(y, calibrated),
            "coef_l2_norm": float(np.linalg.norm(self.model.coef_)),
        }

    def transform_probabilities(self, probs: np.ndarray) -> np.ndarray:
        x_raw = np.log(np.clip(normalize_probabilities(probs), EPS, 1.0))
        x = self.scaler.transform(x_raw)
        calibrated = self.model.predict_proba(x)
        return normalize_probabilities(calibrated)


class ErrorDetector:
    def __init__(self) -> None:
        self.constant_probability: Optional[float] = None
        self.model: Optional[LogisticRegression] = None

    def fit(self, probs: np.ndarray, targets: np.ndarray) -> Dict[str, Any]:
        arr = normalize_probabilities(probs)
        y = np.asarray(targets, dtype=np.int64)
        error = (arr.argmax(axis=1) != y).astype(np.int64)
        positive_rate = float(error.mean())
        if np.unique(error).size < 2:
            self.constant_probability = positive_rate
            validation_probs = np.full(error.shape[0], positive_rate, dtype=np.float64)
        else:
            self.model = LogisticRegression(
                solver="lbfgs",
                class_weight="balanced",
                max_iter=500,
            )
            self.model.fit(sorted_probability_features(arr), error)
            validation_probs = self.predict_error_probabilities(arr)
        validation_brier = float(np.mean((validation_probs - error.astype(np.float64)) ** 2))
        return {
            "validation_error_positive_rate": positive_rate,
            "validation_error_brier": validation_brier,
            "detector_mode": "constant" if self.constant_probability is not None else "logistic",
        }

    def predict_error_probabilities(self, probs: np.ndarray) -> np.ndarray:
        arr = normalize_probabilities(probs)
        if self.constant_probability is not None:
            return np.full(arr.shape[0], float(self.constant_probability), dtype=np.float64)
        if self.model is None:
            raise RuntimeError("Error detector has not been fit.")
        return self.model.predict_proba(sorted_probability_features(arr))[:, 1].astype(np.float64)


def expected_calibration_error(
    y_true: np.ndarray,
    probs: np.ndarray,
    bins: int = 15,
    adaptive: bool = False,
) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    if y_true.size == 0:
        return float("nan")
    confidence = probs.max(axis=1)
    prediction = probs.argmax(axis=1)
    correctness = (prediction == y_true).astype(np.float64)
    if adaptive:
        quantiles = np.linspace(0.0, 1.0, bins + 1)
        edges = np.quantile(confidence, quantiles)
        edges[0] = 0.0
        edges[-1] = 1.0
    else:
        edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    total = float(y_true.size)
    for idx in range(len(edges) - 1):
        left = float(edges[idx])
        right = float(edges[idx + 1])
        if idx == len(edges) - 2:
            in_bin = (confidence >= left) & (confidence <= right)
        else:
            in_bin = (confidence >= left) & (confidence < right)
        if not np.any(in_bin):
            continue
        bin_acc = float(correctness[in_bin].mean())
        bin_conf = float(confidence[in_bin].mean())
        ece += (float(in_bin.sum()) / total) * abs(bin_acc - bin_conf)
    return float(ece)


def multiclass_nll(y_true: np.ndarray, probs: np.ndarray) -> float:
    arr = normalize_probabilities(probs)
    y_true = np.asarray(y_true, dtype=np.int64)
    idx = np.arange(y_true.shape[0], dtype=np.int64)
    return float(-np.mean(np.log(np.clip(arr[idx, y_true], EPS, 1.0))))


def multiclass_brier(y_true: np.ndarray, probs: np.ndarray) -> float:
    arr = normalize_probabilities(probs)
    y_true = np.asarray(y_true, dtype=np.int64)
    one_hot = np.zeros_like(arr)
    one_hot[np.arange(y_true.shape[0]), y_true] = 1.0
    return float(np.mean(np.sum((arr - one_hot) ** 2, axis=1)))


def risk_coverage_metrics(y_true: np.ndarray, probs: np.ndarray, score_name: str, raw_scores: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    accept_scores = acceptance_scores(score_name, raw_scores)
    prediction = probs.argmax(axis=1)
    error = (prediction != y_true).astype(np.float64)
    order = np.argsort(-accept_scores, kind="mergesort")
    sorted_error = error[order]
    accepted = np.arange(1, y_true.shape[0] + 1, dtype=np.int64)
    coverage = accepted / float(y_true.shape[0])
    risk = np.cumsum(sorted_error) / accepted
    aurc = float(np.trapezoid(risk, coverage)) if hasattr(np, "trapezoid") else float(np.trapz(risk, coverage))

    oracle_accept_scores = 1.0 - error
    oracle_order = np.argsort(-oracle_accept_scores, kind="mergesort")
    oracle_error = error[oracle_order]
    oracle_risk = np.cumsum(oracle_error) / accepted
    oracle_aurc = float(np.trapezoid(oracle_risk, coverage)) if hasattr(np, "trapezoid") else float(np.trapz(oracle_risk, coverage))

    out: Dict[str, Any] = {
        "aurc": aurc,
        "eaurc": float(aurc - oracle_aurc),
        "base_error_rate": float(error.mean()),
    }
    for target in [0.50, 0.60, 0.70, 0.80, 0.90, 0.95]:
        accepted_count = int(math.ceil(float(target) * y_true.shape[0]))
        accepted_count = min(max(accepted_count, 1), y_true.shape[0])
        idx = accepted_count - 1
        out[f"risk_at_cov_{target:.2f}"] = float(risk[idx])
    return out


def error_ranking_metrics(y_true: np.ndarray, probs: np.ndarray, score_name: str, raw_scores: np.ndarray) -> Dict[str, Any]:
    from sklearn.metrics import average_precision_score, roc_auc_score

    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    uncertainty = uncertainty_scores(score_name, raw_scores)
    error = (probs.argmax(axis=1) != y_true).astype(np.int64)
    positives = int(error.sum())
    negatives = int(error.shape[0] - positives)
    auroc: Optional[float] = None
    auprc: Optional[float] = None
    if positives > 0 and negatives > 0:
        auroc = float(roc_auc_score(error, uncertainty))
    if positives > 0:
        auprc = float(average_precision_score(error, uncertainty))
    return {"error_auroc": auroc, "error_auprc": auprc}


def build_score_map(probs: np.ndarray, detector: Optional[ErrorDetector]) -> Dict[str, np.ndarray]:
    score_map: Dict[str, np.ndarray] = {
        "entropy": entropy_score(probs),
        "max_probability": max_probability_score(probs),
        "top2_margin": top2_margin_score(probs),
    }
    if detector is not None:
        score_map["learned_error_detector"] = detector.predict_error_probabilities(probs)
    return score_map


def compute_score_metrics(
    dataset_info: Dict[str, Any],
    model_name: str,
    seed: int,
    calibration_method: str,
    probability_variant: str,
    y_true: np.ndarray,
    probs: np.ndarray,
    detector: Optional[ErrorDetector],
    model_family: str,
) -> List[Dict[str, Any]]:
    arr = normalize_probabilities(probs)
    score_map = build_score_map(arr, detector)
    accuracy = float((arr.argmax(axis=1) == y_true).mean())
    nll = multiclass_nll(y_true, arr)
    brier = multiclass_brier(y_true, arr)
    ece = expected_calibration_error(y_true, arr, bins=15, adaptive=False)
    adaptive_ece = expected_calibration_error(y_true, arr, bins=15, adaptive=True)
    rows: List[Dict[str, Any]] = []
    base_common = {
        "dataset_slug": dataset_info["dataset_slug"],
        "dataset_name": dataset_info["dataset_name"],
        "data_id": int(dataset_info["data_id"]),
        "model_name": model_name,
        "model_family": model_family,
        "seed": int(seed),
        "split": "test",
        "calibration_method": calibration_method,
        "probability_variant": probability_variant,
        "n_rows": int(dataset_info["n_rows"]),
        "n_classes": int(dataset_info["n_classes"]),
        "n_features_used": int(dataset_info["n_features_used"]),
        "accuracy": accuracy,
        "nll": nll,
        "brier": brier,
        "ece": ece,
        "adaptive_ece": adaptive_ece,
    }
    for score_name, raw_scores in score_map.items():
        row = dict(base_common)
        row["score_name"] = score_name
        row.update(risk_coverage_metrics(y_true, arr, score_name, raw_scores))
        row.update(error_ranking_metrics(y_true, arr, score_name, raw_scores))
        rows.append(row)
    return rows


def fit_calibrator(base: Any, method: str, raw_probs: np.ndarray, raw_logits: np.ndarray, targets: np.ndarray) -> Tuple[Any, Dict[str, Any]]:
    if method == "dirichlet_logistic":
        calibrator = DirichletLogisticCalibrator()
        info = calibrator.fit(raw_probs, targets)
        return calibrator, info
    return base.fit_calibrator(method, raw_probs, raw_logits, targets)


def transform_probabilities(base: Any, method: str, calibrator: Any, raw_probs: np.ndarray, raw_logits: np.ndarray) -> np.ndarray:
    if method == "dirichlet_logistic":
        return calibrator.transform_probabilities(raw_probs)
    return base.transform_probabilities(method, calibrator, raw_probs, raw_logits)


def build_entropy_pair_rows(base: Any, metrics_df: pd.DataFrame) -> pd.DataFrame:
    return base.build_entropy_pair_rows(metrics_df)


def build_cluster_aware_entropy_tests(pair_df: pd.DataFrame) -> pd.DataFrame:
    dataset_df = (
        pair_df.groupby(["calibration_method", "dataset_slug", "dataset_name"], as_index=False)[ROBUSTNESS_METRICS]
        .mean()
        .sort_values(["calibration_method", "dataset_slug"])
        .reset_index(drop=True)
    )
    rows: List[Dict[str, Any]] = []
    for method, group in dataset_df.groupby("calibration_method", sort=True):
        for metric in ROBUSTNESS_METRICS:
            values = group[metric].astype(float).tolist()
            stats = wilcoxon_test(values)
            boot = bootstrap_dataset_ci(values, seed=hash((method, metric)) % (2**32))
            rows.append(
                {
                    "calibration_method": method,
                    "metric": metric,
                    "n_datasets": int(group["dataset_slug"].nunique()),
                    "mean": float(group[metric].mean()),
                    "median": median(values),
                    "dataset_ci95_low": boot["ci95_low"],
                    "dataset_ci95_high": boot["ci95_high"],
                    "statistic": stats["statistic"],
                    "p_value": stats["p_value"],
                }
            )
    return pd.DataFrame(rows).sort_values(["metric", "calibration_method"]).reset_index(drop=True)


def build_baseline_comparison(metrics_df: pd.DataFrame) -> pd.DataFrame:
    ranked = metrics_df.copy()
    run_cols = ["dataset_slug", "model_name", "seed", "calibration_method"]
    ranked["aurc_rank_within_run"] = ranked.groupby(run_cols)["aurc"].rank(method="dense", ascending=True)
    ranked["error_auprc_rank_within_run"] = ranked.groupby(run_cols)["error_auprc"].rank(method="dense", ascending=False)
    rows: List[Dict[str, Any]] = []
    for (method, score_name), group in ranked.groupby(["calibration_method", "score_name"], sort=True):
        rows.append(
            {
                "calibration_method": method,
                "score_name": score_name,
                "n_runs": int(len(group)),
                "n_datasets": int(group["dataset_slug"].nunique()),
                "n_models": int(group["model_name"].nunique()),
                "n_seeds": int(group["seed"].nunique()),
                "mean_aurc": float(group["aurc"].mean()),
                "mean_eaurc": float(group["eaurc"].mean()),
                "mean_risk_at_cov_0.90": float(group["risk_at_cov_0.90"].mean()),
                "mean_error_auprc": float(group["error_auprc"].mean()),
                "share_best_aurc": float((group["aurc_rank_within_run"] == 1.0).mean()),
                "share_best_error_auprc": float((group["error_auprc_rank_within_run"] == 1.0).mean()),
            }
        )
    return pd.DataFrame(rows).sort_values(["calibration_method", "mean_aurc", "score_name"]).reset_index(drop=True)


def build_baseline_dataset_tests(metrics_df: pd.DataFrame) -> pd.DataFrame:
    base = metrics_df.copy()
    index_cols = ["dataset_slug", "dataset_name", "model_name", "seed", "calibration_method"]
    entropy = base[base["score_name"] == "entropy"][index_cols + PAIRWISE_METRICS]
    rows: List[Dict[str, Any]] = []
    for comparator in ["max_probability", "top2_margin", "learned_error_detector"]:
        other = base[base["score_name"] == comparator][index_cols + PAIRWISE_METRICS]
        merged = entropy.merge(other, on=index_cols, how="inner", suffixes=("_entropy", "_baseline"))
        for metric in PAIRWISE_METRICS:
            merged[f"gap_{metric}"] = merged[f"{metric}_entropy"] - merged[f"{metric}_baseline"]
        dataset_df = (
            merged.groupby(["calibration_method", "dataset_slug", "dataset_name"], as_index=False)
            [[f"gap_{metric}" for metric in PAIRWISE_METRICS]]
            .mean()
        )
        for method, group in dataset_df.groupby("calibration_method", sort=True):
            for metric in PAIRWISE_METRICS:
                col = f"gap_{metric}"
                values = group[col].astype(float).tolist()
                stats = wilcoxon_test(values)
                boot = bootstrap_dataset_ci(values, seed=hash((comparator, method, metric)) % (2**32))
                rows.append(
                    {
                        "comparison": f"entropy_vs_{comparator}",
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
    return pd.DataFrame(rows).sort_values(["metric", "calibration_method", "comparison"]).reset_index(drop=True)


def build_interface_summary(interface_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    rows: List[Dict[str, Any]] = []
    ordering_rows: List[Dict[str, Any]] = []
    if interface_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    dataset_df = (
        interface_df.groupby(["model_name", "model_family", "calibration_method", "interface_name", "dataset_slug", "dataset_name"], as_index=False)[
            [
                "nll",
                "ece",
                "entropy_aurc",
                "max_probability_aurc",
                "top2_margin_aurc",
                "entropy_gap_vs_max_probability_aurc",
                "entropy_gap_vs_top2_margin_aurc",
            ]
        ]
        .mean()
    )
    native = dataset_df[dataset_df["interface_name"] == "native_decision_function"].copy()
    logprob = dataset_df[dataset_df["interface_name"] == "centered_log_probabilities"].copy()
    merged = native.merge(
        logprob,
        on=["model_name", "model_family", "calibration_method", "dataset_slug", "dataset_name"],
        suffixes=("_native", "_logprob"),
    )

    metric_names = [
        "nll",
        "ece",
        "entropy_aurc",
        "max_probability_aurc",
        "top2_margin_aurc",
        "entropy_gap_vs_max_probability_aurc",
        "entropy_gap_vs_top2_margin_aurc",
    ]
    for (model_name, model_family, method), group in merged.groupby(["model_name", "model_family", "calibration_method"], sort=True):
        for metric in metric_names:
            diff_col = f"{metric}_logprob"
            native_col = f"{metric}_native"
            diffs = (group[diff_col] - group[native_col]).astype(float).tolist()
            stats = wilcoxon_test(diffs)
            boot = bootstrap_dataset_ci(diffs, seed=hash((model_name, method, metric)) % (2**32))
            rows.append(
                {
                    "model_name": model_name,
                    "model_family": model_family,
                    "calibration_method": method,
                    "metric": metric,
                    "n_datasets": int(group["dataset_slug"].nunique()),
                    "mean_logprob_minus_native": float(np.mean(diffs)),
                    "median_logprob_minus_native": median(diffs),
                    "dataset_ci95_low": boot["ci95_low"],
                    "dataset_ci95_high": boot["ci95_high"],
                    "statistic": stats["statistic"],
                    "p_value": stats["p_value"],
                }
            )
        ordering_rows.append(
            {
                "model_name": model_name,
                "model_family": model_family,
                "calibration_method": method,
                "n_datasets": int(group["dataset_slug"].nunique()),
                "flip_rate_entropy_vs_max_probability": float(
                    (
                        np.sign(group["entropy_gap_vs_max_probability_aurc_native"])
                        != np.sign(group["entropy_gap_vs_max_probability_aurc_logprob"])
                    ).mean()
                ),
                "flip_rate_entropy_vs_top2_margin": float(
                    (
                        np.sign(group["entropy_gap_vs_top2_margin_aurc_native"])
                        != np.sign(group["entropy_gap_vs_top2_margin_aurc_logprob"])
                    ).mean()
                ),
                "native_entropy_worse_than_max_probability_share": float(
                    (group["entropy_gap_vs_max_probability_aurc_native"] > 0.0).mean()
                ),
                "logprob_entropy_worse_than_max_probability_share": float(
                    (group["entropy_gap_vs_max_probability_aurc_logprob"] > 0.0).mean()
                ),
            }
        )
    return (
        pd.DataFrame(rows).sort_values(["metric", "calibration_method", "model_name"]).reset_index(drop=True),
        pd.DataFrame(ordering_rows).sort_values(["calibration_method", "model_name"]).reset_index(drop=True),
    )


def main() -> int:
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    project_dir = script_dir.parent.parent
    exp_dir = script_dir.parent
    base = load_module("rev03_base_module", exp_dir / "rev02_task_01" / "run.py")
    task02_module = load_module("rev03_task02_module", exp_dir / "task_02" / "run.py")
    task01_module = load_module("rev03_task01_module", exp_dir / "task_01" / "run.py")
    datasets, _, _ = base.load_task_inputs(script_dir)

    results_path = script_dir / "results.json"
    metrics_path = script_dir / "score_metrics_with_stronger_baselines.csv"
    fit_path = script_dir / "calibration_fit_summary.csv"
    effect_sizes_path = script_dir / "effect_sizes_by_seed.csv"
    entropy_tests_path = script_dir / "entropy_cluster_tests.csv"
    baseline_comparison_path = script_dir / "baseline_comparison.csv"
    baseline_tests_path = script_dir / "baseline_dataset_tests.csv"
    interface_path = script_dir / "interface_ablation_by_run.csv"
    interface_summary_path = script_dir / "interface_ablation_summary.csv"
    interface_ordering_path = script_dir / "interface_ordering_stability.csv"

    started_at = time.time()
    summary: Dict[str, Any] = {
        "status": "running",
        "script_dir": str(script_dir),
        "project_dir": str(project_dir),
        "config": {
            "calibration_methods": CALIBRATION_METHODS,
            "score_names": SCORE_NAMES,
            "interface_ablation_methods": INTERFACE_METHODS,
            "detector_features": "sorted calibrated probabilities plus entropy, max probability, and top-2 margin",
        },
        "errors": [],
    }

    try:
        score_metric_rows: List[Dict[str, Any]] = []
        fit_rows: List[Dict[str, Any]] = []
        interface_rows: List[Dict[str, Any]] = []

        for dataset_idx, dataset_info in enumerate(datasets, start=1):
            dataset_slug = str(dataset_info["dataset_slug"])
            safe_print(f"[{dataset_idx}/{len(datasets)}] dataset={dataset_slug}")
            try:
                schema = base.load_schema(project_dir, dataset_info)
                frame = task02_module.load_openml_frame(int(dataset_info["data_id"]), str(dataset_info["target_name"]))
                features, target = task02_module.prepare_features(frame, schema, str(dataset_info["target_name"]))

                for seed in base.SEEDS:
                    safe_print(f"  seed={seed}")
                    split_map = task01_module.split_indices(target, seed, float(0.6), float(0.2), float(0.2))
                    train_indices = np.asarray(split_map["train"], dtype=np.int64)
                    calibration_indices = np.asarray(split_map["calibration"], dtype=np.int64)
                    test_indices = np.asarray(split_map["test"], dtype=np.int64)

                    x_train = features.iloc[train_indices].reset_index(drop=True)
                    y_train = target.iloc[train_indices].reset_index(drop=True)
                    x_calibration = features.iloc[calibration_indices].reset_index(drop=True)
                    y_calibration = target.iloc[calibration_indices].reset_index(drop=True)
                    x_test = features.iloc[test_indices].reset_index(drop=True)
                    y_test = target.iloc[test_indices].reset_index(drop=True)

                    for model_name in task02_module.MODEL_ORDER:
                        safe_print(f"    model={model_name}")
                        model_started = time.time()
                        try:
                            task02_module.RANDOM_SEED = int(seed)
                            model = task02_module.build_estimator(model_name=model_name, schema=schema)
                            _, y_train_enc, y_calibration_enc, y_test_enc = task02_module.encode_labels(
                                y_train, y_calibration, y_test
                            )
                            model.fit(x_train, y_train_enc)

                            raw_calibration_probs = task02_module.normalize_probabilities(model.predict_proba(x_calibration))
                            raw_test_probs = task02_module.normalize_probabilities(model.predict_proba(x_test))
                            raw_native_logits, score_source = base.get_score_vectors(
                                task02_module, model, x_calibration, raw_calibration_probs
                            )
                            raw_test_native_logits, _ = base.get_score_vectors(task02_module, model, x_test, raw_test_probs)
                            raw_calibration_logprob = base.probs_to_logits(raw_calibration_probs)
                            raw_test_logprob = base.probs_to_logits(raw_test_probs)
                            model_family = base.model_family_for_name(model_name)

                            raw_detector = ErrorDetector()
                            raw_detector_info = raw_detector.fit(raw_calibration_probs, y_calibration_enc)
                            raw_fit_row = {
                                "dataset_slug": dataset_slug,
                                "dataset_name": dataset_info["dataset_name"],
                                "model_name": model_name,
                                "model_family": model_family,
                                "seed": int(seed),
                                "calibration_method": "raw",
                                "score_vector_source": score_source,
                                "validation_nll_raw": multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                "validation_nll_calibrated": multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                "validation_ece_raw": expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                "validation_ece_calibrated": expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                            }
                            raw_fit_row.update(raw_detector_info)
                            fit_rows.append(raw_fit_row)
                            score_metric_rows.extend(
                                compute_score_metrics(
                                    dataset_info=dataset_info,
                                    model_name=model_name,
                                    seed=seed,
                                    calibration_method="raw",
                                    probability_variant="raw",
                                    y_true=y_test_enc,
                                    probs=raw_test_probs,
                                    detector=raw_detector,
                                    model_family=model_family,
                                )
                            )

                            for method in CALIBRATION_METHODS:
                                calibrator, fit_info = fit_calibrator(
                                    base,
                                    method,
                                    raw_probs=raw_calibration_probs,
                                    raw_logits=raw_native_logits,
                                    targets=y_calibration_enc,
                                )
                                calibrated_calibration_probs = transform_probabilities(
                                    base,
                                    method,
                                    calibrator,
                                    raw_probs=raw_calibration_probs,
                                    raw_logits=raw_native_logits,
                                )
                                calibrated_test_probs = transform_probabilities(
                                    base,
                                    method,
                                    calibrator,
                                    raw_probs=raw_test_probs,
                                    raw_logits=raw_test_native_logits,
                                )
                                detector = ErrorDetector()
                                detector_info = detector.fit(calibrated_calibration_probs, y_calibration_enc)
                                fit_row = {
                                    "dataset_slug": dataset_slug,
                                    "dataset_name": dataset_info["dataset_name"],
                                    "model_name": model_name,
                                    "model_family": model_family,
                                    "seed": int(seed),
                                    "calibration_method": method,
                                    "score_vector_source": score_source if method != "dirichlet_logistic" else "log_probabilities",
                                    "validation_nll_raw": multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                    "validation_nll_calibrated": multiclass_nll(y_calibration_enc, calibrated_calibration_probs),
                                    "validation_ece_raw": expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                    "validation_ece_calibrated": expected_calibration_error(y_calibration_enc, calibrated_calibration_probs),
                                }
                                fit_row.update(fit_info)
                                fit_row.update(detector_info)
                                fit_rows.append(fit_row)
                                score_metric_rows.extend(
                                    compute_score_metrics(
                                        dataset_info=dataset_info,
                                        model_name=model_name,
                                        seed=seed,
                                        calibration_method=method,
                                        probability_variant="calibrated",
                                        y_true=y_test_enc,
                                        probs=calibrated_test_probs,
                                        detector=detector,
                                        model_family=model_family,
                                    )
                                )

                            if score_source == "decision_function":
                                for method in INTERFACE_METHODS:
                                    for interface_name, cal_logits, test_logits in [
                                        ("native_decision_function", raw_native_logits, raw_test_native_logits),
                                        ("centered_log_probabilities", raw_calibration_logprob, raw_test_logprob),
                                    ]:
                                        calibrator, _ = fit_calibrator(
                                            base,
                                            method,
                                            raw_probs=raw_calibration_probs,
                                            raw_logits=cal_logits,
                                            targets=y_calibration_enc,
                                        )
                                        ablated_test_probs = transform_probabilities(
                                            base,
                                            method,
                                            calibrator,
                                            raw_probs=raw_test_probs,
                                            raw_logits=test_logits,
                                        )
                                        simple_scores = build_score_map(ablated_test_probs, detector=None)
                                        interface_rows.append(
                                            {
                                                "dataset_slug": dataset_slug,
                                                "dataset_name": dataset_info["dataset_name"],
                                                "model_name": model_name,
                                                "model_family": model_family,
                                                "seed": int(seed),
                                                "calibration_method": method,
                                                "interface_name": interface_name,
                                                "nll": multiclass_nll(y_test_enc, ablated_test_probs),
                                                "ece": expected_calibration_error(y_test_enc, ablated_test_probs),
                                                "entropy_aurc": risk_coverage_metrics(
                                                    y_test_enc,
                                                    ablated_test_probs,
                                                    "entropy",
                                                    simple_scores["entropy"],
                                                )["aurc"],
                                                "max_probability_aurc": risk_coverage_metrics(
                                                    y_test_enc,
                                                    ablated_test_probs,
                                                    "max_probability",
                                                    simple_scores["max_probability"],
                                                )["aurc"],
                                                "top2_margin_aurc": risk_coverage_metrics(
                                                    y_test_enc,
                                                    ablated_test_probs,
                                                    "top2_margin",
                                                    simple_scores["top2_margin"],
                                                )["aurc"],
                                                "entropy_gap_vs_max_probability_aurc": float(
                                                    risk_coverage_metrics(
                                                        y_test_enc,
                                                        ablated_test_probs,
                                                        "entropy",
                                                        simple_scores["entropy"],
                                                    )["aurc"]
                                                    - risk_coverage_metrics(
                                                        y_test_enc,
                                                        ablated_test_probs,
                                                        "max_probability",
                                                        simple_scores["max_probability"],
                                                    )["aurc"]
                                                ),
                                                "entropy_gap_vs_top2_margin_aurc": float(
                                                    risk_coverage_metrics(
                                                        y_test_enc,
                                                        ablated_test_probs,
                                                        "entropy",
                                                        simple_scores["entropy"],
                                                    )["aurc"]
                                                    - risk_coverage_metrics(
                                                        y_test_enc,
                                                        ablated_test_probs,
                                                        "top2_margin",
                                                        simple_scores["top2_margin"],
                                                    )["aurc"]
                                                ),
                                                "elapsed_seconds": float(time.time() - model_started),
                                            }
                                        )
                        except Exception as exc:
                            summary["errors"].append(
                                {
                                    "dataset_slug": dataset_slug,
                                    "model_name": model_name,
                                    "seed": int(seed),
                                    "error": str(exc),
                                    "traceback": traceback.format_exc(),
                                }
                            )
                            safe_print(f"      failed: {exc}")
            except Exception as exc:
                summary["errors"].append(
                    {
                        "dataset_slug": dataset_slug,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                )
                safe_print(f"  dataset failed: {exc}")

        metrics_df = pd.DataFrame(score_metric_rows).sort_values(
            ["dataset_slug", "model_name", "seed", "calibration_method", "score_name"]
        ).reset_index(drop=True)
        fit_df = pd.DataFrame(fit_rows).sort_values(
            ["dataset_slug", "model_name", "seed", "calibration_method"]
        ).reset_index(drop=True)
        interface_df = pd.DataFrame(interface_rows)

        metrics_df.to_csv(metrics_path, index=False)
        fit_df.to_csv(fit_path, index=False)
        if not interface_df.empty:
            interface_df.sort_values(
                ["dataset_slug", "model_name", "seed", "calibration_method", "interface_name"]
            ).to_csv(interface_path, index=False)
        else:
            pd.DataFrame().to_csv(interface_path, index=False)

        pair_df = build_entropy_pair_rows(base, metrics_df)
        pair_df.to_csv(effect_sizes_path, index=False)
        entropy_tests_df = build_cluster_aware_entropy_tests(pair_df)
        entropy_tests_df.to_csv(entropy_tests_path, index=False)

        baseline_comparison_df = build_baseline_comparison(metrics_df)
        baseline_comparison_df.to_csv(baseline_comparison_path, index=False)
        baseline_tests_df = build_baseline_dataset_tests(metrics_df)
        baseline_tests_df.to_csv(baseline_tests_path, index=False)

        interface_summary_df, interface_ordering_df = build_interface_summary(interface_df)
        interface_summary_df.to_csv(interface_summary_path, index=False)
        interface_ordering_df.to_csv(interface_ordering_path, index=False)

        entropy_lookup = {
            (row["calibration_method"], row["metric"]): row for row in entropy_tests_df.to_dict(orient="records")
        }
        baseline_lookup = {
            (row["comparison"], row["calibration_method"], row["metric"]): row
            for row in baseline_tests_df.to_dict(orient="records")
        }
        best_score_by_method: Dict[str, Any] = {}
        for method, group in baseline_comparison_df.groupby("calibration_method", sort=True):
            best_aurc = group.sort_values(["mean_aurc", "score_name"]).iloc[0].to_dict()
            best_error_auprc = group.sort_values(["mean_error_auprc", "score_name"], ascending=[False, True]).iloc[0].to_dict()
            best_score_by_method[method] = {
                "best_score_by_mean_aurc": best_aurc["score_name"],
                "best_score_by_mean_error_auprc": best_error_auprc["score_name"],
            }

        summary["status"] = "success"
        summary["elapsed_seconds"] = float(time.time() - started_at)
        summary["artifacts"] = {
            "score_metrics_with_stronger_baselines_csv": str(metrics_path),
            "calibration_fit_summary_csv": str(fit_path),
            "effect_sizes_by_seed_csv": str(effect_sizes_path),
            "entropy_cluster_tests_csv": str(entropy_tests_path),
            "baseline_comparison_csv": str(baseline_comparison_path),
            "baseline_dataset_tests_csv": str(baseline_tests_path),
            "interface_ablation_by_run_csv": str(interface_path),
            "interface_ablation_summary_csv": str(interface_summary_path),
            "interface_ordering_stability_csv": str(interface_ordering_path),
        }
        summary["best_score_by_method"] = best_score_by_method
        summary["key_findings"] = {
            "dirichlet_entropy_delta_aurc": entropy_lookup.get(("dirichlet_logistic", "delta_aurc")),
            "dirichlet_entropy_delta_ece": entropy_lookup.get(("dirichlet_logistic", "delta_ece")),
            "temperature_entropy_vs_learned_error_detector_aurc": baseline_lookup.get(
                ("entropy_vs_learned_error_detector", "temperature", "aurc")
            ),
            "dirichlet_entropy_vs_max_probability_aurc": baseline_lookup.get(
                ("entropy_vs_max_probability", "dirichlet_logistic", "aurc")
            ),
            "interface_ordering_stability": interface_ordering_df.to_dict(orient="records"),
        }
        write_json(results_path, summary)
        safe_print(json.dumps({"status": "ok", "results": str(results_path)}, ensure_ascii=False))
        return 0
    except Exception as exc:
        summary["status"] = "error"
        summary["elapsed_seconds"] = float(time.time() - started_at)
        summary["fatal_error"] = str(exc)
        summary["traceback"] = traceback.format_exc()
        write_json(results_path, summary)
        safe_print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
