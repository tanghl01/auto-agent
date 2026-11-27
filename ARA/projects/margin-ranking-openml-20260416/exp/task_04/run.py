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


def _ensure_user_site() -> None:
    import site
    from pathlib import Path

    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    candidates = []
    try:
        candidates.extend(site.getsitepackages())
    except Exception:
        pass
    try:
        candidates.append(site.getusersitepackages())
    except Exception:
        pass
    home = Path.home()
    candidates.extend(
        [
            home / ".local" / "lib" / f"python{version}" / "site-packages",
            home / ".local" / "lib" / f"python{version}" / "dist-packages",
        ]
    )
    seen = set()
    for candidate in candidates:
        candidate = str(candidate)
        if candidate in seen:
            continue
        seen.add(candidate)
        if os.path.isdir(candidate) and candidate not in sys.path:
            sys.path.append(candidate)


_ensure_user_site()

import gzip
import importlib
import importlib.metadata as md
import inspect
import json
import math
import pickle
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def require_module(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise RuntimeError(f"Required package '{name}' could not be imported: {type(exc).__name__}: {exc}") from exc


np = require_module("numpy")
pd = require_module("pandas")
sklearn = require_module("sklearn")

from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def safe_log_loss(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    try:
        probs = np.clip(np.asarray(probs, dtype=float), 1e-6, 1.0 - 1e-6)
        return float(log_loss(y_true, probs, labels=[0, 1]))
    except Exception:
        return None


def safe_roc_auc(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    if len(np.unique(y_true)) < 2:
        return None
    try:
        return float(roc_auc_score(y_true, probs))
    except Exception:
        return None


def brier_score(y_true: np.ndarray, probs: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=float)
    probs = np.asarray(probs, dtype=float)
    return float(np.mean((probs - y_true) ** 2))


def sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    x = np.clip(x, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-x))


def softmax(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=float)
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    expv = np.exp(np.clip(shifted, -60.0, 60.0))
    denom = np.sum(expv, axis=1, keepdims=True)
    denom = np.where(denom <= 0.0, 1.0, denom)
    return expv / denom


def normalize_rows(probs: np.ndarray) -> np.ndarray:
    probs = np.asarray(probs, dtype=float)
    probs = np.clip(probs, 1e-12, None)
    denom = np.sum(probs, axis=1, keepdims=True)
    denom = np.where(denom <= 0.0, 1.0, denom)
    return probs / denom


def top2_margin(scores: np.ndarray) -> np.ndarray:
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 2 or scores.shape[1] < 2:
        raise ValueError(f"Need a 2D score array with at least 2 classes, got shape={scores.shape}")
    top2 = np.partition(scores, kth=scores.shape[1] - 2, axis=1)[:, -2:]
    return top2[:, 1] - top2[:, 0]


def predictive_entropy_acceptance(probs: np.ndarray) -> np.ndarray:
    probs = normalize_rows(probs)
    n_classes = max(2, probs.shape[1])
    entropy = -np.sum(probs * np.log(np.clip(probs, 1e-12, 1.0)), axis=1)
    max_entropy = math.log(float(n_classes))
    if max_entropy <= 0.0:
        return np.ones(probs.shape[0], dtype=float)
    acceptance = 1.0 - (entropy / max_entropy)
    return np.clip(acceptance, 0.0, 1.0)


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> tuple[float, dict[str, Any]]:
    logits = np.asarray(logits, dtype=float)
    labels = np.asarray(labels, dtype=int)
    if logits.ndim != 2 or logits.shape[0] != labels.shape[0]:
        raise ValueError("Temperature scaling requires logits with shape [n_examples, n_classes] aligned to labels")
    base_loss = float(log_loss(labels, softmax(logits), labels=list(range(logits.shape[1]))))
    grid = np.concatenate(
        [
            np.linspace(0.05, 1.0, 20),
            np.linspace(1.0, 3.0, 21)[1:],
            np.linspace(3.0, 10.0, 15)[1:],
        ]
    )
    losses = []
    best_t = 1.0
    best_loss = base_loss
    for temperature in grid:
        probs = softmax(logits / float(temperature))
        loss = float(log_loss(labels, probs, labels=list(range(logits.shape[1]))))
        losses.append({"temperature": float(temperature), "nll": loss})
        if loss < best_loss:
            best_loss = loss
            best_t = float(temperature)
    return best_t, {"base_nll": base_loss, "best_nll": best_loss, "grid_results_head": losses[:10], "n_grid": int(len(grid))}


@dataclass
class ConstantCalibrator:
    value: float
    name: str

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        scores = np.asarray(scores)
        return np.full(scores.shape[0], float(self.value), dtype=float)


@dataclass
class LogisticScoreCalibrator:
    model: Any

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        arr = np.asarray(scores, dtype=float).reshape(-1, 1)
        probs = self.model.predict_proba(arr)
        return np.asarray(probs[:, 1], dtype=float)


@dataclass
class IsotonicScoreCalibrator:
    model: Any

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        arr = np.asarray(scores, dtype=float).reshape(-1)
        preds = self.model.predict(arr)
        return np.clip(np.asarray(preds, dtype=float), 0.0, 1.0)


def fit_acceptance_calibrators(scores: np.ndarray, correctness: np.ndarray) -> dict[str, Any]:
    scores = np.asarray(scores, dtype=float).reshape(-1)
    correctness = np.asarray(correctness, dtype=int).reshape(-1)
    if scores.shape[0] != correctness.shape[0]:
        raise ValueError("scores and correctness must be aligned")
    mean_correct = float(np.mean(correctness)) if correctness.size else 0.0
    outputs: dict[str, Any] = {}
    if scores.size == 0:
        constant = ConstantCalibrator(value=mean_correct, name="empty")
        for name in ["logistic", "isotonic"]:
            outputs[name] = {"calibrator": constant, "fitted": False, "reason": "empty_input"}
        return outputs
    if len(np.unique(correctness)) < 2:
        reason = "single_class_validation_correctness"
        for name in ["logistic", "isotonic"]:
            outputs[name] = {"calibrator": ConstantCalibrator(value=mean_correct, name=name), "fitted": False, "reason": reason}
        return outputs
    if len(np.unique(scores)) < 2:
        reason = "constant_validation_score"
        for name in ["logistic", "isotonic"]:
            outputs[name] = {"calibrator": ConstantCalibrator(value=mean_correct, name=name), "fitted": False, "reason": reason}
        return outputs
    logistic_model = LogisticRegression(max_iter=1000, solver="lbfgs")
    logistic_model.fit(scores.reshape(-1, 1), correctness)
    isotonic_model = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    isotonic_model.fit(scores, correctness)
    outputs["logistic"] = {"calibrator": LogisticScoreCalibrator(logistic_model), "fitted": True, "reason": None}
    outputs["isotonic"] = {"calibrator": IsotonicScoreCalibrator(isotonic_model), "fitted": True, "reason": None}
    return outputs


def prediction_schema(files: list[str]) -> str:
    names = set(files)
    if {"row_indices", "y_true", "y_pred", "class_names", "probabilities"}.issubset(names):
        return "task_02_baseline"
    if {"logits", "probabilities", "predictions", "labels"}.issubset(names):
        return "task_03_neural"
    return "unknown"


@dataclass
class RunSpec:
    source_task: str
    dataset_slug: str
    model_family: str
    seed: int
    metadata_path: Path
    validation_path: Path
    test_path: Path


@dataclass
class SplitPayload:
    row_indices: np.ndarray
    labels_idx: np.ndarray
    predictions_idx: np.ndarray
    label_names: list[str]
    probabilities: np.ndarray
    logits: np.ndarray | None
    raw_scores: np.ndarray | None
    schema: str


def project_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task_01": exp_dir / "task_01",
        "task_02": exp_dir / "task_02",
        "task_03": exp_dir / "task_03",
        "output_dir": task_dir / "outputs",
    }


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def discover_runs(task_dir: Path, task_02: Path, task_03: Path) -> list[RunSpec]:
    runs: list[RunSpec] = []
    for metadata_path in sorted(task_02.glob("artifacts/*/seed_*/metadata.json")):
        dataset_slug = metadata_path.parent.parent.name
        seed_str = metadata_path.parent.name.split("_", 1)[-1]
        try:
            seed = int(seed_str)
        except Exception:
            continue
        runs.append(
            RunSpec(
                source_task="task_02",
                dataset_slug=dataset_slug,
                model_family="gbdt",
                seed=seed,
                metadata_path=metadata_path,
                validation_path=metadata_path.parent / "validation_predictions.npz",
                test_path=metadata_path.parent / "test_predictions.npz",
            )
        )
    for metadata_path in sorted(task_03.glob("artifacts/*/*/seed_*/metadata.json")):
        dataset_slug = metadata_path.parent.parent.parent.name
        model_family = metadata_path.parent.parent.name
        seed_str = metadata_path.parent.name.split("_", 1)[-1]
        try:
            seed = int(seed_str)
        except Exception:
            continue
        runs.append(
            RunSpec(
                source_task="task_03",
                dataset_slug=dataset_slug,
                model_family=model_family,
                seed=seed,
                metadata_path=metadata_path,
                validation_path=metadata_path.parent / "validation_predictions.npz",
                test_path=metadata_path.parent / "test_predictions.npz",
            )
        )
    deduped = {}
    for run in runs:
        key = (run.dataset_slug, run.model_family, run.seed)
        if key not in deduped:
            deduped[key] = run
    return [deduped[key] for key in sorted(deduped)]


def load_dataset_manifest(task_01: Path) -> dict[str, Any]:
    manifest = read_json(task_01 / "datasets" / "manifest.json")
    datasets = manifest.get("datasets", [])
    by_slug = {}
    for record in datasets:
        slug = str(record.get("dataset_slug"))
        by_slug[slug] = record
    return by_slug


def load_split_indices(task_01: Path, dataset_slug: str) -> dict[str, np.ndarray]:
    dataset_dir = task_01 / "datasets" / dataset_slug
    splits = read_json(dataset_dir / "splits.json")
    normalized = {}
    for key, values in splits.items():
        normalized[key] = np.asarray(values, dtype=int)
    if "calibration" in normalized and "validation" not in normalized:
        normalized["validation"] = normalized["calibration"]
    return normalized


def coerce_string_array(values: Any) -> np.ndarray:
    arr = np.asarray(values)
    if arr.dtype.kind in {"U", "S", "O"}:
        return arr.astype(str)
    return arr.astype(str)


def to_label_indices(labels: np.ndarray, label_names: list[str]) -> np.ndarray:
    labels = np.asarray(labels)
    if labels.dtype.kind in {"i", "u"}:
        return labels.astype(int)
    labels_as_str = labels.astype(str)
    mapping = {name: idx for idx, name in enumerate(label_names)}
    output = np.empty(labels_as_str.shape[0], dtype=int)
    for i, value in enumerate(labels_as_str):
        if value not in mapping:
            raise KeyError(f"Unknown label value '{value}' not found in label names")
        output[i] = mapping[value]
    return output


def load_split_payload(npz_path: Path, fallback_row_indices: np.ndarray | None) -> SplitPayload:
    if not npz_path.exists():
        raise FileNotFoundError(f"Missing predictions artifact: {npz_path}")
    data = np.load(npz_path, allow_pickle=True)
    schema = prediction_schema(list(data.files))
    if schema == "unknown":
        raise RuntimeError(f"Unknown prediction schema for {npz_path}: available keys={list(data.files)}")
    if schema == "task_02_baseline":
        label_names = [str(x) for x in np.asarray(data["class_names"]).tolist()]
        labels_idx = to_label_indices(coerce_string_array(data["y_true"]), label_names)
        predictions_idx = to_label_indices(coerce_string_array(data["y_pred"]), label_names)
        probabilities = normalize_rows(np.asarray(data["probabilities"], dtype=float))
        row_indices = np.asarray(data["row_indices"], dtype=int)
        raw_scores = np.asarray(data["raw_scores"], dtype=float) if "raw_scores" in data.files else None
        return SplitPayload(
            row_indices=row_indices,
            labels_idx=labels_idx,
            predictions_idx=predictions_idx,
            label_names=label_names,
            probabilities=probabilities,
            logits=raw_scores,
            raw_scores=raw_scores,
            schema=schema,
        )
    label_names = [str(x) for x in np.asarray(data["label_classes"]).tolist()] if "label_classes" in data.files else []
    probabilities = normalize_rows(np.asarray(data["probabilities"], dtype=float))
    logits = np.asarray(data["logits"], dtype=float)
    labels_idx = np.asarray(data["labels"], dtype=int)
    predictions_idx = np.asarray(data["predictions"], dtype=int)
    if fallback_row_indices is None:
        row_indices = np.arange(labels_idx.shape[0], dtype=int)
    else:
        row_indices = np.asarray(fallback_row_indices, dtype=int)
    return SplitPayload(
        row_indices=row_indices,
        labels_idx=labels_idx,
        predictions_idx=predictions_idx,
        label_names=label_names,
        probabilities=probabilities,
        logits=logits,
        raw_scores=logits,
        schema=schema,
    )


def infer_score_vectors(payload: SplitPayload) -> np.ndarray:
    if payload.raw_scores is not None:
        return np.asarray(payload.raw_scores, dtype=float)
    if payload.logits is not None:
        return np.asarray(payload.logits, dtype=float)
    return np.asarray(payload.probabilities, dtype=float)


def build_methods(validation: SplitPayload, test: SplitPayload) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    val_probs = validation.probabilities
    test_probs = test.probabilities
    val_scores = infer_score_vectors(validation)
    test_scores = infer_score_vectors(test)
    methods: list[dict[str, Any]] = []
    manifest: dict[str, Any] = {}
    methods.append(
        {
            "method_id": "max_softmax",
            "group": "control",
            "ranking_validation": np.max(val_probs, axis=1),
            "ranking_test": np.max(test_probs, axis=1),
            "uncalibrated_validation": np.max(val_probs, axis=1),
            "uncalibrated_test": np.max(test_probs, axis=1),
            "score_source": "probabilities",
        }
    )
    manifest["max_softmax"] = {
        "group": "control",
        "score_source": "probabilities",
        "ranking_score": "max(probabilities)",
        "uncalibrated_acceptance": "max(probabilities)",
        "calibrators": ["logistic", "isotonic"],
    }
    if validation.logits is not None and test.logits is not None:
        temperature, temperature_info = fit_temperature(validation.logits, validation.labels_idx)
        val_temp_probs = softmax(validation.logits / temperature)
        test_temp_probs = softmax(test.logits / temperature)
        methods.append(
            {
                "method_id": "temperature_scaled_max_softmax",
                "group": "control",
                "ranking_validation": np.max(val_temp_probs, axis=1),
                "ranking_test": np.max(test_temp_probs, axis=1),
                "uncalibrated_validation": np.max(val_temp_probs, axis=1),
                "uncalibrated_test": np.max(test_temp_probs, axis=1),
                "score_source": "temperature_scaled_logits",
                "temperature": float(temperature),
                "temperature_info": temperature_info,
            }
        )
        manifest["temperature_scaled_max_softmax"] = {
            "group": "control",
            "score_source": "temperature_scaled_logits",
            "temperature_fit": {
                "objective": "validation multiclass negative log-likelihood",
                "uses_only_validation_data": True,
                "temperature": float(temperature),
            },
            "ranking_score": "max(softmax(logits / T))",
            "uncalibrated_acceptance": "max(softmax(logits / T))",
            "calibrators": ["logistic", "isotonic"],
        }
    entropy_val = predictive_entropy_acceptance(val_probs)
    entropy_test = predictive_entropy_acceptance(test_probs)
    methods.append(
        {
            "method_id": "predictive_entropy",
            "group": "control",
            "ranking_validation": entropy_val,
            "ranking_test": entropy_test,
            "uncalibrated_validation": entropy_val,
            "uncalibrated_test": entropy_test,
            "score_source": "probabilities",
        }
    )
    manifest["predictive_entropy"] = {
        "group": "control",
        "score_source": "probabilities",
        "ranking_score": "1 - normalized_predictive_entropy(probabilities)",
        "uncalibrated_acceptance": "1 - normalized_predictive_entropy(probabilities)",
        "calibrators": ["logistic", "isotonic"],
    }
    val_margin = top2_margin(val_scores)
    test_margin = top2_margin(test_scores)
    methods.append(
        {
            "method_id": "raw_top2_margin",
            "group": "main",
            "ranking_validation": val_margin,
            "ranking_test": test_margin,
            "uncalibrated_validation": None,
            "uncalibrated_test": None,
            "score_source": "logits_or_score_vectors",
        }
    )
    manifest["raw_top2_margin"] = {
        "group": "main",
        "score_source": "logits_or_score_vectors",
        "ranking_score": "top1(score_vector) - top2(score_vector)",
        "uncalibrated_acceptance": None,
        "calibrators": ["logistic", "isotonic"],
    }
    manifest["calibrated_top2_margin"] = {
        "group": "main",
        "score_source": "logits_or_score_vectors",
        "ranking_score": "top1(score_vector) - top2(score_vector)",
        "uncalibrated_acceptance": None,
        "calibrated_acceptance": {
            "logistic": "logistic(top2_margin)",
            "isotonic": "isotonic(top2_margin)",
        },
    }
    return methods, manifest


def evaluate_calibration(y_true: np.ndarray, probs: np.ndarray) -> dict[str, Any]:
    return {
        "mean_prediction": float(np.mean(probs)) if probs.size else None,
        "mean_outcome": float(np.mean(y_true)) if y_true.size else None,
        "brier": brier_score(y_true, probs) if probs.size else None,
        "log_loss": safe_log_loss(y_true, probs),
        "roc_auc": safe_roc_auc(y_true, probs),
    }


def write_dataframe_csv_gz(path: Path, frame: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        frame.to_csv(handle, index=False)


def process_run(run: RunSpec, task_01: Path, output_dir: Path) -> dict[str, Any]:
    metadata = read_json(run.metadata_path)
    split_indices = load_split_indices(task_01, run.dataset_slug)
    validation_rows = split_indices.get("validation")
    test_rows = split_indices.get("test")
    validation = load_split_payload(run.validation_path, validation_rows)
    test = load_split_payload(run.test_path, test_rows)
    if validation_rows is not None and validation.row_indices.shape[0] != validation_rows.shape[0]:
        raise ValueError(f"Validation row index length mismatch for {run.dataset_slug}/{run.model_family}/seed_{run.seed}")
    if test_rows is not None and test.row_indices.shape[0] != test_rows.shape[0]:
        raise ValueError(f"Test row index length mismatch for {run.dataset_slug}/{run.model_family}/seed_{run.seed}")
    val_correct = (validation.predictions_idx == validation.labels_idx).astype(int)
    test_correct = (test.predictions_idx == test.labels_idx).astype(int)
    methods, method_manifest = build_methods(validation, test)
    run_dir = output_dir / run.dataset_slug / run.model_family / f"seed_{run.seed}"
    run_dir.mkdir(parents=True, exist_ok=True)
    validation_rows_out = []
    test_rows_out = []
    calibrators_payload = {}
    diagnostics = {
        "dataset_slug": run.dataset_slug,
        "model_family": run.model_family,
        "seed": run.seed,
        "source_task": run.source_task,
        "validation_size": int(validation.labels_idx.shape[0]),
        "test_size": int(test.labels_idx.shape[0]),
        "validation_accuracy": float(np.mean(val_correct)),
        "test_accuracy": float(np.mean(test_correct)),
        "methods": {},
    }
    for method in methods:
        method_id = method["method_id"]
        rank_val = np.asarray(method["ranking_validation"], dtype=float)
        rank_test = np.asarray(method["ranking_test"], dtype=float)
        calibrators = fit_acceptance_calibrators(rank_val, val_correct)
        calibrators_payload[method_id] = {"score_source": method.get("score_source"), "calibrators": {}}
        method_diag = {
            "group": method.get("group"),
            "score_source": method.get("score_source"),
            "uncalibrated_validation": None,
            "uncalibrated_test": None,
            "calibrators": {},
        }
        unc_val = method.get("uncalibrated_validation")
        unc_test = method.get("uncalibrated_test")
        if unc_val is not None:
            unc_val = np.clip(np.asarray(unc_val, dtype=float), 0.0, 1.0)
            unc_test = np.clip(np.asarray(unc_test, dtype=float), 0.0, 1.0)
            method_diag["uncalibrated_validation"] = evaluate_calibration(val_correct, unc_val)
            method_diag["uncalibrated_test"] = evaluate_calibration(test_correct, unc_test)
        for calibrator_name, calibrator_info in calibrators.items():
            calibrator = calibrator_info["calibrator"]
            val_probs = np.clip(calibrator.predict_proba(rank_val), 0.0, 1.0)
            test_probs = np.clip(calibrator.predict_proba(rank_test), 0.0, 1.0)
            calibrators_payload[method_id]["calibrators"][calibrator_name] = calibrator
            method_diag["calibrators"][calibrator_name] = {
                "fitted": bool(calibrator_info["fitted"]),
                "reason": calibrator_info["reason"],
                "validation": evaluate_calibration(val_correct, val_probs),
                "test": evaluate_calibration(test_correct, test_probs),
            }
            if method_id == "raw_top2_margin" and calibrator_name in {"logistic", "isotonic"}:
                method_manifest["calibrated_top2_margin"][f"{calibrator_name}_validation_summary"] = method_diag["calibrators"][calibrator_name]["validation"]
        diagnostics["methods"][method_id] = method_diag
        for split_name, payload, correctness, row_store, rank_scores, unc_scores in [
            ("validation", validation, val_correct, validation_rows_out, rank_val, unc_val),
            ("test", test, test_correct, test_rows_out, rank_test, unc_test),
        ]:
            for idx in range(payload.labels_idx.shape[0]):
                row = {
                    "dataset_slug": run.dataset_slug,
                    "model_family": run.model_family,
                    "seed": run.seed,
                    "source_task": run.source_task,
                    "split": split_name,
                    "row_index": int(payload.row_indices[idx]),
                    "method_id": method_id,
                    "method_group": method.get("group"),
                    "schema": payload.schema,
                    "label_index": int(payload.labels_idx[idx]),
                    "prediction_index": int(payload.predictions_idx[idx]),
                    "correct": int(correctness[idx]),
                    "ranking_score": float(rank_scores[idx]),
                    "uncalibrated_acceptance": None if unc_scores is None else float(unc_scores[idx]),
                }
                if payload.label_names:
                    row["label_name"] = payload.label_names[int(payload.labels_idx[idx])]
                    row["prediction_name"] = payload.label_names[int(payload.predictions_idx[idx])]
                for calibrator_name, calibrator_info in calibrators.items():
                    calibrator = calibrator_info["calibrator"]
                    row[f"{calibrator_name}_acceptance"] = float(np.clip(calibrator.predict_proba(np.asarray([rank_scores[idx]], dtype=float))[0], 0.0, 1.0))
                row_store.append(row)
    validation_df = pd.DataFrame(validation_rows_out)
    test_df = pd.DataFrame(test_rows_out)
    write_dataframe_csv_gz(run_dir / "validation_scores.csv.gz", validation_df)
    write_dataframe_csv_gz(run_dir / "test_scores.csv.gz", test_df)
    with open(run_dir / "calibrators.pkl", "wb") as handle:
        pickle.dump(calibrators_payload, handle)
    write_json(run_dir / "diagnostics.json", diagnostics)
    write_json(run_dir / "method_manifest.json", method_manifest)
    return {
        "dataset_slug": run.dataset_slug,
        "model_family": run.model_family,
        "seed": run.seed,
        "source_task": run.source_task,
        "status": "success",
        "n_validation_examples": int(validation.labels_idx.shape[0]),
        "n_test_examples": int(test.labels_idx.shape[0]),
        "artifacts": {
            "validation_scores": str((run_dir / "validation_scores.csv.gz").relative_to(output_dir.parent)),
            "test_scores": str((run_dir / "test_scores.csv.gz").relative_to(output_dir.parent)),
            "calibrators": str((run_dir / "calibrators.pkl").relative_to(output_dir.parent)),
            "diagnostics": str((run_dir / "diagnostics.json").relative_to(output_dir.parent)),
            "method_manifest": str((run_dir / "method_manifest.json").relative_to(output_dir.parent)),
        },
        "validation_accuracy": float(np.mean(val_correct)),
        "test_accuracy": float(np.mean(test_correct)),
        "methods": sorted(diagnostics["methods"].keys()),
    }


def summarize_runs(run_results: list[dict[str, Any]]) -> dict[str, Any]:
    successes = [r for r in run_results if r.get("status") == "success"]
    failures = [r for r in run_results if r.get("status") != "success"]
    summary = {
        "total_runs": len(run_results),
        "successful_runs": len(successes),
        "failed_runs": len(failures),
        "success_rate": float(len(successes) / len(run_results)) if run_results else 0.0,
        "datasets": sorted({r["dataset_slug"] for r in successes}),
        "model_families": sorted({r["model_family"] for r in successes}),
        "seeds": sorted({int(r["seed"]) for r in successes}),
    }
    if successes:
        summary["validation_accuracy_mean"] = float(np.mean([r["validation_accuracy"] for r in successes]))
        summary["test_accuracy_mean"] = float(np.mean([r["test_accuracy"] for r in successes]))
    else:
        summary["validation_accuracy_mean"] = None
        summary["test_accuracy_mean"] = None
    return summary


def main() -> int:
    paths = project_paths()
    task_dir = paths["task_dir"]
    output_dir = paths["output_dir"]
    results_path = task_dir / "results.json"
    output_dir.mkdir(parents=True, exist_ok=True)
    environment = {
        "python": sys.version,
        "python_executable": sys.executable,
        "numpy": md.version("numpy") if importlib.util.find_spec("numpy") else None,
        "pandas": md.version("pandas") if importlib.util.find_spec("pandas") else None,
        "scikit_learn": md.version("scikit-learn") if importlib.util.find_spec("sklearn") else None,
        "logistic_regression_signature": str(inspect.signature(LogisticRegression.__init__)),
        "isotonic_regression_signature": str(inspect.signature(IsotonicRegression.__init__)),
    }
    results: dict[str, Any] = {
        "started_at": utc_now(),
        "task": "selective_score_calibration_and_control_comparisons",
        "project_root": str(task_dir),
        "environment": environment,
        "status": "running",
        "run_results": [],
        "summary": {},
    }
    write_json(results_path, results)
    try:
        safe_print(f"[info] project_root={task_dir}")
        runs = discover_runs(task_dir, paths["task_02"], paths["task_03"])
        safe_print(f"[info] discovered {len(runs)} run artifacts")
        if not runs:
            raise RuntimeError("No run artifacts were discovered under task_02/artifacts or task_03/artifacts")
        dataset_manifest = load_dataset_manifest(paths["task_01"])
        results["discovered_runs"] = len(runs)
        results["datasets_in_manifest"] = sorted(dataset_manifest.keys())
        run_results = []
        for idx, run in enumerate(runs, start=1):
            safe_print(f"[run {idx}/{len(runs)}] {run.dataset_slug} | {run.model_family} | seed={run.seed}")
            try:
                run_result = process_run(run, paths["task_01"], output_dir)
                run_results.append(run_result)
            except Exception as exc:
                run_results.append(
                    {
                        "dataset_slug": run.dataset_slug,
                        "model_family": run.model_family,
                        "seed": run.seed,
                        "source_task": run.source_task,
                        "status": "failed",
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                )
                safe_print(f"[error] {type(exc).__name__}: {exc}")
        summary = summarize_runs(run_results)
        method_manifest_global = {
            "created_at": utc_now(),
            "description": "Selective acceptance score comparisons using validation-only calibration and common per-example outputs",
            "score_definitions": [
                "max_softmax",
                "temperature_scaled_max_softmax",
                "predictive_entropy",
                "raw_top2_margin",
                "calibrated_top2_margin",
            ],
            "calibration_models": ["logistic", "isotonic"],
            "temperature_scaling": {
                "fit_split": "validation",
                "fit_target": "multiclass negative log-likelihood on validation labels",
            },
            "acceptance_calibration": {
                "fit_split": "validation",
                "fit_target": "binary correctness indicator on validation predictions",
                "leakage_prevention": "test labels are never used when fitting temperatures or calibrators",
            },
            "output_format": {
                "per_run_validation_scores": "outputs/<dataset>/<model>/seed_<seed>/validation_scores.csv.gz",
                "per_run_test_scores": "outputs/<dataset>/<model>/seed_<seed>/test_scores.csv.gz",
                "per_run_calibrators": "outputs/<dataset>/<model>/seed_<seed>/calibrators.pkl",
                "per_run_diagnostics": "outputs/<dataset>/<model>/seed_<seed>/diagnostics.json",
            },
        }
        write_json(output_dir / "method_manifest.json", method_manifest_global)
        results["completed_at"] = utc_now()
        results["status"] = "completed" if summary["failed_runs"] == 0 else "partial_failure"
        results["run_results"] = run_results
        results["summary"] = summary
        results["method_manifest_path"] = str((output_dir / "method_manifest.json").relative_to(task_dir))
        write_json(results_path, results)
        safe_print(f"[done] successful_runs={summary['successful_runs']} failed_runs={summary['failed_runs']}")
        return 0 if summary["failed_runs"] == 0 else 1
    except Exception as exc:
        results["completed_at"] = utc_now()
        results["status"] = "failed"
        results["error_type"] = type(exc).__name__
        results["error"] = str(exc)
        results["traceback"] = traceback.format_exc()
        write_json(results_path, results)
        safe_print(f"[fatal] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())