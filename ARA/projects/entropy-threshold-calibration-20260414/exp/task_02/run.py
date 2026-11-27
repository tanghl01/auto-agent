
import os as __ara_os
import sys as __ara_sys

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
import pickle
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score


_ORIGINAL_PRINT = print
_PRINT_ENABLED = True


def print(*args, **kwargs):
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIGINAL_PRINT(*args, **kwargs)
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


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, data: Any) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if np.isnan(value):
            return None
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    return value


def find_project_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in [current] + list(current.parents):
        if (candidate / "requirements.txt").exists() and (candidate / "projects").exists():
            return candidate
    raise RuntimeError(f"Could not determine project root from {start}")


def safe_logit(p: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), eps, 1.0 - eps)
    return np.log(p / (1.0 - p))


def sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    out = np.empty_like(x, dtype=float)
    positive = x >= 0
    out[positive] = 1.0 / (1.0 + np.exp(-x[positive]))
    exp_x = np.exp(x[~positive])
    out[~positive] = exp_x / (1.0 + exp_x)
    return out


def binary_entropy_bits(p: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), eps, 1.0 - eps)
    q = 1.0 - p
    return -(p * np.log2(p) + q * np.log2(q))


def expected_calibration_error(y_true: np.ndarray, prob_pos: np.ndarray, n_bins: int = 15) -> float:
    y_true = np.asarray(y_true, dtype=int)
    prob_pos = np.clip(np.asarray(prob_pos, dtype=float), 0.0, 1.0)
    pred = (prob_pos >= 0.5).astype(int)
    conf = np.where(pred == 1, prob_pos, 1.0 - prob_pos)
    correct = (pred == y_true).astype(float)
    if len(conf) == 0:
        return float("nan")
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    total = float(len(conf))
    ece = 0.0
    for left, right in zip(bins[:-1], bins[1:]):
        if right == 1.0:
            mask = (conf >= left) & (conf <= right)
        else:
            mask = (conf >= left) & (conf < right)
        if not np.any(mask):
            continue
        bin_acc = float(correct[mask].mean())
        bin_conf = float(conf[mask].mean())
        ece += (mask.sum() / total) * abs(bin_acc - bin_conf)
    return float(ece)


def compute_metrics(y_true: np.ndarray, prob_pos: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=int)
    prob_pos = np.clip(np.asarray(prob_pos, dtype=float), 1e-12, 1.0 - 1e-12)
    pred = (prob_pos >= 0.5).astype(int)
    metrics = {
        "n_examples": int(len(y_true)),
        "positive_rate": float(y_true.mean()) if len(y_true) else float("nan"),
        "accuracy": float(accuracy_score(y_true, pred)) if len(y_true) else float("nan"),
        "brier_score": float(brier_score_loss(y_true, prob_pos)) if len(y_true) else float("nan"),
        "log_loss": float(log_loss(y_true, np.column_stack([1.0 - prob_pos, prob_pos]), labels=[0, 1])) if len(y_true) else float("nan"),
        "ece_15": expected_calibration_error(y_true, prob_pos, n_bins=15),
        "mean_entropy_bits": float(binary_entropy_bits(prob_pos).mean()) if len(y_true) else float("nan"),
    }
    try:
        metrics["roc_auc"] = float(roc_auc_score(y_true, prob_pos))
    except Exception:
        metrics["roc_auc"] = float("nan")
    return metrics


@dataclass
class IdentityCalibrator:
    name: str = "none"

    def fit(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray, y_true: np.ndarray) -> "IdentityCalibrator":
        return self

    def predict_proba(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray) -> np.ndarray:
        prob_pos = np.clip(np.asarray(raw_prob_pos, dtype=float), 1e-12, 1.0 - 1e-12)
        return np.column_stack([1.0 - prob_pos, prob_pos])

    def get_params(self) -> Dict[str, Any]:
        return {}


@dataclass
class ConstantCalibrator:
    name: str
    probability: float

    def fit(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray, y_true: np.ndarray) -> "ConstantCalibrator":
        return self

    def predict_proba(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray) -> np.ndarray:
        p = np.full(len(np.asarray(raw_prob_pos)), float(np.clip(self.probability, 1e-12, 1.0 - 1e-12)))
        return np.column_stack([1.0 - p, p])

    def get_params(self) -> Dict[str, Any]:
        return {"probability": float(self.probability)}


