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

import hashlib
import importlib
import inspect
import json
import math
import os
import pickle
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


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
    try:
        import numpy as np
        import pandas as pd
    except Exception:
        np = None
        pd = None
    if isinstance(obj, Path):
        return str(obj)
    if np is not None and isinstance(obj, np.ndarray):
        return obj.tolist()
    if np is not None and isinstance(obj, np.integer):
        return int(obj)
    if np is not None and isinstance(obj, np.floating):
        return float(obj)
    if np is not None and isinstance(obj, np.bool_):
        return bool(obj)
    if pd is not None and isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_dependencies() -> dict[str, Any]:
    missing = []
    modules = {}
    for name in ["numpy", "pandas", "sklearn"]:
        try:
            modules[name] = importlib.import_module(name)
        except Exception as exc:
            missing.append({"package": name, "error": f"{type(exc).__name__}: {exc}"})
    if missing:
        raise RuntimeError(f"Missing required packages: {missing}")
    return modules


def get_project_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    task01_dir = task_dir.parent / "task_01"
    datasets_dir = task01_dir / "datasets"
    manifest_path = datasets_dir / "manifest.json"
    return {
        "task_dir": task_dir,
        "task01_dir": task01_dir,
        "datasets_dir": datasets_dir,
        "manifest_path": manifest_path,
    }


def discover_seeds(task_dir: Path, task01_dir: Path) -> list[int]:
    candidate_paths = [
        task_dir / "seeds.json",
        task_dir / "config.json",
        task01_dir / "seeds.json",
        task01_dir / "config.json",
    ]
    for path in candidate_paths:
        if not path.exists():
            continue
        try:
            payload = load_json(path)
        except Exception:
            continue
        seeds = None
        if isinstance(payload, list):
            seeds = payload
        elif isinstance(payload, dict):
            for key in ["seeds", "random_seeds", "seed_list"]:
                value = payload.get(key)
                if isinstance(value, list):
                    seeds = value
                    break
        if seeds:
            parsed = []
            for seed in seeds:
                try:
                    parsed.append(int(seed))
                except Exception:
                    pass
            if parsed:
                return sorted(dict.fromkeys(parsed))
    return [0, 1, 2]


def infer_target_name(bunch: Any, frame: Any) -> str:
    target_name = getattr(getattr(bunch, "target", None), "name", None)
    if not target_name:
        target_names = getattr(bunch, "target_names", None)
        if isinstance(target_names, (list, tuple)) and target_names:
            target_name = target_names[0]
    details = dict(getattr(bunch, "details", {}) or {})
    if not target_name:
        target_name = details.get("default_target_attribute")
    if not target_name and frame is not None and len(frame.columns) > 0:
        target_name = frame.columns[-1]
    return str(target_name or "target")


def load_openml_frame(dataset_name: str) -> tuple[Any, str, dict[str, Any]]:
    from sklearn.datasets import fetch_openml

    bunch = fetch_openml(name=dataset_name, version="active", as_frame=True, parser="auto")
    frame = getattr(bunch, "frame", None)
    if frame is None:
        import pandas as pd

        target_name = infer_target_name(bunch, None)
        frame = pd.DataFrame(bunch.data)
        frame[target_name] = pd.Series(bunch.target, name=target_name)
    else:
        frame = frame.copy()
        target_name = infer_target_name(bunch, frame)
        if target_name not in frame.columns and getattr(bunch, "target", None) is not None:
            frame[target_name] = bunch.target
    if target_name not in frame.columns:
        raise RuntimeError(f"Could not determine target column for dataset {dataset_name}")
    details = dict(getattr(bunch, "details", {}) or {})
    return frame, target_name, details


def resolve_dataset_name(dataset_record: dict[str, Any], dataset_dir: Path) -> str:
    metadata_path = dataset_dir / "metadata.json"
    if metadata_path.exists():
        metadata = load_json(metadata_path)
        name = metadata.get("dataset_name")
        if name:
            return str(name)
    return str(dataset_record.get("dataset_name") or dataset_record.get("dataset_slug"))


