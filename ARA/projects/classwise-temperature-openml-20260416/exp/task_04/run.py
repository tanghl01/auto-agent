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
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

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
RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = ROOT / "research_seeds.json"
ARTIFACTS_OUT = ROOT / "artifacts"
PARAMS_OUT = ROOT / "fitted_params"
CURVES_OUT = ROOT / "curves"
TABLES_OUT = ROOT / "tables"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sanitize_name(text: str) -> str:
    value = str(text)
    chars: List[str] = []
    for ch in value:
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


def discover_metric_columns(df: pd.DataFrame, prefixes: Sequence[str]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for prefix in prefixes:
        cols = [col for col in df.columns if str(col).startswith(prefix)]
        out[prefix] = sorted(cols)
    return out


def find_best_python_executable() -> str:
    candidates = [
        Path(sys.executable),
        Path("/usr/bin/python3"),
        Path("/bin/python3"),
    ]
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
    cuda_available = bool(torch.cuda.is_available())
    info: Dict[str, Any] = {
        "python_executable": find_best_python_executable(),
        "python_version": sys.version,
        "project_root": str(PROJECT_ROOT),
        "cwd": str(Path.cwd()),
        "started_at": utc_now(),
        "package_versions": package_versions,
        "cuda_available": cuda_available,
    }
    if cuda_available:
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
class BenchmarkConfig:
    lambda_grid: Tuple[float, ...] = (0.0, 0.01, 0.1, 1.0, 10.0)
    weighting_schemes: Tuple[str, ...] = ("uniform", "sqrt_freq", "inverse_freq")
    ece_bins: int = 15
    threshold_grid_size: int = 401
    minority_fraction: float = 0.25
    min_minority_classes: int = 1
    max_iters: int = 300
    learning_rate: float = 0.05
    tolerance: float = 1e-7
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


def find_files(root: Path, pattern: str) -> List[Path]:
    if not root.exists():
        return []
    return sorted(root.rglob(pattern))


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def softmax_np(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 2:
        raise ValueError(f"Expected 2D array, got shape {x.shape}")
    shifted = x - x.max(axis=1, keepdims=True)
    exp_x = np.exp(shifted)
    denom = exp_x.sum(axis=1, keepdims=True)
    denom = np.clip(denom, 1e-12, None)
    return exp_x / denom


def probabilities_to_logits(probabilities: np.ndarray) -> np.ndarray:
    probs = np.asarray(probabilities, dtype=np.float64)
    probs = np.clip(probs, 1e-12, 1.0)
    probs = probs / np.clip(probs.sum(axis=1, keepdims=True), 1e-12, None)
    return np.log(probs)


def normalize_probabilities(probabilities: np.ndarray) -> np.ndarray:
    probs = np.asarray(probabilities, dtype=np.float64)
    probs = np.clip(probs, 1e-12, None)
    return probs / np.clip(probs.sum(axis=1, keepdims=True), 1e-12, None)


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
    for candidate in ["logits", "scores", "raw_scores", "decision_function"]:
        if candidate in key_map:
            logits_key = key_map[candidate]
            break
    labels = np.asarray(data[y_key]).astype(int)
    probabilities = None
    logits = None
    if probs_key is not None:
        probabilities = normalize_probabilities(np.asarray(data[probs_key]))
    if logits_key is not None:
        logits = np.asarray(data[logits_key], dtype=np.float64)
    if probabilities is None and logits is None:
        raise KeyError(f"Could not find probabilities or logits in {path}; available keys={keys}")
    if logits is None:
        logits = probabilities_to_logits(probabilities)
    if probabilities is None:
        probabilities = softmax_np(logits)
    return {
        "labels": labels,
        "probabilities": probabilities,
        "logits": logits,
        "keys": keys,
    }


def load_csv_predictions(path: Path) -> Dict[str, Any]:
    header = pd.read_csv(path, nrows=0)
    columns = list(header.columns)
    lower_map = {col.lower(): col for col in columns}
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
    probabilities = None
    logits = None
    if prob_cols:
        probabilities = normalize_probabilities(df[prob_cols].to_numpy(dtype=np.float64))
    if logit_cols:
        logits = df[logit_cols].to_numpy(dtype=np.float64)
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


def build_examples() -> List[Dict[str, Any]]:
    examples: List[Dict[str, Any]] = []

    task02_results_path = UPSTREAM_TASK02 / "results.json"
    if task02_results_path.exists():
        payload = read_json(task02_results_path)
        for run in payload.get("runs", []):
            artifacts = run.get("artifacts", {})
            splits = artifacts.get("splits", {})
            calibration = splits.get("calibration", {}).get("path")
            test = splits.get("test", {}).get("path")
            if not calibration or not test:
                continue
            train = splits.get("train", {}).get("path")
            example = {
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
                "train_path": Path(train) if train else None,
                "metadata_path": Path(artifacts.get("model_path")).parent / "metadata.json" if artifacts.get("model_path") else None,
                "run_name": f"{sanitize_name(run.get('dataset_slug'))}__{sanitize_name(run.get('model_name'))}__seed{run.get('seed', 0)}",
            }
            examples.append(example)

    task03_results_path = UPSTREAM_TASK03 / "results.json"
    if task03_results_path.exists():
        payload = read_json(task03_results_path)
        for run in payload.get("runs", []):
            calibration = run.get("calibration_predictions_path")
            test = run.get("test_predictions_path")
            if not calibration or not test:
                continue
            train = run.get("train_predictions_path")
            example = {
                "source_task": "task_03",
                "dataset_slug": run.get("dataset_slug"),
                "dataset_name": run.get("dataset_name", run.get("dataset_slug")),
                "data_id": run.get("data_id"),
                "model_name": run.get("model_name"),
                "model_family": "neural",
                "seed": run.get("seed", 0),
                "n_classes": run.get("n_classes"),
                "class_names": None,
                "calibration_path": (UPSTREAM_TASK03 / calibration) if not str(calibration).startswith("/") else Path(calibration),
                "test_path": (UPSTREAM_TASK03 / test) if not str(test).startswith("/") else Path(test),
                "train_path": (UPSTREAM_TASK03 / train) if train and not str(train).startswith("/") else (Path(train) if train else None),
                "metadata_path": (UPSTREAM_TASK03 / run.get("output_dir", "") / "summary.json") if run.get("output_dir") else None,
                "run_name": run.get("run_name") or f"{sanitize_name(run.get('dataset_slug'))}__{sanitize_name(run.get('model_name'))}__seed{run.get('seed', 0)}",
            }
            examples.append(example)

    examples = [ex for ex in examples if ex["calibration_path"].exists() and ex["test_path"].exists()]
    examples.sort(key=lambda ex: (str(ex["dataset_slug"]), str(ex["model_name"]), int(ex["seed"])))
    return examples


def load_split(path: Path) -> Dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".npz":
        return load_npz_split(path)
    if suffix == ".csv":
        return load_csv_predictions(path)
    raise ValueError(f"Unsupported split file format: {path}")


def compute_class_frequencies(labels: np.ndarray, n_classes: int) -> np.ndarray:
    counts = np.bincount(labels.astype(int), minlength=n_classes)
    return counts.astype(np.int64)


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
        if not np.any(mask):
            continue
        ece += (mask.sum() / total) * abs(acc[mask].mean() - conf[mask].mean())
    return float(ece)


def class_conditional_ece(probabilities: np.ndarray, labels: np.ndarray, n_bins: int, n_classes: int) -> Dict[str, Any]:
    per_class: Dict[str, float] = {}
    values: List[float] = []
    preds = probabilities.argmax(axis=1)
    conf = probabilities.max(axis=1)
    correct = (preds == labels).astype(np.float64)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    for cls in range(n_classes):
        mask_cls = preds == cls
        if not np.any(mask_cls):
            continue
        total = float(mask_cls.sum())
        cls_ece = 0.0
        cls_conf = conf[mask_cls]
        cls_correct = correct[mask_cls]
        for i in range(n_bins):
            lo = edges[i]
            hi = edges[i + 1]
            if i == n_bins - 1:
                mask = (cls_conf >= lo) & (cls_conf <= hi)
            else:
                mask = (cls_conf >= lo) & (cls_conf < hi)
            if not np.any(mask):
                continue
            cls_ece += (mask.sum() / total) * abs(cls_correct[mask].mean() - cls_conf[mask].mean())
        per_class[str(cls)] = float(cls_ece)
        values.append(float(cls_ece))
    return {
        "per_class": per_class,
        "macro": float(np.mean(values)) if values else None,
    }


def multiclass_brier(probabilities: np.ndarray, labels: np.ndarray, n_classes: int) -> float:
    probs = normalize_probabilities(probabilities)
    one_hot = np.eye(n_classes, dtype=np.float64)[labels.astype(int)]
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def negative_log_likelihood(probabilities: np.ndarray, labels: np.ndarray) -> float:
    probs = normalize_probabilities(probabilities)
    true_probs = probs[np.arange(len(labels)), labels.astype(int)]
    return float(-np.mean(np.log(np.clip(true_probs, 1e-12, 1.0))))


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
    correct = (preds == labels)
    thresholds = np.unique(np.concatenate(([0.0], np.quantile(conf, np.linspace(0.0, 1.0, threshold_grid_size)), [1.0])))
    rows: List[Dict[str, Any]] = []
    total = len(labels)
    minority_set = set(int(x) for x in minority_classes)
    for threshold in thresholds:
        sel = conf >= threshold
        coverage = float(sel.mean())
        selected = int(sel.sum())
        if selected == 0:
            row = {
                "threshold": float(threshold),
                "coverage": 0.0,
                "selected": 0,
                "selective_accuracy": None,
                "risk": None,
                "minority_coverage": None,
                "minority_selective_accuracy": None,
                "minority_risk": None,
                "macro_selective_risk": None,
            }
            for cls in range(len(counts)):
                row[f"per_class_coverage_{cls}"] = None
                row[f"per_class_selective_recall_{cls}"] = None
            rows.append(row)
            continue
        selected_correct = correct[sel]
        selective_accuracy = float(selected_correct.mean())
        risk = float(1.0 - selective_accuracy)
        row = {
            "threshold": float(threshold),
            "coverage": coverage,
            "selected": selected,
            "selective_accuracy": selective_accuracy,
            "risk": risk,
        }
        macro_risks: List[float] = []
        for cls in range(len(counts)):
            class_total = int(counts[cls])
            class_mask = labels == cls
            selected_class = sel & class_mask
            class_selected = int(selected_class.sum())
            per_class_coverage = (class_selected / class_total) if class_total > 0 else None
            row[f"per_class_coverage_{cls}"] = float(per_class_coverage) if per_class_coverage is not None else None
            if class_total > 0:
                row[f"per_class_selective_recall_{cls}"] = float(class_selected / class_total)
            else:
                row[f"per_class_selective_recall_{cls}"] = None
            if class_selected > 0:
                class_acc = float(np.mean(correct[selected_class]))
                macro_risks.append(1.0 - class_acc)
        row["macro_selective_risk"] = float(np.mean(macro_risks)) if macro_risks else None
        if minority_set:
            minority_truth = np.isin(labels, list(minority_set))
            minority_total = int(minority_truth.sum())
            minority_selected = sel & minority_truth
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
    if curve.empty:
        return curve
    return curve.sort_values(["coverage", "threshold"], ascending=[True, True], kind="stable").reset_index(drop=True)


def aurc_from_curve(curve: pd.DataFrame) -> Optional[float]:
    if curve.empty:
        return None
    valid = curve.dropna(subset=["coverage", "risk"])
    if valid.empty or len(valid) < 2:
        return None
    x = valid["coverage"].to_numpy(dtype=np.float64)
    y = valid["risk"].to_numpy(dtype=np.float64)
    order = np.argsort(x, kind="stable")
    x = x[order]
    y = y[order]
    return float(np.trapz(y, x))


def interpolate_metric_at_coverage(curve: pd.DataFrame, target_coverage: float, metric_col: str) -> Optional[float]:
    valid = curve.dropna(subset=["coverage", metric_col])
    if valid.empty:
        return None
    valid = valid.sort_values("coverage", kind="stable")
    x = valid["coverage"].to_numpy(dtype=np.float64)
    y = valid[metric_col].to_numpy(dtype=np.float64)
    if len(x) == 1:
        return float(y[0])
    target = float(np.clip(target_coverage, x.min(), x.max()))
    return float(np.interp(target, x, y))


def max_coverage_under_risk(curve: pd.DataFrame, target_risk: float) -> Optional[float]:
    valid = curve.dropna(subset=["coverage", "risk"])
    if valid.empty:
        return None
    ok = valid[valid["risk"] <= target_risk]
    if ok.empty:
        return None
    return float(ok["coverage"].max())


def summarize_curve(curve: pd.DataFrame) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "aurc": aurc_from_curve(curve),
    }
    for target_cov in [0.5, 0.8, 0.9, 0.95]:
        summary[f"accuracy_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "selective_accuracy")
        summary[f"risk_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "risk")
        summary[f"minority_risk_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "minority_risk")
        summary[f"macro_selective_risk_at_cov_{target_cov:.2f}"] = interpolate_metric_at_coverage(curve, target_cov, "macro_selective_risk")
    for target_risk in [0.05, 0.1, 0.2]:
        summary[f"coverage_at_risk_{target_risk:.2f}"] = max_coverage_under_risk(curve, target_risk)
    threshold_cols = discover_metric_columns(curve, ["threshold", "coverage", "risk", "per_class_coverage_", "per_class_selective_recall_"])
    summary["discovered_curve_columns"] = threshold_cols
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


def apply_global_temperature(logits: np.ndarray, log_temperature: np.ndarray) -> np.ndarray:
    temperature = float(np.exp(np.asarray(log_temperature, dtype=np.float64).reshape(-1)[0]))
    return softmax_np(logits / max(temperature, 1e-6))


def apply_classwise_temperature(logits: np.ndarray, predicted_classes: np.ndarray, log_temperatures: np.ndarray) -> np.ndarray:
    temps = np.exp(np.asarray(log_temperatures, dtype=np.float64).reshape(-1))
    sample_temps = temps[predicted_classes.astype(int)]
    scaled = logits / np.clip(sample_temps[:, None], 1e-6, None)
    return softmax_np(scaled)


def fit_global_temperature(logits: np.ndarray, labels: np.ndarray, config: BenchmarkConfig) -> Dict[str, Any]:
    device = config.device
    logits_t = make_tensor(logits, device)
    labels_t = make_tensor(labels.astype(np.int64), device, dtype=torch.long)
    log_t = torch.zeros(1, device=device, requires_grad=True)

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
        log_t = torch.zeros(1, device=device)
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
    if scheme == "uniform":
        weights[present] = 1.0
    elif scheme == "sqrt_freq":
        weights[present] = np.sqrt(counts[present] / np.maximum(counts[present].mean(), 1.0))
    elif scheme == "inverse_freq":
        weights[present] = np.maximum(counts[present].mean(), 1.0) / counts[present]
    else:
        raise ValueError(f"Unknown weighting scheme: {scheme}")
    weights[~present] = 0.0
    return weights


def fit_classwise_temperature(
    logits: np.ndarray,
    labels: np.ndarray,
    config: BenchmarkConfig,
    shrinkage_lambda: float,
    weighting_scheme: str,
    anchor_log_temperature: float,
) -> Dict[str, Any]:
    n_classes = logits.shape[1]
    preds = logits.argmax(axis=1).astype(int)
    counts = compute_class_frequencies(preds, n_classes)
    device = config.device
    logits_t = make_tensor(logits, device)
    labels_t = make_tensor(labels.astype(np.int64), device, dtype=torch.long)
    preds_t = make_tensor(preds.astype(np.int64), device, dtype=torch.long)
    weights_np = classwise_weights(counts, weighting_scheme)
    weights_t = make_tensor(weights_np, device)
    log_t = torch.full((n_classes,), float(anchor_log_temperature), device=device, requires_grad=True)
    anchor_t = torch.full((n_classes,), float(anchor_log_temperature), device=device)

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
        log_t = torch.full((n_classes,), float(anchor_log_temperature), device=device)
    return {
        "status": status,
        "error": error,
        "optimization_steps": steps,
        "calibration_loss": loss,
        "shrinkage_lambda": float(shrinkage_lambda),
        "weighting_scheme": weighting_scheme,
        "anchor_log_temperature": float(anchor_log_temperature),
        "log_temperatures": log_t.detach().cpu().numpy(),
        "temperatures": np.exp(log_t.detach().cpu().numpy()),
        "predicted_class_counts": counts,
    }


def evaluate_candidate(
    candidate_name: str,
    probabilities: np.ndarray,
    labels: np.ndarray,
    counts: np.ndarray,
    minority_classes: Sequence[int],
    config: BenchmarkConfig,
) -> Dict[str, Any]:
    calibration = global_metrics(probabilities, labels, probabilities.shape[1], config.ece_bins)
    curve = selective_curves(probabilities, labels, counts, minority_classes, config.threshold_grid_size)
    selective_summary = summarize_curve(curve)
    objective = calibration["nll"]
    if selective_summary.get("aurc") is not None:
        objective += 0.05 * float(selective_summary["aurc"])
    return {
        "candidate_name": candidate_name,
        "probabilities": probabilities,
        "curve": curve,
        "metrics": {
            **calibration,
            **selective_summary,
        },
        "selection_objective": float(objective),
    }


def select_best_candidate(candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    ranked = sorted(
        candidates,
        key=lambda item: (
            float("inf") if item["selection_objective"] is None else item["selection_objective"],
            item["candidate_name"],
        ),
    )
    return ranked[0]


def fit_all_methods(
    calib_logits: np.ndarray,
    calib_labels: np.ndarray,
    test_logits: np.ndarray,
    test_labels: np.ndarray,
    config: BenchmarkConfig,
) -> Dict[str, Dict[str, Any]]:
    n_classes = calib_logits.shape[1]
    calib_counts = compute_class_frequencies(calib_labels, n_classes)
    test_counts = compute_class_frequencies(test_labels, n_classes)
    minority_classes = determine_minority_classes(calib_counts, config.minority_fraction, config.min_minority_classes)

    results: Dict[str, Dict[str, Any]] = {}

    raw_calib_probs = softmax_np(calib_logits)
    raw_test_probs = softmax_np(test_logits)
    raw_curve = selective_curves(raw_test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
    results["raw_confidence"] = {
        "fit": {
            "method": "raw_confidence",
            "status": "ok",
            "error": None,
            "optimization_steps": 0,
        },
        "calibration_metrics": global_metrics(raw_calib_probs, calib_labels, n_classes, config.ece_bins),
        "test_metrics": {
            **global_metrics(raw_test_probs, test_labels, n_classes, config.ece_bins),
            **summarize_curve(raw_curve),
        },
        "curve": raw_curve,
        "minority_classes": minority_classes,
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    global_fit = fit_global_temperature(calib_logits, calib_labels, config)
    global_calib_probs = apply_global_temperature(calib_logits, np.array([global_fit["log_temperature"]]))
    global_test_probs = apply_global_temperature(test_logits, np.array([global_fit["log_temperature"]]))
    global_curve = selective_curves(global_test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
    results["global_temperature_scaling"] = {
        "fit": global_fit,
        "calibration_metrics": global_metrics(global_calib_probs, calib_labels, n_classes, config.ece_bins),
        "test_metrics": {
            **global_metrics(global_test_probs, test_labels, n_classes, config.ece_bins),
            **summarize_curve(global_curve),
        },
        "curve": global_curve,
        "minority_classes": minority_classes,
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    anchor_log_t = float(global_fit.get("log_temperature", 0.0))

    unreg_fit = fit_classwise_temperature(
        calib_logits,
        calib_labels,
        config,
        shrinkage_lambda=0.0,
        weighting_scheme="uniform",
        anchor_log_temperature=anchor_log_t,
    )
    calib_preds = calib_logits.argmax(axis=1)
    test_preds = test_logits.argmax(axis=1)
    unreg_calib_probs = apply_classwise_temperature(calib_logits, calib_preds, unreg_fit["log_temperatures"])
    unreg_test_probs = apply_classwise_temperature(test_logits, test_preds, unreg_fit["log_temperatures"])
    unreg_curve = selective_curves(unreg_test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
    results["classwise_temperature_scaling"] = {
        "fit": {
            **unreg_fit,
            "method": "classwise_temperature_scaling",
        },
        "calibration_metrics": global_metrics(unreg_calib_probs, calib_labels, n_classes, config.ece_bins),
        "test_metrics": {
            **global_metrics(unreg_test_probs, test_labels, n_classes, config.ece_bins),
            **summarize_curve(unreg_curve),
        },
        "curve": unreg_curve,
        "minority_classes": minority_classes,
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    shrinkage_candidates: List[Dict[str, Any]] = []
    for lam in config.lambda_grid:
        fit = fit_classwise_temperature(
            calib_logits,
            calib_labels,
            config,
            shrinkage_lambda=float(lam),
            weighting_scheme="uniform",
            anchor_log_temperature=anchor_log_t,
        )
        probs = apply_classwise_temperature(calib_logits, calib_preds, fit["log_temperatures"])
        candidate = evaluate_candidate(
            candidate_name=f"lambda={lam:g}",
            probabilities=probs,
            labels=calib_labels,
            counts=calib_counts,
            minority_classes=minority_classes,
            config=config,
        )
        candidate["fit"] = fit
        shrinkage_candidates.append(candidate)
    shrinkage_best = select_best_candidate(shrinkage_candidates)
    shrinkage_fit = shrinkage_best["fit"]
    shrinkage_test_probs = apply_classwise_temperature(test_logits, test_preds, shrinkage_fit["log_temperatures"])
    shrinkage_curve = selective_curves(shrinkage_test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
    results["shrinkage_classwise_scaling"] = {
        "fit": {
            **shrinkage_fit,
            "method": "shrinkage_classwise_scaling",
            "grid_search": [
                {
                    "candidate_name": item["candidate_name"],
                    "selection_objective": item["selection_objective"],
                    "metrics": item["metrics"],
                }
                for item in shrinkage_candidates
            ],
            "selected_candidate": shrinkage_best["candidate_name"],
        },
        "calibration_metrics": global_metrics(shrinkage_best["probabilities"], calib_labels, n_classes, config.ece_bins),
        "test_metrics": {
            **global_metrics(shrinkage_test_probs, test_labels, n_classes, config.ece_bins),
            **summarize_curve(shrinkage_curve),
        },
        "curve": shrinkage_curve,
        "minority_classes": minority_classes,
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    freq_candidates: List[Dict[str, Any]] = []
    for scheme in config.weighting_schemes:
        for lam in config.lambda_grid:
            fit = fit_classwise_temperature(
                calib_logits,
                calib_labels,
                config,
                shrinkage_lambda=float(lam),
                weighting_scheme=scheme,
                anchor_log_temperature=anchor_log_t,
            )
            probs = apply_classwise_temperature(calib_logits, calib_preds, fit["log_temperatures"])
            candidate = evaluate_candidate(
                candidate_name=f"scheme={scheme}__lambda={lam:g}",
                probabilities=probs,
                labels=calib_labels,
                counts=calib_counts,
                minority_classes=minority_classes,
                config=config,
            )
            candidate["fit"] = fit
            freq_candidates.append(candidate)
    freq_best = select_best_candidate(freq_candidates)
    freq_fit = freq_best["fit"]
    freq_test_probs = apply_classwise_temperature(test_logits, test_preds, freq_fit["log_temperatures"])
    freq_curve = selective_curves(freq_test_probs, test_labels, test_counts, minority_classes, config.threshold_grid_size)
    results["frequency_aware_shrinkage"] = {
        "fit": {
            **freq_fit,
            "method": "frequency_aware_shrinkage",
            "grid_search": [
                {
                    "candidate_name": item["candidate_name"],
                    "selection_objective": item["selection_objective"],
                    "metrics": item["metrics"],
                }
                for item in freq_candidates
            ],
            "selected_candidate": freq_best["candidate_name"],
        },
        "calibration_metrics": global_metrics(freq_best["probabilities"], calib_labels, n_classes, config.ece_bins),
        "test_metrics": {
            **global_metrics(freq_test_probs, test_labels, n_classes, config.ece_bins),
            **summarize_curve(freq_curve),
        },
        "curve": freq_curve,
        "minority_classes": minority_classes,
        "class_counts_calibration": calib_counts,
        "class_counts_test": test_counts,
    }

    return results


def flatten_metrics(base_info: Dict[str, Any], methods: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for method_name, payload in methods.items():
        row = dict(base_info)
        row["method"] = method_name
        fit = payload.get("fit", {})
        test_metrics = payload.get("test_metrics", {})
        calib_metrics = payload.get("calibration_metrics", {})
        row["fit_status"] = fit.get("status")
        row["fit_error"] = fit.get("error")
        row["optimization_steps"] = fit.get("optimization_steps")
        row["calibration_loss"] = fit.get("calibration_loss")
        for prefix, metric_dict in [("calib", calib_metrics), ("test", test_metrics)]:
            for key, value in metric_dict.items():
                if isinstance(value, dict):
                    if key == "class_conditional_ece":
                        macro_value = value.get("macro")
                        row[f"{prefix}_{key}_macro"] = macro_value
                    continue
                row[f"{prefix}_{key}"] = value
        rows.append(row)
    return rows


def save_method_artifacts(run_dir: Path, methods: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    saved: Dict[str, Dict[str, str]] = {}
    for method_name, payload in methods.items():
        method_dir = run_dir / sanitize_name(method_name)
        method_dir.mkdir(parents=True, exist_ok=True)
        fit_payload = payload.get("fit", {})
        fit_path = method_dir / "params.json"
        write_json(fit_path, fit_payload)
        curve = payload.get("curve")
        curve_path = method_dir / "risk_coverage_curve.csv"
        if isinstance(curve, pd.DataFrame):
            curve.to_csv(curve_path, index=False)
        metrics_path = method_dir / "metrics.json"
        metrics_payload = {
            "calibration_metrics": payload.get("calibration_metrics", {}),
            "test_metrics": payload.get("test_metrics", {}),
            "minority_classes": payload.get("minority_classes", []),
            "class_counts_calibration": payload.get("class_counts_calibration"),
            "class_counts_test": payload.get("class_counts_test"),
        }
        write_json(metrics_path, metrics_payload)
        saved[method_name] = {
            "params_path": str(fit_path.relative_to(ROOT)),
            "curve_path": str(curve_path.relative_to(ROOT)),
            "metrics_path": str(metrics_path.relative_to(ROOT)),
        }
    return saved


def plot_curves(run_id: str, methods: Dict[str, Dict[str, Any]]) -> Optional[str]:
    fig, ax = plt.subplots(figsize=(8, 5))
    plotted = False
    for method_name, payload in methods.items():
        curve = payload.get("curve")
        if not isinstance(curve, pd.DataFrame) or curve.empty:
            continue
        valid = curve.dropna(subset=["coverage", "risk"])
        if valid.empty:
            continue
        ax.plot(valid["coverage"], valid["risk"], label=method_name)
        plotted = True
    if not plotted:
        plt.close(fig)
        return None
    ax.set_xlabel("Coverage")
    ax.set_ylabel("Selective Risk")
    ax.set_title(run_id)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    out_path = CURVES_OUT / f"{sanitize_name(run_id)}__risk_coverage.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return str(out_path.relative_to(ROOT))


def maybe_make_research_seed(summary_df: pd.DataFrame) -> List[Dict[str, Any]]:
    if summary_df.empty:
        return []
    available = discover_metric_columns(summary_df, ["test_risk_at_cov_", "test_coverage_at_risk_", "test_accuracy_at_cov_", "test_minority_risk_at_cov_"])
    risk_cols = available.get("test_risk_at_cov_", [])
    if not risk_cols:
        return []
    seeds: List[Dict[str, Any]] = []
    target_col = risk_cols[-1]
    for run_keys, group in summary_df.groupby(["dataset_slug", "model_name", "seed"], dropna=False):
        raw = group[group["method"] == "raw_confidence"]
        freq = group[group["method"] == "frequency_aware_shrinkage"]
        if raw.empty or freq.empty:
            continue
        raw_row = raw.iloc[0]
        freq_row = freq.iloc[0]
        raw_metric = raw_row.get(target_col)
        freq_metric = freq_row.get(target_col)
        minority_col = "test_minority_risk_at_cov_0.90"
        if minority_col not in group.columns:
            candidate_cols = available.get("test_minority_risk_at_cov_", [])
            minority_col = candidate_cols[-1] if candidate_cols else None
        minority_raw = raw_row.get(minority_col) if minority_col else None
        minority_freq = freq_row.get(minority_col) if minority_col else None
        if raw_metric is None or freq_metric is None or pd.isna(raw_metric) or pd.isna(freq_metric):
            continue
        improvement = float(raw_metric - freq_metric)
        subgroup_reversal = False
        if minority_col and minority_raw is not None and minority_freq is not None and not pd.isna(minority_raw) and not pd.isna(minority_freq):
            subgroup_reversal = improvement > 0.02 and (float(minority_freq) - float(minority_raw)) > 0.05
        if subgroup_reversal:
            dataset_slug, model_name, seed = run_keys
            seeds.append(
                {
                    "title": f"Frequency-aware shrinkage improves global selective risk but hurts minority selective risk on {dataset_slug}",
                    "summary": "A frequency-aware shrinkage calibrator reduced overall selective risk at high coverage while increasing minority-class selective risk, suggesting a subgroup reversal.",
                    "seed_type": "subgroup_reversal",
                    "trigger": {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "seed": int(seed) if pd.notna(seed) else seed,
                        "global_metric_column": target_col,
                        "global_raw": float(raw_metric),
                        "global_frequency_aware": float(freq_metric),
                        "minority_metric_column": minority_col,
                        "minority_raw": float(minority_raw),
                        "minority_frequency_aware": float(minority_freq),
                    },
                    "follow_up_questions": [
                        "Does the reversal persist under alternative minority definitions?",
                        "Is the effect driven by predicted-class shrinkage or by confidence thresholding itself?",
                        "Would per-true-class regularization avoid this tradeoff?",
                    ],
                    "tags": ["calibration", "selective-classification", "minority-classes", "subgroup-reversal"],
                    "confidence": 0.64,
                    "evidence_paths": ["results.json", "tables/summary_metrics.csv"],
                }
            )
    return seeds


def main() -> int:
    started = utc_now()
    config = BenchmarkConfig()
    summary_rows: List[Dict[str, Any]] = []
    run_payloads: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for path in [ARTIFACTS_OUT, PARAMS_OUT, CURVES_OUT, TABLES_OUT]:
        path.mkdir(parents=True, exist_ok=True)

    examples = build_examples()
    safe_print(f"Discovered {len(examples)} model outputs to evaluate.")
    if not examples:
        payload = {
            "status": "error",
            "message": "No saved model outputs were found in sibling task directories.",
            "project_root": str(PROJECT_ROOT),
            "started_at": started,
            "finished_at": utc_now(),
            "environment": get_environment_info(),
            "runs": [],
            "errors": [],
        }
        write_json(RESULTS_PATH, payload)
        return 1

    for idx, example in enumerate(examples, start=1):
        run_id = example["run_name"]
        safe_print(f"[{idx}/{len(examples)}] Evaluating {run_id}")
        try:
            calib = load_split(example["calibration_path"])
            test = load_split(example["test_path"])
            calib_logits = np.asarray(calib["logits"], dtype=np.float64)
            test_logits = np.asarray(test["logits"], dtype=np.float64)
            calib_labels = np.asarray(calib["labels"], dtype=int)
            test_labels = np.asarray(test["labels"], dtype=int)
            if calib_logits.ndim != 2 or test_logits.ndim != 2:
                raise ValueError(f"Expected 2D logits for {run_id}")
            if calib_logits.shape[1] != test_logits.shape[1]:
                raise ValueError(f"Mismatched class dimensions for {run_id}: {calib_logits.shape[1]} vs {test_logits.shape[1]}")
            methods = fit_all_methods(calib_logits, calib_labels, test_logits, test_labels, config)
            run_dir = ARTIFACTS_OUT / sanitize_name(run_id)
            artifact_paths = save_method_artifacts(run_dir, methods)
            plot_path = plot_curves(run_id, methods)
            base_info = {
                "run_name": run_id,
                "source_task": example["source_task"],
                "dataset_slug": example["dataset_slug"],
                "dataset_name": example["dataset_name"],
                "data_id": example["data_id"],
                "model_name": example["model_name"],
                "model_family": example["model_family"],
                "seed": example["seed"],
                "n_classes": int(calib_logits.shape[1]),
                "calibration_path": str(example["calibration_path"]),
                "test_path": str(example["test_path"]),
                "calibration_schema": calib.get("keys", calib.get("columns")),
                "test_schema": test.get("keys", test.get("columns")),
                "calibration_metric_columns": calib.get("metric_columns"),
                "test_metric_columns": test.get("metric_columns"),
                "plot_path": plot_path,
            }
            summary_rows.extend(flatten_metrics(base_info, methods))
            run_payloads.append(
                {
                    **base_info,
                    "status": "ok",
                    "artifact_paths": artifact_paths,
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
            safe_print(f"Failed on {run_id}: {type(exc).__name__}: {exc}")
            errors.append(
                {
                    "run_name": run_id,
                    "dataset_slug": example.get("dataset_slug"),
                    "model_name": example.get("model_name"),
                    "seed": example.get("seed"),
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": tb,
                }
            )
            run_payloads.append(
                {
                    "run_name": run_id,
                    "dataset_slug": example.get("dataset_slug"),
                    "model_name": example.get("model_name"),
                    "seed": example.get("seed"),
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    summary_df = pd.DataFrame(summary_rows)
    summary_csv = TABLES_OUT / "summary_metrics.csv"
    if not summary_df.empty:
        summary_df.to_csv(summary_csv, index=False)

    curve_metric_columns = discover_metric_columns(summary_df, ["test_risk_at_cov_", "test_coverage_at_risk_", "test_accuracy_at_cov_", "test_minority_risk_at_cov_", "test_macro_selective_risk_at_cov_"]) if not summary_df.empty else {}
    aggregate: Dict[str, Any] = {
        "n_examples": len(examples),
        "n_successful_runs": int(sum(1 for run in run_payloads if run.get("status") == "ok")),
        "n_failed_runs": int(sum(1 for run in run_payloads if run.get("status") == "error")),
        "methods_evaluated": sorted(summary_df["method"].dropna().unique().tolist()) if not summary_df.empty else [],
        "datasets": sorted(summary_df["dataset_slug"].dropna().unique().tolist()) if not summary_df.empty else [],
        "models": sorted(summary_df["model_name"].dropna().unique().tolist()) if not summary_df.empty else [],
        "summary_metrics_csv": str(summary_csv.relative_to(ROOT)) if summary_csv.exists() else None,
        "discovered_metric_columns": curve_metric_columns,
    }

    if not summary_df.empty:
        grouped = summary_df.groupby("method", dropna=False)
        aggregate["mean_test_nll_by_method"] = grouped["test_nll"].mean(numeric_only=True).to_dict() if "test_nll" in summary_df.columns else {}
        aggregate["mean_test_aurc_by_method"] = grouped["test_aurc"].mean(numeric_only=True).to_dict() if "test_aurc" in summary_df.columns else {}
        aggregate["mean_test_ece_by_method"] = grouped["test_ece"].mean(numeric_only=True).to_dict() if "test_ece" in summary_df.columns else {}

    research_seeds = maybe_make_research_seed(summary_df)
    if len(research_seeds) == 1:
        write_json(RESEARCH_SEED_PATH, research_seeds[0])
    elif len(research_seeds) > 1:
        write_json(RESEARCH_SEEDS_PATH, research_seeds)

    results_payload = {
        "status": "success" if not errors else ("partial_success" if summary_rows else "error"),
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
    if research_seeds:
        safe_print(f"Saved {len(research_seeds)} research seed(s).")
    return 0 if summary_rows else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)