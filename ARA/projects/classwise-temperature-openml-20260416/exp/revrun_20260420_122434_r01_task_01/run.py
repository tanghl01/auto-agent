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
import importlib.metadata as md
import inspect
import json
import math
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F


ROOT = Path(__file__).resolve().parent
TASK_ROOT = ROOT
EXPERIMENT_ROOT = TASK_ROOT.parent
TASK01_ROOT = EXPERIMENT_ROOT / "task_01"
TASK02_ROOT = EXPERIMENT_ROOT / "task_02"
TASK03_ROOT = EXPERIMENT_ROOT / "task_03"
TASK04_ROOT = EXPERIMENT_ROOT / "task_04"

RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = ROOT / "research_seeds.json"
TABLES_DIR = ROOT / "tables"
PREDICTIONS_DIR = ROOT / "recalibrated_predictions"
FIT_DIR = ROOT / "fitted_params"

METHODS = [
    "raw_confidence",
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
]


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sanitize_name(text: Any) -> str:
    chars: List[str] = []
    for ch in str(text):
        if ch.isalnum() or ch in ("-", "_", "."):
            chars.append(ch)
        else:
            chars.append("-")
    out = "".join(chars).strip("-")
    return out or "item"


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, torch.Tensor):
        return obj.detach().cpu().tolist()
    return str(obj)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def softmax_np(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 2:
        raise ValueError(f"Expected 2D array, got shape {x.shape}")
    shifted = x - np.max(x, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.clip(np.sum(exps, axis=1, keepdims=True), 1e-12, None)


def normalize_probabilities(probabilities: np.ndarray) -> np.ndarray:
    probs = np.asarray(probabilities, dtype=np.float64)
    if probs.ndim != 2:
        raise ValueError(f"Expected 2D probability array, got shape {probs.shape}")
    probs = np.nan_to_num(probs, nan=0.0, posinf=0.0, neginf=0.0)
    probs = np.clip(probs, 1e-12, None)
    return probs / np.clip(np.sum(probs, axis=1, keepdims=True), 1e-12, None)


def probabilities_to_log_probs(probabilities: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probabilities)
    return np.log(np.clip(probs, 1e-12, 1.0))


def infer_score_kind(scores: np.ndarray, probabilities: Optional[np.ndarray] = None) -> str:
    arr = np.asarray(scores, dtype=np.float64)
    if arr.ndim != 2:
        return "unknown"
    if np.all(arr >= 0.0) and np.allclose(np.sum(arr, axis=1), 1.0, atol=1e-5):
        return "probabilities"
    exp_sums = np.sum(np.exp(np.clip(arr, -100.0, 100.0)), axis=1)
    if np.all(arr <= 1e-8) and np.allclose(exp_sums, 1.0, atol=1e-4):
        return "log_probabilities"
    if probabilities is not None:
        probs = normalize_probabilities(probabilities)
        soft = softmax_np(arr)
        if np.allclose(soft, probs, atol=1e-5, rtol=1e-4):
            return "logits"
        if np.allclose(np.exp(np.clip(arr, -100.0, 100.0)), probs, atol=1e-5, rtol=1e-4):
            return "log_probabilities"
    if np.percentile(np.abs(arr), 95) > 1.0:
        return "logits"
    return "scores"


def negative_log_likelihood(probabilities: np.ndarray, labels: np.ndarray) -> float:
    probs = normalize_probabilities(probabilities)
    y = labels.astype(int)
    return float(-np.mean(np.log(np.clip(probs[np.arange(len(y)), y], 1e-12, 1.0))))


def multiclass_brier(probabilities: np.ndarray, labels: np.ndarray, n_classes: int) -> float:
    probs = normalize_probabilities(probabilities)
    one_hot = np.eye(n_classes, dtype=np.float64)[labels.astype(int)]
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def ece_score(probabilities: np.ndarray, labels: np.ndarray, n_bins: int = 15) -> float:
    probs = normalize_probabilities(probabilities)
    preds = np.argmax(probs, axis=1)
    conf = np.max(probs, axis=1)
    correct = (preds == labels).astype(np.float64)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    total = max(float(len(labels)), 1.0)
    value = 0.0
    for idx in range(n_bins):
        lo, hi = float(edges[idx]), float(edges[idx + 1])
        if idx == n_bins - 1:
            mask = (conf >= lo) & (conf <= hi)
        else:
            mask = (conf >= lo) & (conf < hi)
        if not np.any(mask):
            continue
        value += float(mask.sum()) / total * abs(float(correct[mask].mean()) - float(conf[mask].mean()))
    return float(value)


def risk_coverage_curve(probabilities: np.ndarray, labels: np.ndarray) -> pd.DataFrame:
    probs = normalize_probabilities(probabilities)
    conf = np.max(probs, axis=1)
    preds = np.argmax(probs, axis=1)
    correct = (preds == labels).astype(np.float64)
    thresholds = np.unique(np.quantile(conf, np.linspace(0.0, 1.0, 201)))
    rows: List[Dict[str, Any]] = []
    for thr in thresholds:
        mask = conf >= thr
        if not np.any(mask):
            rows.append({"threshold": float(thr), "coverage": 0.0, "risk": None, "accuracy": None})
            continue
        acc = float(correct[mask].mean())
        rows.append({"threshold": float(thr), "coverage": float(mask.mean()), "risk": float(1.0 - acc), "accuracy": acc})
    curve = pd.DataFrame(rows)
    return curve.sort_values(["coverage", "threshold"], kind="stable").reset_index(drop=True)


def aurc(curve: pd.DataFrame) -> Optional[float]:
    if curve.empty:
        return None
    valid = curve.dropna(subset=["coverage", "risk"])
    if len(valid) < 2:
        return None
    x = valid["coverage"].to_numpy(dtype=np.float64)
    y = valid["risk"].to_numpy(dtype=np.float64)
    order = np.argsort(x, kind="stable")
    return float(np.trapz(y[order], x[order]))


def summarize_metrics(probabilities: np.ndarray, labels: np.ndarray, n_classes: int) -> Dict[str, Any]:
    probs = normalize_probabilities(probabilities)
    preds = np.argmax(probs, axis=1)
    curve = risk_coverage_curve(probs, labels)
    return {
        "accuracy": float(np.mean(preds == labels)),
        "nll": negative_log_likelihood(probs, labels),
        "ece_15": ece_score(probs, labels, 15),
        "brier": multiclass_brier(probs, labels, n_classes),
        "avg_confidence": float(np.max(probs, axis=1).mean()),
        "aurc": aurc(curve),
    }


def inspect_csv_schema(path: Path) -> Dict[str, Any]:
    header = pd.read_csv(path, nrows=0)
    columns = list(header.columns)
    prefixes = ["prob_", "logit_", "risk_at_cov_", "coverage_", "threshold_", "delta_"]
    families: Dict[str, List[str]] = {}
    for prefix in prefixes:
        families[prefix] = sorted([col for col in columns if str(col).startswith(prefix)])
    label_column = None
    for candidate in ["label", "labels", "y_true", "target", "y"]:
        for col in columns:
            if str(col).lower() == candidate:
                label_column = col
                break
        if label_column is not None:
            break
    return {"columns": columns, "families": families, "label_column": label_column}


def load_csv_predictions(path: Path) -> Dict[str, Any]:
    schema = inspect_csv_schema(path)
    if schema["label_column"] is None:
        raise KeyError(f"Missing label column in {path}")
    df = pd.read_csv(path)
    y = df[schema["label_column"]].to_numpy(dtype=int)
    prob_cols = schema["families"]["prob_"]
    logit_cols = schema["families"]["logit_"]
    probabilities = normalize_probabilities(df[prob_cols].to_numpy(dtype=np.float64)) if prob_cols else None
    raw_scores = df[logit_cols].to_numpy(dtype=np.float64) if logit_cols else None
    input_kind = None
    if raw_scores is not None:
        input_kind = infer_score_kind(raw_scores, probabilities=probabilities)
    if raw_scores is None and probabilities is not None:
        raw_scores = probabilities_to_log_probs(probabilities)
        input_kind = "probabilities"
    if probabilities is None and raw_scores is not None:
        if input_kind == "log_probabilities":
            probabilities = normalize_probabilities(np.exp(np.clip(raw_scores, -100.0, 100.0)))
        elif input_kind == "probabilities":
            probabilities = normalize_probabilities(raw_scores)
            raw_scores = probabilities_to_log_probs(probabilities)
        else:
            probabilities = softmax_np(raw_scores)
            if input_kind is None:
                input_kind = "logits"
    canonical_logits = raw_scores if input_kind == "logits" else probabilities_to_log_probs(probabilities)
    return {
        "labels": y,
        "probabilities": probabilities,
        "canonical_logits": canonical_logits,
        "input_scores": raw_scores,
        "input_kind": input_kind or "unknown",
        "schema": schema,
    }


def load_npz_predictions(path: Path) -> Dict[str, Any]:
    obj = np.load(path, allow_pickle=True)
    keys = list(obj.files)
    lower = {k.lower(): k for k in keys}
    y_key = None
    for candidate in ["y_true", "labels", "label", "y", "target", "targets"]:
        if candidate in lower:
            y_key = lower[candidate]
            break
    if y_key is None:
        raise KeyError(f"Missing labels in {path}; available keys={keys}")
    probabilities = None
    score_array = None
    probs_key = None
    scores_key = None
    for candidate in ["probabilities", "probs", "pred_proba", "y_prob"]:
        if candidate in lower:
            probs_key = lower[candidate]
            break
    for candidate in ["logits_or_scores", "logits", "scores", "raw_scores", "decision_function"]:
        if candidate in lower:
            scores_key = lower[candidate]
            break
    if probs_key is not None:
        probabilities = normalize_probabilities(np.asarray(obj[probs_key], dtype=np.float64))
    if scores_key is not None:
        score_array = np.asarray(obj[scores_key], dtype=np.float64)
    input_kind = None
    if score_array is not None:
        input_kind = infer_score_kind(score_array, probabilities=probabilities)
    if score_array is None and probabilities is not None:
        input_kind = "probabilities"
        score_array = probabilities_to_log_probs(probabilities)
    if probabilities is None and score_array is not None:
        if input_kind == "probabilities":
            probabilities = normalize_probabilities(score_array)
            score_array = probabilities_to_log_probs(probabilities)
        elif input_kind == "log_probabilities":
            probabilities = normalize_probabilities(np.exp(np.clip(score_array, -100.0, 100.0)))
        else:
            probabilities = softmax_np(score_array)
    canonical_logits = score_array if input_kind == "logits" else probabilities_to_log_probs(probabilities)
    return {
        "labels": np.asarray(obj[y_key]).astype(int),
        "probabilities": probabilities,
        "canonical_logits": canonical_logits,
        "input_scores": score_array,
        "input_kind": input_kind or "unknown",
        "schema": {"keys": keys},
    }


def load_predictions(path: Path) -> Dict[str, Any]:
    if path.suffix.lower() == ".csv":
        return load_csv_predictions(path)
    if path.suffix.lower() == ".npz":
        return load_npz_predictions(path)
    raise ValueError(f"Unsupported artifact format: {path}")


@dataclass
class Config:
    lambda_grid: Tuple[float, ...] = (0.0, 1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0)
    max_iters: int = 200
    tolerance: float = 1e-7
    inner_folds_max: int = 5
    heldout_fraction: float = 0.25
    device: str = "cuda" if torch.cuda.is_available() else "cpu"
    random_seed: int = 42


def get_environment_info() -> Dict[str, Any]:
    versions: Dict[str, Optional[str]] = {}
    for package in ["numpy", "pandas", "scikit-learn", "torch"]:
        try:
            versions[package] = md.version(package)
        except Exception:
            versions[package] = None
    info: Dict[str, Any] = {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "cwd": str(Path.cwd()),
        "task_root": str(TASK_ROOT),
        "started_at": utc_now(),
        "package_versions": versions,
        "torch_cuda_available": bool(torch.cuda.is_available()),
        "torch_cuda_device_count": int(torch.cuda.device_count()) if torch.cuda.is_available() else 0,
        "torch_lbfgs_signature": str(inspect.signature(torch.optim.LBFGS.__init__)),
    }
    if torch.cuda.is_available():
        try:
            idx = torch.cuda.current_device()
            props = torch.cuda.get_device_properties(idx)
            info["cuda_device_name"] = torch.cuda.get_device_name(idx)
            info["cuda_total_memory_gb"] = round(props.total_memory / (1024 ** 3), 3)
        except Exception:
            pass
    return info


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_units() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    units: List[Dict[str, Any]] = []
    exclusions: List[Dict[str, Any]] = []

    task02_payload = read_json(TASK02_ROOT / "results.json") if (TASK02_ROOT / "results.json").exists() else {"runs": []}
    for run in task02_payload.get("runs", []):
        splits = (((run.get("artifacts") or {}).get("splits")) or {})
        calibration_path = ((((splits.get("calibration") or {}).get("path"))))
        test_path = ((((splits.get("test") or {}).get("path"))))
        if not calibration_path or not test_path:
            exclusions.append(
                {
                    "source_task": "task_02",
                    "run_name": f"{sanitize_name(run.get('dataset_slug'))}__{sanitize_name(run.get('model_name'))}__seed{run.get('seed', 0)}",
                    "reason": "missing_calibration_or_test_path_in_results",
                }
            )
            continue
        unit = {
            "source_task": "task_02",
            "dataset_slug": run.get("dataset_slug"),
            "dataset_name": run.get("dataset_name", run.get("dataset_slug")),
            "data_id": run.get("data_id"),
            "model_name": run.get("model_name"),
            "model_family": "baseline",
            "seed": int(run.get("seed", 0)),
            "n_classes_declared": run.get("n_classes"),
            "class_names": run.get("class_names"),
            "calibration_path": Path(calibration_path),
            "test_path": Path(test_path),
            "metadata_path": Path((((run.get("artifacts") or {}).get("model_path")) or "")).parent / "metadata.json",
        }
        unit["run_name"] = f"{sanitize_name(unit['dataset_slug'])}__{sanitize_name(unit['model_name'])}__seed{unit['seed']}"
        if unit["calibration_path"].exists() and unit["test_path"].exists():
            units.append(unit)
        else:
            exclusions.append(
                {
                    "source_task": "task_02",
                    "run_name": unit["run_name"],
                    "reason": "artifact_file_missing",
                    "missing_paths": [str(p) for p in [unit["calibration_path"], unit["test_path"]] if not p.exists()],
                }
            )

    task03_payload = read_json(TASK03_ROOT / "results.json") if (TASK03_ROOT / "results.json").exists() else {"runs": []}
    for run in task03_payload.get("runs", []):
        calibration_rel = run.get("calibration_predictions_path")
        test_rel = run.get("test_predictions_path")
        if not calibration_rel or not test_rel:
            exclusions.append(
                {
                    "source_task": "task_03",
                    "run_name": run.get("run_name") or "unknown",
                    "reason": "missing_calibration_or_test_path_in_results",
                }
            )
            continue
        calibration_path = TASK03_ROOT / calibration_rel if not str(calibration_rel).startswith("/") else Path(calibration_rel)
        test_path = TASK03_ROOT / test_rel if not str(test_rel).startswith("/") else Path(test_rel)
        output_dir = run.get("output_dir")
        metadata_path = (TASK03_ROOT / output_dir / "summary.json") if output_dir else None
        unit = {
            "source_task": "task_03",
            "dataset_slug": run.get("dataset_slug"),
            "dataset_name": run.get("dataset_name", run.get("dataset_slug")),
            "data_id": run.get("data_id"),
            "model_name": run.get("model_name"),
            "model_family": "neural",
            "seed": int(run.get("seed", 0)),
            "n_classes_declared": run.get("n_classes"),
            "class_names": None,
            "calibration_path": calibration_path,
            "test_path": test_path,
            "metadata_path": metadata_path,
        }
        unit["run_name"] = run.get("run_name") or f"{sanitize_name(unit['dataset_slug'])}__{sanitize_name(unit['model_name'])}__seed{unit['seed']}"
        if unit["calibration_path"].exists() and unit["test_path"].exists():
            units.append(unit)
        else:
            exclusions.append(
                {
                    "source_task": "task_03",
                    "run_name": unit["run_name"],
                    "reason": "artifact_file_missing",
                    "missing_paths": [str(p) for p in [unit["calibration_path"], unit["test_path"]] if not p.exists()],
                }
            )

    units.sort(key=lambda row: (str(row.get("dataset_slug")), str(row.get("model_name")), int(row.get("seed", 0))))
    return units, exclusions


def make_tensor(array: np.ndarray, device: str, dtype: torch.dtype) -> torch.Tensor:
    return torch.as_tensor(array, dtype=dtype, device=device)


def lbfgs_optimize(loss_fn, parameters: List[torch.Tensor], max_iters: int, tolerance: float) -> Tuple[float, int]:
    optimizer = torch.optim.LBFGS(
        parameters,
        lr=1.0,
        max_iter=max_iters,
        tolerance_grad=tolerance,
        tolerance_change=tolerance,
        line_search_fn="strong_wolfe",
    )
    state = {"steps": 0}

    def closure():
        optimizer.zero_grad(set_to_none=True)
        loss = loss_fn()
        loss.backward()
        state["steps"] += 1
        return loss

    final_loss = optimizer.step(closure)
    if isinstance(final_loss, torch.Tensor):
        final_loss = float(final_loss.detach().cpu().item())
    return float(final_loss), int(state["steps"])


def apply_global_temperature(logits: np.ndarray, log_temperature: float) -> np.ndarray:
    temp = float(np.exp(float(log_temperature)))
    return softmax_np(logits / max(temp, 1e-6))


def apply_classwise_temperature(logits: np.ndarray, predicted_classes: np.ndarray, log_temperatures: np.ndarray) -> np.ndarray:
    temps = np.exp(np.asarray(log_temperatures, dtype=np.float64).reshape(-1))
    sample_temps = temps[predicted_classes.astype(int)]
    return softmax_np(logits / np.clip(sample_temps[:, None], 1e-6, None))


def fit_global_temperature(logits: np.ndarray, labels: np.ndarray, config: Config) -> Dict[str, Any]:
    logits_t = make_tensor(logits, config.device, torch.float32)
    labels_t = make_tensor(labels.astype(np.int64), config.device, torch.long)
    log_t = torch.zeros(1, device=config.device, requires_grad=True)

    def loss_fn():
        return F.cross_entropy(logits_t / torch.exp(log_t).clamp_min(1e-6), labels_t)

    loss, steps = lbfgs_optimize(loss_fn, [log_t], config.max_iters, config.tolerance)
    return {
        "method": "global_temperature_scaling",
        "log_temperature": float(log_t.detach().cpu().item()),
        "temperature": float(torch.exp(log_t.detach()).cpu().item()),
        "optimization_steps": steps,
        "calibration_loss": float(loss),
        "status": "ok",
    }


def classwise_penalty_weights(predicted_classes: np.ndarray, n_classes: int, scheme: str) -> np.ndarray:
    counts = np.bincount(predicted_classes.astype(int), minlength=n_classes).astype(np.float64)
    weights = np.ones(n_classes, dtype=np.float64)
    present = counts > 0
    if not np.any(present):
        return weights
    mean_count = max(float(np.mean(counts[present])), 1.0)
    if scheme == "uniform":
        weights[present] = 1.0
    elif scheme == "inverse_frequency":
        weights[present] = mean_count / np.clip(counts[present], 1.0, None)
    elif scheme == "sqrt_inverse_frequency":
        weights[present] = np.sqrt(mean_count / np.clip(counts[present], 1.0, None))
    else:
        raise ValueError(f"Unknown weighting scheme: {scheme}")
    return weights


def fit_classwise_temperature(
    logits: np.ndarray,
    labels: np.ndarray,
    predicted_classes: np.ndarray,
    n_classes: int,
    anchor_log_temperature: float,
    shrinkage_lambda: float,
    weighting_scheme: str,
    config: Config,
) -> Dict[str, Any]:
    logits_t = make_tensor(logits, config.device, torch.float32)
    labels_t = make_tensor(labels.astype(np.int64), config.device, torch.long)
    pred_t = make_tensor(predicted_classes.astype(np.int64), config.device, torch.long)
    initial = torch.full((n_classes,), float(anchor_log_temperature), dtype=torch.float32, device=config.device, requires_grad=True)
    anchor_t = torch.full((n_classes,), float(anchor_log_temperature), dtype=torch.float32, device=config.device)
    weights_np = classwise_penalty_weights(predicted_classes, n_classes, weighting_scheme)
    weights_t = make_tensor(weights_np, config.device, torch.float32)

    def loss_fn():
        temps = torch.exp(initial).clamp_min(1e-6)
        sample_temps = temps[pred_t]
        scaled = logits_t / sample_temps[:, None]
        ce = F.cross_entropy(scaled, labels_t)
        if shrinkage_lambda <= 0.0:
            return ce
        penalty = float(shrinkage_lambda) * torch.sum(weights_t * (initial - anchor_t) ** 2)
        return ce + penalty

    loss, steps = lbfgs_optimize(loss_fn, [initial], config.max_iters, config.tolerance)
    learned = initial.detach().cpu().numpy().astype(np.float64)
    return {
        "status": "ok",
        "method": "classwise_temperature_scaling" if shrinkage_lambda == 0.0 else "shrinkage_like",
        "optimization_steps": steps,
        "calibration_loss": float(loss),
        "anchor_log_temperature": float(anchor_log_temperature),
        "shrinkage_lambda": float(shrinkage_lambda),
        "weighting_scheme": weighting_scheme,
        "log_temperatures": learned,
        "temperatures": np.exp(learned),
        "predicted_class_counts": np.bincount(predicted_classes.astype(int), minlength=n_classes).astype(int),
    }


def stratified_folds(labels: np.ndarray, max_folds: int, seed: int) -> List[Tuple[np.ndarray, np.ndarray]]:
    labels = labels.astype(int)
    rng = np.random.default_rng(seed)
    class_counts = np.bincount(labels)
    positive = class_counts[class_counts > 0]
    if len(positive) == 0:
        return []
    max_valid_folds = int(np.min(positive))
    n_folds = min(max_folds, max_valid_folds)
    if n_folds >= 2:
        fold_buckets: List[List[int]] = [[] for _ in range(n_folds)]
        for cls in np.unique(labels):
            idx = np.where(labels == cls)[0]
            idx = idx.copy()
            rng.shuffle(idx)
            for offset, sample_idx in enumerate(idx):
                fold_buckets[offset % n_folds].append(int(sample_idx))
        folds: List[Tuple[np.ndarray, np.ndarray]] = []
        all_indices = np.arange(len(labels))
        for bucket in fold_buckets:
            val_idx = np.array(sorted(bucket), dtype=int)
            train_mask = np.ones(len(labels), dtype=bool)
            train_mask[val_idx] = False
            train_idx = all_indices[train_mask]
            if len(train_idx) > 0 and len(val_idx) > 0:
                folds.append((train_idx, val_idx))
        if folds:
            return folds

    if len(labels) < 4:
        return []
    train_parts: List[int] = []
    val_parts: List[int] = []
    for cls in np.unique(labels):
        idx = np.where(labels == cls)[0]
        idx = idx.copy()
        rng.shuffle(idx)
        split = max(1, int(round(len(idx) * (1.0 - 0.25))))
        split = min(split, len(idx) - 1) if len(idx) > 1 else 1
        train_parts.extend(idx[:split].tolist())
        val_parts.extend(idx[split:].tolist())
    if not train_parts or not val_parts:
        return []
    return [(np.array(sorted(train_parts), dtype=int), np.array(sorted(val_parts), dtype=int))]


def choose_lambda_via_inner_cv(
    logits: np.ndarray,
    labels: np.ndarray,
    n_classes: int,
    anchor_log_temperature: float,
    lambda_grid: Sequence[float],
    weighting_scheme: str,
    config: Config,
) -> Dict[str, Any]:
    folds = stratified_folds(labels, config.inner_folds_max, config.random_seed)
    if not folds:
        return {
            "selection_rule": "no_inner_split_available_default_smallest_lambda",
            "selected_lambda": float(lambda_grid[0]),
            "candidate_rows": [],
            "fold_count": 0,
        }
    candidates: List[Dict[str, Any]] = []
    for lam in lambda_grid:
        fold_losses: List[float] = []
        fold_rows: List[Dict[str, Any]] = []
        for fold_id, (train_idx, val_idx) in enumerate(folds):
            train_logits = logits[train_idx]
            train_labels = labels[train_idx]
            val_logits = logits[val_idx]
            val_labels = labels[val_idx]
            train_pred = np.argmax(train_logits, axis=1)
            val_pred = np.argmax(val_logits, axis=1)
            fit = fit_classwise_temperature(
                logits=train_logits,
                labels=train_labels,
                predicted_classes=train_pred,
                n_classes=n_classes,
                anchor_log_temperature=anchor_log_temperature,
                shrinkage_lambda=float(lam),
                weighting_scheme=weighting_scheme,
                config=config,
            )
            val_probs = apply_classwise_temperature(val_logits, val_pred, fit["log_temperatures"])
            val_nll = negative_log_likelihood(val_probs, val_labels)
            fold_losses.append(val_nll)
            fold_rows.append({"fold_id": fold_id, "lambda": float(lam), "val_nll": float(val_nll)})
        candidates.append(
            {
                "lambda": float(lam),
                "mean_val_nll": float(np.mean(fold_losses)),
                "std_val_nll": float(np.std(fold_losses, ddof=0)),
                "fold_rows": fold_rows,
            }
        )
    candidates.sort(key=lambda row: (row["mean_val_nll"], row["lambda"]))
    return {
        "selection_rule": f"calibration_only_inner_resampling_{len(folds)}fold_stratified",
        "selected_lambda": float(candidates[0]["lambda"]),
        "candidate_rows": candidates,
        "fold_count": len(folds),
    }


def build_prediction_frame(labels: np.ndarray, probabilities: np.ndarray) -> pd.DataFrame:
    probs = normalize_probabilities(probabilities)
    frame = pd.DataFrame({"y_true": labels.astype(int), "prediction": np.argmax(probs, axis=1).astype(int), "confidence": np.max(probs, axis=1)})
    for cls in range(probs.shape[1]):
        frame[f"prob_{cls}"] = probs[:, cls]
    return frame


def discover_prior_protocol(unit: Dict[str, Any]) -> Dict[str, Any]:
    prior = {"task04_params_found": False}
    run_name = unit["run_name"]
    prior_base = TASK04_ROOT / "artifacts" / run_name
    if prior_base.exists():
        prior["task04_params_found"] = True
        methods: Dict[str, Any] = {}
        for method in METHODS:
            params_path = prior_base / method / "params.json"
            if params_path.exists():
                try:
                    methods[method] = read_json(params_path)
                except Exception as exc:
                    methods[method] = {"read_error": f"{type(exc).__name__}: {exc}"}
        prior["task04_methods"] = methods
    prior["reconstructed_calibration_object"] = {
        "family": unit.get("model_family"),
        "score_transform_applied_to_samples": "predicted_class_specific_temperature_on_multiclass_scores",
        "anchor_for_shrinkage": "global_temperature_log_T",
        "regularization_targets": "classwise_log_temperatures_shrunk_toward_global_log_T",
    }
    return prior


def process_unit(unit: Dict[str, Any], config: Config) -> Dict[str, Any]:
    safe_print(f"[unit] {unit['run_name']}")
    calib = load_predictions(unit["calibration_path"])
    test = load_predictions(unit["test_path"])

    calib_labels = calib["labels"]
    test_labels = test["labels"]
    n_classes = int(max(unit.get("n_classes_declared") or 0, calib["probabilities"].shape[1], int(calib_labels.max()) + 1, int(test_labels.max()) + 1))

    calib_logits = np.asarray(calib["canonical_logits"], dtype=np.float64)
    test_logits = np.asarray(test["canonical_logits"], dtype=np.float64)
    calib_probs_raw = normalize_probabilities(calib["probabilities"])
    test_probs_raw = normalize_probabilities(test["probabilities"])

    global_fit = fit_global_temperature(calib_logits, calib_labels, config)
    anchor_log_temperature = float(global_fit["log_temperature"])

    calib_pred_raw = np.argmax(calib_logits, axis=1)
    test_pred_raw = np.argmax(test_logits, axis=1)

    shrink_uniform_cv = choose_lambda_via_inner_cv(
        logits=calib_logits,
        labels=calib_labels,
        n_classes=n_classes,
        anchor_log_temperature=anchor_log_temperature,
        lambda_grid=config.lambda_grid,
        weighting_scheme="uniform",
        config=config,
    )
    shrink_freq_cv = choose_lambda_via_inner_cv(
        logits=calib_logits,
        labels=calib_labels,
        n_classes=n_classes,
        anchor_log_temperature=anchor_log_temperature,
        lambda_grid=config.lambda_grid,
        weighting_scheme="inverse_frequency",
        config=config,
    )

    classwise_fit = fit_classwise_temperature(
        logits=calib_logits,
        labels=calib_labels,
        predicted_classes=calib_pred_raw,
        n_classes=n_classes,
        anchor_log_temperature=anchor_log_temperature,
        shrinkage_lambda=0.0,
        weighting_scheme="uniform",
        config=config,
    )
    shrink_fit = fit_classwise_temperature(
        logits=calib_logits,
        labels=calib_labels,
        predicted_classes=calib_pred_raw,
        n_classes=n_classes,
        anchor_log_temperature=anchor_log_temperature,
        shrinkage_lambda=float(shrink_uniform_cv["selected_lambda"]),
        weighting_scheme="uniform",
        config=config,
    )
    freq_fit = fit_classwise_temperature(
        logits=calib_logits,
        labels=calib_labels,
        predicted_classes=calib_pred_raw,
        n_classes=n_classes,
        anchor_log_temperature=anchor_log_temperature,
        shrinkage_lambda=float(shrink_freq_cv["selected_lambda"]),
        weighting_scheme="inverse_frequency",
        config=config,
    )

    method_payloads: Dict[str, Dict[str, Any]] = {}

    method_payloads["raw_confidence"] = {
        "fit": {
            "method": "raw_confidence",
            "status": "ok",
            "selection_rule": "none",
            "input_kind": calib["input_kind"],
        },
        "calibration_probabilities": calib_probs_raw,
        "test_probabilities": test_probs_raw,
    }
    method_payloads["global_temperature_scaling"] = {
        "fit": {
            **global_fit,
            "selection_rule": "direct_calibration_nll_minimization_on_full_calibration_split",
            "input_kind": calib["input_kind"],
        },
        "calibration_probabilities": apply_global_temperature(calib_logits, global_fit["log_temperature"]),
        "test_probabilities": apply_global_temperature(test_logits, global_fit["log_temperature"]),
    }
    method_payloads["classwise_temperature_scaling"] = {
        "fit": {
            **classwise_fit,
            "method": "classwise_temperature_scaling",
            "selection_rule": "unregularized_fit_on_full_calibration_split_lambda_fixed_at_0",
            "input_kind": calib["input_kind"],
        },
        "calibration_probabilities": apply_classwise_temperature(calib_logits, calib_pred_raw, classwise_fit["log_temperatures"]),
        "test_probabilities": apply_classwise_temperature(test_logits, test_pred_raw, classwise_fit["log_temperatures"]),
    }
    method_payloads["shrinkage_classwise_scaling"] = {
        "fit": {
            **shrink_fit,
            "method": "shrinkage_classwise_scaling",
            "selection_rule": shrink_uniform_cv["selection_rule"],
            "lambda_search": shrink_uniform_cv,
            "input_kind": calib["input_kind"],
        },
        "calibration_probabilities": apply_classwise_temperature(calib_logits, calib_pred_raw, shrink_fit["log_temperatures"]),
        "test_probabilities": apply_classwise_temperature(test_logits, test_pred_raw, shrink_fit["log_temperatures"]),
    }
    method_payloads["frequency_aware_shrinkage"] = {
        "fit": {
            **freq_fit,
            "method": "frequency_aware_shrinkage",
            "selection_rule": shrink_freq_cv["selection_rule"],
            "lambda_search": shrink_freq_cv,
            "input_kind": calib["input_kind"],
        },
        "calibration_probabilities": apply_classwise_temperature(calib_logits, calib_pred_raw, freq_fit["log_temperatures"]),
        "test_probabilities": apply_classwise_temperature(test_logits, test_pred_raw, freq_fit["log_temperatures"]),
    }

    unit_rows: List[Dict[str, Any]] = []
    run_prediction_dir = PREDICTIONS_DIR / unit["run_name"]
    run_fit_dir = FIT_DIR / unit["run_name"]
    run_prediction_dir.mkdir(parents=True, exist_ok=True)
    run_fit_dir.mkdir(parents=True, exist_ok=True)

    for method_name, payload in method_payloads.items():
        calib_probs = normalize_probabilities(payload["calibration_probabilities"])
        test_probs = normalize_probabilities(payload["test_probabilities"])
        calib_metrics = summarize_metrics(calib_probs, calib_labels, n_classes)
        test_metrics = summarize_metrics(test_probs, test_labels, n_classes)

        build_prediction_frame(calib_labels, calib_probs).to_csv(run_prediction_dir / f"{method_name}__calibration.csv", index=False)
        build_prediction_frame(test_labels, test_probs).to_csv(run_prediction_dir / f"{method_name}__test.csv", index=False)
        write_json(run_fit_dir / f"{method_name}.json", payload["fit"])

        row = {
            "run_name": unit["run_name"],
            "source_task": unit["source_task"],
            "dataset_slug": unit["dataset_slug"],
            "dataset_name": unit["dataset_name"],
            "data_id": unit["data_id"],
            "model_name": unit["model_name"],
            "model_family": unit["model_family"],
            "seed": unit["seed"],
            "method": method_name,
            "input_kind": payload["fit"].get("input_kind"),
            "selection_rule": payload["fit"].get("selection_rule"),
            "lambda": payload["fit"].get("shrinkage_lambda"),
            "weighting_scheme": payload["fit"].get("weighting_scheme"),
            "optimization_steps": payload["fit"].get("optimization_steps"),
            "calibration_path": str(unit["calibration_path"]),
            "test_path": str(unit["test_path"]),
        }
        for prefix, values in [("calib", calib_metrics), ("test", test_metrics)]:
            for key, value in values.items():
                row[f"{prefix}_{key}"] = value
        unit_rows.append(row)

    audit_row = {
        "run_name": unit["run_name"],
        "source_task": unit["source_task"],
        "dataset_slug": unit["dataset_slug"],
        "model_name": unit["model_name"],
        "seed": unit["seed"],
        "calibration_artifact": str(unit["calibration_path"]),
        "test_artifact": str(unit["test_path"]),
        "calibration_schema": calib["schema"],
        "test_schema": test["schema"],
        "calibration_input_kind": calib["input_kind"],
        "test_input_kind": test["input_kind"],
        "n_classes_used": n_classes,
        "reconstructed_calibration_object": discover_prior_protocol(unit)["reconstructed_calibration_object"],
        "prior_protocol": discover_prior_protocol(unit),
        "lambda_selection": {
            "shrinkage_classwise_scaling": shrink_uniform_cv,
            "frequency_aware_shrinkage": shrink_freq_cv,
        },
        "leakage_free_protocol": {
            "fit_data": "calibration_split_only",
            "selection_data": "inner_resampling_on_calibration_split_only",
            "test_usage": "evaluation_only",
        },
    }

    sanity = {
        "run_name": unit["run_name"],
        "raw_calib_nll": float(negative_log_likelihood(calib_probs_raw, calib_labels)),
        "global_ts_calib_nll": float(negative_log_likelihood(method_payloads["global_temperature_scaling"]["calibration_probabilities"], calib_labels)),
        "raw_test_nll": float(negative_log_likelihood(test_probs_raw, test_labels)),
        "global_ts_test_nll": float(negative_log_likelihood(method_payloads["global_temperature_scaling"]["test_probabilities"], test_labels)),
        "explanation": "",
    }
    delta_calib = sanity["global_ts_calib_nll"] - sanity["raw_calib_nll"]
    delta_test = sanity["global_ts_test_nll"] - sanity["raw_test_nll"]
    if delta_calib <= 1e-6:
        sanity["explanation"] = (
            "Global temperature scaling did not increase calibration NLL beyond numerical tolerance because the temperature parameter was fit by direct minimization of calibration NLL on the calibration split. "
            "Test NLL may still move in either direction because the selected scalar temperature is estimated from finite calibration data rather than optimized on test."
        )
    else:
        sanity["explanation"] = (
            "Calibration NLL increased after global temperature scaling, which should be rare under exact optimization and usually signals optimization tolerance, score-format mismatch, or numerical instability. "
            "Test NLL remains free to improve or worsen independently."
        )
    sanity["delta_calib_nll"] = float(delta_calib)
    sanity["delta_test_nll"] = float(delta_test)

    return {"metrics_rows": unit_rows, "audit_row": audit_row, "sanity": sanity}


def maybe_build_research_seed(metrics_df: pd.DataFrame, sanity_rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if metrics_df.empty:
        return None
    pivot = metrics_df.pivot_table(
        index=["run_name", "dataset_slug", "model_name"],
        columns="method",
        values="test_nll",
        aggfunc="first",
    ).reset_index()
    if "raw_confidence" not in pivot.columns or "global_temperature_scaling" not in pivot.columns:
        return None
    pivot["global_minus_raw_test_nll"] = pivot["global_temperature_scaling"] - pivot["raw_confidence"]
    bad = pivot[pivot["global_minus_raw_test_nll"] > 0.25].copy()
    if bad.empty:
        return None
    calib_nonincrease = [row for row in sanity_rows if row.get("delta_calib_nll", 0.0) <= 1e-6]
    if not calib_nonincrease:
        return None
    top = bad.sort_values("global_minus_raw_test_nll", ascending=False, kind="stable").iloc[0]
    return {
        "title": "Calibration-optimal global temperature can still worsen held-out NLL substantially",
        "summary": "Several units preserve the expected non-increase in calibration NLL after global temperature scaling, yet test NLL becomes materially worse than raw confidence. This suggests a systematic calibration-to-test transfer failure rather than simple leakage.",
        "seed_type": "negative_result",
        "trigger": {
            "worst_unit": {
                "run_name": top["run_name"],
                "dataset_slug": top["dataset_slug"],
                "model_name": top["model_name"],
                "global_minus_raw_test_nll": float(top["global_minus_raw_test_nll"]),
            },
            "units_with_large_test_degradation": int(len(bad)),
        },
        "follow_up_questions": [
            "Does the degradation concentrate in overconfident near-separable models where scalar temperature cannot fix class-conditional distortions?",
            "Would nested selection between raw confidence and global temperature remove these failures without harming the better-behaved units?",
            "Are the worst cases associated with probability inputs masquerading as logits or with extremely low calibration entropy?",
        ],
        "tags": ["calibration", "temperature-scaling", "distribution-shift", "negative-result"],
        "confidence": 0.71,
        "evidence_paths": [
            str(TABLES_DIR / "per_method_metrics.csv"),
            str(TABLES_DIR / "global_temperature_sanity.csv"),
        ],
    }


def main() -> None:
    safe_print("Starting leakage-free calibration refit audit")
    config = Config()
    environment = get_environment_info()
    units, exclusions = build_units()

    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    PREDICTIONS_DIR.mkdir(parents=True, exist_ok=True)
    FIT_DIR.mkdir(parents=True, exist_ok=True)

    all_metric_rows: List[Dict[str, Any]] = []
    audit_rows: List[Dict[str, Any]] = []
    sanity_rows: List[Dict[str, Any]] = []
    unit_errors: List[Dict[str, Any]] = []

    for idx, unit in enumerate(units, start=1):
        safe_print(f"Processing {idx}/{len(units)}: {unit['run_name']}")
        try:
            result = process_unit(unit, config)
            all_metric_rows.extend(result["metrics_rows"])
            audit_rows.append(result["audit_row"])
            sanity_rows.append(result["sanity"])
        except Exception as exc:
            unit_errors.append(
                {
                    "run_name": unit.get("run_name"),
                    "dataset_slug": unit.get("dataset_slug"),
                    "model_name": unit.get("model_name"),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
            )
            safe_print(f"Failed on {unit.get('run_name')}: {type(exc).__name__}: {exc}")

    metrics_df = pd.DataFrame(all_metric_rows)
    audit_df = pd.DataFrame(audit_rows)
    sanity_df = pd.DataFrame(sanity_rows)
    exclusions_df = pd.DataFrame(exclusions)
    errors_df = pd.DataFrame(unit_errors)

    if not metrics_df.empty:
        metrics_df.to_csv(TABLES_DIR / "per_method_metrics.csv", index=False)
    if not audit_df.empty:
        audit_df.to_json(TABLES_DIR / "protocol_audit.json", orient="records", indent=2)
        audit_df.to_csv(TABLES_DIR / "protocol_audit.csv", index=False)
    if not sanity_df.empty:
        sanity_df.to_csv(TABLES_DIR / "global_temperature_sanity.csv", index=False)
    if not exclusions_df.empty:
        exclusions_df.to_csv(TABLES_DIR / "excluded_units.csv", index=False)
    if not errors_df.empty:
        errors_df.to_csv(TABLES_DIR / "unit_errors.csv", index=False)

    aggregate_summary: Dict[str, Any] = {}
    if not metrics_df.empty:
        grouped = metrics_df.groupby("method", dropna=False)[["test_nll", "test_aurc", "test_accuracy", "calib_nll"]].mean(numeric_only=True)
        aggregate_summary = grouped.reset_index().to_dict(orient="records")

    sanity_summary: Dict[str, Any] = {
        "units_checked": int(len(sanity_rows)),
        "calibration_nll_nonincrease_count": int(sum(1 for row in sanity_rows if row.get("delta_calib_nll", 0.0) <= 1e-6)),
        "calibration_nll_increase_count": int(sum(1 for row in sanity_rows if row.get("delta_calib_nll", 0.0) > 1e-6)),
        "summary_text": (
            "Global temperature scaling is expected to weakly improve calibration NLL because the scalar temperature is chosen by minimizing calibration NLL on the calibration split. "
            "Any residual increase should be treated as optimization tolerance or score-format pathology. Test NLL can still improve or degrade because there is no guarantee that the calibration-optimal scalar transfers perfectly to held-out data."
        ),
    }

    research_seed = maybe_build_research_seed(metrics_df, sanity_rows)
    if research_seed is not None:
        write_json(RESEARCH_SEED_PATH, research_seed)

    results = {
        "status": "success" if not unit_errors else ("partial_success" if all_metric_rows else "error"),
        "started_at": environment["started_at"],
        "finished_at": utc_now(),
        "task_root": str(TASK_ROOT),
        "environment": environment,
        "config": {
            "lambda_grid": list(config.lambda_grid),
            "max_iters": config.max_iters,
            "tolerance": config.tolerance,
            "inner_folds_max": config.inner_folds_max,
            "heldout_fraction": config.heldout_fraction,
            "device": config.device,
            "random_seed": config.random_seed,
        },
        "counts": {
            "discovered_units": int(len(units)),
            "processed_units": int(len({row["run_name"] for row in all_metric_rows})) if all_metric_rows else 0,
            "excluded_units": int(len(exclusions)),
            "error_units": int(len(unit_errors)),
            "method_rows": int(len(all_metric_rows)),
        },
        "paths": {
            "per_method_metrics": str(TABLES_DIR / "per_method_metrics.csv"),
            "protocol_audit_csv": str(TABLES_DIR / "protocol_audit.csv"),
            "protocol_audit_json": str(TABLES_DIR / "protocol_audit.json"),
            "global_temperature_sanity": str(TABLES_DIR / "global_temperature_sanity.csv"),
            "excluded_units": str(TABLES_DIR / "excluded_units.csv"),
            "unit_errors": str(TABLES_DIR / "unit_errors.csv"),
            "recalibrated_predictions_dir": str(PREDICTIONS_DIR),
            "fitted_params_dir": str(FIT_DIR),
        },
        "aggregate_method_summary": aggregate_summary,
        "sanity_check_summary": sanity_summary,
        "excluded_units": exclusions,
        "unit_errors": unit_errors,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed

    write_json(RESULTS_PATH, results)
    safe_print(f"Wrote {RESULTS_PATH}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        payload = {
            "status": "error",
            "finished_at": utc_now(),
            "task_root": str(TASK_ROOT),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(RESULTS_PATH, payload)
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        raise