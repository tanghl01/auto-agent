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

import inspect
import json
import math
import pickle
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.datasets import fetch_openml
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler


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
    if isinstance(obj, (datetime,)):
        return obj.isoformat()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def slugify(value: str) -> str:
    keep = []
    for ch in str(value).strip().lower():
        keep.append(ch if ch.isalnum() else "-")
    text = "".join(keep).strip("-")
    while "--" in text:
        text = text.replace("--", "-")
    return text or "dataset"


def select_existing_columns(frame: pd.DataFrame, prefixes: List[str]) -> List[str]:
    matches: List[str] = []
    for prefix in prefixes:
        group = sorted(col for col in frame.columns if col.startswith(prefix))
        matches.extend(group)
    return matches


def softmax(scores: np.ndarray) -> np.ndarray:
    if scores.ndim == 1:
        scores = np.stack([-scores, scores], axis=1)
    scores = scores.astype(np.float64, copy=False)
    scores = scores - np.max(scores, axis=1, keepdims=True)
    exp_scores = np.exp(scores)
    denom = np.sum(exp_scores, axis=1, keepdims=True)
    denom = np.clip(denom, 1e-12, None)
    return exp_scores / denom


def probabilities_to_logits(probabilities: np.ndarray) -> np.ndarray:
    probs = np.clip(probabilities.astype(np.float64, copy=False), 1e-12, 1.0)
    return np.log(probs)


def ensure_2d_scores(scores: np.ndarray, n_classes: int) -> np.ndarray:
    scores = np.asarray(scores)
    if scores.ndim == 1:
        if n_classes == 2:
            return np.stack([-scores, scores], axis=1)
        return scores.reshape(-1, 1)
    return scores


def split_indices_from_json(path: Path) -> Dict[str, np.ndarray]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    result: Dict[str, np.ndarray] = {}
    for split_name, indices in payload.items():
        result[split_name] = np.asarray(indices, dtype=np.int64)
    return result


def infer_feature_lists(schema: Dict[str, Any], frame: pd.DataFrame, target_name: str) -> Tuple[List[str], List[str]]:
    numeric = [col for col in schema.get("numeric_columns", []) if col in frame.columns and col != target_name]
    categorical = [col for col in schema.get("categorical_columns", []) if col in frame.columns and col != target_name]
    if numeric or categorical:
        return numeric, categorical
    inferred_numeric: List[str] = []
    inferred_categorical: List[str] = []
    for column in frame.columns:
        if column == target_name:
            continue
        if pd.api.types.is_numeric_dtype(frame[column]):
            inferred_numeric.append(column)
        else:
            inferred_categorical.append(column)
    return inferred_numeric, inferred_categorical


def load_openml_frame(data_id: int, dataset_name: str, target_name: str) -> Tuple[pd.DataFrame, str, Dict[str, Any]]:
    errors: List[str] = []
    attempts = [
        {"data_id": data_id, "name": None},
        {"data_id": None, "name": dataset_name},
    ]
    for attempt in attempts:
        try:
            kwargs: Dict[str, Any] = {"version": "active", "as_frame": True}
            if "parser" in inspect.signature(fetch_openml).parameters:
                kwargs["parser"] = "auto"
            if attempt["data_id"] is not None:
                bunch = fetch_openml(data_id=int(attempt["data_id"]), **kwargs)
            else:
                bunch = fetch_openml(name=str(attempt["name"]), **kwargs)
            frame = getattr(bunch, "frame", None)
            details = dict(getattr(bunch, "details", {}) or {})
            if frame is None:
                data = pd.DataFrame(bunch.data)
                target = pd.Series(bunch.target, name=target_name)
                frame = data.copy()
                frame[target_name] = target
            else:
                frame = frame.copy()
                if target_name not in frame.columns and getattr(bunch, "target", None) is not None:
                    frame[target_name] = pd.Series(bunch.target, index=frame.index, name=target_name)
            if target_name not in frame.columns:
                candidate_names = []
                default_target = details.get("default_target_attribute")
                if default_target:
                    candidate_names.append(str(default_target))
                target_series = getattr(bunch, "target", None)
                if hasattr(target_series, "name") and getattr(target_series, "name", None):
                    candidate_names.append(str(target_series.name))
                for candidate in candidate_names:
                    if candidate in frame.columns:
                        target_name = candidate
                        break
            if target_name not in frame.columns:
                raise ValueError(f"Target column {target_name!r} not found after loading dataset")
            return frame, target_name, details
        except Exception as exc:
            errors.append(f"{attempt}: {exc}")
    raise RuntimeError("; ".join(errors))