@dataclass
class PlattCalibrator:
    model: Optional[LogisticRegression] = None

    @property
    def name(self) -> str:
        return "platt"

    def fit(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray, y_true: np.ndarray) -> "PlattCalibrator":
        y_true = np.asarray(y_true, dtype=int)
        raw_scores = np.asarray(raw_scores, dtype=float).reshape(-1, 1)
        if len(np.unique(y_true)) < 2:
            self.model = None
            self.constant_probability = float(y_true.mean()) if len(y_true) else 0.5
            return self
        self.model = LogisticRegression(
            C=1e6,
            solver="lbfgs",
            max_iter=1000,
            random_state=0,
        )
        self.model.fit(raw_scores, y_true)
        return self

    def predict_proba(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray) -> np.ndarray:
        raw_scores = np.asarray(raw_scores, dtype=float).reshape(-1, 1)
        if self.model is None:
            p = np.full(len(raw_scores), float(np.clip(getattr(self, "constant_probability", 0.5), 1e-12, 1.0 - 1e-12)))
        else:
            p = self.model.predict_proba(raw_scores)[:, 1]
        p = np.clip(p, 1e-12, 1.0 - 1e-12)
        return np.column_stack([1.0 - p, p])

    def get_params(self) -> Dict[str, Any]:
        if self.model is None:
            return {"constant_probability": float(getattr(self, "constant_probability", 0.5))}
        return {
            "coef": float(self.model.coef_.ravel()[0]),
            "intercept": float(self.model.intercept_.ravel()[0]),
        }


@dataclass
class IsotonicCalibrator:
    model: Optional[IsotonicRegression] = None

    @property
    def name(self) -> str:
        return "isotonic"

    def fit(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray, y_true: np.ndarray) -> "IsotonicCalibrator":
        y_true = np.asarray(y_true, dtype=int)
        raw_prob_pos = np.asarray(raw_prob_pos, dtype=float)
        if len(np.unique(y_true)) < 2:
            self.model = None
            self.constant_probability = float(y_true.mean()) if len(y_true) else 0.5
            return self
        self.model = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        self.model.fit(raw_prob_pos, y_true)
        return self

    def predict_proba(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray) -> np.ndarray:
        raw_prob_pos = np.asarray(raw_prob_pos, dtype=float)
        if self.model is None:
            p = np.full(len(raw_prob_pos), float(np.clip(getattr(self, "constant_probability", 0.5), 1e-12, 1.0 - 1e-12)))
        else:
            p = self.model.predict(raw_prob_pos)
        p = np.clip(np.asarray(p, dtype=float), 1e-12, 1.0 - 1e-12)
        return np.column_stack([1.0 - p, p])

    def get_params(self) -> Dict[str, Any]:
        if self.model is None:
            return {"constant_probability": float(getattr(self, "constant_probability", 0.5))}
        return {}


