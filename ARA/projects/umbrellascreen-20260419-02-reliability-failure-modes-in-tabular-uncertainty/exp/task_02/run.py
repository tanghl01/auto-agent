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
import os
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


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
    if np is not None:
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, (np.bool_,)):
            return bool(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
    if pd is not None and isinstance(obj, getattr(pd, "Timestamp", ())):
        return obj.isoformat()
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def discover_project_root() -> Path:
    here = Path(__file__).resolve()
    return here.parents[2]


def find_first_existing(paths: Iterable[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def require_packages() -> Tuple[Any, Any, Any, Any, Any]:
    try:
        import importlib.metadata as md
        import inspect
        import numpy as np
        import pandas as pd
        from sklearn.datasets import fetch_openml
        from sklearn.metrics import accuracy_score, log_loss
    except Exception as exc:
        raise RuntimeError(f"Required Python packages are unavailable: {exc}") from exc
    try:
        import lightgbm as lgb
    except Exception as exc:
        raise RuntimeError(
            "This task requires LightGBM, but `lightgbm` is not installed in the current Python environment."
        ) from exc

    lgbm_version = md.version("lightgbm")
    classifier_sig = str(inspect.signature(lgb.LGBMClassifier.__init__))
    safe_print(f"Detected lightgbm=={lgbm_version}")
    safe_print(f"LGBMClassifier.__init__ signature: {classifier_sig}")
    return np, pd, fetch_openml, accuracy_score, log_loss


@dataclass
class RegimeSpec:
    regime_name: str
    source: str
    config: Dict[str, Any]


def canonical_regime_name(raw: Any, fallback: str) -> str:
    text = str(raw).strip() if raw is not None else ""
    return text or fallback


def normalize_regime_entry(entry: Dict[str, Any], fallback_name: str, source: str) -> RegimeSpec:
    regime_name = canonical_regime_name(
        entry.get("regime_name")
        or entry.get("name")
        or entry.get("id")
        or entry.get("regime")
        or entry.get("label"),
        fallback_name,
    )
    normalized = dict(entry)
    normalized["regime_name"] = regime_name
    return RegimeSpec(regime_name=regime_name, source=source, config=normalized)


def extract_regimes_from_unknown_config(config_obj: Any, dataset_slug: str) -> List[RegimeSpec]:
    regimes: List[RegimeSpec] = []
    if config_obj is None:
        return regimes

    if isinstance(config_obj, list):
        for idx, entry in enumerate(config_obj):
            if isinstance(entry, dict):
                entry_slug = (
                    entry.get("dataset_slug")
                    or entry.get("dataset")
                    or entry.get("dataset_id")
                    or entry.get("slug")
                )
                if entry_slug is None or str(entry_slug) == dataset_slug:
                    regimes.append(normalize_regime_entry(entry, f"regime_{idx:02d}", "list"))
        return regimes

    if isinstance(config_obj, dict):
        candidate_keys = [
            dataset_slug,
            "datasets",
            "regimes",
            "configs",
            "missingness_configs",
            "entries",
        ]
        direct = config_obj.get(dataset_slug)
        if isinstance(direct, list):
            for idx, entry in enumerate(direct):
                if isinstance(entry, dict):
                    regimes.append(normalize_regime_entry(entry, f"regime_{idx:02d}", f"dict:{dataset_slug}"))
            return regimes
        if isinstance(direct, dict):
            regimes.append(normalize_regime_entry(direct, dataset_slug, f"dict:{dataset_slug}"))
            return regimes
        datasets_block = config_obj.get("datasets")
        if isinstance(datasets_block, dict):
            nested = datasets_block.get(dataset_slug)
            if isinstance(nested, list):
                for idx, entry in enumerate(nested):
                    if isinstance(entry, dict):
                        regimes.append(normalize_regime_entry(entry, f"regime_{idx:02d}", "dict:datasets"))
                return regimes
            if isinstance(nested, dict):
                nested_regimes = nested.get("regimes")
                if isinstance(nested_regimes, list):
                    for idx, entry in enumerate(nested_regimes):
                        if isinstance(entry, dict):
                            regimes.append(normalize_regime_entry(entry, f"regime_{idx:02d}", "dict:datasets.regimes"))
                    return regimes
                regimes.append(normalize_regime_entry(nested, dataset_slug, "dict:datasets"))
                return regimes
        for key in candidate_keys:
            block = config_obj.get(key)
            if isinstance(block, list):
                for idx, entry in enumerate(block):
                    if isinstance(entry, dict):
                        entry_slug = (
                            entry.get("dataset_slug")
                            or entry.get("dataset")
                            or entry.get("dataset_id")
                            or entry.get("slug")
                        )
                        if entry_slug is None or str(entry_slug) == dataset_slug:
                            regimes.append(normalize_regime_entry(entry, f"regime_{idx:02d}", f"dict:{key}"))
                if regimes:
                    return regimes
        for _, value in config_obj.items():
            if isinstance(value, list):
                for idx, entry in enumerate(value):
                    if isinstance(entry, dict):
                        entry_slug = (
                            entry.get("dataset_slug")
                            or entry.get("dataset")
                            or entry.get("dataset_id")
                            or entry.get("slug")
                        )
                        if entry_slug is not None and str(entry_slug) == dataset_slug:
                            regimes.append(normalize_regime_entry(entry, f"regime_{idx:02d}", "dict:any"))
                if regimes:
                    return regimes
    return regimes


def resolve_missingness_regimes(project_root: Path, dataset_slug: str) -> Tuple[List[RegimeSpec], Optional[Path]]:
    candidate_paths = [
        project_root / "exp" / "task_02" / "missingness_configs.json",
        project_root / "missingness_configs.json",
        project_root / "exp" / "task_01" / "missingness_configs.json",
    ]
    config_path = find_first_existing(candidate_paths)
    if config_path is None:
        return [RegimeSpec(regime_name="observed", source="implicit", config={"regime_name": "observed"})], None

    try:
        config_obj = load_json(config_path)
    except Exception:
        safe_print(f"Warning: failed to parse missingness config at {config_path}; using observed regime only.")
        return [RegimeSpec(regime_name="observed", source="fallback_after_parse_error", config={"regime_name": "observed"})], config_path

    regimes = extract_regimes_from_unknown_config(config_obj, dataset_slug)
    if not regimes:
        return [RegimeSpec(regime_name="observed", source="fallback_no_matching_regime", config={"regime_name": "observed"})], config_path
    return regimes, config_path


def infer_missing_fraction(config: Dict[str, Any]) -> float:
    candidates = [
        "missing_fraction",
        "missing_rate",
        "fraction",
        "rate",
        "p",
        "probability",
    ]
    for key in candidates:
        value = config.get(key)
        if value is None:
            continue
        try:
            result = float(value)
            if math.isfinite(result) and 0.0 <= result <= 1.0:
                return result
        except (TypeError, ValueError):
            continue
    return 0.0


def infer_random_state(config: Dict[str, Any], default_seed: int) -> int:
    for key in ["seed", "random_state", "rng_seed"]:
        value = config.get(key)
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return default_seed


def infer_feature_subset(config: Dict[str, Any], feature_columns: List[str]) -> List[str]:
    for key in ["columns", "features", "feature_columns", "selected_columns"]:
        value = config.get(key)
        if isinstance(value, list):
            chosen = [str(item) for item in value if str(item) in feature_columns]
            if chosen:
                return chosen
    prefix_values = []
    for key, value in config.items():
        if isinstance(key, str) and key.startswith("feature_") and isinstance(value, list):
            prefix_values.extend(str(item) for item in value if str(item) in feature_columns)
    return sorted(set(prefix_values))


def apply_missingness_regime(df, feature_columns: List[str], config: Dict[str, Any], seed: int):
    import numpy as np

    result = df.copy()
    regime_name = str(config.get("regime_name", "observed"))
    if regime_name == "observed":
        return result, {"applied_missing_fraction": 0.0, "columns_with_missingness": []}

    frac = infer_missing_fraction(config)
    if frac <= 0.0:
        return result, {"applied_missing_fraction": 0.0, "columns_with_missingness": []}

    selected_columns = infer_feature_subset(config, feature_columns)
    if not selected_columns:
        selected_columns = list(feature_columns)

    rng = np.random.default_rng(infer_random_state(config, seed))
    affected = []
    for column in selected_columns:
        mask = rng.random(len(result)) < frac
        if bool(mask.any()):
            result.loc[mask, column] = np.nan
            affected.append(column)
    return result, {"applied_missing_fraction": frac, "columns_with_missingness": affected}


def load_manifest(project_root: Path) -> Dict[str, Any]:
    candidate_paths = [
        project_root / "exp" / "task_02" / "dataset_manifest.json",
        project_root / "dataset_manifest.json",
        project_root / "exp" / "task_01" / "datasets" / "manifest.json",
    ]
    manifest_path = find_first_existing(candidate_paths)
    if manifest_path is None:
        raise FileNotFoundError("Could not locate dataset manifest.")
    manifest = load_json(manifest_path)
    if not isinstance(manifest, dict):
        raise RuntimeError(f"Dataset manifest must be a JSON object, found {type(manifest).__name__}.")
    datasets = manifest.get("datasets")
    if not isinstance(datasets, list):
        raise RuntimeError("Dataset manifest is missing a `datasets` list.")
    manifest["_resolved_path"] = str(manifest_path)
    return manifest


def read_split_indices(dataset_dir: Path, split_name: str):
    import pandas as pd

    csv_path = dataset_dir / f"{split_name}_indices.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing split file: {csv_path}")
    frame = pd.read_csv(csv_path)
    columns = list(frame.columns)
    if "index" not in columns:
        raise RuntimeError(f"Expected column `index` in {csv_path}, found {columns}")
    return frame["index"].astype(int).to_numpy()


def load_openml_frame(fetch_openml, dataset_name: str, data_id: Optional[int]):
    kwargs = {"as_frame": True, "parser": "auto"}
    try:
        if data_id is not None:
            bunch = fetch_openml(data_id=data_id, **kwargs)
        else:
            bunch = fetch_openml(name=dataset_name, version="active", **kwargs)
    except TypeError:
        kwargs.pop("parser", None)
        if data_id is not None:
            bunch = fetch_openml(data_id=data_id, **kwargs)
        else:
            bunch = fetch_openml(name=dataset_name, version="active", **kwargs)

    frame = getattr(bunch, "frame", None)
    target_name = None
    if frame is not None:
        frame = frame.copy()
    else:
        import pandas as pd

        frame = pd.DataFrame(bunch.data).copy()
    details = dict(getattr(bunch, "details", {}) or {})
    target_name = details.get("default_target_attribute")
    if not target_name:
        target_name = getattr(getattr(bunch, "target", None), "name", None)
    if not target_name:
        target_names = getattr(bunch, "target_names", None)
        if isinstance(target_names, list) and target_names:
            target_name = target_names[0]
    if not target_name and len(frame.columns) > 0:
        target_name = str(frame.columns[-1])
    if target_name not in frame.columns and getattr(bunch, "target", None) is not None:
        frame[target_name] = bunch.target
    if target_name not in frame.columns:
        raise RuntimeError(f"Could not infer target column for OpenML dataset {dataset_name}")
    return frame, str(target_name)


def prepare_feature_matrix(frame, target_name: str):
    import pandas as pd

    target = frame[target_name].astype(str)
    features = frame.drop(columns=[target_name]).copy()
    categorical_columns: List[str] = []
    numeric_columns: List[str] = []
    for column in features.columns:
        series = features[column]
        if pd.api.types.is_numeric_dtype(series):
            numeric_columns.append(column)
        else:
            categorical_columns.append(column)
            features[column] = series.astype("category")
    return features, target, numeric_columns, categorical_columns


def build_classifier_kwargs(n_classes: int) -> Dict[str, Any]:
    objective = "multiclass" if n_classes > 2 else "binary"
    metric = "multi_logloss" if n_classes > 2 else "binary_logloss"
    kwargs: Dict[str, Any] = {
        "objective": objective,
        "metric": metric,
        "n_estimators": 300,
        "learning_rate": 0.05,
        "num_leaves": 63,
        "min_child_samples": 20,
        "subsample": 0.9,
        "subsample_freq": 1,
        "colsample_bytree": 0.9,
        "reg_alpha": 0.0,
        "reg_lambda": 0.0,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }
    if n_classes > 2:
        kwargs["num_class"] = n_classes
    return kwargs


def train_lightgbm_model(train_x, train_y, n_classes: int):
    import importlib.metadata as md
    import inspect
    import lightgbm as lgb

    _ = md.version("lightgbm")
    signature = inspect.signature(lgb.LGBMClassifier.__init__)
    kwargs = build_classifier_kwargs(n_classes)
    supported = set(signature.parameters)
    kwargs = {key: value for key, value in kwargs.items() if key in supported}
    model = lgb.LGBMClassifier(**kwargs)
    model.fit(train_x, train_y)
    return model


def multiclass_brier_score(y_true, proba, classes: List[str]) -> float:
    import numpy as np
    from sklearn.preprocessing import label_binarize

    if len(classes) == 2:
        positive_proba = proba[:, 1] if proba.shape[1] == 2 else proba[:, 0]
        truth = (y_true == classes[1]).astype(float)
        return float(np.mean((positive_proba - truth) ** 2))
    target = label_binarize(y_true, classes=classes)
    if target.shape[1] != proba.shape[1]:
        raise RuntimeError(
            f"Brier computation shape mismatch: target {target.shape[1]} vs probabilities {proba.shape[1]}"
        )
    return float(np.mean(np.sum((proba - target) ** 2, axis=1)))


def predict_with_metadata(model, x, y, split_name: str, dataset_slug: str, regime_name: str):
    import numpy as np
    import pandas as pd

    class_labels = [str(item) for item in model.classes_]
    proba = np.asarray(model.predict_proba(x), dtype=float)
    if proba.ndim == 1:
        proba = np.column_stack([1.0 - proba, proba])
    if proba.shape[1] != len(class_labels):
        raise RuntimeError(f"Probability shape mismatch for {dataset_slug}/{regime_name}/{split_name}")

    pred_idx = np.argmax(proba, axis=1)
    pred_label = np.array([class_labels[idx] for idx in pred_idx], dtype=object)
    confidence = proba[np.arange(len(proba)), pred_idx]

    output = pd.DataFrame(
        {
            "dataset_slug": dataset_slug,
            "regime_name": regime_name,
            "split": split_name,
            "row_index": x.index.to_numpy(),
            "y_true": y.astype(str).to_numpy(),
            "y_pred": pred_label,
            "predicted_class_index": pred_idx.astype(int),
            "confidence": confidence.astype(float),
        }
    )
    for class_index, class_name in enumerate(class_labels):
        output[f"proba__{class_name}"] = proba[:, class_index]
    return output, proba, class_labels


def compute_metrics(y_true, proba, classes: List[str], accuracy_score, log_loss) -> Dict[str, float]:
    import numpy as np

    pred_idx = np.argmax(proba, axis=1)
    pred_labels = np.array([classes[idx] for idx in pred_idx], dtype=object)
    return {
        "accuracy": float(accuracy_score(y_true, pred_labels)),
        "nll": float(log_loss(y_true, proba, labels=classes)),
        "brier": float(multiclass_brier_score(np.asarray(y_true, dtype=object), proba, classes)),
        "n_examples": int(len(y_true)),
    }


def maybe_build_research_seed(dataset_rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not dataset_rows:
        return None
    largest_gap = None
    for row in dataset_rows:
        calib = row.get("metrics", {}).get("calibration", {})
        test = row.get("metrics", {}).get("test", {})
        if not calib or not test:
            continue
        gap = float(calib.get("nll", 0.0)) - float(test.get("nll", 0.0))
        if abs(gap) < 0.25:
            continue
        candidate = {
            "gap": gap,
            "dataset_slug": row.get("dataset_slug"),
            "regime_name": row.get("regime_name"),
            "calibration_nll": calib.get("nll"),
            "test_nll": test.get("nll"),
            "calibration_accuracy": calib.get("accuracy"),
            "test_accuracy": test.get("accuracy"),
        }
        if largest_gap is None or abs(gap) > abs(largest_gap["gap"]):
            largest_gap = candidate
    if largest_gap is None:
        return None
    direction = "higher" if largest_gap["gap"] > 0 else "lower"
    return {
        "title": "Large calibration-test NLL gap in a simple LightGBM baseline",
        "summary": (
            f"{largest_gap['dataset_slug']} under regime {largest_gap['regime_name']} shows calibration-split NLL "
            f"{direction} than test by {abs(largest_gap['gap']):.3f}, despite using the same frozen baseline."
        ),
        "seed_type": "distribution_shift_or_split_instability",
        "trigger": {
            "dataset_slug": largest_gap["dataset_slug"],
            "regime_name": largest_gap["regime_name"],
            "calibration_nll": largest_gap["calibration_nll"],
            "test_nll": largest_gap["test_nll"],
            "calibration_accuracy": largest_gap["calibration_accuracy"],
            "test_accuracy": largest_gap["test_accuracy"],
        },
        "follow_up_questions": [
            "Is the gap driven by class imbalance differences between the calibration and test splits?",
            "Does adding monotonic or stronger regularization reduce the split instability?",
            "Do abstention policies tuned on calibration overfit when this NLL gap is large?",
        ],
        "tags": ["lightgbm", "calibration", "tabular", "split-instability"],
        "confidence": 0.57,
        "evidence_paths": [
            "baseline_metrics.json",
            "per_dataset_summary.csv",
        ],
    }


def main() -> int:
    started_at = datetime.now(timezone.utc)
    results: Dict[str, Any] = {
        "status": "failed",
        "started_at": started_at.isoformat(),
        "artifacts": {},
        "datasets": [],
        "errors": [],
    }
    try:
        np, pd, fetch_openml, accuracy_score, log_loss = require_packages()

        project_root = discover_project_root()
        task_dir = Path(__file__).resolve().parent
        task01_datasets_dir = project_root / "exp" / "task_01" / "datasets"
        predictions_dir = task_dir / "raw_prediction_files"
        predictions_dir.mkdir(parents=True, exist_ok=True)

        manifest = load_manifest(project_root)
        manifest_path = Path(manifest["_resolved_path"])
        dataset_entries = manifest.get("datasets", [])
        safe_print(f"Resolved project root: {project_root}")
        safe_print(f"Using dataset manifest: {manifest_path}")
        safe_print(f"Found {len(dataset_entries)} curated datasets in the manifest")

        summary_rows: List[Dict[str, Any]] = []
        baseline_metrics: Dict[str, Any] = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "manifest_path": str(manifest_path),
            "missingness_config_path": None,
            "datasets": [],
            "errors": [],
        }

        global_missingness_path = None

        for entry_idx, entry in enumerate(dataset_entries, start=1):
            if not isinstance(entry, dict):
                baseline_metrics["errors"].append({"dataset_entry_index": entry_idx - 1, "error": "Non-dict dataset entry"})
                continue

            dataset_slug = str(entry.get("dataset_slug", f"dataset_{entry_idx:03d}"))
            dataset_name = str(entry.get("dataset_name", dataset_slug))
            data_id = entry.get("data_id")
            dataset_dir = task01_datasets_dir / dataset_slug
            safe_print(f"[{entry_idx}/{len(dataset_entries)}] Dataset {dataset_slug}: loading metadata and splits")

            try:
                train_idx = read_split_indices(dataset_dir, "train")
                calib_idx = read_split_indices(dataset_dir, "calibration")
                test_idx = read_split_indices(dataset_dir, "test")
                frame, target_name = load_openml_frame(fetch_openml, dataset_name=dataset_name, data_id=data_id)
                if max(train_idx.max(initial=-1), calib_idx.max(initial=-1), test_idx.max(initial=-1)) >= len(frame):
                    raise RuntimeError(
                        f"Split indices exceed dataset length for {dataset_slug}: max_index="
                        f"{max(train_idx.max(initial=-1), calib_idx.max(initial=-1), test_idx.max(initial=-1))}, "
                        f"n_rows={len(frame)}"
                    )
                features, target, numeric_columns, categorical_columns = prepare_feature_matrix(frame, target_name)
                feature_columns = list(features.columns)
                regimes, missingness_path = resolve_missingness_regimes(project_root, dataset_slug)
                if global_missingness_path is None and missingness_path is not None:
                    global_missingness_path = missingness_path
                    baseline_metrics["missingness_config_path"] = str(missingness_path)
            except Exception as exc:
                error_payload = {
                    "dataset_slug": dataset_slug,
                    "stage": "load_dataset",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
                baseline_metrics["errors"].append(error_payload)
                results["errors"].append(error_payload)
                safe_print(f"  failed during loading: {exc}")
                continue

            for regime in regimes:
                safe_print(f"  regime {regime.regime_name}: training baseline")
                try:
                    regime_features, regime_stats = apply_missingness_regime(
                        features,
                        feature_columns=feature_columns,
                        config=regime.config,
                        seed=42,
                    )

                    train_x = regime_features.iloc[train_idx].copy()
                    calib_x = regime_features.iloc[calib_idx].copy()
                    test_x = regime_features.iloc[test_idx].copy()
                    train_y = target.iloc[train_idx].copy()
                    calib_y = target.iloc[calib_idx].copy()
                    test_y = target.iloc[test_idx].copy()

                    n_classes = int(train_y.nunique())
                    model = train_lightgbm_model(train_x, train_y, n_classes=n_classes)

                    calib_pred_df, calib_proba, class_labels = predict_with_metadata(
                        model=model,
                        x=calib_x,
                        y=calib_y,
                        split_name="calibration",
                        dataset_slug=dataset_slug,
                        regime_name=regime.regime_name,
                    )
                    test_pred_df, test_proba, _ = predict_with_metadata(
                        model=model,
                        x=test_x,
                        y=test_y,
                        split_name="test",
                        dataset_slug=dataset_slug,
                        regime_name=regime.regime_name,
                    )

                    dataset_output_dir = predictions_dir / dataset_slug
                    dataset_output_dir.mkdir(parents=True, exist_ok=True)
                    calib_csv = dataset_output_dir / f"{regime.regime_name}__calibration_predictions.csv"
                    test_csv = dataset_output_dir / f"{regime.regime_name}__test_predictions.csv"
                    calib_pred_df.to_csv(calib_csv, index=False)
                    test_pred_df.to_csv(test_csv, index=False)

                    metrics_payload = {
                        "dataset_slug": dataset_slug,
                        "dataset_name": dataset_name,
                        "regime_name": regime.regime_name,
                        "target_name": target_name,
                        "n_rows": int(len(frame)),
                        "n_features": int(len(feature_columns)),
                        "n_numeric_features": int(len(numeric_columns)),
                        "n_categorical_features": int(len(categorical_columns)),
                        "n_classes": int(len(class_labels)),
                        "class_labels": class_labels,
                        "split_sizes": {
                            "train": int(len(train_idx)),
                            "calibration": int(len(calib_idx)),
                            "test": int(len(test_idx)),
                        },
                        "metrics": {
                            "calibration": compute_metrics(calib_y.astype(str).to_numpy(), calib_proba, class_labels, accuracy_score, log_loss),
                            "test": compute_metrics(test_y.astype(str).to_numpy(), test_proba, class_labels, accuracy_score, log_loss),
                        },
                        "raw_prediction_files": {
                            "calibration": str(calib_csv.relative_to(task_dir)),
                            "test": str(test_csv.relative_to(task_dir)),
                        },
                        "regime_details": {
                            "source": regime.source,
                            "config": regime.config,
                            "applied_missingness": regime_stats,
                        },
                    }
                    baseline_metrics["datasets"].append(metrics_payload)
                    summary_rows.append(
                        {
                            "dataset_slug": dataset_slug,
                            "dataset_name": dataset_name,
                            "regime_name": regime.regime_name,
                            "n_rows": int(len(frame)),
                            "n_features": int(len(feature_columns)),
                            "n_classes": int(len(class_labels)),
                            "calibration_accuracy": metrics_payload["metrics"]["calibration"]["accuracy"],
                            "calibration_nll": metrics_payload["metrics"]["calibration"]["nll"],
                            "calibration_brier": metrics_payload["metrics"]["calibration"]["brier"],
                            "test_accuracy": metrics_payload["metrics"]["test"]["accuracy"],
                            "test_nll": metrics_payload["metrics"]["test"]["nll"],
                            "test_brier": metrics_payload["metrics"]["test"]["brier"],
                            "calibration_predictions_path": str(calib_csv.relative_to(task_dir)),
                            "test_predictions_path": str(test_csv.relative_to(task_dir)),
                        }
                    )
                except Exception as exc:
                    error_payload = {
                        "dataset_slug": dataset_slug,
                        "regime_name": regime.regime_name,
                        "stage": "train_or_predict",
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                    baseline_metrics["errors"].append(error_payload)
                    results["errors"].append(error_payload)
                    safe_print(f"  regime {regime.regime_name} failed: {exc}")

        summary_df = pd.DataFrame(summary_rows)
        if not summary_df.empty:
            sort_columns = [column for column in ["dataset_slug", "regime_name"] if column in summary_df.columns]
            if sort_columns:
                summary_df = summary_df.sort_values(sort_columns).reset_index(drop=True)

        baseline_metrics_path = task_dir / "baseline_metrics.json"
        summary_csv_path = task_dir / "per_dataset_summary.csv"
        summary_json_path = task_dir / "per_dataset_summary.json"

        write_json(baseline_metrics_path, baseline_metrics)
        if not summary_df.empty:
            summary_df.to_csv(summary_csv_path, index=False)
            write_json(summary_json_path, summary_df.to_dict(orient="records"))
        else:
            summary_csv_path.write_text("", encoding="utf-8")
            write_json(summary_json_path, [])

        research_seed = maybe_build_research_seed(baseline_metrics["datasets"])
        if research_seed is not None:
            research_seed_path = task_dir / "research_seed.json"
            write_json(research_seed_path, research_seed)
            results["research_seed"] = research_seed
            results["artifacts"]["research_seed"] = str(research_seed_path.relative_to(task_dir))

        results["status"] = "success" if baseline_metrics["datasets"] else "failed"
        results["finished_at"] = datetime.now(timezone.utc).isoformat()
        results["project_root"] = str(project_root)
        results["manifest_path"] = str(manifest_path)
        results["missingness_config_path"] = str(global_missingness_path) if global_missingness_path else None
        results["datasets_trained"] = len(baseline_metrics["datasets"])
        results["dataset_regimes_expected"] = int(
            sum(
                max(1, len(resolve_missingness_regimes(project_root, str(entry.get("dataset_slug", "")))[0]))
                for entry in dataset_entries
                if isinstance(entry, dict)
            )
        )
        results["dataset_regimes_succeeded"] = len(baseline_metrics["datasets"])
        results["dataset_regimes_failed"] = len(baseline_metrics["errors"])
        results["datasets"] = baseline_metrics["datasets"]
        results["artifacts"].update(
            {
                "baseline_metrics": str(baseline_metrics_path.relative_to(task_dir)),
                "per_dataset_summary_csv": str(summary_csv_path.relative_to(task_dir)),
                "per_dataset_summary_json": str(summary_json_path.relative_to(task_dir)),
                "raw_prediction_dir": str(predictions_dir.relative_to(task_dir)),
            }
        )

        if not summary_df.empty:
            metric_columns = [column for column in summary_df.columns if any(token in column for token in ["accuracy", "nll", "brier"])]
            aggregate_metrics = {}
            for column in metric_columns:
                values = pd.to_numeric(summary_df[column], errors="coerce")
                if values.notna().any():
                    aggregate_metrics[column] = float(values.mean())
            results["aggregate_metrics_mean"] = aggregate_metrics

        write_json(task_dir / "results.json", results)
        safe_print(f"Completed {len(baseline_metrics['datasets'])} dataset-regimes")
        return 0 if baseline_metrics["datasets"] else 1

    except Exception as exc:
        results["status"] = "failed"
        results["finished_at"] = datetime.now(timezone.utc).isoformat()
        results["fatal_error"] = str(exc)
        results["fatal_traceback"] = traceback.format_exc()
        write_json(Path(__file__).resolve().parent / "results.json", results)
        safe_print(f"Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())