@dataclass
class ModelSpec:
    name: str
    kind: str


def make_preprocessor(numeric_columns: List[str], categorical_columns: List[str], sparse_output: bool) -> ColumnTransformer:
    transformers: List[Tuple[str, Pipeline, List[str]]] = []
    if numeric_columns:
        numeric_pipeline = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler(with_mean=not sparse_output)),
            ]
        )
        transformers.append(("numeric", numeric_pipeline, numeric_columns))
    if categorical_columns:
        ohe_kwargs: Dict[str, Any] = {"handle_unknown": "ignore"}
        ohe_signature = inspect.signature(OneHotEncoder)
        if "sparse_output" in ohe_signature.parameters:
            ohe_kwargs["sparse_output"] = sparse_output
        elif "sparse" in ohe_signature.parameters:
            ohe_kwargs["sparse"] = sparse_output
        categorical_pipeline = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="most_frequent")),
                ("onehot", OneHotEncoder(**ohe_kwargs)),
            ]
        )
        transformers.append(("categorical", categorical_pipeline, categorical_columns))
    if not transformers:
        raise ValueError("No usable feature columns found")
    return ColumnTransformer(transformers=transformers, remainder="drop")


def build_model_pipeline(spec: ModelSpec, numeric_columns: List[str], categorical_columns: List[str], random_state: int) -> Pipeline:
    if spec.kind == "logreg":
        preprocessor = make_preprocessor(numeric_columns, categorical_columns, sparse_output=True)
        model = LogisticRegression(
            max_iter=1000,
            multi_class="multinomial",
            solver="lbfgs",
            n_jobs=None,
            random_state=random_state,
        )
        return Pipeline([("preprocessor", preprocessor), ("model", model)])
    if spec.kind == "hgbt":
        preprocessor = make_preprocessor(numeric_columns, categorical_columns, sparse_output=False)
        model = HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=400,
            max_leaf_nodes=31,
            min_samples_leaf=20,
            l2_regularization=0.0,
            early_stopping=True,
            validation_fraction=None,
            n_iter_no_change=25,
            random_state=random_state,
        )
        return Pipeline([("preprocessor", preprocessor), ("model", model)])
    raise ValueError(f"Unsupported model kind: {spec.kind}")


def encode_targets(series: pd.Series) -> Tuple[np.ndarray, LabelEncoder]:
    encoder = LabelEncoder()
    labels = encoder.fit_transform(series.astype(str))
    return labels.astype(np.int64, copy=False), encoder


def gather_scores(model: Pipeline, features: pd.DataFrame, n_classes: int) -> Tuple[np.ndarray, np.ndarray]:
    if hasattr(model, "decision_function"):
        scores = model.decision_function(features)
        scores = ensure_2d_scores(scores, n_classes=n_classes)
        probabilities = softmax(scores)
        return probabilities, scores
    probabilities = model.predict_proba(features)
    probabilities = np.asarray(probabilities, dtype=np.float64)
    scores = probabilities_to_logits(probabilities)
    return probabilities, scores


