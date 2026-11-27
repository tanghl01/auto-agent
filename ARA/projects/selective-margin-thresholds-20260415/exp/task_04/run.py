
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
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

EPS = 1e-12
_ORIG_PRINT = print
_PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx > 0:
            return Path(*parts[:idx])
    return resolved.parent


SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = find_project_root(SCRIPT_PATH)
EXP_DIR = SCRIPT_DIR.parent
TASK02_DIR = EXP_DIR / "task_02"
TASK03_DIR = EXP_DIR / "task_03"

RESULTS_PATH = SCRIPT_DIR / "results.json"
OUTPUTS_DIR = SCRIPT_DIR / "outputs"
CALIBRATED_DIR = OUTPUTS_DIR / "calibrated_predictions"
THRESHOLDS_DIR = OUTPUTS_DIR / "thresholds"
SELECTIVE_DIR = OUTPUTS_DIR / "selective_outputs"
METRICS_DIR = OUTPUTS_DIR / "metrics"
TABLES_DIR = OUTPUTS_DIR / "tables"

DEFAULT_COVERAGE_TARGETS = [0.60, 0.70, 0.80, 0.90, 0.95]
DEFAULT_RISK_TARGETS = [0.01, 0.02, 0.05, 0.10, 0.15]
DEFAULT_CALIBRATION_METHODS = ["temperature"]
DEFAULT_ECE_BINS = 15
DEFAULT_SELECTIVE_ECE_BINS = 15
DEFAULT_MIN_SAMPLES_FOR_VECTOR = 50
DEFAULT_SAVE_VALIDATION_ARTIFACTS = True


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def env_list_float(name: str, default: Sequence[float]) -> List[float]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    values: List[float] = []
    for token in raw.split(","):
        token = token.strip()
        if token:
            values.append(float(token))
    return values or list(default)