def load_split_indices(dataset_dir: Path) -> dict[str, list[int]]:
    splits = load_json(dataset_dir / "splits.json")
    normalized = {}
    for split_name, indices in splits.items():
        if not isinstance(indices, list):
            raise ValueError(f"Split {split_name} is not a list")
        normalized[split_name] = [int(i) for i in indices]
    for required in ["train", "calibration", "test"]:
        if required not in normalized:
            raise ValueError(f"Missing split {required}")
    return normalized


def compute_dataframe_hash(frame: Any, target_name: str) -> str:
    import numpy as np
    import pandas as pd

    hasher = hashlib.sha256()
    hasher.update(target_name.encode("utf-8"))
    hasher.update(str(frame.shape).encode("utf-8"))
    ordered = frame.copy()
    ordered = ordered.reindex(sorted(ordered.columns), axis=1)
    for column in ordered.columns:
        series = ordered[column]
        hashed = pd.util.hash_pandas_object(series, index=True, categorize=True).to_numpy(dtype=np.uint64, copy=False)
        hasher.update(str(column).encode("utf-8"))
        hasher.update(str(series.dtype).encode("utf-8"))
        hasher.update(hashed.tobytes())
    return hasher.hexdigest()


def build_preprocessor(frame: Any, feature_columns: list[str], categorical_columns: list[str]) -> Any:
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OrdinalEncoder

    numeric_columns = [col for col in feature_columns if col not in set(categorical_columns)]
    transformers = []
    if numeric_columns:
        numeric_pipeline = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
            ]
        )
        transformers.append(("numeric", numeric_pipeline, numeric_columns))
    if categorical_columns:
        categorical_pipeline = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="most_frequent")),
                (
                    "encoder",
                    OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1, encoded_missing_value=-1),
                ),
            ]
        )
        transformers.append(("categorical", categorical_pipeline, categorical_columns))
    if not transformers:
        raise ValueError("No feature columns available for preprocessing")
    return ColumnTransformer(transformers=transformers, remainder="drop", sparse_threshold=0.0)


def build_model(seed: int, n_classes: int) -> Any:
    from sklearn.ensemble import HistGradientBoostingClassifier

    signature = inspect.signature(HistGradientBoostingClassifier.__init__)
    kwargs = {
        "loss": "log_loss",
        "learning_rate": 0.05,
        "max_iter": 300,
        "max_leaf_nodes": 31,
        "min_samples_leaf": 20,
        "l2_regularization": 1.0,
        "max_bins": 255,
        "early_stopping": True,
        "validation_fraction": 0.1,
        "n_iter_no_change": 30,
        "tol": 1e-7,
        "random_state": seed,
    }
    safe_kwargs = {k: v for k, v in kwargs.items() if k in signature.parameters}
    model = HistGradientBoostingClassifier(**safe_kwargs)
    if n_classes < 2:
        raise ValueError("Need at least 2 classes")
    return model


def estimate_memory_bytes(frame: Any, model_artifact_path: Path | None = None) -> int:
    total = 0
    try:
        total += int(frame.memory_usage(deep=True).sum())
    except Exception:
        pass
    if model_artifact_path is not None and model_artifact_path.exists():
        try:
            total += int(model_artifact_path.stat().st_size)
        except Exception:
            pass
    return total


def softmax(logits: Any) -> Any:
    import numpy as np

    logits = np.asarray(logits, dtype=np.float64)
    max_vals = np.max(logits, axis=1, keepdims=True)
    exp = np.exp(logits - max_vals)
    denom = np.sum(exp, axis=1, keepdims=True)
    denom[denom == 0] = 1.0
    return exp / denom


def ensure_2d_scores(scores: Any, n_classes: int) -> Any:
    import numpy as np

    scores = np.asarray(scores)
    if scores.ndim == 1:
        if n_classes == 2:
            scores = np.stack([-scores, scores], axis=1)
        else:
            scores = scores.reshape(-1, 1)
    return scores


