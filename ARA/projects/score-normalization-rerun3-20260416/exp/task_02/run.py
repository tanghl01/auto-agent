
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


import argparse
import inspect
import json
import pickle
import sys
import time
import traceback
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.datasets import fetch_openml
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder


SEED = 42


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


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
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train tree-based baseline tabular models and export score matrices.")
    parser.add_argument("--dataset", action="append", default=[], help="Optional dataset slug(s) to run.")
    parser.add_argument("--model", action="append", default=[], help="Optional model name(s) to run.")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--max-datasets", type=int, default=None)
    return parser


def resolve_paths() -> Dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    project_dir = exp_dir.parent
    repo_root = Path(__file__).resolve().parents[4]
    task01_dir = exp_dir / "task_01"
    return {
        "repo_root": repo_root,
        "project_dir": project_dir,
        "exp_dir": exp_dir,
        "task_dir": task_dir,
        "task01_dir": task01_dir,
        "manifest_path": task01_dir / "datasets" / "manifest.json",
        "outputs_dir": task_dir / "outputs",
        "cache_dir": repo_root / ".cache" / "scikit_learn_data",
    }


def get_runtime_info() -> Dict[str, Any]:
    runtime: Dict[str, Any] = {
        "python_version": sys.version,
        "packages": {},
        "signatures": {},
    }
    for package_name in ["scikit-learn", "numpy", "pandas"]:
        try:
            runtime["packages"][package_name] = importlib_metadata.version(package_name)
        except importlib_metadata.PackageNotFoundError:
            runtime["packages"][package_name] = None
    runtime["signatures"]["fetch_openml"] = str(inspect.signature(fetch_openml))
    runtime["signatures"]["OneHotEncoder"] = str(inspect.signature(OneHotEncoder))
    runtime["signatures"]["HistGradientBoostingClassifier"] = str(inspect.signature(HistGradientBoostingClassifier))
    runtime["signatures"]["RandomForestClassifier"] = str(inspect.signature(RandomForestClassifier))
    return runtime


def make_one_hot_encoder() -> OneHotEncoder:
    params = inspect.signature(OneHotEncoder).parameters
    if "sparse_output" in params:
        return OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    if "sparse" in params:
        return OneHotEncoder(handle_unknown="ignore", sparse=False)
    return OneHotEncoder(handle_unknown="ignore")


def load_manifest(manifest_path: Path) -> List[Dict[str, Any]]:
    manifest = read_json(manifest_path)
    if not isinstance(manifest, dict):
        raise RuntimeError(f"Unexpected manifest schema in {manifest_path}")
    datasets = manifest.get("datasets", [])
    if not isinstance(datasets, list):
        raise RuntimeError("Manifest missing list-valued 'datasets'")
    return datasets


def load_schema(task01_dir: Path, schema_path: str) -> Dict[str, Any]:
    payload = read_json(task01_dir / schema_path)
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected schema payload for {schema_path}")
    return payload


def load_splits(task01_dir: Path, splits_path: str) -> Dict[str, List[int]]:
    payload = read_json(task01_dir / splits_path)
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected splits payload for {splits_path}")
    split_map: Dict[str, List[int]] = {}
    for key, value in payload.items():
        if isinstance(value, list):
            split_map[key] = [int(v) for v in value]
    return split_map


def load_openml_frame(data_id: int, cache_dir: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    fetch_params: Dict[str, Any] = {
        "data_id": int(data_id),
        "as_frame": True,
        "data_home": str(cache_dir),
    }
    if "parser" in inspect.signature(fetch_openml).parameters:
        fetch_params["parser"] = "auto"
    bunch = fetch_openml(**fetch_params)
    frame = getattr(bunch, "frame", None)
    if frame is None:
        raise RuntimeError(f"fetch_openml returned no frame for data_id={data_id}")
    return frame.copy(), dict(getattr(bunch, "details", {}) or {})


def make_preprocessor(numeric_columns: List[str], categorical_columns: List[str]) -> ColumnTransformer:
    transformers: List[Tuple[str, Pipeline, List[str]]] = []
    if numeric_columns:
        numeric_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
            ]
        )
        transformers.append(("numeric", numeric_pipe, numeric_columns))
    if categorical_columns:
        categorical_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="most_frequent")),
                ("onehot", make_one_hot_encoder()),
            ]
        )
        transformers.append(("categorical", categorical_pipe, categorical_columns))
    if not transformers:
        raise RuntimeError("No usable feature columns were found")
    return ColumnTransformer(transformers=transformers, remainder="drop")


