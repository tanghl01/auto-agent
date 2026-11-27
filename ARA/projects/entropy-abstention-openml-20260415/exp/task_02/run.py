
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.datasets import fetch_openml
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, OrdinalEncoder, StandardScaler

_ORIG_PRINT = print
_PRINT_BROKEN = False

RANDOM_SEED = 42
PROB_EPS = 1e-12

MODEL_ORDER = [
    "logistic_regression",
    "random_forest",
    "hist_gradient_boosting",
    "mlp",
]

MODEL_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "logistic_regression": {
        "max_iter": 400,
        "C": 1.0,
        "solver": "lbfgs",
    },
    "random_forest": {
        "n_estimators": 200,
        "max_depth": None,
        "min_samples_leaf": 1,
        "max_features": "sqrt",
        "bootstrap": True,
        "max_samples": 0.8,
        "n_jobs": -1,
    },
    "hist_gradient_boosting": {
        "learning_rate": 0.05,
        "max_iter": 200,
        "max_leaf_nodes": 31,
        "min_samples_leaf": 20,
        "l2_regularization": 0.0,
        "early_stopping": True,
        "validation_fraction": 0.1,
        "n_iter_no_change": 15,
    },
    "mlp": {
        "hidden_layer_sizes": [128, 64],
        "activation": "relu",
        "alpha": 1e-4,
        "batch_size": 256,
        "learning_rate_init": 1e-3,
        "max_iter": 120,
        "early_stopping": True,
        "validation_fraction": 0.1,
        "n_iter_no_change": 12,
    },
}


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    kwargs.setdefault("flush", True)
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


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def safe_relpath(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except Exception:
        return str(path)


def find_repo_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx > 0:
            return Path(*parts[:idx])
    return resolved.parent


def infer_target_name(bunch: Any, frame: Optional[pd.DataFrame]) -> str:
    target_name = getattr(getattr(bunch, "target", None), "name", None)
    if not target_name:
        details = dict(getattr(bunch, "details", {}) or {})
        target_name = details.get("default_target_attribute")
    if not target_name and frame is not None and len(frame.columns) > 0:
        target_name = frame.columns[-1]
    return str(target_name or "target")


def find_task01_dir(run_dir: Path) -> Path:
    candidates = [
        run_dir.parent / "task_01",
        run_dir / "task_01",
    ]
    for candidate in candidates:
        manifest = candidate / "datasets" / "manifest.json"
        if manifest.exists():
            return candidate
    raise FileNotFoundError(
        "Could not find task_01 inputs. Expected manifest at '../task_01/datasets/manifest.json' "
        "or './task_01/datasets/manifest.json' relative to this script."
    )


def make_one_hot_encoder() -> OneHotEncoder:
    try:
        return OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    except TypeError:
        return OneHotEncoder(handle_unknown="ignore", sparse=False)


def load_openml_frame(data_id: int, target_name: str) -> pd.DataFrame:
    bunch = fetch_openml(data_id=int(data_id), as_frame=True, parser="auto")
    frame = getattr(bunch, "frame", None)
    if frame is None:
        inferred_target = infer_target_name(bunch, None)
        inferred_target = inferred_target or target_name
        frame = pd.DataFrame(bunch.data)
        frame[inferred_target] = pd.Series(bunch.target, index=frame.index, name=inferred_target)
    else:
        frame = frame.copy()
        inferred_target = infer_target_name(bunch, frame)
        if inferred_target not in frame.columns and getattr(bunch, "target", None) is not None:
            frame[inferred_target] = pd.Series(bunch.target, index=frame.index, name=inferred_target)
    if target_name not in frame.columns:
        if inferred_target in frame.columns:
            frame[target_name] = frame[inferred_target]
        else:
            raise RuntimeError(f"Target column '{target_name}' not found for data_id={data_id}")
    return frame


def prepare_features(frame: pd.DataFrame, schema: Dict[str, Any], target_name: str) -> Tuple[pd.DataFrame, pd.Series]:
    numeric_columns = list(schema.get("numeric_columns", []))
    categorical_columns = list(schema.get("categorical_columns", []))
    feature_columns = numeric_columns + categorical_columns

    missing_columns = [column for column in feature_columns + [target_name] if column not in frame.columns]
    if missing_columns:
        raise RuntimeError(f"Missing columns in dataset frame: {missing_columns}")

    x = frame.loc[:, feature_columns].copy()
    y = frame.loc[:, target_name].copy()

    for column in numeric_columns:
        x[column] = pd.to_numeric(x[column], errors="coerce")

    for column in categorical_columns:
        x[column] = x[column].astype("object")
        x[column] = x[column].where(~x[column].isna(), None)

    return x, y


def build_linear_or_mlp_preprocessor(schema: Dict[str, Any]) -> ColumnTransformer:
    transformers: List[Tuple[str, Pipeline, Sequence[str]]] = []
    numeric_columns = list(schema.get("numeric_columns", []))
    categorical_columns = list(schema.get("categorical_columns", []))

    if numeric_columns:
        transformers.append(
            (
                "numeric",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                numeric_columns,
            )
        )

    if categorical_columns:
        transformers.append(
            (
                "categorical",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("onehot", make_one_hot_encoder()),
                    ]
                ),
                categorical_columns,
            )
        )

    return ColumnTransformer(transformers=transformers, remainder="drop")