def env_list_str(name: str, default: Sequence[str]) -> List[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    values = [token.strip() for token in raw.split(",") if token.strip()]
    return values or list(default)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


COVERAGE_TARGETS = env_list_float("ARA_COVERAGE_TARGETS", DEFAULT_COVERAGE_TARGETS)
RISK_TARGETS = env_list_float("ARA_RISK_TARGETS", DEFAULT_RISK_TARGETS)
CALIBRATION_METHODS = env_list_str("ARA_CALIBRATION_METHODS", DEFAULT_CALIBRATION_METHODS)
ECE_BINS = env_int("ARA_ECE_BINS", DEFAULT_ECE_BINS)
SELECTIVE_ECE_BINS = env_int("ARA_SELECTIVE_ECE_BINS", DEFAULT_SELECTIVE_ECE_BINS)
MIN_SAMPLES_FOR_VECTOR = env_int("ARA_MIN_SAMPLES_FOR_VECTOR", DEFAULT_MIN_SAMPLES_FOR_VECTOR)
SAVE_VALIDATION_ARTIFACTS = env_bool("ARA_SAVE_VALIDATION_ARTIFACTS", DEFAULT_SAVE_VALIDATION_ARTIFACTS)


@dataclass
class PredictionBundle:
    dataset_slug: str
    model_name: str
    seed: int
    split: str
    row_ids: np.ndarray
    targets: np.ndarray
    class_names: List[str]
    probabilities: np.ndarray
    logits: np.ndarray
    source_task: str
    source_path: Path


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return to_jsonable(value.tolist())
    if isinstance(value, torch.Tensor):
        return to_jsonable(value.detach().cpu().tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        if not math.isfinite(value):
            return None
        return value
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(to_jsonable(payload), handle, indent=2, ensure_ascii=False)


def rel_to_script(path: Path) -> str:
    try:
        return str(path.relative_to(SCRIPT_DIR))
    except Exception:
        return str(path)


def normalize_probabilities(probs: np.ndarray) -> np.ndarray:
    probs = np.asarray(probs, dtype=np.float64)
    if probs.ndim == 1:
        probs = probs[:, None]
    probs = np.clip(probs, EPS, None)
    denom = np.clip(probs.sum(axis=1, keepdims=True), EPS, None)
    return probs / denom


def softmax_np(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    logits = logits - logits.max(axis=1, keepdims=True)
    exp_logits = np.exp(logits)
    return exp_logits / np.clip(exp_logits.sum(axis=1, keepdims=True), EPS, None)


def probs_to_logits(probs: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probs)
    log_probs = np.log(np.clip(probs, EPS, 1.0))
    return log_probs - log_probs.mean(axis=1, keepdims=True)


def multiclass_nll(y_true: np.ndarray, probs: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    if y_true.size == 0:
        return float("nan")
    idx = np.arange(y_true.shape[0], dtype=np.int64)
    p = np.clip(probs[idx, y_true], EPS, 1.0)
    return float(-np.mean(np.log(p)))


def multiclass_brier(y_true: np.ndarray, probs: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    if y_true.size == 0:
        return float("nan")
    one_hot = np.zeros_like(probs, dtype=np.float64)
    one_hot[np.arange(y_true.shape[0]), y_true] = 1.0
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def expected_calibration_error(
    y_true: np.ndarray,
    probs: np.ndarray,
    bins: int = 15,
    mask: Optional[np.ndarray] = None,
) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    if mask is None:
        mask = np.ones(y_true.shape[0], dtype=bool)
    mask = np.asarray(mask, dtype=bool)
    if mask.size != y_true.size or mask.sum() == 0:
        return float("nan")
    y = y_true[mask]
    p = probs[mask]
    confidence = p.max(axis=1)
    prediction = p.argmax(axis=1)
    correctness = (prediction == y).astype(np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = float(mask.sum())
    ece = 0.0
    for i in range(bins):
        left = edges[i]
        right = edges[i + 1]
        if i == bins - 1:
            in_bin = (confidence >= left) & (confidence <= right)
        else:
            in_bin = (confidence >= left) & (confidence < right)
        if not np.any(in_bin):
            continue
        bin_acc = float(correctness[in_bin].mean())
        bin_conf = float(confidence[in_bin].mean())
        ece += (float(in_bin.sum()) / total) * abs(bin_acc - bin_conf)
    return float(ece)


def top1_top2_margin(probs: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probs)
    if probs.shape[1] == 1:
        return probs[:, 0].astype(np.float64)
    top2 = np.partition(probs, kth=probs.shape[1] - 2, axis=1)[:, -2:]
    top2.sort(axis=1)
    return (top2[:, 1] - top2[:, 0]).astype(np.float64)


def max_probability_score(probs: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probs)
    return probs.max(axis=1).astype(np.float64)


def quantile_threshold_for_coverage(scores: np.ndarray, target_coverage: float) -> float:
    scores = np.asarray(scores, dtype=np.float64)
    n = scores.shape[0]
    if n == 0:
        return float("nan")
    target_coverage = min(max(float(target_coverage), 0.0), 1.0)
    if target_coverage <= 0.0:
        return float(np.max(scores) + 1.0)
    if target_coverage >= 1.0:
        return float(np.min(scores))
    accepted = int(math.ceil(target_coverage * n))
    accepted = min(max(accepted, 1), n)
    sorted_scores = np.sort(scores)[::-1]
    return float(sorted_scores[accepted - 1])


def acceptance_from_threshold(scores: np.ndarray, threshold: float) -> np.ndarray:
    return np.asarray(np.asarray(scores, dtype=np.float64) >= float(threshold), dtype=bool)


def selective_curve(y_true: np.ndarray, probs: np.ndarray, scores: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    scores = np.asarray(scores, dtype=np.float64)
    n = y_true.shape[0]
    if n == 0:
        return {"aurc": float("nan"), "coverage": [], "risk": [], "thresholds": []}
    prediction = probs.argmax(axis=1)
    error = (prediction != y_true).astype(np.float64)
    order = np.argsort(-scores, kind="mergesort")
    sorted_error = error[order]
    sorted_scores = scores[order]
    accepted = np.arange(1, n + 1)
    coverage = accepted / float(n)
    risk = np.cumsum(sorted_error) / accepted
    aurc = float(np.trapezoid(risk, coverage)) if hasattr(np, "trapezoid") else float(np.trapz(risk, coverage))
    return {
        "aurc": aurc,
        "coverage": coverage.tolist(),
        "risk": risk.tolist(),
        "thresholds": sorted_scores.tolist(),
    }


def coverage_at_fixed_risk(
    y_true: np.ndarray,
    probs: np.ndarray,
    scores: np.ndarray,
    risk_targets: Sequence[float],
) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    scores = np.asarray(scores, dtype=np.float64)
    if y_true.size == 0:
        return {}
    prediction = probs.argmax(axis=1)
    error = (prediction != y_true).astype(np.float64)
    order = np.argsort(-scores, kind="mergesort")
    sorted_error = error[order]
    sorted_scores = scores[order]
    accepted = np.arange(1, len(y_true) + 1)
    coverage = accepted / float(len(y_true))
    risk = np.cumsum(sorted_error) / accepted
    out: Dict[str, Any] = {}
    for target in risk_targets:
        target = float(target)
        valid = np.flatnonzero(risk <= target)
        if valid.size == 0:
            out[f"{target:.4f}"] = {
                "target_risk": target,
                "coverage": 0.0,
                "accepted_count": 0,
                "threshold": float(np.max(scores) + 1.0),
                "achieved_risk": float("nan"),
            }
        else:
            idx = int(valid[-1])
            out[f"{target:.4f}"] = {
                "target_risk": target,
                "coverage": float(coverage[idx]),
                "accepted_count": int(accepted[idx]),
                "threshold": float(sorted_scores[idx]),
                "achieved_risk": float(risk[idx]),
            }
    return out


def metrics_for_acceptance(y_true: np.ndarray, probs: np.ndarray, accept_mask: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    accept_mask = np.asarray(accept_mask, dtype=bool)
    accepted_count = int(accept_mask.sum())
    total = int(accept_mask.shape[0])
    coverage = float(accepted_count / total) if total else float("nan")
    if accepted_count == 0:
        return {
            "accepted_count": 0,
            "coverage": coverage,
            "selective_risk": float("nan"),
            "selective_ece": float("nan"),
            "nll": float("nan"),
            "brier": float("nan"),
        }
    y_acc = y_true[accept_mask]
    p_acc = probs[accept_mask]
    pred_acc = p_acc.argmax(axis=1)
    return {
        "accepted_count": accepted_count,
        "coverage": coverage,
        "selective_risk": float(np.mean(pred_acc != y_acc)),
        "selective_ece": expected_calibration_error(y_acc, p_acc, bins=SELECTIVE_ECE_BINS),
        "nll": multiclass_nll(y_acc, p_acc),
        "brier": multiclass_brier(y_acc, p_acc),
    }


def metrics_with_thresholds(
    y_true: np.ndarray,
    probs: np.ndarray,
    scores: np.ndarray,
    thresholds: Dict[str, float],
    coverage_targets: Sequence[float],
    risk_targets: Sequence[float],
) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    scores = np.asarray(scores, dtype=np.float64)
    curve = selective_curve(y_true, probs, scores)
    cov_metrics: Dict[str, Any] = {}
    for target in coverage_targets:
        key = f"{float(target):.2f}"
        threshold = float(thresholds[key])
        accept = acceptance_from_threshold(scores, threshold)
        metric = metrics_for_acceptance(y_true, probs, accept)
        metric["target_coverage"] = float(target)
        metric["threshold"] = threshold
        cov_metrics[key] = metric
    return {
        "overall": {
            "accuracy": float(np.mean(probs.argmax(axis=1) == y_true)) if y_true.size else float("nan"),
            "nll": multiclass_nll(y_true, probs),
            "ece": expected_calibration_error(y_true, probs, bins=ECE_BINS),
            "brier": multiclass_brier(y_true, probs),
        },
        "aurc": curve["aurc"],
        "curve": curve,
        "selective_risk_at_coverage": cov_metrics,
        "coverage_at_fixed_risk": coverage_at_fixed_risk(y_true, probs, scores, risk_targets),
    }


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
        optimizer = torch.optim.LBFGS(
            [self.log_temperature],
            lr=0.1,
            max_iter=max_iter,
            line_search_fn="strong_wolfe",
        )

        def closure() -> torch.Tensor:
            optimizer.zero_grad()
            loss = criterion(self.forward(x), y)
            loss.backward()
            return loss

        optimizer.step(closure)
        with torch.no_grad():
            nll = float(criterion(self.forward(x), y).item())
            temperature = float(torch.exp(self.log_temperature).item())
        return {"method": "temperature", "temperature": temperature, "validation_nll": nll}

    def transform_logits(self, logits: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            x = torch.tensor(np.asarray(logits, dtype=np.float32))
            out = self.forward(x).cpu().numpy()
        return out.astype(np.float64)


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
            nll = float(criterion(self.forward(x), y).item())
            scale = torch.exp(self.log_scale).cpu().numpy()
            bias = self.bias.cpu().numpy()
        return {
            "method": "vector",
            "scale": scale.tolist(),
            "bias": bias.tolist(),
            "validation_nll": nll,
        }

    def transform_logits(self, logits: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            x = torch.tensor(np.asarray(logits, dtype=np.float32))
            out = self.forward(x).cpu().numpy()
        return out.astype(np.float64)


def fit_calibrator(method: str, logits: np.ndarray, targets: np.ndarray) -> Tuple[Optional[Any], Dict[str, Any]]:
    method = method.strip().lower()
    logits = np.asarray(logits, dtype=np.float64)
    targets = np.asarray(targets, dtype=np.int64)
    if method == "none":
        return None, {"method": "none"}
    if logits.ndim != 2 or logits.shape[0] != targets.shape[0]:
        raise ValueError("Invalid logits/targets shapes for calibration fitting.")
    if method == "temperature":
        model = TemperatureScaler()
        return model, model.fit(logits, targets)
    if method == "vector":
        if logits.shape[0] < MIN_SAMPLES_FOR_VECTOR:
            return None, {
                "method": "vector",
                "skipped": True,
                "reason": f"too_few_validation_samples<{MIN_SAMPLES_FOR_VECTOR}",
            }
        if logits.shape[1] < 2:
            return None, {
                "method": "vector",
                "skipped": True,
                "reason": "vector_scaling_requires_at_least_2_classes",
            }
        model = VectorScaler(logits.shape[1])
        return model, model.fit(logits, targets)
    raise ValueError(f"Unsupported calibration method: {method}")


def transform_with_calibrator(
    calibrator: Optional[Any],
    logits: np.ndarray,
    probs: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    logits = np.asarray(logits, dtype=np.float64)
    probs = normalize_probabilities(probs)
    if calibrator is None:
        return logits, probs
    calibrated_logits = np.asarray(calibrator.transform_logits(logits), dtype=np.float64)
    calibrated_probs = softmax_np(calibrated_logits)
    return calibrated_logits, calibrated_probs


def extract_prob_columns(df: pd.DataFrame) -> List[str]:
    return [col for col in df.columns if col.startswith("prob__")]


def infer_class_names_from_prob_columns(columns: Sequence[str]) -> List[str]:
    return [str(col)[len("prob__") :] for col in columns]


def sanitize_label(label: Any) -> str:
    text = str(label)
    chars: List[str] = []
    for ch in text:
        if ch.isalnum() or ch in {"-", "_"}:
            chars.append(ch)
        else:
            chars.append("_")
    collapsed = "".join(chars).strip("_")
    return collapsed or "class"


def load_csv_bundle(
    path: Path,
    dataset_slug: str,
    model_name: str,
    seed: int,
    split: str,
    source_task: str,
) -> PredictionBundle:
    df = pd.read_csv(path)
    prob_cols = extract_prob_columns(df)
    if not prob_cols:
        raise ValueError(f"No probability columns found in {path}")
    class_names = infer_class_names_from_prob_columns(prob_cols)
    probs = normalize_probabilities(df[prob_cols].to_numpy(dtype=np.float64))
    row_ids = df["row_id"].to_numpy(dtype=np.int64) if "row_id" in df.columns else np.arange(len(df), dtype=np.int64)
    if "target_index" in df.columns:
        targets = df["target_index"].to_numpy(dtype=np.int64)
    elif "target" in df.columns:
        mapping = {str(name): idx for idx, name in enumerate(class_names)}
        target_values = df["target"].astype(str).tolist()
        try:
            targets = np.asarray([mapping[value] for value in target_values], dtype=np.int64)
        except KeyError as exc:
            raise ValueError(f"Target label {exc} not found in class names for {path}") from exc
    else:
        raise ValueError(f"Missing target information in {path}")
    logits = probs_to_logits(probs)
    return PredictionBundle(
        dataset_slug=dataset_slug,
        model_name=model_name,
        seed=seed,
        split=split,
        row_ids=row_ids,
        targets=targets,
        class_names=class_names,
        probabilities=probs,
        logits=logits,
        source_task=source_task,
        source_path=path,
    )


def load_npz_bundle(
    path: Path,
    dataset_slug: str,
    model_name: str,
    seed: int,
    split: str,
    source_task: str,
) -> PredictionBundle:
    arr = np.load(path, allow_pickle=True)
    if "probabilities" not in arr.files:
        raise ValueError(f"Missing probabilities in {path}")
    probs = normalize_probabilities(arr["probabilities"])
    logits = np.asarray(arr["logits"], dtype=np.float64) if "logits" in arr.files else probs_to_logits(probs)
    row_ids = np.asarray(arr["row_ids"], dtype=np.int64) if "row_ids" in arr.files else np.arange(probs.shape[0], dtype=np.int64)
    if "targets" not in arr.files:
        raise ValueError(f"Missing targets in {path}")
    targets = np.asarray(arr["targets"], dtype=np.int64)
    if "class_names" in arr.files:
        class_names = [str(x) for x in arr["class_names"].tolist()]
    else:
        class_names = [str(i) for i in range(probs.shape[1])]
    return PredictionBundle(
        dataset_slug=dataset_slug,
        model_name=model_name,
        seed=seed,
        split=split,
        row_ids=row_ids,
        targets=targets,
        class_names=class_names,
        probabilities=probs,
        logits=np.asarray(logits, dtype=np.float64),
        source_task=source_task,
        source_path=path,
    )


def parse_seed_from_stem(stem: str) -> int:
    parts = stem.split("_")
    for idx, part in enumerate(parts):
        if part == "seed" and idx + 1 < len(parts):
            return int(parts[idx + 1])
    raise ValueError(f"Could not parse seed from filename stem: {stem}")


def discover_run_pairs() -> List[Tuple[PredictionBundle, PredictionBundle]]:
    runs: Dict[Tuple[str, str, int], Dict[str, PredictionBundle]] = {}

    task02_pred_dir = TASK02_DIR / "outputs" / "predictions"
    if task02_pred_dir.exists():
        for path in sorted(task02_pred_dir.glob("*/*/seed_*_validation_predictions.csv")):
            dataset_slug = path.parts[-4]
            model_name = path.parts[-3]
            seed = parse_seed_from_stem(path.stem)
            key = (dataset_slug, model_name, seed)
            runs.setdefault(key, {})
            runs[key]["validation"] = load_csv_bundle(path, dataset_slug, model_name, seed, "validation", "task_02")
            test_path = path.with_name(path.name.replace("_validation_", "_test_"))
            if test_path.exists():
                runs[key]["test"] = load_csv_bundle(test_path, dataset_slug, model_name, seed, "test", "task_02")

    task03_pred_dir = TASK03_DIR / "outputs" / "predictions"
    if task03_pred_dir.exists():
        for path in sorted(task03_pred_dir.glob("*/*/seed_*_validation_predictions.npz")):
            dataset_slug = path.parts[-4]
            model_name = path.parts[-3]
            seed = parse_seed_from_stem(path.stem)
            key = (dataset_slug, model_name, seed)
            runs.setdefault(key, {})
            runs[key]["validation"] = load_npz_bundle(path, dataset_slug, model_name, seed, "validation", "task_03")
            test_path = path.with_name(path.name.replace("_validation_", "_test_"))
            if test_path.exists():
                runs[key]["test"] = load_npz_bundle(test_path, dataset_slug, model_name, seed, "test", "task_03")

    paired: List[Tuple[PredictionBundle, PredictionBundle]] = []
    for key in sorted(runs):
        entry = runs[key]
        if "validation" in entry and "test" in entry:
            paired.append((entry["validation"], entry["test"]))
    return paired


def validate_run_pair(validation: PredictionBundle, test: PredictionBundle) -> None:
    if validation.dataset_slug != test.dataset_slug:
        raise ValueError("Dataset mismatch between validation and test bundles.")
    if validation.model_name != test.model_name:
        raise ValueError("Model mismatch between validation and test bundles.")
    if validation.seed != test.seed:
        raise ValueError("Seed mismatch between validation and test bundles.")
    if validation.probabilities.ndim != 2 or test.probabilities.ndim != 2:
        raise ValueError("Probabilities must be 2D arrays.")
    if validation.probabilities.shape[1] != test.probabilities.shape[1]:
        raise ValueError("Validation/test class dimension mismatch.")
    if validation.logits.shape != validation.probabilities.shape:
        raise ValueError("Validation logits/probabilities shape mismatch.")
    if test.logits.shape != test.probabilities.shape:
        raise ValueError("Test logits/probabilities shape mismatch.")
    if validation.targets.shape[0] != validation.probabilities.shape[0]:
        raise ValueError("Validation targets/probabilities row mismatch.")
    if test.targets.shape[0] != test.probabilities.shape[0]:
        raise ValueError("Test targets/probabilities row mismatch.")
    if len(validation.class_names) != validation.probabilities.shape[1]:
        raise ValueError("Validation class name count mismatch.")
    if len(test.class_names) != test.probabilities.shape[1]:
        raise ValueError("Test class name count mismatch.")


def build_thresholds_for_validation(scores: np.ndarray, coverage_targets: Sequence[float]) -> Dict[str, float]:
    return {
        f"{float(target):.2f}": quantile_threshold_for_coverage(scores, float(target))
        for target in coverage_targets
    }


def save_calibrated_artifact(
    bundle: PredictionBundle,
    calibration_name: str,
    logits: np.ndarray,
    probs: np.ndarray,
) -> str:
    out_dir = CALIBRATED_DIR / bundle.dataset_slug / bundle.model_name
    ensure_dir(out_dir)
    out_path = out_dir / f"seed_{bundle.seed}_{bundle.split}_{calibration_name}.npz"
    np.savez_compressed(
        out_path,
        row_ids=np.asarray(bundle.row_ids, dtype=np.int64),
        targets=np.asarray(bundle.targets, dtype=np.int64),
        class_names=np.asarray(bundle.class_names, dtype=object),
        logits=np.asarray(logits, dtype=np.float32),
        probabilities=np.asarray(probs, dtype=np.float32),
        source_task=np.asarray(bundle.source_task),
        source_path=np.asarray(str(bundle.source_path)),
    )
    return rel_to_script(out_path)


def save_thresholds(
    dataset_slug: str,
    model_name: str,
    seed: int,
    calibration_name: str,
    thresholds: Dict[str, Any],
) -> str:
    out_path = THRESHOLDS_DIR / dataset_slug / model_name / f"seed_{seed}_{calibration_name}_thresholds.json"
    write_json(out_path, thresholds)
    return rel_to_script(out_path)


def save_selective_outputs(
    bundle: PredictionBundle,
    calibration_name: str,
    probs_for_predictions: np.ndarray,
    score_map: Dict[str, np.ndarray],
    threshold_map: Dict[str, Dict[str, float]],
) -> str:
    out_dir = SELECTIVE_DIR / bundle.dataset_slug / bundle.model_name
    ensure_dir(out_dir)
    out_path = out_dir / f"seed_{bundle.seed}_{bundle.split}_{calibration_name}_selective.csv"
    probs_for_predictions = normalize_probabilities(probs_for_predictions)
    df = pd.DataFrame(
        {
            "row_id": np.asarray(bundle.row_ids, dtype=np.int64),
            "target_index": np.asarray(bundle.targets, dtype=np.int64),
            "predicted_index": probs_for_predictions.argmax(axis=1).astype(np.int64),
            "max_probability": max_probability_score(probs_for_predictions),
            "margin": top1_top2_margin(probs_for_predictions),
        }
    )
    for idx, class_name in enumerate(bundle.class_names):
        df[f"prob__{sanitize_label(class_name)}"] = probs_for_predictions[:, idx]
    for score_name, scores in score_map.items():
        scores = np.asarray(scores, dtype=np.float64)
        df[f"score__{score_name}"] = scores
        for cov_key, threshold in threshold_map.get(score_name, {}).items():
            df[f"accept__{score_name}__cov_{cov_key}"] = (scores >= float(threshold)).astype(np.int8)
    df.to_csv(out_path, index=False)
    return rel_to_script(out_path)


def save_metrics(
    dataset_slug: str,
    model_name: str,
    seed: int,
    calibration_name: str,
    metrics: Dict[str, Any],
) -> str:
    out_path = METRICS_DIR / dataset_slug / model_name / f"seed_{seed}_{calibration_name}_metrics.json"
    write_json(out_path, metrics)
    return rel_to_script(out_path)


def summarize_mean_metrics(metrics_df: pd.DataFrame) -> List[Dict[str, Any]]:
    if metrics_df.empty:
        return []
    numeric_cols = [col for col in metrics_df.columns if pd.api.types.is_numeric_dtype(metrics_df[col])]
    if not numeric_cols:
        return []
    grouped = (
        metrics_df.groupby(["split", "calibration", "score_name"], dropna=False)[numeric_cols]
        .mean(numeric_only=True)
        .reset_index()
    )
    return grouped.to_dict(orient="records")


def main() -> None:
    start_time = time.time()
    for path in [OUTPUTS_DIR, CALIBRATED_DIR, THRESHOLDS_DIR, SELECTIVE_DIR, METRICS_DIR, TABLES_DIR]:
        ensure_dir(path)

    summary: Dict[str, Any] = {
        "status": "success",
        "project_root": str(PROJECT_ROOT),
        "script_dir": str(SCRIPT_DIR),
        "task_02_dir": str(TASK02_DIR),
        "task_03_dir": str(TASK03_DIR),
        "coverage_targets": COVERAGE_TARGETS,
        "risk_targets": RISK_TARGETS,
        "calibration_methods": CALIBRATION_METHODS,
        "runs": [],
        "failed_runs": [],
    }

    runs = discover_run_pairs()
    if not runs:
        raise FileNotFoundError("No paired validation/test prediction artifacts were found in task_02 or task_03 outputs.")

    safe_print(f"Discovered {len(runs)} validation/test run pairs.")

    metrics_rows: List[Dict[str, Any]] = []
    threshold_rows: List[Dict[str, Any]] = []
    calibration_rows: List[Dict[str, Any]] = []

    for idx, (val_bundle, test_bundle) in enumerate(runs, start=1):
        run_id = f"{val_bundle.dataset_slug}/{val_bundle.model_name}/seed_{val_bundle.seed}"
        safe_print(f"[{idx}/{len(runs)}] Processing {run_id} from {val_bundle.source_task}")
        try:
            validate_run_pair(val_bundle, test_bundle)

            raw_val_probs = normalize_probabilities(val_bundle.probabilities)
            raw_test_probs = normalize_probabilities(test_bundle.probabilities)
            raw_val_logits = np.asarray(val_bundle.logits, dtype=np.float64)
            raw_test_logits = np.asarray(test_bundle.logits, dtype=np.float64)

            calibrations_to_run = ["none"] + [m for m in CALIBRATION_METHODS if m.strip().lower() != "none"]
            run_record: Dict[str, Any] = {
                "dataset_slug": val_bundle.dataset_slug,
                "model_name": val_bundle.model_name,
                "seed": val_bundle.seed,
                "class_count": int(raw_val_probs.shape[1]),
                "source_task": val_bundle.source_task,
                "source_validation_path": str(val_bundle.source_path),
                "source_test_path": str(test_bundle.source_path),
                "calibrations": [],
            }

            for calibration_name in calibrations_to_run:
                safe_print(f"  calibration={calibration_name}")
                calibrator = None
                fit_info: Dict[str, Any] = {"method": calibration_name}
                if calibration_name != "none":
                    calibrator, fit_info = fit_calibrator(calibration_name, raw_val_logits, val_bundle.targets)
                    if fit_info.get("skipped"):
                        safe_print(f"    skipped: {fit_info.get('reason', 'unknown')}")
                        run_record["calibrations"].append(
                            {"calibration": calibration_name, "fit_info": fit_info, "artifacts": {}}
                        )
                        continue

                cal_val_logits, cal_val_probs = transform_with_calibrator(calibrator, raw_val_logits, raw_val_probs)
                cal_test_logits, cal_test_probs = transform_with_calibrator(calibrator, raw_test_logits, raw_test_probs)

                calibration_rows.append(
                    {
                        "dataset_slug": val_bundle.dataset_slug,
                        "model_name": val_bundle.model_name,
                        "seed": val_bundle.seed,
                        "calibration": calibration_name,
                        "validation_nll_raw": multiclass_nll(val_bundle.targets, raw_val_probs),
                        "validation_nll_calibrated": multiclass_nll(val_bundle.targets, cal_val_probs),
                        "validation_ece_raw": expected_calibration_error(val_bundle.targets, raw_val_probs, bins=ECE_BINS),
                        "validation_ece_calibrated": expected_calibration_error(val_bundle.targets, cal_val_probs, bins=ECE_BINS),
                    }
                )

                val_artifact = (
                    save_calibrated_artifact(val_bundle, calibration_name, cal_val_logits, cal_val_probs)
                    if SAVE_VALIDATION_ARTIFACTS
                    else None
                )
                test_artifact = save_calibrated_artifact(test_bundle, calibration_name, cal_test_logits, cal_test_probs)

                val_score_map = {
                    "raw_margin": top1_top2_margin(raw_val_probs),
                    "calibrated_margin": top1_top2_margin(cal_val_probs),
                    "max_probability": max_probability_score(cal_val_probs),
                }
                test_score_map = {
                    "raw_margin": top1_top2_margin(raw_test_probs),
                    "calibrated_margin": top1_top2_margin(cal_test_probs),
                    "max_probability": max_probability_score(cal_test_probs),
                }

                thresholds = {
                    score_name: build_thresholds_for_validation(scores, COVERAGE_TARGETS)
                    for score_name, scores in val_score_map.items()
                }
                threshold_path = save_thresholds(
                    val_bundle.dataset_slug,
                    val_bundle.model_name,
                    val_bundle.seed,
                    calibration_name,
                    thresholds,
                )

                for score_name, score_thresholds in thresholds.items():
                    for cov_key, threshold in score_thresholds.items():
                        threshold_rows.append(
                            {
                                "dataset_slug": val_bundle.dataset_slug,
                                "model_name": val_bundle.model_name,
                                "seed": val_bundle.seed,
                                "calibration": calibration_name,
                                "score_name": score_name,
                                "coverage_target": float(cov_key),
                                "threshold": float(threshold),
                            }
                        )

                val_metrics = {
                    "raw_margin": metrics_with_thresholds(
                        val_bundle.targets,
                        raw_val_probs,
                        val_score_map["raw_margin"],
                        thresholds["raw_margin"],
                        COVERAGE_TARGETS,
                        RISK_TARGETS,
                    ),
                    "calibrated_margin": metrics_with_thresholds(
                        val_bundle.targets,
                        cal_val_probs,
                        val_score_map["calibrated_margin"],
                        thresholds["calibrated_margin"],
                        COVERAGE_TARGETS,
                        RISK_TARGETS,
                    ),
                    "max_probability": metrics_with_thresholds(
                        val_bundle.targets,
                        cal_val_probs,
                        val_score_map["max_probability"],
                        thresholds["max_probability"],
                        COVERAGE_TARGETS,
                        RISK_TARGETS,
                    ),
                }
                test_metrics = {
                    "raw_margin": metrics_with_thresholds(
                        test_bundle.targets,
                        raw_test_probs,
                        test_score_map["raw_margin"],
                        thresholds["raw_margin"],
                        COVERAGE_TARGETS,
                        RISK_TARGETS,
                    ),
                    "calibrated_margin": metrics_with_thresholds(
                        test_bundle.targets,
                        cal_test_probs,
                        test_score_map["calibrated_margin"],
                        thresholds["calibrated_margin"],
                        COVERAGE_TARGETS,
                        RISK_TARGETS,
                    ),
                    "max_probability": metrics_with_thresholds(
                        test_bundle.targets,
                        cal_test_probs,
                        test_score_map["max_probability"],
                        thresholds["max_probability"],
                        COVERAGE_TARGETS,
                        RISK_TARGETS,
                    ),
                }

                selective_test_path = save_selective_outputs(
                    test_bundle,
                    calibration_name,
                    cal_test_probs,
                    test_score_map,
                    thresholds,
                )

                metrics_payload = {
                    "dataset_slug": val_bundle.dataset_slug,
                    "model_name": val_bundle.model_name,
                    "seed": val_bundle.seed,
                    "calibration": calibration_name,
                    "fit_info": fit_info,
                    "validation_metrics": val_metrics,
                    "test_metrics": test_metrics,
                    "artifacts": {
                        "validation_calibrated_predictions": val_artifact,
                        "test_calibrated_predictions": test_artifact,
                        "thresholds": threshold_path,
                        "test_selective_outputs": selective_test_path,
                    },
                }
                metrics_path = save_metrics(
                    val_bundle.dataset_slug,
                    val_bundle.model_name,
                    val_bundle.seed,
                    calibration_name,
                    metrics_payload,
                )

                for split_name, metric_group in [("validation", val_metrics), ("test", test_metrics)]:
                    for score_name, values in metric_group.items():
                        row: Dict[str, Any] = {
                            "dataset_slug": val_bundle.dataset_slug,
                            "model_name": val_bundle.model_name,
                            "seed": val_bundle.seed,
                            "calibration": calibration_name,
                            "split": split_name,
                            "score_name": score_name,
                            "aurc": values["aurc"],
                            "accuracy": values["overall"]["accuracy"],
                            "nll": values["overall"]["nll"],
                            "ece": values["overall"]["ece"],
                            "brier": values["overall"]["brier"],
                        }
                        for cov_key, cov_values in values["selective_risk_at_coverage"].items():
                            row[f"sr_cov_{cov_key}"] = cov_values["selective_risk"]
                            row[f"sel_ece_cov_{cov_key}"] = cov_values["selective_ece"]
                            row[f"ach_cov_{cov_key}"] = cov_values["coverage"]
                            row[f"nll_cov_{cov_key}"] = cov_values["nll"]
                            row[f"brier_cov_{cov_key}"] = cov_values["brier"]
                        for risk_key, risk_values in values["coverage_at_fixed_risk"].items():
                            row[f"cov_risk_{risk_key}"] = risk_values["coverage"]
                            row[f"ach_risk_{risk_key}"] = risk_values["achieved_risk"]
                        metrics_rows.append(row)

                run_record["calibrations"].append(
                    {
                        "calibration": calibration_name,
                        "fit_info": fit_info,
                        "artifacts": {
                            "validation_calibrated_predictions": val_artifact,
                            "test_calibrated_predictions": test_artifact,
                            "thresholds": threshold_path,
                            "test_selective_outputs": selective_test_path,
                            "metrics": metrics_path,
                        },
                    }
                )

            summary["runs"].append(run_record)

        except Exception as exc:
            safe_print(f"  failed: {exc}")
            summary["failed_runs"].append(
                {
                    "dataset_slug": val_bundle.dataset_slug,
                    "model_name": val_bundle.model_name,
                    "seed": val_bundle.seed,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
            )

    metrics_df = pd.DataFrame(metrics_rows)
    thresholds_df = pd.DataFrame(threshold_rows)
    calibration_df = pd.DataFrame(calibration_rows)

    if not metrics_df.empty:
        metrics_csv = TABLES_DIR / "metrics_table.csv"
        metrics_df.to_csv(metrics_csv, index=False)
        summary["metrics_table_csv"] = rel_to_script(metrics_csv)
    if not thresholds_df.empty:
        thresholds_csv = TABLES_DIR / "threshold_table.csv"
        thresholds_df.to_csv(thresholds_csv, index=False)
        summary["threshold_table_csv"] = rel_to_script(thresholds_csv)
    if not calibration_df.empty:
        calibration_csv = TABLES_DIR / "calibration_table.csv"
        calibration_df.to_csv(calibration_csv, index=False)
        summary["calibration_table_csv"] = rel_to_script(calibration_csv)

    summary["run_count"] = len(summary["runs"])
    summary["failed_run_count"] = len(summary["failed_runs"])
    summary["status"] = "success" if not summary["failed_runs"] else "partial_success"
    summary["elapsed_seconds"] = float(time.time() - start_time)
    summary["mean_metrics_by_variant"] = summarize_mean_metrics(metrics_df)

    write_json(RESULTS_PATH, summary)
    safe_print(f"Finished with status={summary['status']}. results.json written to {RESULTS_PATH}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        failure = {
            "status": "failure",
            "project_root": str(PROJECT_ROOT),
            "script_dir": str(SCRIPT_DIR),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(RESULTS_PATH, failure)
        except Exception:
            pass
        safe_print(f"Fatal error: {exc}")
        sys.exit(1)