@dataclass
class TemperatureCalibrator:
    temperature: float = 1.0

    @property
    def name(self) -> str:
        return "temperature"

    def _nll(self, raw_scores: np.ndarray, y_true: np.ndarray, temperature: float) -> float:
        probs = sigmoid(raw_scores / temperature)
        probs = np.clip(probs, 1e-12, 1.0 - 1e-12)
        return float(-np.mean(y_true * np.log(probs) + (1.0 - y_true) * np.log(1.0 - probs)))

    def fit(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray, y_true: np.ndarray) -> "TemperatureCalibrator":
        raw_scores = np.asarray(raw_scores, dtype=float)
        y_true = np.asarray(y_true, dtype=int)
        if len(raw_scores) == 0:
            self.temperature = 1.0
            return self
        if len(np.unique(y_true)) < 2:
            self.temperature = 1.0
            self.constant_probability = float(y_true.mean()) if len(y_true) else 0.5
            return self

        log_grid = np.linspace(-4.0, 4.0, 161)
        best_t = 1.0
        best_loss = float("inf")
        for log_t in log_grid:
            t = float(np.exp(log_t))
            loss = self._nll(raw_scores, y_true, t)
            if loss < best_loss:
                best_loss = loss
                best_t = t

        refine_grid = np.linspace(np.log(best_t) - 0.75, np.log(best_t) + 0.75, 161)
        for log_t in refine_grid:
            t = float(np.exp(log_t))
            loss = self._nll(raw_scores, y_true, t)
            if loss < best_loss:
                best_loss = loss
                best_t = t

        self.temperature = float(best_t)
        return self

    def predict_proba(self, raw_scores: np.ndarray, raw_prob_pos: np.ndarray) -> np.ndarray:
        raw_scores = np.asarray(raw_scores, dtype=float)
        if hasattr(self, "constant_probability"):
            p = np.full(len(raw_scores), float(np.clip(self.constant_probability, 1e-12, 1.0 - 1e-12)))
        else:
            p = sigmoid(raw_scores / max(float(self.temperature), 1e-6))
            p = np.clip(p, 1e-12, 1.0 - 1e-12)
        return np.column_stack([1.0 - p, p])

    def get_params(self) -> Dict[str, Any]:
        data = {"temperature": float(self.temperature)}
        if hasattr(self, "constant_probability"):
            data["constant_probability"] = float(self.constant_probability)
        return data


