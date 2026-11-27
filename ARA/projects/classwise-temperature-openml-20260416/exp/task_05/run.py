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
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT
UPSTREAM_TASK02 = ROOT.parent / "task_02"
UPSTREAM_TASK03 = ROOT.parent / "task_03"
UPSTREAM_TASK04 = ROOT.parent / "task_04"
RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = ROOT / "research_seeds.json"
TABLES_DIR = ROOT / "tables"
ARTIFACTS_DIR = ROOT / "artifacts"
PLOTS_DIR = ROOT / "plots"
CACHE_DIR = ROOT / "cache"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def sanitize_name(text: Any) -> str:
    chars: List[str] = []
    for ch in str(text):
        if ch.isalnum() or ch in ("-", "_", "."):
            chars.append(ch)
        else:
            chars.append("-")
    out = "".join(chars).strip("-")
    return out or "item"


def discover_metric_columns(df: pd.DataFrame, prefixes: Sequence[str]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for prefix in prefixes:
        cols = [col for col in df.columns if str(col).startswith(prefix)]
        out[prefix] = sorted(cols)
    return out


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def softmax_np(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    shifted = x - np.max(x, axis=1, keepdims=True)
    exp_x = np.exp(shifted)
    return exp_x / np.clip(exp_x.sum(axis=1, keepdims=True), 1e-12, None)


def normalize_probabilities(probabilities: np.ndarray) -> np.ndarray:
    probs = np.asarray(probabilities, dtype=np.float64)
    probs = np.clip(probs, 1e-12, None)
    return probs / np.clip(probs.sum(axis=1, keepdims=True), 1e-12, None)


def probabilities_to_logits(probabilities: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probabilities)
    return np.log(np.clip(probs, 1e-12, 1.0))


def load_npz_split(path: Path) -> Dict[str, Any]:
    data = np.load(path, allow_pickle=True)
    keys = list(data.files)
    key_map = {key.lower(): key for key in keys}
    y_key = None
    for candidate in ["y_true", "labels", "label", "y", "target", "targets"]:
        if candidate in key_map:
            y_key = key_map[candidate]
            break
    if y_key is None:
        raise KeyError(f"Could not find labels in {path}; available keys={keys}")
    probs_key = None
    for candidate in ["probabilities", "probs", "y_prob", "pred_proba"]:
        if candidate in key_map:
            probs_key = key_map[candidate]
            break
    logits_key = None
    for candidate in ["logits", "scores", "raw_scores", "decision_function", "logits_or_scores"]:
        if candidate in key_map:
            logits_key = key_map[candidate]
            break
    labels = np.asarray(data[y_key]).astype(int)
    probabilities = None
    logits = None
    if probs_key is not None:
        probabilities = normalize_probabilities(np.asarray(data[probs_key], dtype=np.float64))
    if logits_key is not None:
        logits = np.asarray(data[logits_key], dtype=np.float64)
    if probabilities is None and logits is None:
        raise KeyError(f"Could not find probabilities or logits in {path}; available keys={keys}")
    if logits is None:
        logits = probabilities_to_logits(probabilities)
    if probabilities is None:
        probabilities = softmax_np(logits)
    return {"labels": labels, "probabilities": probabilities, "logits": logits, "keys": keys}


def load_csv_predictions(path: Path) -> Dict[str, Any]:
    header = pd.read_csv(path, nrows=0)
    columns = list(header.columns)
    lower_map = {str(col).lower(): col for col in columns}
    label_col = None
    for candidate in ["label", "labels", "y_true", "target", "y"]:
        if candidate in lower_map:
            label_col = lower_map[candidate]
            break
    if label_col is None:
        raise KeyError(f"Could not find label column in {path}; available columns={columns}")
    prob_cols = sorted([col for col in columns if str(col).startswith("prob_")], key=lambda x: int(str(x).split("_")[-1]))
    logit_cols = sorted([col for col in columns if str(col).startswith("logit_")], key=lambda x: int(str(x).split("_")[-1]))
    df = pd.read_csv(path)
    labels = df[label_col].to_numpy(dtype=int)
    probabilities = normalize_probabilities(df[prob_cols].to_numpy(dtype=np.float64)) if prob_cols else None
    logits = df[logit_cols].to_numpy(dtype=np.float64) if logit_cols else None
    if probabilities is None and logits is None:
        raise KeyError(f"Could not find prob_* or logit_* columns in {path}")
    if logits is None:
        logits = probabilities_to_logits(probabilities)
    if probabilities is None:
        probabilities = softmax_np(logits)
    return {
        "labels": labels,
        "probabilities": probabilities,
        "logits": logits,
        "columns": columns,
        "metric_columns": discover_metric_columns(df, ["prob_", "logit_", "delta_", "risk_at_cov_", "coverage_", "threshold_"]),
    }


def load_split(path: Path) -> Dict[str, Any]:
    if path.suffix.lower() == ".npz":
        return load_npz_split(path)
    if path.suffix.lower() == ".csv":
        return load_csv_predictions(path)
    raise ValueError(f"Unsupported split file format: {path}")


def find_best_python_executable() -> str:
    candidates = [Path(sys.executable), Path("/usr/bin/python3"), Path("/bin/python3")]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return sys.executable


def get_environment_info() -> Dict[str, Any]:
    import importlib.metadata as md

    package_versions: Dict[str, Optional[str]] = {}
    for package in ["numpy", "pandas", "matplotlib", "scikit-learn", "torch"]:
        try:
            package_versions[package] = md.version(package)
        except Exception:
            package_versions[package] = None
    info: Dict[str, Any] = {
        "python_executable": find_best_python_executable(),
        "python_version": sys.version,
        "project_root": str(PROJECT_ROOT),
        "cwd": str(Path.cwd()),
        "started_at": utc_now(),
        "package_versions": package_versions,
        "cuda_available": bool(torch.cuda.is_available()),
    }
    if torch.cuda.is_available():
        try:
            idx = torch.cuda.current_device()
            props = torch.cuda.get_device_properties(idx)
            info["cuda_device_name"] = torch.cuda.get_device_name(idx)
            info["cuda_total_memory_gb"] = round(props.total_memory / (1024 ** 3), 3)
            info["cuda_device_count"] = int(torch.cuda.device_count())
        except Exception:
            pass
    return info


@dataclass
class AblationConfig:
    fraction_grid: Tuple[float, ...] = (1.0, 0.5, 0.25, 0.1)
    subset_seeds: Tuple[int, ...] = (0, 1, 2, 3, 4)
    lambda_grid: Tuple[float, ...] = (0.0, 0.001, 0.01, 0.1, 1.0, 10.0, 100.0)
    weighting_schemes: Tuple[str, ...] = ("uniform", "sqrt_freq", "inverse_freq")
    ece_bins: int = 15
    threshold_grid_size: int = 401
    minority_fraction: float = 0.25
    min_minority_classes: int = 1
    max_iters: int = 300
    tolerance: float = 1e-7
    device: str = "cuda" if torch.cuda.is_available() else "cpu"
    plot_max_datasets: int = 12
    overfit_nll_gap_threshold: float = 0.25
    minority_risk_gap_threshold: float = 0.10
    variance_ratio_threshold: float = 1.5


def build_examples() -> List[Dict[str, Any]]:
    examples: List[Dict[str, Any]] = []
    task02_results = UPSTREAM_TASK02 / "results.json"
    if task02_results.exists():
        payload = read_json(task02_results)
        for run in payload.get("runs", []):
            artifacts = run.get("artifacts", {})
            splits = artifacts.get("splits", {})
            calibration = splits.get("calibration", {}).get("path")
            test = splits.get("test", {}).get("path")
            if not calibration or not test:
                continue
            examples.append(
                {
                    "source_task": "task_02",
                    "dataset_slug": run.get("dataset_slug"),
                    "dataset_name": run.get("dataset_name", run.get("dataset_slug")),
                    "data_id": run.get("data_id"),
                    "model_name": run.get("model_name"),
                    "model_family": "baseline",
                    "seed": run.get("seed", 0),
                    "n_classes": run.get("n_classes"),
                    "class_names": run.get("class_names"),
                    "calibration_path": Path(calibration),
                    "test_path": Path(test),
                    "run_name": f"{sanitize_name(run.get('dataset_slug'))}__{sanitize_name(run.get('model_name'))}__seed{run.get('seed', 0)}",
                }
            )
    task03_results = UPSTREAM_TASK03 / "results.json"
    if task03_results.exists():
        payload = read_json(task03_results)
        for run in payload.get("runs", []):
            calibration = run.get("calibration_predictions_path")
            test = run.get("test_predictions_path")
            if not calibration or not test:
                continue
            examples.append(
                {
                    "source_task": "task_03",
                    "dataset_slug": run.get("dataset_slug"),
                    "dataset_name": run.get("dataset_name", run.get("dataset_slug")),
                    "data_id": run.get("data_id"),
                    "model_name": run.get("model_name"),
                    "model_family": "neural",
                    "seed": run.get("seed", 0),
                    "n_classes": run.get("n_classes"),
                    "class_names": run.get("class_names"),
                    "calibration_path": (UPSTREAM_TASK03 / calibration) if not str(calibration).startswith("/") else Path(calibration),
                    "test_path": (UPSTREAM_TASK03 / test) if not str(test).startswith("/") else Path(test),
                    "run_name": run.get("run_name") or f"{sanitize_name(run.get('dataset_slug'))}__{sanitize_name(run.get('model_name'))}__seed{run.get('seed', 0)}",
                }
            )
    examples = [ex for ex in examples if ex["calibration_path"].exists() and ex["test_path"].exists()]
    examples.sort(key=lambda ex: (str(ex["dataset_slug"]), str(ex["model_name"]), int(ex["seed"])))
    return examples


def compute_class_frequencies(labels: np.ndarray, n_classes: int) -> np.ndarray:
    return np.bincount(labels.astype(int), minlength=n_classes).astype(np.int64)


def determine_minority_classes(counts: np.ndarray, fraction: float, min_classes: int) -> List[int]:
    present = np.flatnonzero(counts > 0)
    if present.size == 0:
        return []
    present_counts = counts[present]
    order = present[np.argsort(present_counts, kind="stable")]
    k = max(min_classes, int(math.ceil(len(order) * fraction)))
    k = min(k, len(order))
    return [int(x) for x in order[:k]]


def ece_score(probabilities: np.ndarray, labels: np.ndarray, n_bins: int) -> float:
    probs = normalize_probabilities(probabilities)
    preds = probs.argmax(axis=1)
    conf = probs.max(axis=1)
    acc = (preds == labels).astype(np.float64)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    total = float(len(labels))
    ece = 0.0
    for i in range(n_bins):
        lo = edges[i]
        hi = edges[i + 1]
        if i == n_bins - 1:
            mask = (conf >= lo) & (conf <= hi)
        else:
            mask = (conf >= lo) & (conf < hi)
        if np.any(mask):
            ece += (mask.sum() / total) * abs(acc[mask].mean() - conf[mask].mean())
    return float(ece)


def class_conditional_ece(probabilities: np.ndarray, labels: np.ndarray, n_bins: int, n_classes: int) -> Dict[str, Any]:
    probs = normalize_probabilities(probabilities)
    preds = probs.argmax(axis=1)
    conf = probs.max(axis=1)
    correct = (preds == labels).astype(np.float64)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    per_class: Dict[str, float] = {}
    values: List[float] = []
    for cls in range(n_classes):
        mask_cls = preds == cls
        if not np.any(mask_cls):
            continue
        cls_conf = conf[mask_cls]
        cls_correct = correct[mask_cls]
        total = float(mask_cls.sum())
        cls_ece = 0.0
        for i in range(n_bins):
            lo = edges[i]
            hi = edges[i + 1]
            if i == n_bins - 1:
                mask = (cls_conf >= lo) & (cls_conf <= hi)
            else:
                mask = (cls_conf >= lo) & (cls_conf < hi)
            if np.any(mask):
                cls_ece += (mask.sum() / total) * abs(cls_correct[mask].mean() - cls_conf[mask].mean())
        per_class[str(cls)] = float(cls_ece)
        values.append(float(cls_ece))
    return {"per_class": per_class, "macro": float(np.mean(values)) if values else None}


def negative_log_likelihood(probabilities: np.ndarray, labels: np.ndarray) -> float:
    probs = normalize_probabilities(probabilities)
    true_probs = probs[np.arange(len(labels)), labels.astype(int)]
    return float(-np.mean(np.log(np.clip(true_probs, 1e-12, 1.0))))


def multiclass_brier(probabilities: np.ndarray, labels: np.ndarray, n_classes: int) -> float:
    probs = normalize_probabilities(probabilities)
    one_hot = np.eye(n_classes, dtype=np.float64)[labels.astype(int)]
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def global_metrics(probabilities: np.ndarray, labels: np.ndarray, n_classes: int, ece_bins: int) -> Dict[str, Any]:
    preds = probabilities.argmax(axis=1)
    return {
        "accuracy": float(np.mean(preds == labels)),
        "nll": negative_log_likelihood(probabilities, labels),
        "ece": ece_score(probabilities, labels, ece_bins),
        "brier": multiclass_brier(probabilities, labels, n_classes),
        "avg_confidence": float(probabilities.max(axis=1).mean()),
        "class_conditional_ece": class_conditional_ece(probabilities, labels, ece_bins, n_classes),
    }


def selective_curves(
    probabilities: np.ndarray,
    labels: np.ndarray,
    counts: np.ndarray,
    minority_classes: Sequence[int],
    threshold_grid_size: int,
) -> pd.DataFrame:
    probs = normalize_probabilities(probabilities)
    preds = probs.argmax(axis=1)
    conf = probs.max(axis=1)
    correct = preds == labels
    thresholds = np.unique(np.concatenate(([0.0], np.quantile(conf, np.linspace(0.0, 1.0, threshold_grid_size)), [1.0])))
    rows: List[Dict[str, Any]] = []
    minority_set = set(int(x) for x in minority_classes)
    for threshold in thresholds:
        selected_mask = conf >= threshold
        selected_n = int(selected_mask.sum())
        coverage = float(selected_mask.mean())
        row: Dict[str, Any] = {"threshold": float(threshold), "coverage": coverage, "selected": selected_n}
        if selected_n == 0:
            row["selective_accuracy"] = None
            row["risk"] = None
            row["minority_coverage"] = None
            row["minority_selective_accuracy"] = None
            row["minority_risk"] = None
            row["macro_selective_risk"] = None
            for cls in range(len(counts)):
                row[f"per_class_coverage_{cls}"] = None
                row[f"per_class_selective_recall_{cls}"] = None
            rows.append(row)
            continue
        row["selective_accuracy"] = float(np.mean(correct[selected_mask]))
        row["risk"] = float(1.0 - row["selective_accuracy"])
        macro_risks: List[float] = []
        for cls in range(len(counts)):
            class_mask = labels == cls
            class_total = int(class_mask.sum())
            class_selected = selected_mask & class_mask
            class_selected_n = int(class_selected.sum())
            row[f"per_class_coverage_{cls}"] = float(class_selected_n / class_total) if class_total > 0 else None
            row[f"per_class_selective_recall_{cls}"] = float(class_selected_n / class_total) if class_total > 0 else None
            if class_selected_n > 0:
                macro_risks.append(float(1.0 - np.mean(correct[class_selected])))
        row["macro_selective_risk"] = float(np.mean(macro_risks)) if macro_risks else None
        if minority_set:
            minority_truth = np.isin(labels, list(minority_set))
            minority_total = int(minority_truth.sum())
            minority_selected = selected_mask & minority_truth
            minority_selected_n = int(minority_selected.sum())
            row["minority_coverage"] = float(minority_selected_n / minority_total) if minority_total > 0 else None
            if minority_selected_n > 0:
                minority_acc = float(np.mean(correct[minority_selected]))
                row["minority_selective_accuracy"] = minority_acc
                row["minority_risk"] = float(1.0 - minority_acc)
            else:
                row["minority_selective_accuracy"] = None
                row["minority_risk"] = None
        else:
            row["minority_coverage"] = None
            row["minority_selective_accuracy"] = None
            row["minority_risk"] = None
        rows.append(row)
    curve = pd.DataFrame(rows)
    return curve.sort_values(["coverage", "threshold"], ascending=[True, True], kind="stable").reset_index(drop=True)


def aurc_from_curve(curve: pd.DataFrame) -> Optional[float]:
    if curve.empty:
        return None
    valid = curve.dropna(subset=["coverage", "risk"])
    if len(valid) < 2:
        return None
    x = valid["coverage"].to_numpy(dtype=np.float64)
    y = valid["risk"].to_numpy(dtype=np.float64)
    order = np.argsort(x, kind="stable")
    return float(np.trapz(y[order], x[order]))


def interpolate_metric_at_coverage(curve: pd.DataFrame, target_coverage: float, metric_col: str) -> Optional[float]:
    if metric_col not in curve.columns:
        return None
    valid = curve.dropna(subset=["coverage", metric_col])
    if valid.empty:
        return None
    valid = valid.sort_values("coverage", kind="stable")
    x = valid["coverage"].to_numpy(dtype=np.float64)
    y = valid[metric_col].to_numpy(dtype=np.float64)
    if len(x) == 1:
        return float(y[0])
    target = float(np.clip(target_coverage, np.min(x), np.max(x)))
    return float(np.interp(target, x, y))


def max_coverage_under_risk(curve: pd.DataFrame, target_risk: float) -> Optional[float]:
    if "risk" not in curve.columns:
        return None
    valid = curve.dropna(subset=["coverage", "risk"])
    if valid.empty:
        return None
    ok = valid[valid["risk"] <= target_risk]
    if ok.empty:
        return None
    return float(ok["coverage"].max())


def summarize_curve(curve: pd.DataFrame) -> Dict[str, Any]:
    summary: Dict[str, Any] = {"aurc": aurc_from_curve(curve)}
    for target_cov in [0.5, 0.8, 0.9, 0.95]:
        summary[f"accuracy_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "selective_accuracy")
        summary[f"risk_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "risk")
        summary[f"minority_risk_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "minority_risk")
        summary[f"macro_selective_risk_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "macro_selective_risk")
    for target_risk in [0.05, 0.10, 0.20]:
        summary[f"coverage_at_risk_{target_risk:.2f}"] = max_coverage_under_risk(curve, target_risk)
    summary["discovered_curve_columns"] = discover_metric_columns(
        curve,
        ["threshold", "coverage", "risk", "per_class_coverage_", "per_class_selective_recall_"],
    )
    return summary


def make_tensor(array: np.ndarray, device: str, dtype: torch.dtype = torch.float32) -> torch.Tensor:
    return torch.as_tensor(array, dtype=dtype, device=device)


def lbfgs_optimize(loss_closure, parameters: List[torch.Tensor], max_iters: int, tolerance: float) -> Tuple[float, int]:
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
        loss = loss_closure()
        loss.backward()
        state["steps"] += 1
        return loss

    final_loss = optimizer.step(closure)
    if isinstance(final_loss, torch.Tensor):
        return float(final_loss.detach().cpu().item()), int(state["steps"])
    return float(final_loss), int(state["steps"])


def apply_global_temperature(logits: np.ndarray, log_temperature: float) -> np.ndarray:
    temperature = float(np.exp(float(log_temperature)))
    return softmax_np(logits / max(temperature, 1e-6))


def apply_classwise_temperature(logits: np.ndarray, predicted_classes: np.ndarray, log_temperatures: np.ndarray) -> np.ndarray:
    temps = np.exp(np.asarray(log_temperatures, dtype=np.float64).reshape(-1))
    sample_temps = temps[predicted_classes.astype(int)]
    return softmax_np(logits / np.clip(sample_temps[:, None], 1e-6, None))


def fit_global_temperature(logits: np.ndarray, labels: np.ndarray, config: AblationConfig) -> Dict[str, Any]:
    logits_t = make_tensor(logits, config.device)
    labels_t = make_tensor(labels.astype(np.int64), config.device, dtype=torch.long)
    log_t = torch.zeros(1, device=config.device, requires_grad=True)

    def loss_closure():
        temp = torch.exp(log_t).clamp_min(1e-6)
        return F.cross_entropy(logits_t / temp, labels_t)

    try:
        loss, steps = lbfgs_optimize(loss_closure, [log_t], config.max_iters, config.tolerance)
        status = "ok"
        error = None
    except Exception as exc:
        loss = float("nan")
        steps = 0
        status = "error"
        error = f"{type(exc).__name__}: {exc}"
        log_t = torch.zeros(1, device=config.device)
    return {
        "method": "global_temperature_scaling",
        "status": status,
        "error": error,
        "optimization_steps": steps,
        "calibration_loss": loss,
        "log_temperature": float(log_t.detach().cpu().item()),
        "temperature": float(torch.exp(log_t.detach()).cpu().item()),
    }


def classwise_weights(counts: np.ndarray, scheme: str) -> np.ndarray:
    counts = counts.astype(np.float64)
    present = counts > 0
    weights = np.ones_like(counts, dtype=np.float64)
    mean_count = float(np.mean(counts[present])) if np.any(present) else 1.0
    mean_count = max(mean_count, 1.0)
    if scheme == "uniform":
        weights[present] = 1.0
    elif scheme == "sqrt_freq":
        weights[present] = np.sqrt(counts[present] / mean_count)
    elif scheme == "inverse_freq":
        weights[present] = mean_count / np.clip(counts[present], 1.0, None)
    else:
        raise ValueError(f"Unknown weighting scheme: {scheme}")
    weights[~present] = 0.0
    return weights


def fit_classwise_temperature(
    logits: np.ndarray,
    labels: np.ndarray,
    config: AblationConfig,
    shrinkage_lambda: float,
    weighting_scheme: str,
    anchor_log_temperature: float,
) -> Dict[str, Any]:
    n_classes = logits.shape[1]
    predicted_classes = logits.argmax(axis=1).astype(int)
    counts = compute_class_frequencies(predicted_classes, n_classes)
    logits_t = make_tensor(logits, config.device)
    labels_t = make_tensor(labels.astype(np.int64), config.device, dtype=torch.long)
    preds_t = make_tensor(predicted_classes.astype(np.int64), config.device, dtype=torch.long)
    weights_t = make_tensor(classwise_weights(counts, weighting_scheme), config.device)
    log_t = torch.full((n_classes,), float(anchor_log_temperature), device=config.device, requires_grad=True)
    anchor_t = torch.full((n_classes,), float(anchor_log_temperature), device=config.device)

    def loss_closure():
        sample_t = torch.exp(log_t[preds_t]).clamp_min(1e-6)
        scaled = logits_t / sample_t[:, None]
        ce = F.cross_entropy(scaled, labels_t)
        penalty = shrinkage_lambda * torch.sum(weights_t * (log_t - anchor_t) ** 2)
        return ce + penalty

    try:
        loss, steps = lbfgs_optimize(loss_closure, [log_t], config.max_iters, config.tolerance)
        status = "ok"
        error = None
    except Exception as exc:
        loss = float("nan")
        steps = 0
        status = "error"
        error = f"{type(exc).__name__}: {exc}"
        log_t = torch.full((n_classes,), float(anchor_log_temperature), device=config.device)
    learned = log_t.detach().cpu().numpy()
    return {
        "status": status,
        "error": error,
        "optimization_steps": steps,
        "calibration_loss": loss,
        "shrinkage_lambda": float(shrinkage_lambda),
        "weighting_scheme": weighting_scheme,
        "anchor_log_temperature": float(anchor_log_temperature),
        "log_temperatures": learned,
        "temperatures": np.exp(learned),
        "predicted_class_counts": counts,
        "predicted_classes_present": np.flatnonzero(counts > 0).astype(int),
    }


def evaluate_method(
    method_name: str,
    fit_payload: Dict[str, Any],
    calib_probs: np.ndarray,
    calib_labels: np.ndarray,
    test_probs: np.ndarray,
    test_labels: np.ndarray,
    minority_classes: Sequence[int],
    calib_counts: np.ndarray,
    test_counts: np.ndarray,
    config: AblationConfig,
) -> Dict[str, Any]:
    test_curve = selective_curves(test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
    return {
        "method": method_name,
        "fit": fit_payload,
        "calibration_metrics": global_metrics(calib_probs, calib_labels, calib_probs.shape[1], config.ece_bins),
        "test_metrics": {
            **global_metrics(test_probs, test_labels, test_probs.shape[1], config.ece_bins),
            **summarize_curve(test_curve),
        },
        "curve": test_curve,
        "minority_classes": list(minority_classes),
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }


def choose_best_shrinkage_candidate(candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    ranked = sorted(
        candidates,
        key=lambda item: (
            float("inf") if item.get("selection_objective") is None else float(item["selection_objective"]),
            sanitize_name(item.get("candidate_name")),
        ),
    )
    return ranked[0]


def candidate_objective(metrics: Dict[str, Any]) -> float:
    nll = float(metrics.get("nll", np.inf))
    aurc = metrics.get("aurc")
    aurc_term = 0.05 * float(aurc) if aurc is not None and not pd.isna(aurc) else 0.0
    return nll + aurc_term


def fit_ablation_methods(
    calib_logits: np.ndarray,
    calib_labels: np.ndarray,
    test_logits: np.ndarray,
    test_labels: np.ndarray,
    config: AblationConfig,
) -> Dict[str, Dict[str, Any]]:
    n_classes = calib_logits.shape[1]
    calib_counts = compute_class_frequencies(calib_labels, n_classes)
    test_counts = compute_class_frequencies(test_labels, n_classes)
    minority_classes = determine_minority_classes(calib_counts, config.minority_fraction, config.min_minority_classes)
    calib_predicted_classes = calib_logits.argmax(axis=1).astype(int)
    test_predicted_classes = test_logits.argmax(axis=1).astype(int)

    methods: Dict[str, Dict[str, Any]] = {}

    raw_calib_probs = softmax_np(calib_logits)
    raw_test_probs = softmax_np(test_logits)
    methods["raw_confidence"] = evaluate_method(
        "raw_confidence",
        {"method": "raw_confidence", "status": "ok", "error": None, "optimization_steps": 0},
        raw_calib_probs,
        calib_labels,
        raw_test_probs,
        test_labels,
        minority_classes,
        calib_counts,
        test_counts,
        config,
    )

    global_fit = fit_global_temperature(calib_logits, calib_labels, config)
    global_calib_probs = apply_global_temperature(calib_logits, global_fit["log_temperature"])
    global_test_probs = apply_global_temperature(test_logits, global_fit["log_temperature"])
    methods["global_temperature_scaling"] = evaluate_method(
        "global_temperature_scaling",
        global_fit,
        global_calib_probs,
        calib_labels,
        global_test_probs,
        test_labels,
        minority_classes,
        calib_counts,
        test_counts,
        config,
    )
    anchor_log_temperature = float(global_fit.get("log_temperature", 0.0))

    candidate_rows: List[Dict[str, Any]] = []
    pooled_candidates: List[Dict[str, Any]] = []
    freq_candidates: List[Dict[str, Any]] = []
    for scheme in config.weighting_schemes:
        for lam in config.lambda_grid:
            fit_payload = fit_classwise_temperature(
                calib_logits,
                calib_labels,
                config,
                shrinkage_lambda=float(lam),
                weighting_scheme=scheme,
                anchor_log_temperature=anchor_log_temperature,
            )
            calib_probs = apply_classwise_temperature(calib_logits, calib_predicted_classes, fit_payload["log_temperatures"])
            test_probs = apply_classwise_temperature(test_logits, test_predicted_classes, fit_payload["log_temperatures"])
            candidate_metrics = global_metrics(calib_probs, calib_labels, n_classes, config.ece_bins)
            candidate_curve = selective_curves(test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
            candidate_test_metrics = {
                **global_metrics(test_probs, test_labels, n_classes, config.ece_bins),
                **summarize_curve(candidate_curve),
            }
            row = {
                "candidate_name": f"scheme={scheme}__lambda={lam:g}",
                "weighting_scheme": scheme,
                "lambda": float(lam),
                "fit": fit_payload,
                "calib_probs": calib_probs,
                "test_probs": test_probs,
                "calibration_metrics": candidate_metrics,
                "test_metrics": candidate_test_metrics,
                "curve": candidate_curve,
                "selection_objective": candidate_objective(candidate_metrics),
            }
            candidate_rows.append(
                {
                    "candidate_name": row["candidate_name"],
                    "weighting_scheme": scheme,
                    "lambda": float(lam),
                    "selection_objective": row["selection_objective"],
                    "calibration_nll": candidate_metrics.get("nll"),
                    "test_nll": candidate_test_metrics.get("nll"),
                    "test_ece": candidate_test_metrics.get("ece"),
                    "test_aurc": candidate_test_metrics.get("aurc"),
                    "test_risk_at_cov_0.90": candidate_test_metrics.get("risk_at_cov_0.90"),
                    "test_minority_risk_at_cov_0.90": candidate_test_metrics.get("minority_risk_at_cov_0.90"),
                }
            )
            if scheme == "uniform":
                pooled_candidates.append(row)
            else:
                freq_candidates.append(row)

    unreg = next((row for row in pooled_candidates if float(row["lambda"]) == 0.0), None)
    if unreg is None:
        raise RuntimeError("Missing unregularized uniform candidate at lambda=0.0")
    methods["classwise_temperature_scaling"] = {
        "method": "classwise_temperature_scaling",
        "fit": {**unreg["fit"], "method": "classwise_temperature_scaling"},
        "calibration_metrics": unreg["calibration_metrics"],
        "test_metrics": unreg["test_metrics"],
        "curve": unreg["curve"],
        "minority_classes": list(minority_classes),
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    pooled_best = choose_best_shrinkage_candidate(pooled_candidates)
    methods["shrinkage_classwise_scaling"] = {
        "method": "shrinkage_classwise_scaling",
        "fit": {
            **pooled_best["fit"],
            "method": "shrinkage_classwise_scaling",
            "selected_candidate": pooled_best["candidate_name"],
            "grid_search": candidate_rows,
        },
        "calibration_metrics": pooled_best["calibration_metrics"],
        "test_metrics": pooled_best["test_metrics"],
        "curve": pooled_best["curve"],
        "minority_classes": list(minority_classes),
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    freq_best = choose_best_shrinkage_candidate(freq_candidates) if freq_candidates else pooled_best
    methods["frequency_aware_shrinkage"] = {
        "method": "frequency_aware_shrinkage",
        "fit": {
            **freq_best["fit"],
            "method": "frequency_aware_shrinkage",
            "selected_candidate": freq_best["candidate_name"],
            "grid_search": candidate_rows,
        },
        "calibration_metrics": freq_best["calibration_metrics"],
        "test_metrics": freq_best["test_metrics"],
        "curve": freq_best["curve"],
        "minority_classes": list(minority_classes),
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    methods["_candidate_table"] = {"rows": candidate_rows}
    return methods


def flatten_method_row(base: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    row = dict(base)
    row["method"] = payload.get("method")
    fit = payload.get("fit", {})
    row["fit_status"] = fit.get("status")
    row["fit_error"] = fit.get("error")
    row["optimization_steps"] = fit.get("optimization_steps")
    row["calibration_loss"] = fit.get("calibration_loss")
    row["selected_candidate"] = fit.get("selected_candidate")
    row["weighting_scheme"] = fit.get("weighting_scheme")
    row["lambda"] = fit.get("shrinkage_lambda")
    for prefix, metrics in [("calib", payload.get("calibration_metrics", {})), ("test", payload.get("test_metrics", {}))]:
        for key, value in metrics.items():
            if isinstance(value, dict):
                if key == "class_conditional_ece":
                    row[f"{prefix}_{key}_macro"] = value.get("macro")
                continue
            row[f"{prefix}_{key}"] = value
    if "minority_classes" in payload:
        row["minority_classes"] = payload.get("minority_classes")
    return row


def select_stratified_subset(labels: np.ndarray, fraction: float, seed: int) -> np.ndarray:
    labels = np.asarray(labels).astype(int)
    n = len(labels)
    if n == 0:
        return np.array([], dtype=int)
    if fraction >= 1.0:
        return np.arange(n, dtype=int)
    target_n = max(1, int(round(n * float(fraction))))
    rng = np.random.default_rng(seed)
    class_to_indices = {int(cls): np.flatnonzero(labels == cls) for cls in np.unique(labels)}
    selected_parts: List[np.ndarray] = []
    leftovers: List[int] = []
    for _, idxs in sorted(class_to_indices.items()):
        idxs = np.asarray(idxs, dtype=int)
        if len(idxs) == 0:
            continue
        desired = int(round(len(idxs) * float(fraction)))
        desired = min(len(idxs), max(1, desired))
        if desired >= len(idxs):
            chosen = idxs.copy()
        else:
            perm = rng.permutation(idxs)
            chosen = np.sort(perm[:desired])
            leftovers.extend(perm[desired:].tolist())
        selected_parts.append(chosen)
    selected = np.unique(np.concatenate(selected_parts)) if selected_parts else np.array([], dtype=int)
    if len(selected) > target_n:
        selected = np.sort(rng.choice(selected, size=target_n, replace=False))
    elif len(selected) < target_n:
        selected_set = set(int(x) for x in selected.tolist())
        remaining = [idx for idx in leftovers if int(idx) not in selected_set]
        if len(remaining) < (target_n - len(selected)):
            remaining = [idx for idx in range(n) if idx not in selected_set]
        if remaining:
            add_n = min(target_n - len(selected), len(remaining))
            add_idx = np.sort(rng.choice(np.asarray(remaining, dtype=int), size=add_n, replace=False))
            selected = np.unique(np.concatenate([selected, add_idx]))
    if len(selected) == 0:
        selected = np.array([int(rng.integers(0, n))], dtype=int)
    return np.sort(selected.astype(int))


def load_upstream_task04_summary() -> Optional[pd.DataFrame]:
    summary_path = UPSTREAM_TASK04 / "tables" / "summary_metrics.csv"
    if not summary_path.exists():
        return None
    try:
        return pd.read_csv(summary_path)
    except Exception:
        return None


def merge_upstream_reference(ablation_df: pd.DataFrame, upstream_df: Optional[pd.DataFrame]) -> pd.DataFrame:
    if upstream_df is None or upstream_df.empty or ablation_df.empty:
        return ablation_df
    needed = ["dataset_slug", "model_name", "seed", "method"]
    if any(col not in upstream_df.columns for col in needed):
        return ablation_df
    metric_cols = [col for col in upstream_df.columns if col.startswith("test_") or col.startswith("calib_")]
    if not metric_cols:
        return ablation_df
    ref = upstream_df[needed + metric_cols].copy()
    rename_map = {col: f"fullref_{col}" for col in metric_cols}
    ref = ref.rename(columns=rename_map)
    return ablation_df.merge(ref, on=needed, how="left", suffixes=("", "_drop"))


def add_delta_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    metric_candidates = sorted(
        [
            col
            for col in df.columns
            if col.startswith("test_")
            and pd.api.types.is_numeric_dtype(df[col])
            and not col.startswith("test_class_conditional_ece")
        ]
    )
    keys = ["dataset_slug", "model_name", "seed", "fraction", "subset_seed"]
    global_rows = df[df["method"] == "global_temperature_scaling"][keys + metric_candidates].copy()
    rename_map = {col: f"global_{col}" for col in metric_candidates}
    global_rows = global_rows.rename(columns=rename_map)
    merged = df.merge(global_rows, on=keys, how="left", suffixes=("", "_globaldup"))
    for metric in metric_candidates:
        gcol = f"global_{metric}"
        if gcol in merged.columns:
            merged[f"delta_vs_global__{metric}"] = merged[metric] - merged[gcol]
    if any(col.startswith("fullref_test_") for col in merged.columns):
        for metric in metric_candidates:
            ref_col = f"fullref_{metric}"
            if ref_col in merged.columns:
                merged[f"delta_vs_full_calibration__{metric}"] = merged[metric] - merged[ref_col]
    return merged


def summarize_parameter_variance(records: List[Dict[str, Any]]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for rec in records:
        fit = rec.get("fit", {})
        temps = fit.get("temperatures")
        if temps is None:
            continue
        temperatures = np.asarray(temps, dtype=np.float64).reshape(-1)
        counts = np.asarray(rec.get("class_counts_calibration"), dtype=np.int64).reshape(-1)
        minority = set(int(x) for x in rec.get("minority_classes", []))
        for cls, temp in enumerate(temperatures):
            count = int(counts[cls]) if cls < len(counts) else 0
            rows.append(
                {
                    "dataset_slug": rec["dataset_slug"],
                    "model_name": rec["model_name"],
                    "seed": rec["seed"],
                    "fraction": rec["fraction"],
                    "subset_seed": rec["subset_seed"],
                    "method": rec["method"],
                    "weighting_scheme": fit.get("weighting_scheme"),
                    "lambda": fit.get("shrinkage_lambda"),
                    "class_id": cls,
                    "temperature": float(temp),
                    "log_temperature": float(np.log(max(float(temp), 1e-12))),
                    "class_count": count,
                    "is_minority_class": cls in minority,
                    "is_rare_class": bool(count <= max(1, int(np.median(counts[counts > 0])) if np.any(counts > 0) else 1)),
                }
            )
    return pd.DataFrame(rows)


def build_stability_summary(metrics_df: pd.DataFrame, param_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    if metrics_df.empty:
        return pd.DataFrame(rows)
    available = discover_metric_columns(metrics_df, ["test_minority_risk_at_cov_", "test_risk_at_cov_", "delta_vs_global__test_minority_risk_at_cov_"])
    minority_cols = available.get("test_minority_risk_at_cov_", [])
    target_minority_col = minority_cols[-1] if minority_cols else None
    for keys, group in metrics_df.groupby(["dataset_slug", "model_name", "seed", "fraction", "method"], dropna=False):
        row: Dict[str, Any] = {
            "dataset_slug": keys[0],
            "model_name": keys[1],
            "seed": keys[2],
            "fraction": keys[3],
            "method": keys[4],
            "n_subsets": int(group["subset_seed"].nunique()) if "subset_seed" in group.columns else len(group),
        }
        for col in ["test_nll", "test_ece", "test_aurc", "test_risk_at_cov_0.90", "test_minority_risk_at_cov_0.90"]:
            if col in group.columns:
                row[f"{col}_mean"] = float(group[col].mean())
                row[f"{col}_std"] = float(group[col].std(ddof=0))
        if target_minority_col and target_minority_col in group.columns:
            row["minority_metric_column"] = target_minority_col
            row["minority_metric_mean"] = float(group[target_minority_col].mean())
            row["minority_metric_std"] = float(group[target_minority_col].std(ddof=0))
        if not param_df.empty:
            mask = (
                (param_df["dataset_slug"] == keys[0])
                & (param_df["model_name"] == keys[1])
                & (param_df["seed"] == keys[2])
                & (param_df["fraction"] == keys[3])
                & (param_df["method"] == keys[4])
            )
            subset_param = param_df[mask]
            if not subset_param.empty:
                row["temperature_std_mean"] = float(subset_param.groupby("class_id")["temperature"].std(ddof=0).fillna(0.0).mean())
                rare = subset_param[subset_param["is_minority_class"]]
                if not rare.empty:
                    row["minority_temperature_std_mean"] = float(rare.groupby("class_id")["temperature"].std(ddof=0).fillna(0.0).mean())
        rows.append(row)
    return pd.DataFrame(rows)


def build_regime_map(metrics_df: pd.DataFrame) -> pd.DataFrame:
    if metrics_df.empty:
        return pd.DataFrame()
    risk_cols = discover_metric_columns(metrics_df, ["test_minority_risk_at_cov_", "test_risk_at_cov_"]).get("test_minority_risk_at_cov_", [])
    minority_col = risk_cols[-1] if risk_cols else None
    rows: List[Dict[str, Any]] = []
    for keys, group in metrics_df.groupby(["dataset_slug", "model_name", "seed", "fraction"], dropna=False):
        unreg = group[group["method"] == "classwise_temperature_scaling"]
        pooled = group[group["method"] == "shrinkage_classwise_scaling"]
        freq = group[group["method"] == "frequency_aware_shrinkage"]
        global_ts = group[group["method"] == "global_temperature_scaling"]
        if unreg.empty or pooled.empty or global_ts.empty:
            continue
        u = unreg.iloc[0]
        p = pooled.iloc[0]
        g = global_ts.iloc[0]
        f = freq.iloc[0] if not freq.empty else p
        row = {
            "dataset_slug": keys[0],
            "model_name": keys[1],
            "seed": keys[2],
            "fraction": keys[3],
            "unreg_test_nll": u.get("test_nll"),
            "pooled_test_nll": p.get("test_nll"),
            "global_test_nll": g.get("test_nll"),
            "freq_test_nll": f.get("test_nll"),
            "unreg_delta_nll_vs_global": u.get("delta_vs_global__test_nll"),
            "pooled_delta_nll_vs_global": p.get("delta_vs_global__test_nll"),
            "freq_delta_nll_vs_global": f.get("delta_vs_global__test_nll"),
            "unreg_lambda": u.get("lambda"),
            "pooled_lambda": p.get("lambda"),
            "freq_lambda": f.get("lambda"),
            "freq_weighting_scheme": f.get("weighting_scheme"),
        }
        if minority_col and minority_col in group.columns:
            row["minority_metric_column"] = minority_col
            row["unreg_minority_metric"] = u.get(minority_col)
            row["pooled_minority_metric"] = p.get(minority_col)
            row["global_minority_metric"] = g.get(minority_col)
            row["freq_minority_metric"] = f.get(minority_col)
            row["unreg_minority_delta_vs_global"] = (
                None if pd.isna(u.get(minority_col)) or pd.isna(g.get(minority_col)) else float(u.get(minority_col) - g.get(minority_col))
            )
            row["pooled_minority_delta_vs_global"] = (
                None if pd.isna(p.get(minority_col)) or pd.isna(g.get(minority_col)) else float(p.get(minority_col) - g.get(minority_col))
            )
        rows.append(row)
    return pd.DataFrame(rows)


def maybe_make_research_seeds(regime_df: pd.DataFrame, stability_df: pd.DataFrame, config: AblationConfig) -> List[Dict[str, Any]]:
    if regime_df.empty:
        return []
    seeds: List[Dict[str, Any]] = []
    stability_lookup = None
    if not stability_df.empty:
        stability_lookup = stability_df.set_index(["dataset_slug", "model_name", "seed", "fraction", "method"])
    for _, row in regime_df.iterrows():
        unreg_gap = row.get("unreg_delta_nll_vs_global")
        pooled_gap = row.get("pooled_delta_nll_vs_global")
        minority_gap = row.get("unreg_minority_delta_vs_global")
        if unreg_gap is None or pooled_gap is None or pd.isna(unreg_gap) or pd.isna(pooled_gap):
            continue
        if float(unreg_gap) <= config.overfit_nll_gap_threshold:
            continue
        if float(pooled_gap) >= 0.0:
            continue
        if minority_gap is None or pd.isna(minority_gap) or float(minority_gap) <= config.minority_risk_gap_threshold:
            continue
        unreg_var = None
        pooled_var = None
        if stability_lookup is not None:
            key_base = (row["dataset_slug"], row["model_name"], row["seed"], row["fraction"])
            try:
                unreg_var = stability_lookup.loc[key_base + ("classwise_temperature_scaling",), "minority_temperature_std_mean"]
            except Exception:
                unreg_var = None
            try:
                pooled_var = stability_lookup.loc[key_base + ("shrinkage_classwise_scaling",), "minority_temperature_std_mean"]
            except Exception:
                pooled_var = None
        if unreg_var is None or pooled_var is None or pd.isna(unreg_var) or pd.isna(pooled_var):
            variance_ratio = None
        else:
            variance_ratio = float(unreg_var / max(float(pooled_var), 1e-12))
        if variance_ratio is not None and variance_ratio < config.variance_ratio_threshold:
            continue
        dataset_slug = row["dataset_slug"]
        fraction = row["fraction"]
        seeds.append(
            {
                "title": f"Unregularized classwise scaling destabilizes rare classes at fraction={fraction:g} on {dataset_slug}",
                "summary": "As the calibration subset shrinks, unregularized predicted-class temperature scaling overfits relative to global temperature scaling, while pooled shrinkage remains better on both overall NLL and minority selective risk.",
                "seed_type": "sample_complexity_failure_mode",
                "trigger": {
                    "dataset_slug": dataset_slug,
                    "model_name": row["model_name"],
                    "seed": int(row["seed"]),
                    "fraction": float(fraction),
                    "unreg_delta_nll_vs_global": float(unreg_gap),
                    "pooled_delta_nll_vs_global": float(pooled_gap),
                    "unreg_minority_delta_vs_global": None if pd.isna(minority_gap) else float(minority_gap),
                    "variance_ratio_unreg_vs_pooled": variance_ratio,
                    "freq_weighting_scheme": row.get("freq_weighting_scheme"),
                    "freq_lambda": row.get("freq_lambda"),
                },
                "follow_up_questions": [
                    "Does the failure threshold depend more on the number of minority classes or the smallest predicted-class count?",
                    "Would tying temperatures across low-count predicted classes recover the same gains with fewer degrees of freedom?",
                    "Can we predict the break point from class-count concentration before fitting the calibrator?",
                ],
                "tags": ["calibration", "sample-complexity", "minority-classes", "overfitting", "temperature-scaling"],
                "confidence": 0.73 if variance_ratio is not None else 0.62,
                "evidence_paths": [
                    "results.json",
                    "tables/regime_map.csv",
                    "tables/stability_summary.csv",
                    "tables/ablation_metrics.csv",
                    "tables/parameter_variance.csv",
                ],
            }
        )
    unique: List[Dict[str, Any]] = []
    seen = set()
    for seed in seeds:
        key = (seed["trigger"]["dataset_slug"], seed["trigger"]["model_name"], seed["trigger"]["seed"], seed["trigger"]["fraction"])
        if key not in seen:
            unique.append(seed)
            seen.add(key)
    return unique


def plot_fraction_curves(metrics_df: pd.DataFrame, config: AblationConfig) -> List[str]:
    paths: List[str] = []
    if metrics_df.empty:
        return paths
    available = discover_metric_columns(metrics_df, ["test_risk_at_cov_", "test_minority_risk_at_cov_"])
    risk_cols = available.get("test_risk_at_cov_", [])
    minority_cols = available.get("test_minority_risk_at_cov_", [])
    target_risk_col = "test_risk_at_cov_0.90" if "test_risk_at_cov_0.90" in metrics_df.columns else (risk_cols[-1] if risk_cols else None)
    target_minority_col = (
        "test_minority_risk_at_cov_0.90"
        if "test_minority_risk_at_cov_0.90" in metrics_df.columns
        else (minority_cols[-1] if minority_cols else None)
    )
    grouped_items = list(metrics_df.groupby(["dataset_slug", "model_name", "seed"], dropna=False))
    grouped_items = grouped_items[: config.plot_max_datasets]
    for keys, group in grouped_items:
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
        plotted = False
        for method_name, method_group in group.groupby("method", dropna=False):
            method_group = method_group.sort_values("fraction")
            axes[0].plot(method_group["fraction"], method_group["test_nll"], marker="o", label=method_name)
            plotted = True
            if target_minority_col and target_minority_col in method_group.columns:
                axes[1].plot(method_group["fraction"], method_group[target_minority_col], marker="o", label=method_name)
        if not plotted:
            plt.close(fig)
            continue
        axes[0].set_title("Test NLL vs calibration fraction")
        axes[0].set_xlabel("Calibration fraction")
        axes[0].set_ylabel("Test NLL")
        axes[0].grid(True, alpha=0.3)
        if target_minority_col:
            axes[1].set_title(f"{target_minority_col} vs fraction")
            axes[1].set_ylabel(target_minority_col)
        else:
            axes[1].set_title("Minority metric unavailable")
            axes[1].set_ylabel("Metric")
        axes[1].set_xlabel("Calibration fraction")
        axes[1].grid(True, alpha=0.3)
        axes[1].legend(fontsize=8)
        axes[0].legend(fontsize=8)
        fig.suptitle(f"{keys[0]} | {keys[1]} | seed={keys[2]}")
        fig.tight_layout()
        out = PLOTS_DIR / f"{sanitize_name(keys[0])}__{sanitize_name(keys[1])}__seed{keys[2]}__fraction_ablation.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=160)
        plt.close(fig)
        paths.append(str(out.relative_to(ROOT)))
    return paths


def plot_lambda_sweep(candidates_df: pd.DataFrame, config: AblationConfig) -> List[str]:
    paths: List[str] = []
    if candidates_df.empty:
        return paths
    cols = discover_metric_columns(candidates_df, ["test_minority_risk_at_cov_", "test_risk_at_cov_"])
    risk_col = "test_risk_at_cov_0.90" if "test_risk_at_cov_0.90" in candidates_df.columns else (cols.get("test_risk_at_cov_", [None])[-1] if cols.get("test_risk_at_cov_") else None)
    minority_col = (
        "test_minority_risk_at_cov_0.90"
        if "test_minority_risk_at_cov_0.90" in candidates_df.columns
        else (cols.get("test_minority_risk_at_cov_", [None])[-1] if cols.get("test_minority_risk_at_cov_") else None)
    )
    grouped_items = list(candidates_df.groupby(["dataset_slug", "model_name", "seed", "fraction"], dropna=False))
    grouped_items = grouped_items[: config.plot_max_datasets]
    for keys, group in grouped_items:
        if group["lambda"].nunique() <= 1:
            continue
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
        for scheme, sub in group.groupby("weighting_scheme", dropna=False):
            sub = sub.sort_values("lambda")
            axes[0].plot(sub["lambda"], sub["test_nll"], marker="o", label=str(scheme))
            ycol = minority_col if minority_col and minority_col in sub.columns else risk_col
            if ycol:
                axes[1].plot(sub["lambda"], sub[ycol], marker="o", label=str(scheme))
        axes[0].set_xscale("symlog", linthresh=1e-3)
        axes[1].set_xscale("symlog", linthresh=1e-3)
        axes[0].set_title("Test NLL vs lambda")
        axes[1].set_title((minority_col or risk_col or "metric") + " vs lambda")
        axes[0].set_xlabel("lambda")
        axes[1].set_xlabel("lambda")
        axes[0].set_ylabel("test_nll")
        axes[1].set_ylabel(minority_col or risk_col or "metric")
        axes[0].grid(True, alpha=0.3)
        axes[1].grid(True, alpha=0.3)
        axes[0].legend(fontsize=8)
        axes[1].legend(fontsize=8)
        fig.suptitle(f"{keys[0]} | {keys[1]} | seed={keys[2]} | fraction={keys[3]:g}")
        fig.tight_layout()
        out = PLOTS_DIR / f"{sanitize_name(keys[0])}__{sanitize_name(keys[1])}__seed{keys[2]}__frac{str(keys[3]).replace('.', 'p')}__lambda_sweep.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=160)
        plt.close(fig)
        paths.append(str(out.relative_to(ROOT)))
    return paths


def main() -> int:
    started = utc_now()
    config = AblationConfig()
    for directory in [TABLES_DIR, ARTIFACTS_DIR, PLOTS_DIR, CACHE_DIR]:
        directory.mkdir(parents=True, exist_ok=True)

    examples = build_examples()
    safe_print(f"Discovered {len(examples)} upstream prediction bundles.")
    if not examples:
        write_json(
            RESULTS_PATH,
            {
                "status": "error",
                "message": "No calibration/test prediction artifacts were found in task_02 or task_03.",
                "project_root": str(PROJECT_ROOT),
                "started_at": started,
                "finished_at": utc_now(),
                "environment": get_environment_info(),
                "runs": [],
                "errors": [],
            },
        )
        return 1

    upstream_summary = load_upstream_task04_summary()
    run_payloads: List[Dict[str, Any]] = []
    flat_rows: List[Dict[str, Any]] = []
    candidate_rows: List[Dict[str, Any]] = []
    param_records: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    total_jobs = len(examples) * len(config.fraction_grid) * len(config.subset_seeds)
    job_idx = 0

    for example in examples:
        run_name = example["run_name"]
        try:
            calib = load_split(example["calibration_path"])
            test = load_split(example["test_path"])
            calib_logits_full = np.asarray(calib["logits"], dtype=np.float64)
            calib_labels_full = np.asarray(calib["labels"], dtype=int)
            test_logits = np.asarray(test["logits"], dtype=np.float64)
            test_labels = np.asarray(test["labels"], dtype=int)
            if calib_logits_full.ndim != 2 or test_logits.ndim != 2:
                raise ValueError(f"Expected 2D logits for {run_name}")
            if calib_logits_full.shape[1] != test_logits.shape[1]:
                raise ValueError(f"Mismatched class dimensions for {run_name}: {calib_logits_full.shape[1]} vs {test_logits.shape[1]}")
            for fraction in config.fraction_grid:
                for subset_seed in config.subset_seeds:
                    job_idx += 1
                    safe_print(f"[{job_idx}/{total_jobs}] {run_name} | fraction={fraction:g} | subset_seed={subset_seed}")
                    subset_idx = select_stratified_subset(calib_labels_full, fraction, seed=int(example["seed"]) * 1000 + int(subset_seed))
                    calib_logits = calib_logits_full[subset_idx]
                    calib_labels = calib_labels_full[subset_idx]
                    methods = fit_ablation_methods(calib_logits, calib_labels, test_logits, test_labels, config)
                    candidate_table = methods.pop("_candidate_table", {"rows": []})
                    for method_name, payload in methods.items():
                        run_dir = ARTIFACTS_DIR / sanitize_name(run_name) / f"fraction_{str(fraction).replace('.', 'p')}" / f"subset_seed_{subset_seed}" / sanitize_name(method_name)
                        run_dir.mkdir(parents=True, exist_ok=True)
                        fit_path = run_dir / "params.json"
                        metrics_path = run_dir / "metrics.json"
                        curve_path = run_dir / "risk_coverage_curve.csv"
                        write_json(fit_path, payload.get("fit", {}))
                        if isinstance(payload.get("curve"), pd.DataFrame):
                            payload["curve"].to_csv(curve_path, index=False)
                        write_json(
                            metrics_path,
                            {
                                "calibration_metrics": payload.get("calibration_metrics", {}),
                                "test_metrics": payload.get("test_metrics", {}),
                                "minority_classes": payload.get("minority_classes", []),
                                "class_counts_calibration": payload.get("class_counts_calibration"),
                                "class_counts_test": payload.get("class_counts_test"),
                            },
                        )
                        base_row = {
                            "run_name": run_name,
                            "source_task": example["source_task"],
                            "dataset_slug": example["dataset_slug"],
                            "dataset_name": example["dataset_name"],
                            "data_id": example["data_id"],
                            "model_name": example["model_name"],
                            "model_family": example["model_family"],
                            "seed": int(example["seed"]),
                            "fraction": float(fraction),
                            "subset_seed": int(subset_seed),
                            "n_classes": int(calib_logits.shape[1]),
                            "calibration_size": int(len(subset_idx)),
                            "full_calibration_size": int(len(calib_labels_full)),
                            "test_size": int(len(test_labels)),
                            "calibration_path": str(example["calibration_path"]),
                            "test_path": str(example["test_path"]),
                            "calibration_schema": calib.get("keys", calib.get("columns")),
                            "test_schema": test.get("keys", test.get("columns")),
                            "artifact_params_path": str(fit_path.relative_to(ROOT)),
                            "artifact_metrics_path": str(metrics_path.relative_to(ROOT)),
                            "artifact_curve_path": str(curve_path.relative_to(ROOT)),
                        }
                        flat = flatten_method_row(base_row, payload)
                        flat_rows.append(flat)
                        param_records.append(flat)
                    for row in candidate_table.get("rows", []):
                        candidate_rows.append(
                            {
                                "run_name": run_name,
                                "dataset_slug": example["dataset_slug"],
                                "dataset_name": example["dataset_name"],
                                "model_name": example["model_name"],
                                "seed": int(example["seed"]),
                                "fraction": float(fraction),
                                "subset_seed": int(subset_seed),
                                "calibration_size": int(len(subset_idx)),
                                **row,
                            }
                        )
                    run_payloads.append(
                        {
                            "run_name": run_name,
                            "dataset_slug": example["dataset_slug"],
                            "model_name": example["model_name"],
                            "seed": int(example["seed"]),
                            "fraction": float(fraction),
                            "subset_seed": int(subset_seed),
                            "status": "ok",
                            "calibration_size": int(len(subset_idx)),
                            "full_calibration_size": int(len(calib_labels_full)),
                            "methods": {
                                method_name: {
                                    "fit": payload.get("fit", {}),
                                    "calibration_metrics": payload.get("calibration_metrics", {}),
                                    "test_metrics": payload.get("test_metrics", {}),
                                    "minority_classes": payload.get("minority_classes", []),
                                }
                                for method_name, payload in methods.items()
                            },
                        }
                    )
        except Exception as exc:
            tb = traceback.format_exc()
            safe_print(f"Failed on {run_name}: {type(exc).__name__}: {exc}")
            errors.append(
                {
                    "run_name": run_name,
                    "dataset_slug": example.get("dataset_slug"),
                    "model_name": example.get("model_name"),
                    "seed": example.get("seed"),
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": tb,
                }
            )
            run_payloads.append(
                {
                    "run_name": run_name,
                    "dataset_slug": example.get("dataset_slug"),
                    "model_name": example.get("model_name"),
                    "seed": example.get("seed"),
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    metrics_df = pd.DataFrame(flat_rows)
    metrics_df = merge_upstream_reference(metrics_df, upstream_summary)
    metrics_df = add_delta_columns(metrics_df)
    candidates_df = pd.DataFrame(candidate_rows)
    param_df = summarize_parameter_variance(flat_rows)
    stability_df = build_stability_summary(metrics_df, param_df)
    regime_df = build_regime_map(metrics_df)

    metrics_path = TABLES_DIR / "ablation_metrics.csv"
    candidates_path = TABLES_DIR / "candidate_sweep.csv"
    params_path = TABLES_DIR / "parameter_variance.csv"
    stability_path = TABLES_DIR / "stability_summary.csv"
    regime_path = TABLES_DIR / "regime_map.csv"
    if not metrics_df.empty:
        metrics_df.to_csv(metrics_path, index=False)
    if not candidates_df.empty:
        candidates_df.to_csv(candidates_path, index=False)
    if not param_df.empty:
        param_df.to_csv(params_path, index=False)
    if not stability_df.empty:
        stability_df.to_csv(stability_path, index=False)
    if not regime_df.empty:
        regime_df.to_csv(regime_path, index=False)

    fraction_plots = plot_fraction_curves(metrics_df, config)
    lambda_plots = plot_lambda_sweep(candidates_df, config)

    research_seeds = maybe_make_research_seeds(regime_df, stability_df, config)
    if len(research_seeds) == 1:
        write_json(RESEARCH_SEED_PATH, research_seeds[0])
    elif len(research_seeds) > 1:
        write_json(RESEARCH_SEEDS_PATH, research_seeds)

    aggregate: Dict[str, Any] = {
        "n_examples": len(examples),
        "n_jobs": total_jobs,
        "n_successful_jobs": int(sum(1 for run in run_payloads if run.get("status") == "ok")),
        "n_failed_jobs": int(sum(1 for run in run_payloads if run.get("status") == "error")),
        "datasets": sorted(metrics_df["dataset_slug"].dropna().unique().tolist()) if not metrics_df.empty else [],
        "models": sorted(metrics_df["model_name"].dropna().unique().tolist()) if not metrics_df.empty else [],
        "fractions": sorted(metrics_df["fraction"].dropna().unique().tolist()) if not metrics_df.empty else list(config.fraction_grid),
        "subset_seeds": list(config.subset_seeds),
        "methods": sorted(metrics_df["method"].dropna().unique().tolist()) if not metrics_df.empty else [],
        "table_paths": {
            "ablation_metrics": str(metrics_path.relative_to(ROOT)) if metrics_path.exists() else None,
            "candidate_sweep": str(candidates_path.relative_to(ROOT)) if candidates_path.exists() else None,
            "parameter_variance": str(params_path.relative_to(ROOT)) if params_path.exists() else None,
            "stability_summary": str(stability_path.relative_to(ROOT)) if stability_path.exists() else None,
            "regime_map": str(regime_path.relative_to(ROOT)) if regime_path.exists() else None,
        },
        "plot_paths": {
            "fraction_plots": fraction_plots,
            "lambda_plots": lambda_plots,
        },
        "discovered_metric_columns": discover_metric_columns(
            metrics_df,
            [
                "test_risk_at_cov_",
                "test_coverage_at_risk_",
                "test_accuracy_at_cov_",
                "test_minority_risk_at_cov_",
                "test_macro_selective_risk_at_cov_",
                "delta_vs_global__",
                "delta_vs_full_calibration__",
            ],
        )
        if not metrics_df.empty
        else {},
    }
    if not metrics_df.empty:
        for col in ["test_nll", "test_ece", "test_aurc"]:
            if col in metrics_df.columns:
                aggregate[f"mean_{col}_by_method_fraction"] = (
                    metrics_df.groupby(["method", "fraction"], dropna=False)[col].mean().reset_index().to_dict(orient="records")
                )
    if not regime_df.empty:
        aggregate["overfit_cases_unregularized_vs_global"] = int(
            np.sum(pd.to_numeric(regime_df.get("unreg_delta_nll_vs_global"), errors="coerce") > config.overfit_nll_gap_threshold)
        )
        aggregate["pooled_useful_cases_vs_global"] = int(
            np.sum(pd.to_numeric(regime_df.get("pooled_delta_nll_vs_global"), errors="coerce") < 0.0)
        )

    results_payload = {
        "status": "success" if not errors else ("partial_success" if not metrics_df.empty else "error"),
        "started_at": started,
        "finished_at": utc_now(),
        "project_root": str(PROJECT_ROOT),
        "environment": get_environment_info(),
        "config": config.__dict__,
        "aggregate": aggregate,
        "runs": run_payloads,
        "errors": errors,
    }
    if research_seeds:
        results_payload["research_seeds"] = research_seeds
    write_json(RESULTS_PATH, results_payload)
    safe_print(f"Wrote {RESULTS_PATH.name}")
    return 0 if not metrics_df.empty else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)