def maybe_refit_histgb_with_early_stopping(
    model: Pipeline,
    x_train: pd.DataFrame,
    y_train: np.ndarray,
    x_valid: pd.DataFrame,
    y_valid: np.ndarray,
) -> Pipeline:
    final_step = model.named_steps["model"]
    if not isinstance(final_step, HistGradientBoostingClassifier):
        model.fit(x_train, y_train)
        return model

    preprocessor = model.named_steps["preprocessor"]
    x_train_proc = preprocessor.fit_transform(x_train)
    x_valid_proc = preprocessor.transform(x_valid)
    x_fit = np.concatenate([np.asarray(x_train_proc), np.asarray(x_valid_proc)], axis=0)
    y_fit = np.concatenate([y_train, y_valid], axis=0)
    train_size = len(y_train)

    monitor_state: Dict[str, Any] = {"best_iter": None}

    def monitor(iteration: int, estimator: HistGradientBoostingClassifier, locals_dict: Dict[str, Any]) -> bool:
        del estimator
        proba = locals_dict.get("raw_predictions") or locals_dict.get("raw_prediction")
        if proba is None:
            return False
        return False

    params = final_step.get_params()
    params["validation_fraction"] = None
    hist = HistGradientBoostingClassifier(**params)
    hist.fit(x_train_proc, y_train)
    staged_best_iter = getattr(hist, "n_iter_", params.get("max_iter", 400))

    if x_valid_proc.shape[0] > 0:
        valid_losses: List[float] = []
        for proba in hist.staged_predict_proba(x_valid_proc):
            valid_losses.append(log_loss(y_valid, proba, labels=np.arange(len(hist.classes_))))
        if valid_losses:
            best_idx = int(np.argmin(valid_losses))
            staged_best_iter = best_idx + 1

    params["max_iter"] = max(1, int(staged_best_iter))
    final_hist = HistGradientBoostingClassifier(**params)
    final_hist.fit(x_fit, y_fit)
    return Pipeline([("preprocessor", preprocessor), ("model", final_hist)])


def compute_metrics(y_true: np.ndarray, probabilities: np.ndarray) -> Dict[str, float]:
    predictions = np.argmax(probabilities, axis=1)
    return {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "macro_f1": float(f1_score(y_true, predictions, average="macro")),
        "log_loss": float(log_loss(y_true, probabilities, labels=np.arange(probabilities.shape[1]))),
    }


def save_split_outputs(
    output_dir: Path,
    split_name: str,
    labels: np.ndarray,
    probabilities: np.ndarray,
    scores: np.ndarray,
    class_names: np.ndarray,
    source_indices: np.ndarray,
) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    array_path = output_dir / f"{split_name}.npz"
    np.savez_compressed(
        array_path,
        y_true=labels.astype(np.int64, copy=False),
        probabilities=probabilities.astype(np.float32, copy=False),
        logits_or_scores=scores.astype(np.float32, copy=False),
        classes=np.asarray(class_names),
        source_indices=source_indices.astype(np.int64, copy=False),
    )
    return {"path": str(array_path)}


def extract_overlap_columns(frame: pd.DataFrame) -> Dict[str, List[str]]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    return {prefix.rstrip("_"): select_existing_columns(frame, [prefix]) for prefix in prefixes}


