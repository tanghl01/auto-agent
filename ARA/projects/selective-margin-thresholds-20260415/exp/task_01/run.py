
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
import json
import math
import re
import sys
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.datasets import fetch_openml
from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "outputs"
DATASETS_DIR = OUTPUT_DIR / "datasets"
SPLITS_DIR = OUTPUT_DIR / "splits"
PREPROCESSING_DIR = OUTPUT_DIR / "preprocessing"
REPORTS_DIR = OUTPUT_DIR / "reports"
RESULTS_PATH = ROOT / "results.json"

DEFAULT_RANDOM_SEED = 42
DEFAULT_TEST_SIZE = 0.2
DEFAULT_VAL_SIZE = 0.1
DEFAULT_MIN_ROWS = 1_000
DEFAULT_MAX_ROWS = 100_000
DEFAULT_MIN_SUCCESS = 15

DEFAULT_SUITES: Dict[str, List[str]] = {
    "curated_small_medium_classification": [
        "adult",
        "bank-marketing",
        "credit-g",
        "spambase",
        "phoneme",
        "kr-vs-kp",
        "tic-tac-toe",
        "car",
        "pc4",
        "kc1",
        "segment",
        "vehicle",
        "steel-plates-fault",
        "blood-transfusion-service-center",
        "mfeat-factors",
        "wall-robot-navigation",
        "wdbc",
        "MagicTelescope",
        "eeg-eye-state",
        "nomao",
        "sylvine",
        "jungle_chess_2pcs_raw_endgame_complete",
        "page-blocks",
        "satimage",
        "letter",
        "pendigits",
        "optdigits",
        "mushroom",
        "Australian",
        "waveform-5000",
        "sick",
        "texture",
    ]
}


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def ensure_dirs() -> None:
    for path in [OUTPUT_DIR, DATASETS_DIR, SPLITS_DIR, PREPROCESSING_DIR, REPORTS_DIR]:
        path.mkdir(parents=True, exist_ok=True)


def slugify(value: str) -> str:
    value = str(value).strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_") or "dataset"


def json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None
        return float(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, (np.ndarray,)):
        return value.tolist()
    if isinstance(value, (set, tuple)):
        return list(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True, default=json_ready)