def build_tree_preprocessor(schema: Dict[str, Any], use_one_hot: bool) -> ColumnTransformer:
    transformers: List[Tuple[str, Pipeline, Sequence[str]]] = []
    numeric_columns = list(schema.get("numeric_columns", []))
    categorical_columns = list(schema.get("categorical_columns", []))

    if numeric_columns:
        transformers.append(
            (
                "numeric",
                Pipeline(steps=[("imputer", SimpleImputer(strategy="median"))]),
                numeric_columns,
            )
        )

    if categorical_columns:
        if use_one_hot:
            categorical_pipeline = Pipeline(
                steps=[
                    ("imputer", SimpleImputer(strategy="most_frequent")),
                    ("onehot", make_one_hot_encoder()),
                ]
            )
        else:
            categorical_pipeline = Pipeline(
                steps=[
                    ("imputer", SimpleImputer(strategy="most_frequent")),
                    ("ordinal", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)),
                ]
            )
        transformers.append(("categorical", categorical_pipeline, categorical_columns))

    return ColumnTransformer(transformers=transformers, remainder="drop")


def build_estimator(model_name: str, schema: Dict[str, Any]) -> Pipeline:
    if model_name == "logistic_regression":
        estimator = LogisticRegression(random_state=RANDOM_SEED, **MODEL_TEMPLATES[model_name])
        preprocessor = build_linear_or_mlp_preprocessor(schema)
    elif model_name == "random_forest":
        estimator = RandomForestClassifier(random_state=RANDOM_SEED, **MODEL_TEMPLATES[model_name])
        preprocessor = build_tree_preprocessor(schema, use_one_hot=True)
    elif model_name == "hist_gradient_boosting":
        estimator = HistGradientBoostingClassifier(random_state=RANDOM_SEED, **MODEL_TEMPLATES[model_name])
        preprocessor = build_tree_preprocessor(schema, use_one_hot=False)
    elif model_name == "mlp":
        params = dict(MODEL_TEMPLATES[model_name])
        params["hidden_layer_sizes"] = tuple(params["hidden_layer_sizes"])
        estimator = MLPClassifier(random_state=RANDOM_SEED, **params)
        preprocessor = build_linear_or_mlp_preprocessor(schema)
    else:
        raise ValueError(f"Unknown model: {model_name}")

    return Pipeline(steps=[("preprocess", preprocessor), ("model", estimator)])


def encode_labels(
    y_train: pd.Series,
    y_calibration: pd.Series,
    y_test: pd.Series,
) -> Tuple[LabelEncoder, np.ndarray, np.ndarray, np.ndarray]:
    encoder = LabelEncoder()

    train_labels = y_train.astype(str).to_numpy()
    calibration_labels = y_calibration.astype(str).to_numpy()
    test_labels = y_test.astype(str).to_numpy()

    encoder.fit(train_labels)
    known_labels = set(encoder.classes_.tolist())

    for split_name, labels in [("calibration", calibration_labels), ("test", test_labels)]:
        unknown = sorted(set(labels.tolist()) - known_labels)
        if unknown:
            raise RuntimeError(f"Unknown labels in {split_name} split: {unknown}")

    return (
        encoder,
        encoder.transform(train_labels),
        encoder.transform(calibration_labels),
        encoder.transform(test_labels),
    )


def normalize_probabilities(probabilities: np.ndarray) -> np.ndarray:
    probabilities = np.asarray(probabilities, dtype=np.float64)

    if probabilities.ndim != 2:
        raise RuntimeError(f"Expected 2D probability array, got shape {probabilities.shape}")
    if probabilities.shape[1] < 2:
        raise RuntimeError(f"Expected multiclass probabilities, got shape {probabilities.shape}")

    probabilities = np.clip(probabilities, PROB_EPS, None)
    row_sums = probabilities.sum(axis=1, keepdims=True)

    if not np.isfinite(row_sums).all() or (row_sums <= 0).any():
        raise RuntimeError("Encountered invalid probability row sums")

    normalized = probabilities / row_sums
    if not np.isfinite(normalized).all():
        raise RuntimeError("Encountered non-finite probabilities after normalization")

    return normalized