def build_model_configs(seed: int) -> Dict[str, Dict[str, Any]]:
    return {
        "hist_gradient_boosting": {
            "kind": "pipeline",
            "estimator": HistGradientBoostingClassifier(
                learning_rate=0.08,
                max_iter=120,
                max_leaf_nodes=31,
                min_samples_leaf=20,
                l2_regularization=0.0,
                early_stopping=True,
                validation_fraction=0.1,
                n_iter_no_change=10,
                random_state=seed,
            ),
        },
        "random_forest": {
            "kind": "pipeline",
            "estimator": RandomForestClassifier(
                n_estimators=250,
                max_depth=20,
                min_samples_leaf=2,
                max_features="sqrt",
                n_jobs=-1,
                random_state=seed,
            ),
        },
    }


def ensure_probability_matrix(probabilities: np.ndarray, expected_classes: int) -> np.ndarray:
    probabilities = np.asarray(probabilities, dtype=np.float64)
    if probabilities.ndim != 2:
        raise RuntimeError(f"Expected 2D probability matrix, got shape={probabilities.shape}")
    if probabilities.shape[1] != expected_classes:
        raise RuntimeError(
            f"Probability matrix class dimension mismatch: got {probabilities.shape[1]} expected {expected_classes}"
        )
    row_sums = probabilities.sum(axis=1, keepdims=True)
    row_sums[row_sums <= 0.0] = 1.0
    probabilities = probabilities / row_sums
    return probabilities


def compute_logits_like(probabilities: np.ndarray) -> np.ndarray:
    eps = 1e-12
    return np.log(np.clip(probabilities, eps, 1.0))


def extract_targets(frame: pd.DataFrame, target_name: str) -> pd.Series:
    if target_name not in frame.columns:
        raise RuntimeError(f"Target column '{target_name}' missing from fetched frame")
    return frame[target_name].astype(str)


def build_splits(
    frame: pd.DataFrame,
    target_name: str,
    split_map: Dict[str, List[int]],
    numeric_columns: List[str],
    categorical_columns: List[str],
) -> Dict[str, Any]:
    required_splits = ["train", "calibration", "test"]
    for split_name in required_splits:
        if split_name not in split_map:
            raise RuntimeError(f"Missing split '{split_name}'")
    target = extract_targets(frame, target_name)
    feature_columns = [col for col in numeric_columns + categorical_columns if col in frame.columns]
    if not feature_columns:
        raise RuntimeError("No feature columns found in frame")
    frame_features = frame.loc[:, feature_columns].copy()
    for column in categorical_columns:
        if column in frame_features.columns:
            frame_features[column] = frame_features[column].astype("string")
    all_labels = target.iloc[sorted(set(split_map["train"] + split_map["calibration"] + split_map["test"]))]
    label_encoder = LabelEncoder()
    label_encoder.fit(all_labels)
    train_labels = set(target.iloc[split_map["train"]].unique().tolist())
    if len(train_labels) != len(label_encoder.classes_):
        missing = sorted(set(label_encoder.classes_) - train_labels)
        raise RuntimeError(f"Train split is missing classes: {missing}")
    payload: Dict[str, Any] = {"label_encoder": label_encoder, "classes": label_encoder.classes_.tolist()}
    for split_name in required_splits:
        idx = split_map[split_name]
        payload[f"X_{split_name}"] = frame_features.iloc[idx].reset_index(drop=True)
        payload[f"y_{split_name}"] = label_encoder.transform(target.iloc[idx]).astype(np.int64)
        payload[f"indices_{split_name}"] = np.asarray(idx, dtype=np.int64)
    return payload