def compute_probabilities(model: Any, features: Any, n_classes: int) -> tuple[Any, Any]:
    import numpy as np

    probabilities = None
    raw_scores = None
    if hasattr(model, "predict_proba"):
        probabilities = model.predict_proba(features)
    if hasattr(model, "decision_function"):
        try:
            raw_scores = model.decision_function(features)
        except Exception:
            raw_scores = None
    if raw_scores is not None:
        raw_scores = ensure_2d_scores(raw_scores, n_classes)
    if probabilities is None:
        if raw_scores is None:
            predictions = np.asarray(model.predict(features))
            probabilities = np.zeros((predictions.shape[0], n_classes), dtype=np.float64)
            probabilities[np.arange(predictions.shape[0]), predictions.astype(int)] = 1.0
            raw_scores = probabilities.copy()
        else:
            probabilities = softmax(raw_scores)
    if raw_scores is None:
        clipped = np.clip(np.asarray(probabilities, dtype=np.float64), 1e-12, 1.0)
        raw_scores = np.log(clipped)
    return np.asarray(probabilities, dtype=np.float64), np.asarray(raw_scores, dtype=np.float64)


def save_predictions(
    output_path: Path,
    row_indices: list[int],
    true_labels: Any,
    predicted_labels: Any,
    class_names: list[str],
    probabilities: Any,
    raw_scores: Any,
) -> None:
    import numpy as np

    output_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_path,
        row_indices=np.asarray(row_indices, dtype=np.int64),
        y_true=np.asarray(true_labels),
        y_pred=np.asarray(predicted_labels),
        class_names=np.asarray(class_names, dtype=object),
        probabilities=np.asarray(probabilities, dtype=np.float32),
        raw_scores=np.asarray(raw_scores, dtype=np.float32),
    )


def compute_metrics(y_true: Any, y_pred: Any, probabilities: Any) -> dict[str, Any]:
    from sklearn.metrics import accuracy_score, log_loss

    metrics = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
    }
    try:
        metrics["log_loss"] = float(log_loss(y_true, probabilities))
    except Exception as exc:
        metrics["log_loss_error"] = f"{type(exc).__name__}: {exc}"
    return metrics