def get_decision_values(model: Pipeline, features: pd.DataFrame) -> Optional[np.ndarray]:
    if not hasattr(model, "decision_function"):
        return None
    raw_values = model.decision_function(features)
    array = np.asarray(raw_values)
    if array.ndim == 1:
        array = array[:, None]
    return array


def compute_metrics(y_true: np.ndarray, probabilities: np.ndarray) -> Dict[str, Any]:
    predicted = probabilities.argmax(axis=1)
    return {
        "n_samples": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predicted)),
        "macro_f1": float(f1_score(y_true, predicted, average="macro")),
        "log_loss": float(log_loss(y_true, probabilities, labels=list(range(probabilities.shape[1])))),
    }


def compute_abstention_scores(probabilities: np.ndarray) -> pd.DataFrame:
    probs = normalize_probabilities(probabilities)
    log_probs = np.log(np.clip(probs, PROB_EPS, 1.0))
    entropy = -np.sum(probs * log_probs, axis=1)
    sorted_probs = np.sort(probs, axis=1)
    max_probability = sorted_probs[:, -1]
    second_probability = sorted_probs[:, -2]
    margin = max_probability - second_probability

    return pd.DataFrame(
        {
            "entropy": entropy,
            "max_probability": max_probability,
            "top2_margin": margin,
        }
    )


def sanitize_class_name(class_name: str, class_index: int) -> str:
    safe_name = "".join(ch if ch.isalnum() else "_" for ch in str(class_name)).strip("_")
    return safe_name or f"class_{class_index}"


def build_prediction_frame(
    indices: Sequence[int],
    y_true_encoded: np.ndarray,
    probabilities: np.ndarray,
    class_names: Sequence[str],
) -> pd.DataFrame:
    predicted_indices = probabilities.argmax(axis=1)
    frame = pd.DataFrame(
        {
            "row_index": np.asarray(indices, dtype=np.int64),
            "true_label_index": y_true_encoded.astype(np.int64),
            "true_label": [class_names[idx] for idx in y_true_encoded],
            "pred_label_index": predicted_indices.astype(np.int64),
            "pred_label": [class_names[idx] for idx in predicted_indices],
        }
    )

    for class_index, class_name in enumerate(class_names):
        frame[f"prob_{class_index}_{sanitize_class_name(class_name, class_index)}"] = probabilities[:, class_index]

    return frame


def build_score_frame(prediction_frame: pd.DataFrame, probabilities: np.ndarray) -> pd.DataFrame:
    base = prediction_frame.loc[:, ["row_index", "true_label_index", "true_label", "pred_label_index", "pred_label"]].copy()
    scores = compute_abstention_scores(probabilities)
    return pd.concat([base, scores], axis=1)