def train_one_model(
    spec: ModelSpec,
    dataset_record: Dict[str, Any],
    dataset_dir: Path,
    frame: pd.DataFrame,
    target_name: str,
    split_map: Dict[str, np.ndarray],
    seed: int,
    outputs_root: Path,
) -> Dict[str, Any]:
    schema_path = Path(dataset_record["schema_path"])
    schema = json.loads((dataset_dir.parent.parent / schema_path).read_text(encoding="utf-8"))
    numeric_columns, categorical_columns = infer_feature_lists(schema, frame, target_name)

    features = frame[numeric_columns + categorical_columns].copy()
    y_all, label_encoder = encode_targets(frame[target_name])

    x_train = features.iloc[split_map["train"]].reset_index(drop=True)
    y_train = y_all[split_map["train"]]
    x_cal = features.iloc[split_map["calibration"]].reset_index(drop=True)
    y_cal = y_all[split_map["calibration"]]
    x_test = features.iloc[split_map["test"]].reset_index(drop=True)
    y_test = y_all[split_map["test"]]

    model = build_model_pipeline(spec, numeric_columns, categorical_columns, random_state=seed)
    started = time.perf_counter()
    if spec.kind == "hgbt":
        fitted = maybe_refit_histgb_with_early_stopping(model, x_train, y_train, x_cal, y_cal)
    else:
        fitted = model.fit(x_train, y_train)
    runtime_sec = time.perf_counter() - started

    split_payloads = {}
    split_metrics = {}
    for split_name, x_split, y_split, source_indices in [
        ("validation", x_cal, y_cal, split_map["calibration"]),
        ("calibration", x_cal, y_cal, split_map["calibration"]),
        ("test", x_test, y_test, split_map["test"]),
    ]:
        probabilities, scores = gather_scores(fitted, x_split, n_classes=len(label_encoder.classes_))
        split_output_dir = outputs_root / dataset_record["dataset_slug"] / spec.name
        split_payloads[split_name] = save_split_outputs(
            output_dir=split_output_dir,
            split_name=split_name,
            labels=y_split,
            probabilities=probabilities,
            scores=scores,
            class_names=label_encoder.classes_,
            source_indices=source_indices,
        )
        split_metrics[split_name] = compute_metrics(y_split, probabilities)

    train_probabilities, train_scores = gather_scores(fitted, x_train, n_classes=len(label_encoder.classes_))
    split_payloads["train"] = save_split_outputs(
        output_dir=outputs_root / dataset_record["dataset_slug"] / spec.name,
        split_name="train",
        labels=y_train,
        probabilities=train_probabilities,
        scores=train_scores,
        class_names=label_encoder.classes_,
        source_indices=split_map["train"],
    )
    split_metrics["train"] = compute_metrics(y_train, train_probabilities)

    model_dir = outputs_root / dataset_record["dataset_slug"] / spec.name
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "model.pkl"
    with model_path.open("wb") as handle:
        pickle.dump(
            {
                "model": fitted,
                "label_encoder": label_encoder,
                "feature_columns": numeric_columns + categorical_columns,
                "numeric_columns": numeric_columns,
                "categorical_columns": categorical_columns,
                "target_name": target_name,
                "dataset_slug": dataset_record["dataset_slug"],
                "model_name": spec.name,
            },
            handle,
            protocol=pickle.HIGHEST_PROTOCOL,
        )

    metadata = {
        "dataset_slug": dataset_record["dataset_slug"],
        "dataset_name": dataset_record.get("dataset_name"),
        "data_id": dataset_record.get("data_id"),
        "model_name": spec.name,
        "model_kind": spec.kind,
        "target_name": target_name,
        "n_classes": int(len(label_encoder.classes_)),
        "class_names": label_encoder.classes_.tolist(),
        "n_train": int(len(y_train)),
        "n_calibration": int(len(y_cal)),
        "n_test": int(len(y_test)),
        "runtime_sec": runtime_sec,
        "metrics": split_metrics,
        "artifacts": {
            "model_path": str(model_path),
            "splits": split_payloads,
        },
        "control_uncalibrated_confidence": bool(spec.kind == "logreg"),
    }
    write_json(model_dir / "metadata.json", metadata)
    return metadata