def load_json_if_exists(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def deep_update(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_update(out[key], value)
        else:
            out[key] = value
    return out


def load_config(task_dir: Path) -> Dict[str, Any]:
    default_config = {
        "models": {
            "logistic_regression": {
                "enabled": True,
                "max_iter": 1000,
                "C": 1.0,
                "solver": "lbfgs",
            },
            "random_forest": {
                "enabled": True,
                "n_estimators": 300,
                "max_depth": None,
                "min_samples_leaf": 2,
                "n_jobs": -1,
            },
            "gradient_boosted_trees": {
                "enabled": True,
                "learning_rate": 0.05,
                "max_iter": 200,
                "max_depth": 6,
                "min_samples_leaf": 20,
                "l2_regularization": 0.0,
            },
        },
        "calibration": {
            "none": {"enabled": True},
            "platt": {"enabled": True},
            "isotonic": {"enabled": True},
            "temperature": {"enabled": True},
        },
        "runtime": {
            "skip_existing": False,
        },
    }

    config_paths = [
        task_dir / "classifier_configs.json",
        task_dir / "calibration_configs.json",
        task_dir / "task_config.json",
        task_dir / "config.json",
        task_dir / "configs" / "classifier_configs.json",
        task_dir / "configs" / "calibration_configs.json",
        task_dir / "configs" / "task_config.json",
    ]

    merged = dict(default_config)
    for path in config_paths:
        payload = load_json_if_exists(path)
        if payload:
            merged = deep_update(merged, payload)

    env_raw = os.environ.get("TASK_CONFIG_JSON")
    if env_raw:
        try:
            merged = deep_update(merged, json.loads(env_raw))
        except Exception as exc:
            safe_print(f"Warning: failed to parse TASK_CONFIG_JSON: {exc}")

    return merged


def discover_datasets(data_root: Path) -> List[Dict[str, Any]]:
    datasets = []
    for meta_path in sorted(data_root.glob("*/base_meta.json")):
        dataset_dir = meta_path.parent
        base_path = dataset_dir / "base.npz"
        if not base_path.exists():
            continue
        try:
            with meta_path.open("r", encoding="utf-8") as handle:
                meta = json.load(handle)
        except Exception as exc:
            safe_print(f"Warning: could not read {meta_path}: {exc}")
            continue
        kind = meta.get("kind", "unknown")
        if kind == "text_public":
            continue
        splits_dir = dataset_dir / "splits"
        if not splits_dir.exists():
            continue
        datasets.append(
            {
                "name": meta.get("name", dataset_dir.name),
                "kind": kind,
                "meta": meta,
                "meta_path": meta_path,
                "dataset_dir": dataset_dir,
                "base_path": base_path,
                "splits_dir": splits_dir,
            }
        )
    return datasets


def discover_split_manifests(dataset: Dict[str, Any]) -> List[Dict[str, Any]]:
    manifests = []
    for manifest_path in sorted(dataset["splits_dir"].glob("*/manifest.json")):
        try:
            with manifest_path.open("r", encoding="utf-8") as handle:
                manifest = json.load(handle)
        except Exception as exc:
            safe_print(f"Warning: could not read split manifest {manifest_path}: {exc}")
            continue
        indices_path = manifest_path.parent / "indices.npz"
        if not indices_path.exists():
            continue
        manifests.append(
            {
                "manifest": manifest,
                "manifest_path": manifest_path,
                "indices_path": indices_path,
                "split_id": manifest.get("split_id", manifest_path.parent.name),
            }
        )
    return manifests


def load_base_arrays(base_path: Path) -> Dict[str, np.ndarray]:
    data = np.load(base_path, allow_pickle=True)
    arrays = {key: data[key] for key in data.files}
    if "X" not in arrays or "y" not in arrays:
        raise ValueError(f"Expected X and y in {base_path}, found {sorted(arrays)}")
    arrays["X"] = np.asarray(arrays["X"])
    arrays["y"] = np.asarray(arrays["y"]).astype(int)
    return arrays


def load_split_indices(indices_path: Path) -> Dict[str, np.ndarray]:
    data = np.load(indices_path, allow_pickle=True)
    required = {"train", "validation", "test"}
    found = set(data.files)
    missing = required - found
    if missing:
        raise ValueError(f"Missing split arrays {sorted(missing)} in {indices_path}")
    return {key: np.asarray(data[key]).astype(int) for key in required}


def build_model(model_name: str, config: Dict[str, Any], seed: int) -> BaseEstimator:
    if model_name == "logistic_regression":
        return LogisticRegression(
            max_iter=int(config.get("max_iter", 1000)),
            C=float(config.get("C", 1.0)),
            solver=str(config.get("solver", "lbfgs")),
            random_state=seed,
        )
    if model_name == "random_forest":
        return RandomForestClassifier(
            n_estimators=int(config.get("n_estimators", 300)),
            max_depth=None if config.get("max_depth", None) is None else int(config["max_depth"]),
            min_samples_leaf=int(config.get("min_samples_leaf", 2)),
            n_jobs=int(config.get("n_jobs", -1)),
            random_state=seed,
        )
    if model_name == "gradient_boosted_trees":
        return HistGradientBoostingClassifier(
            learning_rate=float(config.get("learning_rate", 0.05)),
            max_iter=int(config.get("max_iter", 200)),
            max_depth=None if config.get("max_depth", None) is None else int(config["max_depth"]),
            min_samples_leaf=int(config.get("min_samples_leaf", 20)),
            l2_regularization=float(config.get("l2_regularization", 0.0)),
            random_state=seed,
        )
    raise ValueError(f"Unsupported model: {model_name}")


def get_model_outputs(model: BaseEstimator, X: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    if not hasattr(model, "predict_proba"):
        raise ValueError(f"Model {type(model).__name__} does not support predict_proba")
    probs = np.asarray(model.predict_proba(X), dtype=float)
    if probs.ndim != 2 or probs.shape[1] != 2:
        raise ValueError(f"Expected binary probabilities, got shape {probs.shape}")
    prob_pos = np.clip(probs[:, 1], 1e-12, 1.0 - 1e-12)
    if hasattr(model, "decision_function"):
        raw_scores = np.asarray(model.decision_function(X), dtype=float).reshape(-1)
    else:
        raw_scores = safe_logit(prob_pos)
    return np.column_stack([1.0 - prob_pos, prob_pos]), raw_scores


def build_calibrator(calibration_name: str):
    if calibration_name == "none":
        return IdentityCalibrator()
    if calibration_name == "platt":
        return PlattCalibrator()
    if calibration_name == "isotonic":
        return IsotonicCalibrator()
    if calibration_name == "temperature":
        return TemperatureCalibrator()
    raise ValueError(f"Unsupported calibrator: {calibration_name}")


def save_pickle(path: Path, obj: Any) -> None:
    ensure_dir(path.parent)
    with path.open("wb") as handle:
        pickle.dump(obj, handle, protocol=pickle.HIGHEST_PROTOCOL)


def make_prediction_frame(
    dataset_name: str,
    dataset_kind: str,
    split_id: str,
    model_name: str,
    calibration_name: str,
    eval_split: str,
    row_indices: np.ndarray,
    y_true: np.ndarray,
    prob_pos: np.ndarray,
    extra_prob_columns: Optional[Dict[str, np.ndarray]] = None,
) -> pd.DataFrame:
    prob_pos = np.asarray(prob_pos, dtype=float)
    prob_neg = 1.0 - prob_pos
    entropy_bits = binary_entropy_bits(prob_pos)
    base = pd.DataFrame(
        {
            "dataset": dataset_name,
            "dataset_kind": dataset_kind,
            "split_id": split_id,
            "model_family": model_name,
            "calibration_method": calibration_name,
            "eval_split": eval_split,
            "row_index": np.asarray(row_indices, dtype=int),
            "y_true": np.asarray(y_true, dtype=int),
            "entropy_bits": entropy_bits,
        }
    )

    long = pd.concat(
        [
            base.assign(class_label=0, probability=prob_neg),
            base.assign(class_label=1, probability=prob_pos),
        ],
        ignore_index=True,
    )

    if extra_prob_columns:
        for key, values in extra_prob_columns.items():
            values = np.asarray(values)
            base[key] = values
        long = long.merge(
            base[["row_index"] + list(extra_prob_columns.keys())],
            on="row_index",
            how="left",
        )

    return long


def save_prediction_frame(path: Path, frame: pd.DataFrame) -> None:
    ensure_dir(path.parent)
    frame.to_csv(path, index=False, compression="gzip")


def summarize_metrics(metrics_df: pd.DataFrame) -> Dict[str, Any]:
    if metrics_df.empty:
        return {
            "rows": 0,
            "by_eval_split": {},
            "by_model": {},
            "by_calibration": {},
        }

    metric_columns = ["accuracy", "brier_score", "log_loss", "roc_auc", "ece_15", "mean_entropy_bits"]

    def grouped_summary(group_cols: List[str]) -> List[Dict[str, Any]]:
        summary_rows = []
        grouped = metrics_df.groupby(group_cols, dropna=False)
        for keys, group in grouped:
            if not isinstance(keys, tuple):
                keys = (keys,)
            row = {col: key for col, key in zip(group_cols, keys)}
            row["n_rows"] = int(len(group))
            for col in metric_columns:
                vals = pd.to_numeric(group[col], errors="coerce")
                row[f"{col}_mean"] = float(vals.mean()) if len(vals) else float("nan")
                row[f"{col}_std"] = float(vals.std(ddof=0)) if len(vals) else float("nan")
            summary_rows.append(row)
        return summary_rows

    return {
        "rows": int(len(metrics_df)),
        "by_eval_split": grouped_summary(["eval_split"]),
        "by_model": grouped_summary(["model_family", "eval_split"]),
        "by_calibration": grouped_summary(["calibration_method", "eval_split"]),
    }


def should_skip_combo(
    skip_existing: bool,
    prediction_paths: Iterable[Path],
    model_path: Path,
    calibrator_path: Path,
) -> bool:
    if not skip_existing:
        return False
    if not model_path.exists() or not calibrator_path.exists():
        return False
    return all(path.exists() for path in prediction_paths)


def run() -> Dict[str, Any]:
    start_time = time.time()

    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    repo_root = find_project_root(script_path)
    project_dir = task_dir.parent.parent
    data_root = task_dir.parent / "task_01" / "data"

    outputs_dir = task_dir / "outputs"
    artifacts_dir = task_dir / "artifacts"
    metrics_dir = outputs_dir / "metrics"
    predictions_dir = outputs_dir / "predictions"

    ensure_dir(outputs_dir)
    ensure_dir(artifacts_dir)
    ensure_dir(metrics_dir)
    ensure_dir(predictions_dir)

    config = load_config(task_dir)
    skip_existing = bool(config.get("runtime", {}).get("skip_existing", False))

    safe_print(f"[info] script_path={script_path}")
    safe_print(f"[info] repo_root={repo_root}")
    safe_print(f"[info] task_dir={task_dir}")
    safe_print(f"[info] data_root={data_root}")

    if not data_root.exists():
        raise FileNotFoundError(f"Required input directory not found: {data_root}")

    datasets = discover_datasets(data_root)
    if not datasets:
        raise RuntimeError(f"No tabular/synthetic datasets with splits found under {data_root}")

    enabled_models = [name for name, cfg in config["models"].items() if cfg.get("enabled", True)]
    enabled_calibrators = [name for name, cfg in config["calibration"].items() if cfg.get("enabled", True)]

    if not enabled_models:
        raise RuntimeError("No enabled models in configuration")
    if not enabled_calibrators:
        raise RuntimeError("No enabled calibration methods in configuration")

    metrics_rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    manifest_rows: List[Dict[str, Any]] = []

    total_splits = 0
    total_model_runs = 0
    total_calibration_runs = 0

    for dataset in datasets:
        dataset_name = dataset["name"]
        dataset_kind = dataset["kind"]
        safe_print(f"[dataset] {dataset_name} ({dataset_kind})")

        split_specs = discover_split_manifests(dataset)
        total_splits += len(split_specs)

        if not split_specs:
            safe_print(f"[warn] no split manifests found for {dataset_name}")
            continue

        try:
            arrays = load_base_arrays(dataset["base_path"])
        except Exception as exc:
            error = {
                "dataset": dataset_name,
                "stage": "load_base_arrays",
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
            errors.append(error)
            safe_print(f"[error] failed loading base arrays for {dataset_name}: {exc}")
            continue

        X = np.asarray(arrays["X"], dtype=np.float32)
        y = np.asarray(arrays["y"], dtype=int)
        oracle_posterior = arrays.get("posterior")
        oracle_logits = arrays.get("logits")

        for split_spec in split_specs:
            split_id = split_spec["split_id"]
            manifest = split_spec["manifest"]
            safe_print(f"[split] {dataset_name} split_id={split_id}")

            try:
                indices = load_split_indices(split_spec["indices_path"])
            except Exception as exc:
                error = {
                    "dataset": dataset_name,
                    "split_id": split_id,
                    "stage": "load_split_indices",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
                errors.append(error)
                safe_print(f"[error] failed loading indices for {dataset_name}/{split_id}: {exc}")
                continue

            train_idx = indices["train"]
            val_idx = indices["validation"]
            test_idx = indices["test"]

            X_train, y_train = X[train_idx], y[train_idx]
            X_val, y_val = X[val_idx], y[val_idx]
            X_test, y_test = X[test_idx], y[test_idx]

            split_seed = int(manifest.get("seed", 0))

            split_info = {
                "dataset": dataset_name,
                "dataset_kind": dataset_kind,
                "split_id": split_id,
                "seed": split_seed,
                "requested_prevalence": manifest.get("requested_prevalence"),
                "realized_prevalence_subset": manifest.get("realized_prevalence_subset"),
                "train_size": int(len(train_idx)),
                "validation_size": int(len(val_idx)),
                "test_size": int(len(test_idx)),
                "train_positive_rate": float(y_train.mean()) if len(y_train) else None,
                "validation_positive_rate": float(y_val.mean()) if len(y_val) else None,
                "test_positive_rate": float(y_test.mean()) if len(y_test) else None,
            }
            manifest_rows.append(split_info)

            for model_name in enabled_models:
                model_cfg = config["models"][model_name]
                model_artifact_path = artifacts_dir / "models" / dataset_name / split_id / f"{model_name}.pkl"

                raw_val_pred_path = predictions_dir / dataset_name / split_id / model_name / "raw_validation_predictions.csv.gz"
                raw_test_pred_path = predictions_dir / dataset_name / split_id / model_name / "raw_test_predictions.csv.gz"

                safe_print(f"[model] {dataset_name}/{split_id} model={model_name}")
                total_model_runs += 1

                try:
                    model = build_model(model_name, model_cfg, seed=split_seed)
                    model.fit(X_train, y_train)
                    save_pickle(model_artifact_path, model)

                    val_probs_raw, val_scores_raw = get_model_outputs(model, X_val)
                    test_probs_raw, test_scores_raw = get_model_outputs(model, X_test)

                    raw_val_frame = make_prediction_frame(
                        dataset_name=dataset_name,
                        dataset_kind=dataset_kind,
                        split_id=split_id,
                        model_name=model_name,
                        calibration_name="raw",
                        eval_split="validation",
                        row_indices=val_idx,
                        y_true=y_val,
                        prob_pos=val_probs_raw[:, 1],
                    )
                    raw_test_frame = make_prediction_frame(
                        dataset_name=dataset_name,
                        dataset_kind=dataset_kind,
                        split_id=split_id,
                        model_name=model_name,
                        calibration_name="raw",
                        eval_split="test",
                        row_indices=test_idx,
                        y_true=y_test,
                        prob_pos=test_probs_raw[:, 1],
                    )
                    save_prediction_frame(raw_val_pred_path, raw_val_frame)
                    save_prediction_frame(raw_test_pred_path, raw_test_frame)

                    raw_val_metrics = compute_metrics(y_val, val_probs_raw[:, 1])
                    raw_test_metrics = compute_metrics(y_test, test_probs_raw[:, 1])

                    metrics_rows.append(
                        {
                            **split_info,
                            "model_family": model_name,
                            "calibration_method": "raw",
                            "eval_split": "validation",
                            **raw_val_metrics,
                        }
                    )
                    metrics_rows.append(
                        {
                            **split_info,
                            "model_family": model_name,
                            "calibration_method": "raw",
                            "eval_split": "test",
                            **raw_test_metrics,
                        }
                    )

                    for calibration_name in enabled_calibrators:
                        calibrator_artifact_path = artifacts_dir / "calibrators" / dataset_name / split_id / model_name / f"{calibration_name}.pkl"
                        calibration_meta_path = artifacts_dir / "calibrators" / dataset_name / split_id / model_name / f"{calibration_name}.json"
                        val_pred_path = predictions_dir / dataset_name / split_id / model_name / calibration_name / "validation_predictions.csv.gz"
                        test_pred_path = predictions_dir / dataset_name / split_id / model_name / calibration_name / "test_predictions.csv.gz"

                        if should_skip_combo(skip_existing, [val_pred_path, test_pred_path], model_artifact_path, calibrator_artifact_path):
                            safe_print(f"[skip] existing outputs for {dataset_name}/{split_id}/{model_name}/{calibration_name}")
                            continue

                        safe_print(f"[calibrate] {dataset_name}/{split_id} model={model_name} calibration={calibration_name}")
                        total_calibration_runs += 1

                        calibrator = build_calibrator(calibration_name)
                        calibrator.fit(val_scores_raw, val_probs_raw[:, 1], y_val)
                        save_pickle(calibrator_artifact_path, calibrator)

                        calibration_meta = {
                            "dataset": dataset_name,
                            "dataset_kind": dataset_kind,
                            "split_id": split_id,
                            "model_family": model_name,
                            "calibration_method": calibration_name,
                            "params": to_jsonable(calibrator.get_params()),
                        }
                        write_json(calibration_meta_path, calibration_meta)

                        val_probs_cal = calibrator.predict_proba(val_scores_raw, val_probs_raw[:, 1])
                        test_probs_cal = calibrator.predict_proba(test_scores_raw, test_probs_raw[:, 1])

                        extra_val = {
                            "raw_score": val_scores_raw,
                            "raw_prob_pos": val_probs_raw[:, 1],
                        }
                        extra_test = {
                            "raw_score": test_scores_raw,
                            "raw_prob_pos": test_probs_raw[:, 1],
                        }
                        if oracle_posterior is not None:
                            extra_val["oracle_prob_pos"] = np.asarray(oracle_posterior)[val_idx]
                            extra_test["oracle_prob_pos"] = np.asarray(oracle_posterior)[test_idx]
                        if oracle_logits is not None:
                            extra_val["oracle_logit"] = np.asarray(oracle_logits)[val_idx]
                            extra_test["oracle_logit"] = np.asarray(oracle_logits)[test_idx]

                        val_frame = make_prediction_frame(
                            dataset_name=dataset_name,
                            dataset_kind=dataset_kind,
                            split_id=split_id,
                            model_name=model_name,
                            calibration_name=calibration_name,
                            eval_split="validation",
                            row_indices=val_idx,
                            y_true=y_val,
                            prob_pos=val_probs_cal[:, 1],
                            extra_prob_columns=extra_val,
                        )
                        test_frame = make_prediction_frame(
                            dataset_name=dataset_name,
                            dataset_kind=dataset_kind,
                            split_id=split_id,
                            model_name=model_name,
                            calibration_name=calibration_name,
                            eval_split="test",
                            row_indices=test_idx,
                            y_true=y_test,
                            prob_pos=test_probs_cal[:, 1],
                            extra_prob_columns=extra_test,
                        )

                        save_prediction_frame(val_pred_path, val_frame)
                        save_prediction_frame(test_pred_path, test_frame)

                        val_metrics = compute_metrics(y_val, val_probs_cal[:, 1])
                        test_metrics = compute_metrics(y_test, test_probs_cal[:, 1])

                        metrics_rows.append(
                            {
                                **split_info,
                                "model_family": model_name,
                                "calibration_method": calibration_name,
                                "eval_split": "validation",
                                **val_metrics,
                            }
                        )
                        metrics_rows.append(
                            {
                                **split_info,
                                "model_family": model_name,
                                "calibration_method": calibration_name,
                                "eval_split": "test",
                                **test_metrics,
                            }
                        )

                except Exception as exc:
                    error = {
                        "dataset": dataset_name,
                        "dataset_kind": dataset_kind,
                        "split_id": split_id,
                        "model_family": model_name,
                        "stage": "train_or_calibrate",
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                    errors.append(error)
                    safe_print(f"[error] failed for {dataset_name}/{split_id}/{model_name}: {exc}")
                    continue

                metrics_df_partial = pd.DataFrame(metrics_rows)
                metrics_csv_path = metrics_dir / "metrics.csv"
                metrics_df_partial.to_csv(metrics_csv_path, index=False)
                pd.DataFrame(manifest_rows).to_csv(metrics_dir / "split_manifest.csv", index=False)
                write_json(outputs_dir / "errors.json", errors)

    metrics_df = pd.DataFrame(metrics_rows)
    split_manifest_df = pd.DataFrame(manifest_rows)

    metrics_csv_path = metrics_dir / "metrics.csv"
    split_manifest_csv_path = metrics_dir / "split_manifest.csv"
    metrics_df.to_csv(metrics_csv_path, index=False)
    split_manifest_df.to_csv(split_manifest_csv_path, index=False)
    write_json(outputs_dir / "errors.json", errors)

    results = {
        "status": "success" if not errors else "completed_with_errors",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "task": "Tabular Baseline Classifiers and Probability Calibration",
        "script_path": str(script_path),
        "repo_root": str(repo_root),
        "project_dir": str(project_dir),
        "task_dir": str(task_dir),
        "data_root": str(data_root),
        "outputs_dir": str(outputs_dir),
        "artifacts_dir": str(artifacts_dir),
        "config": to_jsonable(config),
        "dataset_count": int(len(datasets)),
        "split_count": int(total_splits),
        "model_run_count": int(total_model_runs),
        "calibration_run_count": int(total_calibration_runs),
        "metrics_rows": int(len(metrics_df)),
        "error_count": int(len(errors)),
        "metrics_csv": str(metrics_csv_path),
        "split_manifest_csv": str(split_manifest_csv_path),
        "errors_json": str(outputs_dir / "errors.json"),
        "summary": summarize_metrics(metrics_df),
        "runtime_seconds": float(time.time() - start_time),
    }

    return results


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    results_path = task_dir / "results.json"
    status_path = task_dir / "status.json"

    try:
        results = run()
        write_json(results_path, to_jsonable(results))
        write_json(
            status_path,
            {
                "status": results["status"],
                "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                "results_path": str(results_path),
            },
        )
        safe_print(f"[done] status={results['status']} runtime_seconds={results['runtime_seconds']:.2f}")
        return 0 if results["status"] == "success" else 1
    except Exception as exc:
        failure = {
            "status": "failed",
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, failure)
        write_json(status_path, failure)
        safe_print(f"[fatal] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())