def train_single_model(
    model_name: str,
    model_cfg: Dict[str, Any],
    preprocessor: ColumnTransformer,
    split_payload: Dict[str, Any],
    output_dir: Path,
) -> Dict[str, Any]:
    estimator = model_cfg["estimator"]
    model = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("classifier", estimator),
        ]
    )

    X_train = split_payload["X_train"]
    y_train = split_payload["y_train"]
    X_cal = split_payload["X_calibration"]
    y_cal = split_payload["y_calibration"]
    X_test = split_payload["X_test"]
    y_test = split_payload["y_test"]
    classes = np.asarray(split_payload["classes"], dtype=object)

    train_start = time.perf_counter()
    model.fit(X_train, y_train)
    fit_seconds = time.perf_counter() - train_start

    val_prob = ensure_probability_matrix(model.predict_proba(X_cal), expected_classes=len(classes))
    test_prob = ensure_probability_matrix(model.predict_proba(X_test), expected_classes=len(classes))
    val_pred = np.argmax(val_prob, axis=1)
    test_pred = np.argmax(test_prob, axis=1)

    metrics = {
        "validation_accuracy": float(accuracy_score(y_cal, val_pred)),
        "validation_macro_f1": float(f1_score(y_cal, val_pred, average="macro")),
        "test_accuracy": float(accuracy_score(y_test, test_pred)),
        "test_macro_f1": float(f1_score(y_test, test_pred, average="macro")),
        "train_seconds": float(fit_seconds),
        "n_classes": int(len(classes)),
        "n_train": int(len(y_train)),
        "n_validation": int(len(y_cal)),
        "n_test": int(len(y_test)),
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = output_dir / "model.pkl"
    with artifact_path.open("wb") as handle:
        pickle.dump(model, handle)

    np.savez_compressed(
        output_dir / "validation_scores.npz",
        probabilities=val_prob.astype(np.float32),
        logits=compute_logits_like(val_prob).astype(np.float32),
        labels=y_cal.astype(np.int64),
        predicted_labels=val_pred.astype(np.int64),
        classes=classes,
        indices=split_payload["indices_calibration"],
    )
    np.savez_compressed(
        output_dir / "test_scores.npz",
        probabilities=test_prob.astype(np.float32),
        logits=compute_logits_like(test_prob).astype(np.float32),
        labels=y_test.astype(np.int64),
        predicted_labels=test_pred.astype(np.int64),
        classes=classes,
        indices=split_payload["indices_test"],
    )

    write_json(output_dir / "baseline_predictive_metrics.json", metrics)
    return {
        "artifact_path": artifact_path,
        "validation_scores_path": output_dir / "validation_scores.npz",
        "test_scores_path": output_dir / "test_scores.npz",
        "metrics_path": output_dir / "baseline_predictive_metrics.json",
        "metrics": metrics,
    }


def run() -> Dict[str, Any]:
    args = make_parser().parse_args()
    paths = resolve_paths()
    runtime_info = get_runtime_info()
    task_dir = paths["task_dir"]
    outputs_dir = paths["outputs_dir"]
    outputs_dir.mkdir(parents=True, exist_ok=True)

    manifest_rows = load_manifest(paths["manifest_path"])
    requested_datasets = set(args.dataset or [])
    requested_models = set(args.model or [])
    model_configs = build_model_configs(args.seed)
    if requested_models:
        unknown_models = sorted(requested_models - set(model_configs))
        if unknown_models:
            raise RuntimeError(f"Unknown model name(s): {unknown_models}")
        model_configs = {name: cfg for name, cfg in model_configs.items() if name in requested_models}

    dataset_rows = [row for row in manifest_rows if not requested_datasets or row.get("dataset_slug") in requested_datasets]
    if args.max_datasets is not None:
        dataset_rows = dataset_rows[: max(0, args.max_datasets)]
    if not dataset_rows:
        raise RuntimeError("No datasets selected to run")

    results: Dict[str, Any] = {
        "task_dir": str(task_dir),
        "task01_dir": str(paths["task01_dir"]),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed": int(args.seed),
        "runtime_info": runtime_info,
        "selected_model_families": list(model_configs.keys()),
        "datasets": [],
        "summary": {
            "requested_dataset_count": int(len(dataset_rows)),
            "successful_dataset_count": 0,
            "successful_model_runs": 0,
            "failed_model_runs": 0,
            "completed_two_family_datasets": 0,
        },
        "errors": [],
    }

    for row_idx, row in enumerate(dataset_rows, start=1):
        dataset_slug = str(row.get("dataset_slug") or "")
        data_id = int(row["data_id"])
        target_name = str(row["target_name"])
        safe_print(f"[{row_idx}/{len(dataset_rows)}] Loading dataset {dataset_slug} (data_id={data_id})")

        dataset_result: Dict[str, Any] = {
            "dataset_slug": dataset_slug,
            "data_id": data_id,
            "target_name": target_name,
            "models": {},
            "status": "pending",
        }

        try:
            schema = load_schema(paths["task01_dir"], str(row["schema_path"]))
            split_map = load_splits(paths["task01_dir"], str(row["splits_path"]))
            numeric_columns = [str(col) for col in schema.get("numeric_columns", [])]
            categorical_columns = [str(col) for col in schema.get("categorical_columns", [])]
            frame, openml_details = load_openml_frame(data_id=data_id, cache_dir=paths["cache_dir"])
            split_payload = build_splits(
                frame=frame,
                target_name=target_name,
                split_map=split_map,
                numeric_columns=numeric_columns,
                categorical_columns=categorical_columns,
            )
            dataset_result["openml_name"] = openml_details.get("name")
            dataset_result["n_classes"] = len(split_payload["classes"])
            dataset_result["split_sizes"] = {
                "train": int(len(split_payload["y_train"])),
                "validation": int(len(split_payload["y_calibration"])),
                "test": int(len(split_payload["y_test"])),
            }
        except Exception as exc:
            dataset_result["status"] = "failed"
            dataset_result["error"] = f"{type(exc).__name__}: {exc}"
            results["errors"].append(
                {
                    "dataset_slug": dataset_slug,
                    "stage": "dataset_load",
                    "error": dataset_result["error"],
                    "traceback": traceback.format_exc(),
                }
            )
            results["datasets"].append(dataset_result)
            safe_print(f"  failed during dataset preparation: {dataset_result['error']}")
            continue

        successful_models = 0
        for model_name, model_cfg in model_configs.items():
            safe_print(f"  training {model_name}")
            model_out_dir = outputs_dir / dataset_slug / model_name
            try:
                preprocessor = make_preprocessor(
                    numeric_columns=[c for c in numeric_columns if c in split_payload["X_train"].columns],
                    categorical_columns=[c for c in categorical_columns if c in split_payload["X_train"].columns],
                )
                model_result = train_single_model(
                    model_name=model_name,
                    model_cfg=model_cfg,
                    preprocessor=preprocessor,
                    split_payload=split_payload,
                    output_dir=model_out_dir,
                )
                dataset_result["models"][model_name] = {
                    "status": "ok",
                    "artifact_path": str(model_result["artifact_path"]),
                    "validation_scores_path": str(model_result["validation_scores_path"]),
                    "test_scores_path": str(model_result["test_scores_path"]),
                    "metrics_path": str(model_result["metrics_path"]),
                    "metrics": model_result["metrics"],
                }
                successful_models += 1
                results["summary"]["successful_model_runs"] += 1
                safe_print(
                    "    "
                    f"validation_acc={model_result['metrics']['validation_accuracy']:.4f} "
                    f"test_acc={model_result['metrics']['test_accuracy']:.4f} "
                    f"test_macro_f1={model_result['metrics']['test_macro_f1']:.4f} "
                    f"time={model_result['metrics']['train_seconds']:.1f}s"
                )
            except Exception as exc:
                dataset_result["models"][model_name] = {
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
                results["summary"]["failed_model_runs"] += 1
                results["errors"].append(
                    {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "stage": "train_or_export",
                        "error": dataset_result["models"][model_name]["error"],
                        "traceback": traceback.format_exc(),
                    }
                )
                safe_print(f"    failed: {dataset_result['models'][model_name]['error']}")

        dataset_result["status"] = "ok" if successful_models > 0 else "failed"
        dataset_result["successful_model_count"] = successful_models
        results["datasets"].append(dataset_result)
        if successful_models > 0:
            results["summary"]["successful_dataset_count"] += 1
        if successful_models >= 2:
            results["summary"]["completed_two_family_datasets"] += 1

    all_test_metrics: List[Dict[str, Any]] = []
    for dataset_entry in results["datasets"]:
        dataset_slug = dataset_entry.get("dataset_slug")
        models = dataset_entry.get("models", {})
        if not isinstance(models, dict):
            continue
        for model_name, model_entry in models.items():
            if isinstance(model_entry, dict) and model_entry.get("status") == "ok":
                metrics = dict(model_entry.get("metrics", {}))
                metrics["dataset_slug"] = dataset_slug
                metrics["model_name"] = model_name
                all_test_metrics.append(metrics)

    if all_test_metrics:
        metrics_df = pd.DataFrame(all_test_metrics)
        metric_columns = [col for col in ["validation_accuracy", "validation_macro_f1", "test_accuracy", "test_macro_f1", "train_seconds"] if col in metrics_df.columns]
        summary_metrics: Dict[str, Any] = {}
        for col in metric_columns:
            summary_metrics[f"mean_{col}"] = float(metrics_df[col].mean())
            summary_metrics[f"median_{col}"] = float(metrics_df[col].median())
        results["summary"]["aggregate_metrics"] = summary_metrics

    write_json(task_dir / "results.json", results)
    return results


if __name__ == "__main__":
    try:
        payload = run()
        safe_print(
            "Completed baseline training: "
            f"{payload['summary']['successful_model_runs']} successful model runs across "
            f"{payload['summary']['successful_dataset_count']} datasets."
        )
    except Exception as exc:
        failure_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        write_json(Path(__file__).resolve().parent / "results.json", failure_payload)
        safe_print(f"Fatal error: {failure_payload['error']}")
        raise