def maybe_build_research_seed(run_summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    completed = [row for row in run_summaries if row.get("status") == "success"]
    if not completed:
        return []
    suspicious = []
    for row in completed:
        val_acc = row.get("validation_metrics", {}).get("accuracy")
        test_acc = row.get("test_metrics", {}).get("accuracy")
        n_classes = row.get("n_classes")
        if val_acc is None or test_acc is None or not n_classes:
            continue
        random_acc = 1.0 / max(int(n_classes), 1)
        if test_acc + 0.02 < random_acc:
            suspicious.append(
                {
                    "title": f"Tree baseline under random on {row['dataset_slug']} seed {row['seed']}",
                    "summary": (
                        f"HistGradientBoostingClassifier test accuracy {test_acc:.4f} fell below "
                        f"random-guess accuracy {random_acc:.4f} despite validation accuracy {val_acc:.4f}."
                    ),
                    "seed_type": "broken_assumption",
                    "trigger": "Test accuracy below random multiclass baseline",
                    "follow_up_questions": [
                        "Is the target encoding or class ordering mismatched between splits?",
                        "Does this dataset contain severe covariate shift across the fixed split?",
                        "Would a simpler linear or nearest-neighbor baseline show the same reversal?",
                    ],
                    "tags": ["baseline", "multiclass", "tabular", "distribution-shift"],
                    "confidence": 0.81,
                    "evidence_paths": row.get("artifact_paths", []),
                }
            )
    return suspicious


def run_single_dataset_seed(
    dataset_record: dict[str, Any],
    dataset_dir: Path,
    seed: int,
    output_root: Path,
) -> dict[str, Any]:
    import numpy as np
    import pandas as pd
    from sklearn.metrics import accuracy_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import LabelEncoder

    started_at = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    run_name = f"{dataset_record['dataset_slug']}_seed{seed}"
    run_dir = output_root / dataset_record["dataset_slug"] / f"seed_{seed}"
    run_dir.mkdir(parents=True, exist_ok=True)

    result = {
        "dataset_slug": dataset_record["dataset_slug"],
        "dataset_name": dataset_record.get("dataset_name"),
        "data_id": dataset_record.get("data_id"),
        "seed": int(seed),
        "status": "failed",
        "started_at": started_at.isoformat(),
        "artifact_paths": [],
    }

    try:
        splits = load_split_indices(dataset_dir)
        dataset_name = resolve_dataset_name(dataset_record, dataset_dir)
        frame, target_name, openml_details = load_openml_frame(dataset_name)
        dataset_hash = compute_dataframe_hash(frame, target_name)

        schema = load_json(dataset_dir / "feature_schema.json")
        candidate_feature_columns = []
        for key in ["numeric_columns", "categorical_columns"]:
            values = schema.get(key, [])
            if isinstance(values, list):
                candidate_feature_columns.extend([str(v) for v in values])
        if not candidate_feature_columns:
            for column in schema.get("columns", []):
                name = column.get("name")
                if name is not None:
                    candidate_feature_columns.append(str(name))
        feature_columns = [col for col in candidate_feature_columns if col in frame.columns and col != target_name]
        categorical_columns = [str(col) for col in schema.get("categorical_columns", []) if str(col) in feature_columns]
        if not feature_columns:
            raise RuntimeError("No feature columns resolved from schema")

        label_encoder = LabelEncoder()
        y_all = label_encoder.fit_transform(frame[target_name].astype(str))
        class_names = [str(x) for x in label_encoder.classes_.tolist()]
        n_classes = int(len(class_names))
        if n_classes < 3:
            raise RuntimeError(f"Expected multiclass dataset, found {n_classes} classes")

        X_all = frame.loc[:, feature_columns].copy()
        train_idx = splits["train"]
        val_idx = splits["calibration"]
        test_idx = splits["test"]

        X_train = X_all.iloc[train_idx].copy()
        X_val = X_all.iloc[val_idx].copy()
        X_test = X_all.iloc[test_idx].copy()
        y_train = y_all[train_idx]
        y_val = y_all[val_idx]
        y_test = y_all[test_idx]

        observed_classes = np.unique(y_train)
        if observed_classes.shape[0] != n_classes:
            raise RuntimeError(
                f"Training split for {run_name} is missing classes: train has {observed_classes.shape[0]}, full dataset has {n_classes}"
            )

        preprocessor = build_preprocessor(frame, feature_columns, categorical_columns)
        model = build_model(seed=seed, n_classes=n_classes)
        pipeline = Pipeline(steps=[("preprocessor", preprocessor), ("model", model)])
        pipeline.fit(X_train, y_train)

        transformed_train = pipeline.named_steps["preprocessor"].transform(X_train)
        train_pred = pipeline.predict(X_train)
        train_acc = float(accuracy_score(y_train, train_pred))

        val_prob, val_raw = compute_probabilities(pipeline, X_val, n_classes=n_classes)
        test_prob, test_raw = compute_probabilities(pipeline, X_test, n_classes=n_classes)
        val_pred = np.argmax(val_prob, axis=1)
        test_pred = np.argmax(test_prob, axis=1)

        model_path = run_dir / "model.pkl"
        with model_path.open("wb") as handle:
            pickle.dump(
                {
                    "pipeline": pipeline,
                    "label_encoder": label_encoder,
                    "feature_columns": feature_columns,
                    "categorical_columns": categorical_columns,
                    "target_name": target_name,
                    "dataset_hash": dataset_hash,
                    "seed": seed,
                },
                handle,
                protocol=pickle.HIGHEST_PROTOCOL,
            )

        val_path = run_dir / "validation_predictions.npz"
        test_path = run_dir / "test_predictions.npz"
        save_predictions(
            output_path=val_path,
            row_indices=val_idx,
            true_labels=label_encoder.inverse_transform(y_val),
            predicted_labels=label_encoder.inverse_transform(val_pred),
            class_names=class_names,
            probabilities=val_prob,
            raw_scores=val_raw,
        )
        save_predictions(
            output_path=test_path,
            row_indices=test_idx,
            true_labels=label_encoder.inverse_transform(y_test),
            predicted_labels=label_encoder.inverse_transform(test_pred),
            class_names=class_names,
            probabilities=test_prob,
            raw_scores=test_raw,
        )

        duration = time.perf_counter() - t0
        memory_bytes = estimate_memory_bytes(frame, model_path)
        run_metadata = {
            "dataset_slug": dataset_record["dataset_slug"],
            "dataset_name": dataset_name,
            "data_id": dataset_record.get("data_id"),
            "seed": int(seed),
            "target_name": target_name,
            "n_rows": int(frame.shape[0]),
            "n_features": int(len(feature_columns)),
            "n_classes": n_classes,
            "feature_columns": feature_columns,
            "categorical_columns": categorical_columns,
            "split_sizes": {
                "train": len(train_idx),
                "validation": len(val_idx),
                "test": len(test_idx),
            },
            "dataset_hash": dataset_hash,
            "train_accuracy": train_acc,
            "validation_metrics": compute_metrics(y_val, val_pred, val_prob),
            "test_metrics": compute_metrics(y_test, test_pred, test_prob),
            "training_time_seconds": float(duration),
            "memory_usage_estimate_bytes": int(memory_bytes),
            "artifact_paths": [
                str(model_path.relative_to(output_root.parent)),
                str(val_path.relative_to(output_root.parent)),
                str(test_path.relative_to(output_root.parent)),
            ],
            "openml_dataset_id": openml_details.get("id"),
            "openml_version": openml_details.get("version"),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json(run_dir / "metadata.json", run_metadata)

        result.update(run_metadata)
        result["status"] = "success"
        result["artifact_paths"] = run_metadata["artifact_paths"]
        safe_print(
            f"[ok] {run_name}: val_acc={run_metadata['validation_metrics'].get('accuracy', float('nan')):.4f} "
            f"test_acc={run_metadata['test_metrics'].get('accuracy', float('nan')):.4f} "
            f"time={duration:.1f}s"
        )
        return result
    except Exception as exc:
        duration = time.perf_counter() - t0
        error_payload = {
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "training_time_seconds": float(duration),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json(run_dir / "error.json", error_payload)
        result.update(error_payload)
        safe_print(f"[error] {run_name}: {type(exc).__name__}: {exc}")
        return result


def aggregate_results(run_summaries: list[dict[str, Any]], seeds: list[int], manifest: dict[str, Any]) -> dict[str, Any]:
    success_runs = [row for row in run_summaries if row.get("status") == "success"]
    failed_runs = [row for row in run_summaries if row.get("status") != "success"]
    total_runs = len(run_summaries)

    def mean_metric(section: str, key: str) -> float | None:
        values = []
        for row in success_runs:
            value = row.get(section, {}).get(key)
            if isinstance(value, (int, float)) and math.isfinite(float(value)):
                values.append(float(value))
        if not values:
            return None
        return float(sum(values) / len(values))

    dataset_rollups = {}
    for row in run_summaries:
        slug = row.get("dataset_slug", "unknown")
        bucket = dataset_rollups.setdefault(
            slug,
            {
                "dataset_slug": slug,
                "dataset_name": row.get("dataset_name"),
                "runs": 0,
                "successes": 0,
                "failures": 0,
                "seeds": [],
                "validation_accuracy_mean": None,
                "test_accuracy_mean": None,
            },
        )
        bucket["runs"] += 1
        bucket["seeds"].append(row.get("seed"))
        if row.get("status") == "success":
            bucket["successes"] += 1
        else:
            bucket["failures"] += 1
    for slug, bucket in dataset_rollups.items():
        dataset_successes = [row for row in success_runs if row.get("dataset_slug") == slug]
        val_values = [row.get("validation_metrics", {}).get("accuracy") for row in dataset_successes]
        test_values = [row.get("test_metrics", {}).get("accuracy") for row in dataset_successes]
        val_values = [float(x) for x in val_values if isinstance(x, (int, float)) and math.isfinite(float(x))]
        test_values = [float(x) for x in test_values if isinstance(x, (int, float)) and math.isfinite(float(x))]
        if val_values:
            bucket["validation_accuracy_mean"] = float(sum(val_values) / len(val_values))
        if test_values:
            bucket["test_accuracy_mean"] = float(sum(test_values) / len(test_values))
        bucket["seeds"] = sorted(int(x) for x in bucket["seeds"] if x is not None)

    research_seeds = maybe_build_research_seed(run_summaries)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task": "gradient_boosted_tree_baseline_training",
        "project_root": str(Path(__file__).resolve().parent),
        "input_manifest_path": str((Path(__file__).resolve().parent.parent / "task_01" / "datasets" / "manifest.json")),
        "seeds": seeds,
        "n_datasets": len(manifest.get("datasets", [])),
        "total_runs": total_runs,
        "successful_runs": len(success_runs),
        "failed_runs": len(failed_runs),
        "success_rate": float(len(success_runs) / total_runs) if total_runs else 0.0,
        "meets_success_criterion": bool(total_runs and (len(success_runs) / total_runs) >= 0.9),
        "validation_accuracy_mean": mean_metric("validation_metrics", "accuracy"),
        "test_accuracy_mean": mean_metric("test_metrics", "accuracy"),
        "validation_log_loss_mean": mean_metric("validation_metrics", "log_loss"),
        "test_log_loss_mean": mean_metric("test_metrics", "log_loss"),
        "dataset_rollups": list(dataset_rollups.values()),
        "runs": run_summaries,
        "research_seeds": research_seeds if research_seeds else [],
    }


def main() -> int:
    started = time.perf_counter()
    paths = get_project_paths()
    task_dir = paths["task_dir"]
    task01_dir = paths["task01_dir"]
    manifest_path = paths["manifest_path"]
    outputs_dir = task_dir / "artifacts"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    results_path = task_dir / "results.json"
    research_seed_path = task_dir / "research_seed.json"
    research_seeds_path = task_dir / "research_seeds.json"

    try:
        modules = ensure_dependencies()
        versions = {}
        for package_name in ["numpy", "pandas", "scikit-learn"]:
            try:
                import importlib.metadata as md

                versions[package_name] = md.version(package_name)
            except Exception:
                versions[package_name] = None
        if not manifest_path.exists():
            raise FileNotFoundError(f"Missing manifest: {manifest_path}")
        manifest = load_json(manifest_path)
        datasets = manifest.get("datasets", [])
        if not isinstance(datasets, list) or not datasets:
            raise RuntimeError("Manifest contains no datasets")
        seeds = discover_seeds(task_dir=task_dir, task01_dir=task01_dir)
        safe_print(f"Loaded {len(datasets)} curated datasets from {manifest_path}")
        safe_print(f"Using seeds: {seeds}")
        run_summaries = []
        for dataset_record in datasets:
            dataset_slug = dataset_record.get("dataset_slug")
            if not dataset_slug:
                safe_print("[skip] Encountered dataset record without dataset_slug")
                continue
            dataset_dir = task01_dir / "datasets" / str(dataset_slug)
            if not dataset_dir.exists():
                run_summaries.append(
                    {
                        "dataset_slug": dataset_slug,
                        "dataset_name": dataset_record.get("dataset_name"),
                        "seed": None,
                        "status": "failed",
                        "error_type": "FileNotFoundError",
                        "error": f"Missing dataset directory: {dataset_dir}",
                    }
                )
                continue
            for seed in seeds:
                safe_print(f"Training {dataset_slug} seed={seed}")
                run_summaries.append(
                    run_single_dataset_seed(
                        dataset_record=dataset_record,
                        dataset_dir=dataset_dir,
                        seed=int(seed),
                        output_root=outputs_dir,
                    )
                )

        results = aggregate_results(run_summaries=run_summaries, seeds=seeds, manifest=manifest)
        results["runtime_seconds"] = float(time.perf_counter() - started)
        results["library_versions"] = versions
        write_json(results_path, results)

        research_seeds = results.get("research_seeds", [])
        if research_seeds:
            if len(research_seeds) == 1:
                write_json(research_seed_path, research_seeds[0])
                if research_seeds_path.exists():
                    research_seeds_path.unlink()
            else:
                write_json(research_seeds_path, research_seeds)
                if research_seed_path.exists():
                    research_seed_path.unlink()
        else:
            if research_seed_path.exists():
                research_seed_path.unlink()
            if research_seeds_path.exists():
                research_seeds_path.unlink()

        safe_print(
            f"Completed {results['successful_runs']}/{results['total_runs']} runs "
            f"(success_rate={results['success_rate']:.3f}) in {results['runtime_seconds']:.1f}s"
        )
        return 0 if results["failed_runs"] == 0 else 1
    except Exception as exc:
        failure_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "task": "gradient_boosted_tree_baseline_training",
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "runtime_seconds": float(time.perf_counter() - started),
        }
        write_json(results_path, failure_payload)
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())