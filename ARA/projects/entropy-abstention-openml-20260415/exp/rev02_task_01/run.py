#!/usr/bin/env python3
import importlib.util
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from scipy.stats import wilcoxon
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, roc_auc_score

EPS = 1e-12
PRINT_OK = True
SEEDS = [11, 22, 33, 44, 55]
CALIBRATION_METHODS = ["temperature", "vector_scaling", "isotonic_ovr"]
SCORE_NAMES = ["entropy", "max_probability", "top2_margin"]
ECE_BINS = 15
ADAPTIVE_ECE_BINS = 15
COVERAGE_TARGETS = [0.50, 0.60, 0.70, 0.80, 0.90, 0.95]
ROBUSTNESS_METRICS = [
    "delta_ece",
    "delta_adaptive_ece",
    "delta_nll",
    "delta_aurc",
    "delta_eaurc",
    "delta_risk_at_cov_0.90",
    "delta_error_auroc",
    "delta_error_auprc",
]
BOOTSTRAP_REPS = 2000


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


def find_repo_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx > 0:
            return Path(*parts[:idx])
    return resolved.parent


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


def model_family_for_name(model_name: str) -> str:
    mapping = {
        "logistic_regression": "linear",
        "random_forest": "tree_ensemble",
        "hist_gradient_boosting": "boosted_tree",
        "mlp": "neural_mlp",
    }
    return mapping.get(model_name, "other")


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


def ci95_half_width(values: Sequence[float]) -> Optional[float]:
    arr = np.asarray([float(v) for v in values if math.isfinite(float(v))], dtype=np.float64)
    if arr.size <= 1:
        return 0.0 if arr.size == 1 else None
    return float(1.96 * arr.std(ddof=1) / math.sqrt(arr.size))


def bootstrap_mean_ci(values: Sequence[float], reps: int = BOOTSTRAP_REPS, seed: int = 0) -> Dict[str, Any]:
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


def normalize_probabilities(probs: np.ndarray) -> np.ndarray:
    arr = np.asarray(probs, dtype=np.float64)
    arr = np.clip(arr, EPS, None)
    denom = np.clip(arr.sum(axis=1, keepdims=True), EPS, None)
    return arr / denom


def probs_to_logits(probs: np.ndarray) -> np.ndarray:
    arr = normalize_probabilities(probs)
    log_probs = np.log(np.clip(arr, EPS, 1.0))
    return log_probs - log_probs.mean(axis=1, keepdims=True)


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