def ensure_directories(base_dir: Path) -> Dict[str, Path]:
    paths = {
        "predictions": base_dir / "predictions",
        "scores": base_dir / "scores",
        "logs": base_dir / "logs",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def train_one_model(
    dataset_info: Dict[str, Any],
    schema: Dict[str, Any],
    splits: Dict[str, List[int]],
    output_root: Path,
    task01_dir: Path,
    model_name: str,
) -> Dict[str, Any]:
    started_at = time.time()

    data_id = int(dataset_info["data_id"])
    target_name = str(dataset_info["target_name"])
    dataset_slug = str(dataset_info["dataset_slug"])
    model_dir = output_root / dataset_slug / model_name
    dirs = ensure_directories(model_dir)

    frame = load_openml_frame(data_id=data_id, target_name=target_name)
    x, y = prepare_features(frame=frame, schema=schema, target_name=target_name)

    train_indices = np.asarray(splits["train"], dtype=np.int64)
    calibration_indices = np.asarray(splits["calibration"], dtype=np.int64)
    test_indices = np.asarray(splits["test"], dtype=np.int64)

    x_train = x.iloc[train_indices].reset_index(drop=True)
    y_train = y.iloc[train_indices].reset_index(drop=True)
    x_calibration = x.iloc[calibration_indices].reset_index(drop=True)
    y_calibration = y.iloc[calibration_indices].reset_index(drop=True)
    x_test = x.iloc[test_indices].reset_index(drop=True)
    y_test = y.iloc[test_indices].reset_index(drop=True)

    label_encoder, y_train_enc, y_calibration_enc, y_test_enc = encode_labels(y_train, y_calibration, y_test)
    class_names = [str(value) for value in label_encoder.classes_.tolist()]

    model = build_estimator(model_name=model_name, schema=schema)

    fit_started = time.time()
    model.fit(x_train, y_train_enc)
    fit_seconds = time.time() - fit_started

    calibration_probabilities = normalize_probabilities(model.predict_proba(x_calibration))
    test_probabilities = normalize_probabilities(model.predict_proba(x_test))
    calibration_decision_values = get_decision_values(model, x_calibration)
    test_decision_values = get_decision_values(model, x_test)

    calibration_metrics = compute_metrics(y_true=y_calibration_enc, probabilities=calibration_probabilities)
    test_metrics = compute_metrics(y_true=y_test_enc, probabilities=test_probabilities)

    calibration_predictions = build_prediction_frame(
        indices=calibration_indices,
        y_true_encoded=y_calibration_enc,
        probabilities=calibration_probabilities,
        class_names=class_names,
    )
    test_predictions = build_prediction_frame(
        indices=test_indices,
        y_true_encoded=y_test_enc,
        probabilities=test_probabilities,
        class_names=class_names,
    )

    calibration_scores = build_score_frame(calibration_predictions, calibration_probabilities)
    test_scores = build_score_frame(test_predictions, test_probabilities)

    calibration_predictions_path = dirs["predictions"] / "calibration_predictions.csv"
    test_predictions_path = dirs["predictions"] / "test_predictions.csv"
    calibration_scores_path = dirs["scores"] / "calibration_scores.csv"
    test_scores_path = dirs["scores"] / "test_scores.csv"
    calibration_npz_path = dirs["predictions"] / "calibration_outputs.npz"
    test_npz_path = dirs["predictions"] / "test_outputs.npz"
    model_log_path = dirs["logs"] / "model_log.json"

    calibration_predictions.to_csv(calibration_predictions_path, index=False)
    test_predictions.to_csv(test_predictions_path, index=False)
    calibration_scores.to_csv(calibration_scores_path, index=False)
    test_scores.to_csv(test_scores_path, index=False)

    np.savez_compressed(
        calibration_npz_path,
        row_index=calibration_indices,
        y_true=y_calibration_enc,
        probabilities=calibration_probabilities,
        decision_values=calibration_decision_values if calibration_decision_values is not None else np.empty((len(calibration_indices), 0)),
        class_names=np.asarray(class_names, dtype=object),
    )
    np.savez_compressed(
        test_npz_path,
        row_index=test_indices,
        y_true=y_test_enc,
        probabilities=test_probabilities,
        decision_values=test_decision_values if test_decision_values is not None else np.empty((len(test_indices), 0)),
        class_names=np.asarray(class_names, dtype=object),
    )

    summary = {
        "dataset_slug": dataset_slug,
        "dataset_name": dataset_info.get("dataset_name"),
        "data_id": data_id,
        "target_name": target_name,
        "model_name": model_name,
        "status": "success",
        "random_seed": RANDOM_SEED,
        "n_classes": len(class_names),
        "class_names": class_names,
        "train_size": int(len(train_indices)),
        "calibration_size": int(len(calibration_indices)),
        "test_size": int(len(test_indices)),
        "fit_seconds": fit_seconds,
        "total_seconds": time.time() - started_at,
        "metrics": {
            "calibration": calibration_metrics,
            "test": test_metrics,
        },
        "probability_checks": {
            "calibration_row_sum_min": float(calibration_probabilities.sum(axis=1).min()),
            "calibration_row_sum_max": float(calibration_probabilities.sum(axis=1).max()),
            "test_row_sum_min": float(test_probabilities.sum(axis=1).min()),
            "test_row_sum_max": float(test_probabilities.sum(axis=1).max()),
        },
        "artifacts": {
            "calibration_predictions_csv": safe_relpath(calibration_predictions_path, output_root.parent),
            "test_predictions_csv": safe_relpath(test_predictions_path, output_root.parent),
            "calibration_scores_csv": safe_relpath(calibration_scores_path, output_root.parent),
            "test_scores_csv": safe_relpath(test_scores_path, output_root.parent),
            "calibration_outputs_npz": safe_relpath(calibration_npz_path, output_root.parent),
            "test_outputs_npz": safe_relpath(test_npz_path, output_root.parent),
            "model_log_json": safe_relpath(model_log_path, output_root.parent),
        },
        "model_template": MODEL_TEMPLATES[model_name],
        "task01_dir": str(task01_dir),
        "project_root": str(find_repo_root(Path(__file__).resolve())),
    }

    write_json(model_log_path, summary)
    return summary


def main() -> int:
    script_path = Path(__file__).resolve()
    run_dir = script_path.parent
    project_root = find_repo_root(script_path)
    results_path = run_dir / "results.json"

    summary: Dict[str, Any] = {
        "status": "running",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "task_dir": str(run_dir),
        "random_seed": RANDOM_SEED,
        "model_order": MODEL_ORDER,
        "model_templates": MODEL_TEMPLATES,
        "datasets": [],
        "errors": [],
    }

    overall_started = time.time()

    try:
        task01_dir = find_task01_dir(run_dir)
        manifest_path = task01_dir / "datasets" / "manifest.json"
        summary["task01_dir"] = str(task01_dir)
        summary["task01_manifest"] = str(manifest_path)

        if not manifest_path.exists():
            raise FileNotFoundError(f"Missing task_01 manifest: {manifest_path}")

        manifest = load_json(manifest_path)
        datasets = list(manifest.get("datasets", []))
        if not datasets:
            raise RuntimeError("No datasets found in task_01 manifest")

        output_root = run_dir / "outputs"
        output_root.mkdir(parents=True, exist_ok=True)

        total_pairs = 0
        completed_pairs = 0

        for dataset_info in datasets:
            dataset_slug = str(dataset_info["dataset_slug"])
            dataset_record: Dict[str, Any] = {
                "dataset_slug": dataset_slug,
                "dataset_name": dataset_info.get("dataset_name"),
                "data_id": int(dataset_info["data_id"]),
                "n_rows": int(dataset_info.get("n_rows", 0)),
                "n_classes": int(dataset_info.get("n_classes", 0)),
                "models": [],
            }

            safe_print(f"[dataset] {dataset_slug}")

            try:
                schema_path = task01_dir / str(dataset_info["schema_path"])
                splits_path = task01_dir / str(dataset_info["splits_path"])

                if not schema_path.exists():
                    raise FileNotFoundError(f"Missing schema file: {schema_path}")
                if not splits_path.exists():
                    raise FileNotFoundError(f"Missing splits file: {splits_path}")

                schema = load_json(schema_path)
                splits = load_json(splits_path)

                for model_name in MODEL_ORDER:
                    total_pairs += 1
                    safe_print(f"  [model] {model_name}")
                    try:
                        model_summary = train_one_model(
                            dataset_info=dataset_info,
                            schema=schema,
                            splits=splits,
                            output_root=output_root,
                            task01_dir=task01_dir,
                            model_name=model_name,
                        )
                        dataset_record["models"].append(model_summary)
                        completed_pairs += 1
                        safe_print(
                            f"    test_accuracy={model_summary['metrics']['test']['accuracy']:.4f} "
                            f"test_log_loss={model_summary['metrics']['test']['log_loss']:.4f}"
                        )
                    except Exception as exc:
                        error_payload = {
                            "dataset_slug": dataset_slug,
                            "data_id": int(dataset_info["data_id"]),
                            "model_name": model_name,
                            "status": "error",
                            "error": str(exc),
                            "traceback": traceback.format_exc(),
                        }
                        dataset_record["models"].append(error_payload)
                        summary["errors"].append(error_payload)
                        safe_print(f"    failed: {exc}")

                summary["datasets"].append(dataset_record)

            except Exception as exc:
                error_payload = {
                    "dataset_slug": dataset_slug,
                    "data_id": int(dataset_info["data_id"]),
                    "stage": "dataset_setup",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
                dataset_record["status"] = "error"
                dataset_record["error"] = str(exc)
                dataset_record["traceback"] = error_payload["traceback"]
                summary["datasets"].append(dataset_record)
                summary["errors"].append(error_payload)
                safe_print(f"  dataset failed: {exc}")

        completion_rate = float(completed_pairs) / float(total_pairs) if total_pairs else 0.0
        summary["pair_counts"] = {
            "total_dataset_model_pairs": int(total_pairs),
            "completed_dataset_model_pairs": int(completed_pairs),
            "failed_dataset_model_pairs": int(total_pairs - completed_pairs),
            "completion_rate": completion_rate,
        }
        summary["elapsed_seconds"] = time.time() - overall_started
        summary["status"] = "success" if completion_rate >= 0.9 else "partial_success"

        write_json(results_path, summary)
        safe_print(
            f"[done] completed={completed_pairs}/{total_pairs} "
            f"completion_rate={completion_rate:.3f} results={results_path.name}"
        )
        return 0

    except Exception as exc:
        summary["status"] = "error"
        summary["elapsed_seconds"] = time.time() - overall_started
        summary["fatal_error"] = str(exc)
        summary["traceback"] = traceback.format_exc()
        write_json(results_path, summary)
        safe_print(f"[fatal] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())