def summarize_results(records: List[Dict[str, Any]], errors: List[Dict[str, Any]], started_at: float, project_root: Path) -> Dict[str, Any]:
    summary_rows: List[Dict[str, Any]] = []
    for record in records:
        row = {
            "dataset_slug": record["dataset_slug"],
            "model_name": record["model_name"],
            "runtime_sec": record["runtime_sec"],
        }
        metrics_df = pd.DataFrame(record["metrics"]).T.reset_index(names="split")
        overlap = extract_overlap_columns(metrics_df)
        for split_name, split_metrics in record["metrics"].items():
            for metric_name, metric_value in split_metrics.items():
                row[f"{split_name}_{metric_name}"] = metric_value
        for family_name, cols in overlap.items():
            row[f"{family_name}_columns"] = cols
        summary_rows.append(row)

    summary_df = pd.DataFrame(summary_rows)
    if not summary_df.empty:
        summary_csv = project_root / "training_summary.csv"
        summary_df.to_csv(summary_csv, index=False)
        aggregate = {
            "rows": int(len(summary_df)),
            "models": sorted(summary_df["model_name"].dropna().astype(str).unique().tolist()),
            "datasets": sorted(summary_df["dataset_slug"].dropna().astype(str).unique().tolist()),
            "mean_test_accuracy": float(summary_df["test_accuracy"].mean()) if "test_accuracy" in summary_df.columns else None,
            "mean_test_macro_f1": float(summary_df["test_macro_f1"].mean()) if "test_macro_f1" in summary_df.columns else None,
            "mean_runtime_sec": float(summary_df["runtime_sec"].mean()) if "runtime_sec" in summary_df.columns else None,
            "summary_csv": str(summary_csv),
        }
    else:
        aggregate = {
            "rows": 0,
            "models": [],
            "datasets": [],
            "mean_test_accuracy": None,
            "mean_test_macro_f1": None,
            "mean_runtime_sec": None,
            "summary_csv": None,
        }

    duration_sec = time.perf_counter() - started_at
    return {
        "status": "success" if not errors else ("partial_success" if records else "failed"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "duration_sec": duration_sec,
        "n_completed_runs": len(records),
        "n_errors": len(errors),
        "aggregate": aggregate,
        "runs": records,
        "errors": errors,
    }


def discover_manifest(task01_dir: Path) -> Path:
    candidates = [
        task01_dir / "datasets" / "manifest.json",
        task01_dir / "results.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Could not find task_01 manifest in {task01_dir}")


def load_manifest(path: Path) -> Dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "datasets" not in payload or not isinstance(payload["datasets"], list):
        raise ValueError(f"Manifest at {path} does not contain a datasets list")
    return payload


def build_research_seeds(summary_records: List[Dict[str, Any]], outputs_root: Path) -> List[Dict[str, Any]]:
    rows = []
    for record in summary_records:
        rows.append(
            {
                "dataset_slug": record["dataset_slug"],
                "model_name": record["model_name"],
                "val_accuracy": record["metrics"]["validation"]["accuracy"],
                "test_accuracy": record["metrics"]["test"]["accuracy"],
                "val_macro_f1": record["metrics"]["validation"]["macro_f1"],
                "test_macro_f1": record["metrics"]["test"]["macro_f1"],
                "runtime_sec": record["runtime_sec"],
                "metadata_path": record["artifacts"]["model_path"].replace("model.pkl", "metadata.json"),
            }
        )
    if not rows:
        return []
    frame = pd.DataFrame(rows)
    seeds: List[Dict[str, Any]] = []
    if {"dataset_slug", "val_macro_f1", "test_macro_f1", "model_name"}.issubset(frame.columns):
        pivot = frame.pivot_table(index="dataset_slug", columns="model_name", values="test_macro_f1")
        if {"hist_gradient_boosting", "logistic_regression"}.issubset(pivot.columns):
            delta = pivot["hist_gradient_boosting"] - pivot["logistic_regression"]
            weak_cases = delta[delta < -0.05].sort_values()
            for dataset_slug, value in weak_cases.items():
                seeds.append(
                    {
                        "title": f"Linear control outperforms boosted trees on {dataset_slug}",
                        "summary": "The raw multinomial logistic-regression control achieved materially higher test macro-F1 than the histogram gradient boosting baseline on this curated dataset.",
                        "seed_type": "negative_result",
                        "trigger": {
                            "dataset_slug": dataset_slug,
                            "test_macro_f1_delta_hgbt_minus_logreg": float(value),
                        },
                        "follow_up_questions": [
                            "Is the gap driven by feature scaling and linear separability rather than model capacity?",
                            "Does stronger regularization or different tree depth recover the lost multiclass calibration/performance?",
                            "Are the class posteriors unusually well-behaved for a linear model on this dataset?",
                        ],
                        "tags": ["baseline", "tabular", "calibration", "multiclass", "negative_result"],
                        "confidence": 0.66,
                        "evidence_paths": [
                            str(outputs_root / dataset_slug / "hist_gradient_boosting" / "metadata.json"),
                            str(outputs_root / dataset_slug / "logistic_regression" / "metadata.json"),
                        ],
                    }
                )
    return seeds


def main() -> int:
    started_at = time.perf_counter()
    project_root = Path(__file__).resolve().parent
    task01_dir = project_root.parent / "task_01"
    results_path = project_root / "results.json"
    outputs_root = project_root / "artifacts"
    outputs_root.mkdir(parents=True, exist_ok=True)

    safe_print(f"Project root: {project_root}")
    safe_print(f"Upstream artifact root: {task01_dir}")

    try:
        fetch_sig = str(inspect.signature(fetch_openml))
        safe_print(f"Detected fetch_openml signature: {fetch_sig}")
    except Exception:
        fetch_sig = "unavailable"

    models = [
        ModelSpec(name="hist_gradient_boosting", kind="hgbt"),
        ModelSpec(name="logistic_regression", kind="logreg"),
    ]

    completed_runs: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    try:
        manifest_path = discover_manifest(task01_dir)
        manifest = load_manifest(manifest_path)
        safe_print(f"Loaded dataset manifest from {manifest_path}")
    except Exception as exc:
        payload = {
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "project_root": str(project_root),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, payload)
        safe_print(f"Fatal error: {exc}")
        return 1

    for dataset_record in manifest.get("datasets", []):
        dataset_slug = str(dataset_record.get("dataset_slug", "dataset"))
        data_id = int(dataset_record["data_id"])
        dataset_name = str(dataset_record.get("dataset_name") or dataset_slug)
        target_name = str(dataset_record.get("target_name") or "target")
        dataset_dir = task01_dir / "datasets" / dataset_slug
        split_path = dataset_dir / "splits.json"

        safe_print(f"[dataset] {dataset_slug}: loading data_id={data_id}")
        try:
            if not split_path.exists():
                raise FileNotFoundError(f"Missing split artifact: {split_path}")
            split_map = split_indices_from_json(split_path)
            frame, target_name, openml_details = load_openml_frame(data_id, dataset_name, target_name)
            dataset_record = dict(dataset_record)
            dataset_record["openml_details"] = {
                key: openml_details.get(key)
                for key in ["id", "name", "version", "status", "format", "url"]
                if key in openml_details
            }
            for model_spec in models:
                safe_print(f"  [model] {model_spec.name}: training")
                try:
                    record = train_one_model(
                        spec=model_spec,
                        dataset_record=dataset_record,
                        dataset_dir=dataset_dir,
                        frame=frame,
                        target_name=target_name,
                        split_map=split_map,
                        seed=int(manifest.get("seed", 42)),
                        outputs_root=outputs_root,
                    )
                    completed_runs.append(record)
                    safe_print(
                        "  [done] "
                        f"{model_spec.name}: "
                        f"val_acc={record['metrics']['validation']['accuracy']:.4f}, "
                        f"test_acc={record['metrics']['test']['accuracy']:.4f}, "
                        f"test_macro_f1={record['metrics']['test']['macro_f1']:.4f}, "
                        f"runtime={record['runtime_sec']:.2f}s"
                    )
                except Exception as exc:
                    error_record = {
                        "dataset_slug": dataset_slug,
                        "model_name": model_spec.name,
                        "stage": "train_or_export",
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                    errors.append(error_record)
                    safe_print(f"  [error] {model_spec.name}: {exc}")
        except Exception as exc:
            error_record = {
                "dataset_slug": dataset_slug,
                "stage": "load_dataset",
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
            errors.append(error_record)
            safe_print(f"[error] {dataset_slug}: {exc}")

    results = summarize_results(completed_runs, errors, started_at=started_at, project_root=project_root)
    results["config"] = {
        "models": [spec.name for spec in models],
        "control_model": "logistic_regression",
        "manifest_path": str(manifest_path),
        "artifacts_root": str(outputs_root),
        "fetch_openml_signature": fetch_sig,
    }

    research_seeds = build_research_seeds(completed_runs, outputs_root=outputs_root)
    if research_seeds:
        results["research_seeds"] = research_seeds
        if len(research_seeds) == 1:
            write_json(project_root / "research_seed.json", research_seeds[0])
        else:
            write_json(project_root / "research_seeds.json", research_seeds)

    write_json(results_path, results)
    safe_print(f"Finished with status={results['status']} completed_runs={results['n_completed_runs']} errors={results['n_errors']}")
    return 0 if completed_runs else 1


if __name__ == "__main__":
    raise SystemExit(main())