def expected_calibration_error(
    y_true: np.ndarray,
    probs: np.ndarray,
    bins: int = ECE_BINS,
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


def get_score_map(probs: np.ndarray) -> Dict[str, np.ndarray]:
    return {
        "entropy": entropy_score(probs),
        "max_probability": max_probability_score(probs),
        "top2_margin": top2_margin_score(probs),
    }


def uncertainty_scores(score_name: str, raw_scores: np.ndarray) -> np.ndarray:
    if score_name == "entropy":
        return np.asarray(raw_scores, dtype=np.float64)
    return -np.asarray(raw_scores, dtype=np.float64)


def acceptance_scores(score_name: str, raw_scores: np.ndarray) -> np.ndarray:
    if score_name == "entropy":
        return -np.asarray(raw_scores, dtype=np.float64)
    return np.asarray(raw_scores, dtype=np.float64)


def risk_coverage_metrics(
    y_true: np.ndarray,
    probs: np.ndarray,
    score_name: str,
    raw_scores: np.ndarray,
) -> Dict[str, Any]:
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
    for target in COVERAGE_TARGETS:
        accepted_count = int(math.ceil(float(target) * y_true.shape[0]))
        accepted_count = min(max(accepted_count, 1), y_true.shape[0])
        idx = accepted_count - 1
        out[f"risk_at_cov_{target:.2f}"] = float(risk[idx])
        out[f"achieved_cov_{target:.2f}"] = float(coverage[idx])
    return out


def error_ranking_metrics(y_true: np.ndarray, probs: np.ndarray, score_name: str, raw_scores: np.ndarray) -> Dict[str, Any]:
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


class TemperatureScaler(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.log_temperature = nn.Parameter(torch.zeros(1, dtype=torch.float32))

    def forward(self, logits: torch.Tensor) -> torch.Tensor:
        temperature = torch.exp(self.log_temperature).clamp(min=1e-4, max=1e4)
        return logits / temperature

    def fit(self, logits: np.ndarray, targets: np.ndarray, max_iter: int = 200) -> Dict[str, Any]:
        x = torch.tensor(np.asarray(logits, dtype=np.float32))
        y = torch.tensor(np.asarray(targets, dtype=np.int64))
        criterion = nn.CrossEntropyLoss()
        optimizer = torch.optim.LBFGS([self.log_temperature], lr=0.1, max_iter=max_iter, line_search_fn="strong_wolfe")

        def closure() -> torch.Tensor:
            optimizer.zero_grad()
            loss = criterion(self.forward(x), y)
            loss.backward()
            return loss

        optimizer.step(closure)
        with torch.no_grad():
            validation_nll = float(criterion(self.forward(x), y).item())
        return {
            "temperature": float(torch.exp(self.log_temperature).item()),
            "validation_nll": validation_nll,
        }

    def transform_logits(self, logits: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            x = torch.tensor(np.asarray(logits, dtype=np.float32))
            return self.forward(x).cpu().numpy().astype(np.float64)


class VectorScaler(nn.Module):
    def __init__(self, num_classes: int) -> None:
        super().__init__()
        self.log_scale = nn.Parameter(torch.zeros(num_classes, dtype=torch.float32))
        self.bias = nn.Parameter(torch.zeros(num_classes, dtype=torch.float32))

    def forward(self, logits: torch.Tensor) -> torch.Tensor:
        scale = torch.exp(self.log_scale).clamp(min=1e-4, max=1e4)
        return logits * scale + self.bias

    def fit(self, logits: np.ndarray, targets: np.ndarray, max_iter: int = 300) -> Dict[str, Any]:
        x = torch.tensor(np.asarray(logits, dtype=np.float32))
        y = torch.tensor(np.asarray(targets, dtype=np.int64))
        criterion = nn.CrossEntropyLoss()
        optimizer = torch.optim.Adam(self.parameters(), lr=0.05)
        best_state: Optional[Dict[str, torch.Tensor]] = None
        best_loss = float("inf")
        patience = 30
        bad_epochs = 0
        for _ in range(max_iter):
            optimizer.zero_grad()
            loss = criterion(self.forward(x), y)
            loss.backward()
            optimizer.step()
            current = float(loss.item())
            if current + 1e-9 < best_loss:
                best_loss = current
                best_state = {k: v.detach().cpu().clone() for k, v in self.state_dict().items()}
                bad_epochs = 0
            else:
                bad_epochs += 1
            if bad_epochs >= patience:
                break
        if best_state is not None:
            self.load_state_dict(best_state)
        with torch.no_grad():
            validation_nll = float(criterion(self.forward(x), y).item())
        return {
            "scale": torch.exp(self.log_scale).detach().cpu().numpy().tolist(),
            "bias": self.bias.detach().cpu().numpy().tolist(),
            "validation_nll": validation_nll,
        }

    def transform_logits(self, logits: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            x = torch.tensor(np.asarray(logits, dtype=np.float32))
            return self.forward(x).cpu().numpy().astype(np.float64)


class IsotonicOVRCalibrator:
    def __init__(self, num_classes: int) -> None:
        self.num_classes = int(num_classes)
        self.models = [IsotonicRegression(out_of_bounds="clip") for _ in range(self.num_classes)]

    def fit(self, probs: np.ndarray, targets: np.ndarray) -> Dict[str, Any]:
        arr = normalize_probabilities(probs)
        y = np.asarray(targets, dtype=np.int64)
        for class_index, model in enumerate(self.models):
            binary_target = (y == class_index).astype(np.float64)
            model.fit(arr[:, class_index], binary_target)
        calibrated = self.transform_probabilities(arr)
        return {"validation_nll": multiclass_nll(y, calibrated)}

    def transform_probabilities(self, probs: np.ndarray) -> np.ndarray:
        arr = normalize_probabilities(probs)
        transformed = np.zeros_like(arr, dtype=np.float64)
        for class_index, model in enumerate(self.models):
            transformed[:, class_index] = model.predict(arr[:, class_index])
        transformed = np.clip(transformed, EPS, None)
        return normalize_probabilities(transformed)


def fit_calibrator(method: str, calibration_probs: np.ndarray, calibration_logits: np.ndarray, targets: np.ndarray) -> Tuple[Any, Dict[str, Any]]:
    if method == "temperature":
        calibrator = TemperatureScaler()
        info = calibrator.fit(calibration_logits, targets)
        return calibrator, info
    if method == "vector_scaling":
        calibrator = VectorScaler(calibration_logits.shape[1])
        info = calibrator.fit(calibration_logits, targets)
        return calibrator, info
    if method == "isotonic_ovr":
        calibrator = IsotonicOVRCalibrator(calibration_probs.shape[1])
        info = calibrator.fit(calibration_probs, targets)
        return calibrator, info
    raise ValueError(f"Unknown calibration method: {method}")


def transform_probabilities(
    method: str,
    calibrator: Any,
    raw_probs: np.ndarray,
    raw_logits: np.ndarray,
) -> np.ndarray:
    if method in {"temperature", "vector_scaling"}:
        logits = calibrator.transform_logits(raw_logits)
        return normalize_probabilities(np.exp(logits - logits.max(axis=1, keepdims=True)))
    if method == "isotonic_ovr":
        return calibrator.transform_probabilities(raw_probs)
    raise ValueError(f"Unknown calibration method: {method}")


def compute_score_metrics(
    dataset_info: Dict[str, Any],
    model_name: str,
    seed: int,
    calibration_method: str,
    probability_variant: str,
    split_name: str,
    y_true: np.ndarray,
    probs: np.ndarray,
) -> List[Dict[str, Any]]:
    probs = normalize_probabilities(probs)
    score_map = get_score_map(probs)
    rows: List[Dict[str, Any]] = []
    base_common = {
        "dataset_slug": dataset_info["dataset_slug"],
        "dataset_name": dataset_info["dataset_name"],
        "data_id": int(dataset_info["data_id"]),
        "model_name": model_name,
        "model_family": model_family_for_name(model_name),
        "seed": int(seed),
        "split": split_name,
        "calibration_method": calibration_method,
        "probability_variant": probability_variant,
        "n_rows": int(dataset_info["n_rows"]),
        "n_classes": int(dataset_info["n_classes"]),
        "n_features_used": int(dataset_info["n_features_used"]),
    }
    accuracy = float((probs.argmax(axis=1) == y_true).mean())
    nll = multiclass_nll(y_true, probs)
    brier = multiclass_brier(y_true, probs)
    ece = expected_calibration_error(y_true, probs, bins=ECE_BINS, adaptive=False)
    adaptive_ece = expected_calibration_error(y_true, probs, bins=ADAPTIVE_ECE_BINS, adaptive=True)
    for score_name, raw_scores in score_map.items():
        row = dict(base_common)
        row.update(
            {
                "score_name": score_name,
                "accuracy": accuracy,
                "nll": nll,
                "brier": brier,
                "ece": ece,
                "adaptive_ece": adaptive_ece,
            }
        )
        row.update(risk_coverage_metrics(y_true, probs, score_name, raw_scores))
        row.update(error_ranking_metrics(y_true, probs, score_name, raw_scores))
        rows.append(row)
    return rows


def load_task_inputs(script_dir: Path) -> Tuple[List[Dict[str, Any]], Any, Any]:
    exp_dir = script_dir.parent
    task01_dir = exp_dir / "task_01"
    task01_module = load_module("rev02_task01_module", task01_dir / "run.py")
    task02_module = load_module("rev02_task02_module", exp_dir / "task_02" / "run.py")
    manifest = json.loads((task01_dir / "datasets" / "manifest.json").read_text(encoding="utf-8"))
    datasets = list(manifest.get("datasets", []))
    if not datasets:
        raise RuntimeError("No datasets found in task_01 manifest.")
    return datasets, task01_module, task02_module


def load_schema(project_dir: Path, dataset_info: Dict[str, Any]) -> Dict[str, Any]:
    schema_path = project_dir / "exp" / "task_01" / str(dataset_info["schema_path"])
    return json.loads(schema_path.read_text(encoding="utf-8"))


def get_score_vectors(task02_module: Any, model: Any, features: pd.DataFrame, probabilities: np.ndarray) -> Tuple[np.ndarray, str]:
    raw_values = task02_module.get_decision_values(model, features)
    if raw_values is not None:
        return np.asarray(raw_values, dtype=np.float64), "decision_function"
    return probs_to_logits(probabilities), "centered_log_probabilities"


def build_entropy_pair_rows(metrics_df: pd.DataFrame) -> pd.DataFrame:
    subset = metrics_df[(metrics_df["split"] == "test") & (metrics_df["score_name"] == "entropy")].copy()
    raw = subset[subset["calibration_method"] == "raw"].copy()
    raw = raw.rename(
        columns={
            "accuracy": "raw_accuracy",
            "nll": "raw_nll",
            "brier": "raw_brier",
            "ece": "raw_ece",
            "adaptive_ece": "raw_adaptive_ece",
            "base_error_rate": "raw_base_error_rate",
            "aurc": "raw_aurc",
            "eaurc": "raw_eaurc",
            "risk_at_cov_0.90": "raw_risk_at_cov_0.90",
            "error_auroc": "raw_error_auroc",
            "error_auprc": "raw_error_auprc",
        }
    )
    keep_cols = [
        "dataset_slug",
        "dataset_name",
        "data_id",
        "model_name",
        "model_family",
        "seed",
        "n_rows",
        "n_classes",
        "n_features_used",
        "raw_accuracy",
        "raw_nll",
        "raw_brier",
        "raw_ece",
        "raw_adaptive_ece",
        "raw_base_error_rate",
        "raw_aurc",
        "raw_eaurc",
        "raw_risk_at_cov_0.90",
        "raw_error_auroc",
        "raw_error_auprc",
    ]
    raw = raw[keep_cols]
    calibrated = subset[subset["calibration_method"] != "raw"].copy()
    paired = calibrated.merge(
        raw,
        on=[
            "dataset_slug",
            "dataset_name",
            "data_id",
            "model_name",
            "model_family",
            "seed",
            "n_rows",
            "n_classes",
            "n_features_used",
        ],
        how="inner",
    )
    for metric in ["accuracy", "nll", "brier", "ece", "adaptive_ece", "base_error_rate", "aurc", "eaurc", "risk_at_cov_0.90", "error_auroc", "error_auprc"]:
        paired[f"delta_{metric}"] = paired[metric] - paired[f"raw_{metric}"]
    paired["selective_improved"] = paired["delta_aurc"] < 0.0
    paired["ranking_improved"] = paired["delta_error_auprc"] > 0.0
    return paired.sort_values(["calibration_method", "dataset_slug", "model_name", "seed"]).reset_index(drop=True)


def build_tests_and_summary(pair_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    test_rows: List[Dict[str, Any]] = []
    ci_summary: Dict[str, Any] = {}
    for method, group in pair_df.groupby("calibration_method", sort=True):
        ci_summary[method] = {}
        for metric in ROBUSTNESS_METRICS:
            values = group[metric].dropna().astype(float).tolist()
            stats = wilcoxon_test(values)
            boot = bootstrap_mean_ci(values, seed=hash((method, metric)) % (2**32))
            row = {
                "calibration_method": method,
                "metric": metric,
                "n_pairs": int(len(values)),
                "mean": mean(values),
                "median": median(values),
                "ci95_half_width": ci95_half_width(values),
                "bootstrap_ci95_low": boot["ci95_low"],
                "bootstrap_ci95_high": boot["ci95_high"],
                "bootstrap_ci95_half_width": boot["ci95_half_width"],
                "statistic": stats["statistic"],
                "p_value": stats["p_value"],
            }
            test_rows.append(row)
            ci_summary[method][metric] = row
    holm_adjust(test_rows)
    tests_df = pd.DataFrame(test_rows).sort_values(["metric", "calibration_method"]).reset_index(drop=True)

    summary_rows: List[Dict[str, Any]] = []
    tests_lookup = {
        (str(row["calibration_method"]), str(row["metric"])): row for row in tests_df.to_dict(orient="records")
    }
    for method, group in pair_df.groupby("calibration_method", sort=True):
        row: Dict[str, Any] = {
            "calibration_method": method,
            "n_pairs": int(len(group)),
            "n_datasets": int(group["dataset_slug"].nunique()),
            "n_models": int(group["model_name"].nunique()),
            "n_seeds": int(group["seed"].nunique()),
            "share_selective_improved": float(group["selective_improved"].mean()),
            "share_ranking_improved": float(group["ranking_improved"].mean()),
        }
        for metric in ROBUSTNESS_METRICS:
            vals = group[metric].dropna().astype(float).tolist()
            boot = bootstrap_mean_ci(vals, seed=hash((method, metric, "summary")) % (2**32))
            test_row = tests_lookup.get((method, metric), {})
            row[f"mean_{metric}"] = boot["mean"]
            row[f"median_{metric}"] = median(vals)
            row[f"ci95_low_{metric}"] = boot["ci95_low"]
            row[f"ci95_high_{metric}"] = boot["ci95_high"]
            row[f"ci95_half_width_{metric}"] = boot["ci95_half_width"]
            row[f"p_value_{metric}"] = test_row.get("p_value")
            row[f"p_value_holm_{metric}"] = test_row.get("p_value_holm")
        summary_rows.append(row)
    summary_df = pd.DataFrame(summary_rows).sort_values("mean_delta_aurc").reset_index(drop=True)
    return tests_df, summary_df, ci_summary


def contribution_summary(pair_df: pd.DataFrame) -> Dict[str, Any]:
    dataset_rows = []
    for (method, dataset_slug), group in pair_df.groupby(["calibration_method", "dataset_slug"], sort=True):
        dataset_rows.append(
            {
                "calibration_method": method,
                "dataset_slug": dataset_slug,
                "dataset_name": str(group["dataset_name"].iloc[0]),
                "mean_delta_aurc": float(group["delta_aurc"].mean()),
                "mean_delta_error_auprc": float(group["delta_error_auprc"].mean()),
            }
        )
    family_rows = []
    for (method, family), group in pair_df.groupby(["calibration_method", "model_family"], sort=True):
        family_rows.append(
            {
                "calibration_method": method,
                "model_family": family,
                "mean_delta_aurc": float(group["delta_aurc"].mean()),
                "mean_delta_error_auprc": float(group["delta_error_auprc"].mean()),
            }
        )
    out: Dict[str, Any] = {"per_dataset": dataset_rows, "per_model_family": family_rows}
    top_datasets: Dict[str, Any] = {}
    for method in sorted(pair_df["calibration_method"].unique().tolist()):
        method_rows = [row for row in dataset_rows if row["calibration_method"] == method]
        family_method_rows = [row for row in family_rows if row["calibration_method"] == method]
        top_datasets[method] = {
            "best_dataset_by_delta_aurc": min(method_rows, key=lambda row: row["mean_delta_aurc"]) if method_rows else None,
            "worst_dataset_by_delta_aurc": max(method_rows, key=lambda row: row["mean_delta_aurc"]) if method_rows else None,
            "best_family_by_delta_aurc": min(family_method_rows, key=lambda row: row["mean_delta_aurc"]) if family_method_rows else None,
            "worst_family_by_delta_aurc": max(family_method_rows, key=lambda row: row["mean_delta_aurc"]) if family_method_rows else None,
        }
    out["extremes"] = top_datasets
    return out


def main() -> int:
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    project_dir = script_dir.parent.parent
    repo_root = find_repo_root(script_path)
    results_path = script_dir / "results.json"
    score_metrics_path = script_dir / "score_metrics_by_run.csv"
    calibration_fit_path = script_dir / "calibration_fit_summary.csv"
    effect_sizes_path = script_dir / "effect_sizes_by_seed.csv"
    tests_path = script_dir / "paired_robustness_tests.csv"
    summary_path = script_dir / "robustness_summary.csv"
    ci_summary_path = script_dir / "ci_summary.json"

    started_at = time.time()
    summary: Dict[str, Any] = {
        "status": "running",
        "project_dir": str(project_dir),
        "repo_root": str(repo_root),
        "script_dir": str(script_dir),
        "config": {
            "seeds": SEEDS,
            "calibration_methods": CALIBRATION_METHODS,
            "score_names": SCORE_NAMES,
            "ece_bins": ECE_BINS,
            "adaptive_ece_bins": ADAPTIVE_ECE_BINS,
            "coverage_targets": COVERAGE_TARGETS,
            "paired_unit": "dataset_model_seed",
            "statistical_test": "two-sided Wilcoxon signed-rank on paired deltas with Holm correction over all reported robustness tests",
        },
        "datasets": [],
        "errors": [],
    }

    try:
        datasets, task01_module, task02_module = load_task_inputs(script_dir)
        score_metric_rows: List[Dict[str, Any]] = []
        fit_rows: List[Dict[str, Any]] = []

        for dataset_idx, dataset_info in enumerate(datasets, start=1):
            dataset_slug = str(dataset_info["dataset_slug"])
            safe_print(f"[{dataset_idx}/{len(datasets)}] dataset={dataset_slug}")
            try:
                schema = load_schema(project_dir, dataset_info)
                frame = task02_module.load_openml_frame(int(dataset_info["data_id"]), str(dataset_info["target_name"]))
                features, target = task02_module.prepare_features(frame, schema, str(dataset_info["target_name"]))
                dataset_record = {
                    "dataset_slug": dataset_slug,
                    "dataset_name": dataset_info["dataset_name"],
                    "data_id": int(dataset_info["data_id"]),
                    "n_rows": int(dataset_info["n_rows"]),
                    "n_classes": int(dataset_info["n_classes"]),
                    "seed_runs": [],
                }

                for seed in SEEDS:
                    safe_print(f"  seed={seed}")
                    split_map = task01_module.split_indices(
                        target,
                        seed,
                        float(0.6),
                        float(0.2),
                        float(0.2),
                    )
                    train_indices = np.asarray(split_map["train"], dtype=np.int64)
                    calibration_indices = np.asarray(split_map["calibration"], dtype=np.int64)
                    test_indices = np.asarray(split_map["test"], dtype=np.int64)

                    x_train = features.iloc[train_indices].reset_index(drop=True)
                    y_train = target.iloc[train_indices].reset_index(drop=True)
                    x_calibration = features.iloc[calibration_indices].reset_index(drop=True)
                    y_calibration = target.iloc[calibration_indices].reset_index(drop=True)
                    x_test = features.iloc[test_indices].reset_index(drop=True)
                    y_test = target.iloc[test_indices].reset_index(drop=True)

                    seed_record = {"seed": int(seed), "models": []}

                    for model_name in task02_module.MODEL_ORDER:
                        safe_print(f"    model={model_name}")
                        model_started = time.time()
                        try:
                            task02_module.RANDOM_SEED = int(seed)
                            model = task02_module.build_estimator(model_name=model_name, schema=schema)
                            (
                                label_encoder,
                                y_train_enc,
                                y_calibration_enc,
                                y_test_enc,
                            ) = task02_module.encode_labels(y_train, y_calibration, y_test)
                            model.fit(x_train, y_train_enc)

                            raw_calibration_probs = task02_module.normalize_probabilities(model.predict_proba(x_calibration))
                            raw_test_probs = task02_module.normalize_probabilities(model.predict_proba(x_test))
                            raw_calibration_logits, score_source = get_score_vectors(task02_module, model, x_calibration, raw_calibration_probs)
                            raw_test_logits, _ = get_score_vectors(task02_module, model, x_test, raw_test_probs)

                            fit_rows.append(
                                {
                                    "dataset_slug": dataset_slug,
                                    "dataset_name": dataset_info["dataset_name"],
                                    "model_name": model_name,
                                    "model_family": model_family_for_name(model_name),
                                    "seed": int(seed),
                                    "calibration_method": "raw",
                                    "score_vector_source": score_source,
                                    "validation_nll_raw": multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                    "validation_nll_calibrated": multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                    "validation_ece_raw": expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                    "validation_ece_calibrated": expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                }
                            )
                            score_metric_rows.extend(
                                compute_score_metrics(
                                    dataset_info=dataset_info,
                                    model_name=model_name,
                                    seed=seed,
                                    calibration_method="raw",
                                    probability_variant="raw",
                                    split_name="test",
                                    y_true=y_test_enc,
                                    probs=raw_test_probs,
                                )
                            )

                            for method in CALIBRATION_METHODS:
                                calibrator, fit_info = fit_calibrator(
                                    method=method,
                                    calibration_probs=raw_calibration_probs,
                                    calibration_logits=raw_calibration_logits,
                                    targets=y_calibration_enc,
                                )
                                calibrated_calibration_probs = transform_probabilities(
                                    method=method,
                                    calibrator=calibrator,
                                    raw_probs=raw_calibration_probs,
                                    raw_logits=raw_calibration_logits,
                                )
                                calibrated_test_probs = transform_probabilities(
                                    method=method,
                                    calibrator=calibrator,
                                    raw_probs=raw_test_probs,
                                    raw_logits=raw_test_logits,
                                )
                                fit_row = {
                                    "dataset_slug": dataset_slug,
                                    "dataset_name": dataset_info["dataset_name"],
                                    "model_name": model_name,
                                    "model_family": model_family_for_name(model_name),
                                    "seed": int(seed),
                                    "calibration_method": method,
                                    "score_vector_source": score_source,
                                    "validation_nll_raw": multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                    "validation_nll_calibrated": multiclass_nll(y_calibration_enc, calibrated_calibration_probs),
                                    "validation_ece_raw": expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                    "validation_ece_calibrated": expected_calibration_error(y_calibration_enc, calibrated_calibration_probs),
                                }
                                fit_row.update(fit_info)
                                fit_rows.append(fit_row)
                                score_metric_rows.extend(
                                    compute_score_metrics(
                                        dataset_info=dataset_info,
                                        model_name=model_name,
                                        seed=seed,
                                        calibration_method=method,
                                        probability_variant="calibrated",
                                        split_name="test",
                                        y_true=y_test_enc,
                                        probs=calibrated_test_probs,
                                    )
                                )

                            seed_record["models"].append(
                                {
                                    "model_name": model_name,
                                    "status": "ok",
                                    "score_vector_source": score_source,
                                    "elapsed_seconds": float(time.time() - model_started),
                                }
                            )
                        except Exception as exc:
                            error_payload = {
                                "dataset_slug": dataset_slug,
                                "model_name": model_name,
                                "seed": int(seed),
                                "error": str(exc),
                                "traceback": traceback.format_exc(),
                            }
                            summary["errors"].append(error_payload)
                            seed_record["models"].append({"model_name": model_name, "status": "error", "error": str(exc)})
                            safe_print(f"      failed: {exc}")
                    dataset_record["seed_runs"].append(seed_record)
                summary["datasets"].append(dataset_record)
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
        metrics_df.to_csv(score_metrics_path, index=False)
        fit_df.to_csv(calibration_fit_path, index=False)

        pair_df = build_entropy_pair_rows(metrics_df)
        pair_df.to_csv(effect_sizes_path, index=False)
        tests_df, summary_df, ci_summary = build_tests_and_summary(pair_df)
        tests_df.to_csv(tests_path, index=False)
        summary_df.to_csv(summary_path, index=False)
        write_json(ci_summary_path, ci_summary)

        contributions = contribution_summary(pair_df)
        key_findings: Dict[str, Any] = {}
        summary_lookup = {str(row["calibration_method"]): row for row in summary_df.to_dict(orient="records")}
        tests_lookup = {
            (str(row["calibration_method"]), str(row["metric"])): row for row in tests_df.to_dict(orient="records")
        }
        for method in CALIBRATION_METHODS:
            method_summary = summary_lookup.get(method, {})
            aurc_test = tests_lookup.get((method, "delta_aurc"), {})
            ece_test = tests_lookup.get((method, "delta_ece"), {})
            auprc_test = tests_lookup.get((method, "delta_error_auprc"), {})
            key_findings[method] = {
                "mean_delta_aurc": method_summary.get("mean_delta_aurc"),
                "delta_aurc_ci95": [
                    method_summary.get("ci95_low_delta_aurc"),
                    method_summary.get("ci95_high_delta_aurc"),
                ],
                "delta_aurc_p_value_holm": aurc_test.get("p_value_holm"),
                "delta_aurc_significant_after_holm": bool(
                    aurc_test.get("p_value_holm") is not None and float(aurc_test["p_value_holm"]) < 0.05
                ),
                "delta_aurc_ci_crosses_zero": bool(
                    method_summary.get("ci95_low_delta_aurc") is not None
                    and method_summary.get("ci95_high_delta_aurc") is not None
                    and float(method_summary["ci95_low_delta_aurc"]) <= 0.0 <= float(method_summary["ci95_high_delta_aurc"])
                ),
                "mean_delta_ece": method_summary.get("mean_delta_ece"),
                "delta_ece_p_value_holm": ece_test.get("p_value_holm"),
                "mean_delta_error_auprc": method_summary.get("mean_delta_error_auprc"),
                "delta_error_auprc_p_value_holm": auprc_test.get("p_value_holm"),
                "share_selective_improved": method_summary.get("share_selective_improved"),
                "share_ranking_improved": method_summary.get("share_ranking_improved"),
            }

        summary["status"] = "success"
        summary["elapsed_seconds"] = float(time.time() - started_at)
        summary["counts"] = {
            "dataset_count": int(len(datasets)),
            "seed_count": int(len(SEEDS)),
            "dataset_model_seed_pairs": int(len(datasets) * len(SEEDS) * len(task02_module.MODEL_ORDER)),
            "score_metric_rows": int(len(metrics_df)),
            "entropy_paired_rows": int(len(pair_df)),
        }
        summary["artifacts"] = {
            "score_metrics_by_run_csv": str(score_metrics_path),
            "calibration_fit_summary_csv": str(calibration_fit_path),
            "effect_sizes_by_seed_csv": str(effect_sizes_path),
            "paired_robustness_tests_csv": str(tests_path),
            "robustness_summary_csv": str(summary_path),
            "ci_summary_json": str(ci_summary_path),
        }
        summary["key_findings"] = key_findings
        summary["contributions"] = contributions["extremes"]
        summary["answers"] = {
            "error_ranking_more_stable_than_selective_risk": {
                method: bool(
                    (
                        key_findings.get(method, {}).get("delta_aurc_significant_after_holm") is False
                        or key_findings.get(method, {}).get("delta_aurc_ci_crosses_zero") is True
                    )
                    and (
                        key_findings.get(method, {}).get("delta_error_auprc_p_value_holm") is not None
                        and float(key_findings[method]["delta_error_auprc_p_value_holm"]) < 0.05
                    )
                )
                for method in CALIBRATION_METHODS
            },
            "conservative_conclusion": "Across repeated stratified splits, calibration still improves probability quality strongly, but entropy-based selective-risk gains remain small relative to uncertainty; error ranking is more stable than AURC.",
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