def write_csv(path: Path, frame: pd.DataFrame) -> None:
    frame.to_csv(path, index=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark curation and data preparation for OpenML tabular classification datasets.")
    parser.add_argument(
        "--suite",
        default="curated_small_medium_classification",
        choices=sorted(DEFAULT_SUITES.keys()),
        help="Benchmark suite definition to use.",
    )
    parser.add_argument(
        "--datasets",
        default="",
        help="Optional comma-separated OpenML dataset names to override the suite.",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_SEED, help="Global random seed.")
    parser.add_argument("--test-size", type=float, default=DEFAULT_TEST_SIZE, help="Test fraction.")
    parser.add_argument("--val-size", type=float, default=DEFAULT_VAL_SIZE, help="Validation fraction.")
    parser.add_argument("--min-rows", type=int, default=DEFAULT_MIN_ROWS, help="Minimum rows before filtering.")
    parser.add_argument("--max-rows", type=int, default=DEFAULT_MAX_ROWS, help="Maximum rows before filtering.")
    parser.add_argument("--min-success", type=int, default=DEFAULT_MIN_SUCCESS, help="Minimum number of successful datasets desired.")
    return parser.parse_args()


def normalize_target(y: Any) -> pd.Series:
    if isinstance(y, pd.DataFrame):
        if y.shape[1] != 1:
            raise ValueError(f"Expected a single target column, got {y.shape[1]}")
        y = y.iloc[:, 0]
    elif not isinstance(y, pd.Series):
        y = pd.Series(y, name="target")
    y = y.copy()
    y.name = y.name or "target"
    return y


def ensure_dataframe(X: Any, feature_names: Optional[List[str]] = None) -> pd.DataFrame:
    if isinstance(X, pd.DataFrame):
        return X.copy()
    if hasattr(X, "toarray"):
        X = X.toarray()
    X = np.asarray(X)
    if X.ndim != 2:
        raise ValueError(f"Expected 2D feature matrix, got shape={getattr(X, 'shape', None)}")
    if feature_names is None or len(feature_names) != X.shape[1]:
        feature_names = [f"feature_{i}" for i in range(X.shape[1])]
    return pd.DataFrame(X, columns=feature_names)


def coerce_feature_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        series = out[col]
        if pd.api.types.is_bool_dtype(series):
            out[col] = series.astype("object")
            continue
        if pd.api.types.is_object_dtype(series):
            converted = pd.to_numeric(series, errors="coerce")
            non_null = series.notna().sum()
            converted_non_null = converted.notna().sum()
            if non_null > 0 and converted_non_null / max(non_null, 1) >= 0.95:
                out[col] = converted
            else:
                out[col] = series.astype("object")
    return out


def infer_feature_types(df: pd.DataFrame) -> Tuple[List[str], List[str]]:
    numeric_cols: List[str] = []
    categorical_cols: List[str] = []
    for col in df.columns:
        series = df[col]
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            numeric_cols.append(col)
        else:
            categorical_cols.append(col)
    return numeric_cols, categorical_cols


def target_to_stratify(y: pd.Series) -> pd.Series:
    y2 = y.astype("object").where(~y.isna(), "__MISSING_TARGET__")
    return y2.astype(str)


def compute_class_balance(y: pd.Series) -> Dict[str, Any]:
    y_s = target_to_stratify(y)
    counts = y_s.value_counts(dropna=False).sort_index()
    total = int(counts.sum())
    return {
        "num_classes": int(counts.shape[0]),
        "counts": {str(k): int(v) for k, v in counts.items()},
        "fractions": {str(k): float(v / total) for k, v in counts.items()},
    }


def summarize_missingness(df: pd.DataFrame) -> Dict[str, Any]:
    if df.empty:
        return {
            "rows_with_any_missing": 0,
            "rows_with_any_missing_fraction": 0.0,
            "total_missing_cells": 0,
            "total_missing_fraction": 0.0,
            "per_feature_missing_fraction": {},
        }
    missing_per_col = df.isna().mean().sort_values(ascending=False)
    any_missing_rows = int(df.isna().any(axis=1).sum())
    total_missing = int(df.isna().sum().sum())
    total_cells = int(df.shape[0] * df.shape[1]) if df.shape[1] > 0 else 0
    return {
        "rows_with_any_missing": any_missing_rows,
        "rows_with_any_missing_fraction": float(any_missing_rows / len(df)),
        "total_missing_cells": total_missing,
        "total_missing_fraction": float(total_missing / total_cells) if total_cells else 0.0,
        "per_feature_missing_fraction": {str(k): float(v) for k, v in missing_per_col.items()},
    }


def validate_dataset(
    dataset_name: str,
    X: pd.DataFrame,
    y: pd.Series,
    min_rows: int,
    max_rows: int,
) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    info: Dict[str, Any] = {
        "dataset_name": dataset_name,
        "n_rows_original": int(len(X)),
        "n_features_original": int(X.shape[1]),
    }

    if len(X) != len(y):
        return False, "feature/target length mismatch", info

    non_missing_target_mask = ~y.isna()
    n_missing_target = int((~non_missing_target_mask).sum())
    info["n_missing_target"] = n_missing_target

    X2 = X.loc[non_missing_target_mask].reset_index(drop=True)
    y2 = y.loc[non_missing_target_mask].reset_index(drop=True)
    info["n_rows_after_target_filter"] = int(len(X2))

    if len(X2) < min_rows:
        return False, f"too few rows after target filtering: {len(X2)} < {min_rows}", info
    if len(X2) > max_rows:
        return False, f"too many rows after target filtering: {len(X2)} > {max_rows}", info
    if X2.shape[1] == 0:
        return False, "no feature columns", info

    y_s = target_to_stratify(y2)
    class_counts = y_s.value_counts(dropna=False)
    if class_counts.shape[0] < 2:
        return False, "target is not binary/multiclass classification", info

    min_class_count = int(class_counts.min())
    info["num_classes"] = int(class_counts.shape[0])
    info["min_class_count"] = min_class_count

    if min_class_count < 3:
        return False, f"class count too small for 3-way split: min_class_count={min_class_count}", info

    numeric_cols, categorical_cols = infer_feature_types(X2)
    info["numeric_feature_count"] = int(len(numeric_cols))
    info["categorical_feature_count"] = int(len(categorical_cols))
    if len(numeric_cols) == 0 and len(categorical_cols) == 0:
        return False, "no usable feature columns", info

    return True, None, info


def make_splits(
    n_rows: int,
    y: pd.Series,
    seed: int,
    test_size: float,
    val_size: float,
) -> Dict[str, np.ndarray]:
    if not (0.0 < test_size < 1.0):
        raise ValueError(f"test_size must be in (0, 1), got {test_size}")
    if not (0.0 < val_size < 1.0):
        raise ValueError(f"val_size must be in (0, 1), got {val_size}")
    if test_size + val_size >= 1.0:
        raise ValueError(f"test_size + val_size must be < 1.0, got {test_size + val_size}")

    indices = np.arange(n_rows)
    y_s = target_to_stratify(y)

    train_val_idx, test_idx = train_test_split(
        indices,
        test_size=test_size,
        random_state=seed,
        shuffle=True,
        stratify=y_s,
    )

    y_train_val = y_s.iloc[train_val_idx].reset_index(drop=True)
    relative_val_size = val_size / (1.0 - test_size)

    train_idx, val_idx = train_test_split(
        train_val_idx,
        test_size=relative_val_size,
        random_state=seed,
        shuffle=True,
        stratify=y_train_val,
    )

    return {
        "train": np.sort(train_idx),
        "val": np.sort(val_idx),
        "test": np.sort(test_idx),
    }


def build_preprocessing_config(df_train: pd.DataFrame, numeric_cols: List[str], categorical_cols: List[str]) -> Dict[str, Any]:
    config: Dict[str, Any] = {
        "numeric": {
            "columns": numeric_cols,
            "imputation": {"strategy": "median", "fill_values": {}},
            "standardization": {"mean": {}, "scale": {}},
        },
        "categorical": {
            "columns": categorical_cols,
            "imputation": {"strategy": "most_frequent", "fill_values": {}},
            "encoding": {"type": "one_hot", "handle_unknown": "ignore", "categories": {}},
        },
    }

    for col in numeric_cols:
        s = pd.to_numeric(df_train[col], errors="coerce")
        non_missing = s.dropna()
        fill_value = float(non_missing.median()) if not non_missing.empty else 0.0
        imputed = s.fillna(fill_value)
        mean = float(imputed.mean()) if len(imputed) else 0.0
        std = float(imputed.std(ddof=0)) if len(imputed) else 1.0
        if not np.isfinite(std) or std == 0.0:
            std = 1.0
        config["numeric"]["imputation"]["fill_values"][col] = fill_value
        config["numeric"]["standardization"]["mean"][col] = mean
        config["numeric"]["standardization"]["scale"][col] = std

    for col in categorical_cols:
        s = df_train[col].astype("object")
        non_missing = s.dropna()
        if non_missing.empty:
            fill_value = "__MISSING__"
            filled = s.fillna(fill_value).astype(str)
        else:
            mode = non_missing.mode(dropna=True)
            fill_value = str(mode.iloc[0]) if not mode.empty else str(non_missing.iloc[0])
            filled = s.fillna(fill_value).astype(str)
        categories = sorted(pd.unique(filled).tolist())
        config["categorical"]["imputation"]["fill_values"][col] = fill_value
        config["categorical"]["encoding"]["categories"][col] = categories

    return config


def save_split_assignments(path: Path, splits: Dict[str, np.ndarray], n_rows: int) -> pd.DataFrame:
    split_labels = np.empty(n_rows, dtype=object)
    split_labels[:] = ""
    for split_name, split_idx in splits.items():
        split_labels[split_idx] = split_name
    frame = pd.DataFrame({"row_idx": np.arange(n_rows, dtype=int), "split": split_labels})
    frame = frame.sort_values("row_idx").reset_index(drop=True)
    write_csv(path, frame)
    return frame


def save_row_data(
    dataset_dir: Path,
    X: pd.DataFrame,
    y: pd.Series,
    splits: Dict[str, np.ndarray],
) -> Dict[str, str]:
    dataset_dir.mkdir(parents=True, exist_ok=True)
    base = X.copy()
    base.insert(0, "row_idx", np.arange(len(base), dtype=int))
    base["_target"] = y.values
    outputs: Dict[str, str] = {}

    for split_name, split_idx in splits.items():
        split_frame = base.iloc[split_idx].reset_index(drop=True)
        split_path = dataset_dir / f"{split_name}.csv"
        write_csv(split_path, split_frame)
        outputs[f"{split_name}_csv"] = str(split_path.relative_to(ROOT))

    return outputs


def fetch_dataset_by_name(dataset_name: str) -> Tuple[pd.DataFrame, pd.Series, Dict[str, Any]]:
    bunch = fetch_openml(name=dataset_name, version="active", as_frame=True, parser="auto")
    X = ensure_dataframe(bunch.data, getattr(bunch, "feature_names", None))
    y = normalize_target(bunch.target)
    X = coerce_feature_dtypes(X)

    details = {}
    if hasattr(bunch, "details") and isinstance(bunch.details, dict):
        details = dict(bunch.details)

    metadata = {
        "dataset_name": dataset_name,
        "openml_data_id": details.get("id") or details.get("did"),
        "openml_version": details.get("version"),
        "description": details.get("description"),
        "url": details.get("url"),
        "source": "openml",
    }
    return X, y, metadata


def process_dataset(
    dataset_name: str,
    seed: int,
    test_size: float,
    val_size: float,
    min_rows: int,
    max_rows: int,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    qc: Dict[str, Any] = {"dataset_name": dataset_name}
    try:
        safe_print(f"[fetch] {dataset_name}")
        X_raw, y_raw, fetch_meta = fetch_dataset_by_name(dataset_name)
        qc.update(fetch_meta)

        is_valid, reason, validation_info = validate_dataset(dataset_name, X_raw, y_raw, min_rows, max_rows)
        qc.update(validation_info)
        if not is_valid:
            qc["status"] = "excluded"
            qc["reason"] = reason
            safe_print(f"[skip] {dataset_name}: {reason}")
            return None, qc

        non_missing_target_mask = ~y_raw.isna()
        X = X_raw.loc[non_missing_target_mask].reset_index(drop=True)
        y = y_raw.loc[non_missing_target_mask].reset_index(drop=True)

        numeric_cols, categorical_cols = infer_feature_types(X)
        qc["feature_type_counts"] = {
            "numeric": int(len(numeric_cols)),
            "categorical": int(len(categorical_cols)),
        }

        splits = make_splits(
            n_rows=len(X),
            y=y,
            seed=seed,
            test_size=test_size,
            val_size=val_size,
        )

        train_df = X.iloc[splits["train"]].reset_index(drop=True)
        preprocessing_config = build_preprocessing_config(train_df, numeric_cols, categorical_cols)

        dataset_slug = slugify(dataset_name)
        dataset_data_dir = DATASETS_DIR / dataset_slug
        split_dir = SPLITS_DIR / dataset_slug
        split_dir.mkdir(parents=True, exist_ok=True)

        split_assignments_path = split_dir / "split_assignments.csv"
        split_assignments = save_split_assignments(split_assignments_path, splits, len(X))
        row_data_outputs = save_row_data(dataset_data_dir, X, y, splits)

        preprocessing_path = PREPROCESSING_DIR / f"{dataset_slug}_preprocessing.json"
        write_json(preprocessing_path, preprocessing_config)

        full_class_balance = compute_class_balance(y)
        split_class_balance = {
            split_name: compute_class_balance(y.iloc[idx].reset_index(drop=True))
            for split_name, idx in splits.items()
        }

        missingness = summarize_missingness(X)

        qc.update(
            {
                "status": "selected",
                "n_rows_final": int(len(X)),
                "n_features_final": int(X.shape[1]),
                "class_balance": full_class_balance,
                "split_row_counts": {k: int(len(v)) for k, v in splits.items()},
                "split_class_balance": split_class_balance,
                "missingness": missingness,
            }
        )

        manifest_entry = {
            "dataset_name": dataset_name,
            "dataset_slug": dataset_slug,
            "status": "selected",
            "source": "openml",
            "openml_data_id": qc.get("openml_data_id"),
            "openml_version": qc.get("openml_version"),
            "n_rows": int(len(X)),
            "n_features": int(X.shape[1]),
            "target_name": str(y.name),
            "num_classes": int(full_class_balance["num_classes"]),
            "numeric_feature_count": int(len(numeric_cols)),
            "categorical_feature_count": int(len(categorical_cols)),
            "test_size": float(test_size),
            "val_size": float(val_size),
            "seed": int(seed),
            "split_assignment_csv": str(split_assignments_path.relative_to(ROOT)),
            "preprocessing_json": str(preprocessing_path.relative_to(ROOT)),
            "data_files": row_data_outputs,
            "class_counts": full_class_balance["counts"],
            "class_fractions": full_class_balance["fractions"],
            "missingness": {
                "rows_with_any_missing": missingness["rows_with_any_missing"],
                "rows_with_any_missing_fraction": missingness["rows_with_any_missing_fraction"],
                "total_missing_fraction": missingness["total_missing_fraction"],
            },
        }

        safe_print(
            f"[ok] {dataset_name}: rows={len(X)} features={X.shape[1]} "
            f"classes={full_class_balance['num_classes']} train/val/test="
            f"{len(splits['train'])}/{len(splits['val'])}/{len(splits['test'])}"
        )
        return manifest_entry, qc

    except Exception as exc:
        qc["status"] = "error"
        qc["reason"] = str(exc)
        qc["traceback"] = traceback.format_exc(limit=5)
        safe_print(f"[error] {dataset_name}: {exc}")
        return None, qc


def save_outputs(
    manifest_entries: List[Dict[str, Any]],
    qc_entries: List[Dict[str, Any]],
    config: Dict[str, Any],
) -> Dict[str, str]:
    manifest_json_path = OUTPUT_DIR / "manifest.json"
    manifest_csv_path = OUTPUT_DIR / "manifest.csv"
    qc_json_path = REPORTS_DIR / "qc_report.json"
    qc_csv_path = REPORTS_DIR / "qc_report.csv"

    write_json(manifest_json_path, manifest_entries)

    manifest_csv = pd.DataFrame(manifest_entries)
    if not manifest_csv.empty:
        write_csv(manifest_csv_path, manifest_csv)
    else:
        write_csv(manifest_csv_path, pd.DataFrame(columns=["dataset_name", "status"]))

    write_json(qc_json_path, {"config": config, "datasets": qc_entries})

    qc_rows: List[Dict[str, Any]] = []
    for entry in qc_entries:
        row = {
            "dataset_name": entry.get("dataset_name"),
            "status": entry.get("status"),
            "reason": entry.get("reason"),
            "openml_data_id": entry.get("openml_data_id"),
            "n_rows_original": entry.get("n_rows_original"),
            "n_rows_after_target_filter": entry.get("n_rows_after_target_filter"),
            "n_rows_final": entry.get("n_rows_final"),
            "n_features_original": entry.get("n_features_original"),
            "n_features_final": entry.get("n_features_final"),
            "num_classes": entry.get("num_classes"),
            "numeric_feature_count": entry.get("numeric_feature_count"),
            "categorical_feature_count": entry.get("categorical_feature_count"),
        }
        qc_rows.append(row)
    write_csv(qc_csv_path, pd.DataFrame(qc_rows))

    return {
        "manifest_json": str(manifest_json_path.relative_to(ROOT)),
        "manifest_csv": str(manifest_csv_path.relative_to(ROOT)),
        "qc_json": str(qc_json_path.relative_to(ROOT)),
        "qc_csv": str(qc_csv_path.relative_to(ROOT)),
    }


def main() -> int:
    ensure_dirs()
    args = parse_args()

    if args.datasets.strip():
        candidate_datasets = [x.strip() for x in args.datasets.split(",") if x.strip()]
    else:
        candidate_datasets = list(DEFAULT_SUITES[args.suite])

    config = {
        "root": str(ROOT),
        "suite": args.suite,
        "candidate_datasets": candidate_datasets,
        "selection_rules": {
            "task_type": "public tabular classification",
            "min_rows": int(args.min_rows),
            "max_rows": int(args.max_rows),
            "feature_types": "mixed or numeric",
            "public_availability": True,
        },
        "split_policy": {
            "seed": int(args.seed),
            "test_size": float(args.test_size),
            "val_size": float(args.val_size),
            "train_size": float(1.0 - args.test_size - args.val_size),
            "stratified": True,
        },
    }

    safe_print(f"[start] suite={args.suite} candidates={len(candidate_datasets)} seed={args.seed}")

    manifest_entries: List[Dict[str, Any]] = []
    qc_entries: List[Dict[str, Any]] = []

    for dataset_name in candidate_datasets:
        manifest_entry, qc = process_dataset(
            dataset_name=dataset_name,
            seed=args.seed,
            test_size=args.test_size,
            val_size=args.val_size,
            min_rows=args.min_rows,
            max_rows=args.max_rows,
        )
        qc_entries.append(qc)
        if manifest_entry is not None:
            manifest_entries.append(manifest_entry)

    outputs = save_outputs(manifest_entries, qc_entries, config)

    selected = [x for x in qc_entries if x.get("status") == "selected"]
    excluded = [x for x in qc_entries if x.get("status") == "excluded"]
    errors = [x for x in qc_entries if x.get("status") == "error"]

    success = len(selected) >= args.min_success
    summary = {
        "success": bool(success),
        "message": (
            f"Prepared {len(selected)} datasets successfully"
            if success
            else f"Only prepared {len(selected)} datasets successfully; target was {args.min_success}"
        ),
        "config": config,
        "counts": {
            "candidates": len(candidate_datasets),
            "selected": len(selected),
            "excluded": len(excluded),
            "errors": len(errors),
            "minimum_required": int(args.min_success),
        },
        "selected_datasets": [x["dataset_name"] for x in manifest_entries],
        "outputs": outputs,
    }

    write_json(RESULTS_PATH, summary)

    safe_print(
        f"[done] selected={len(selected)} excluded={len(excluded)} errors={len(errors)} "
        f"success={'yes' if success else 'no'}"
    )
    safe_print(f"[results] {RESULTS_PATH.relative_to(ROOT)}")
    return 0 if success else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception as exc:
        failure = {
            "success": False,
            "message": f"Unhandled error: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(RESULTS_PATH, failure)
        except Exception:
            pass
        safe_print(f"[fatal] {exc}")
        raise SystemExit(1)