import argparse
import json
import math
import re
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.datasets import fetch_openml
from sklearn.model_selection import train_test_split

CANDIDATE_DATASETS = [
    "letter",
    "optdigits",
    "pendigits",
    "satimage",
    "page-blocks",
    "yeast",
    "mfeat-factors",
    "mfeat-fourier",
    "mfeat-karhunen",
    "waveform-5000",
    "segment",
    "nursery",
    "dna",
    "dry-bean",
    "jungle_chess_2pcs_raw_endgame_complete",
    "texture",
    "solar-flare",
    "mnist_784",
]


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    print(*args, **kwargs)


def to_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return None


def slugify(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", str(value).strip().lower()).strip("-")
    return value or "dataset"


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def infer_target_name(bunch: Any, frame: Optional[pd.DataFrame]) -> str:
    target_name = getattr(getattr(bunch, "target", None), "name", None)
    if not target_name:
        target_names = getattr(bunch, "target_names", None)
        if isinstance(target_names, list) and target_names:
            target_name = target_names[0]
    details = getattr(bunch, "details", {}) or {}
    if not target_name:
        target_name = details.get("default_target_attribute")
    if not target_name and frame is not None and len(frame.columns) > 0:
        target_name = frame.columns[-1]
    return str(target_name or "target")


def load_dataset(name: str) -> tuple[pd.DataFrame, str, dict[str, Any]]:
    bunch = fetch_openml(name=name, version="active", as_frame=True, parser="auto")
    frame = getattr(bunch, "frame", None)
    if frame is None:
        target_name = infer_target_name(bunch, None)
        frame = pd.DataFrame(bunch.data)
        frame[target_name] = pd.Series(bunch.target, name=target_name)
    else:
        frame = frame.copy()
        target_name = infer_target_name(bunch, frame)
        if target_name not in frame.columns and getattr(bunch, "target", None) is not None:
            frame[target_name] = pd.Series(bunch.target, index=frame.index, name=target_name)
    if target_name not in frame.columns:
        raise RuntimeError(f"Could not determine target column for {name}")
    return frame, target_name, dict(getattr(bunch, "details", {}) or {})


def build_feature_schema(frame: pd.DataFrame, target_name: str) -> dict[str, Any]:
    numeric_columns: List[str] = []
    categorical_columns: List[str] = []
    columns: List[Dict[str, Any]] = []
    for idx, column in enumerate(frame.columns):
        if column == target_name:
            continue
        series = frame[column]
        if pd.api.types.is_numeric_dtype(series):
            semantic_type = "numeric"
            openml_type = "numeric"
            numeric_columns.append(column)
        else:
            semantic_type = "categorical"
            openml_type = "nominal"
            categorical_columns.append(column)
        columns.append(
            {
                "name": column,
                "index": idx,
                "semantic_type": semantic_type,
                "dtype": str(series.dtype),
                "openml_data_type": openml_type,
                "n_missing": int(series.isna().sum()),
                "n_unique": int(series.nunique(dropna=True)),
            }
        )
    return {
        "target_name": target_name,
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "columns": columns,
    }


def build_quality_stats(frame: pd.DataFrame, target_name: str) -> dict[str, Any]:
    n_rows = int(len(frame))
    n_features = int(max(frame.shape[1] - 1, 0))
    n_classes = int(frame[target_name].nunique(dropna=True))
    n_missing = int(frame.isna().sum().sum())
    denom = max(n_rows * max(frame.shape[1], 1), 1)
    return {
        "n_instances": n_rows,
        "n_features": n_features,
        "n_classes": n_classes,
        "n_missing_values": n_missing,
        "missing_fraction": float(n_missing) / float(denom),
    }


def split_indices(target: pd.Series, seed: int, train_frac: float, calib_frac: float, test_frac: float) -> dict[str, List[int]]:
    labels = target.astype(str)
    class_counts = labels.value_counts()
    if (class_counts < 3).any():
        raise ValueError("At least one class has fewer than 3 rows")
    all_idx = np.arange(len(labels))
    train_cal_idx, test_idx = train_test_split(
        all_idx,
        test_size=test_frac,
        random_state=seed,
        shuffle=True,
        stratify=labels,
    )
    calib_share = calib_frac / (train_frac + calib_frac)
    train_idx, calib_idx = train_test_split(
        train_cal_idx,
        test_size=calib_share,
        random_state=seed,
        shuffle=True,
        stratify=labels.iloc[train_cal_idx],
    )
    return {
        "train": sorted(int(i) for i in train_idx.tolist()),
        "calibration": sorted(int(i) for i in calib_idx.tolist()),
        "test": sorted(int(i) for i in test_idx.tolist()),
    }


def save_split_files(dataset_dir: Path, split_map: dict[str, List[int]]) -> None:
    write_json(dataset_dir / "splits.json", split_map)
    for split_name, indices in split_map.items():
        pd.DataFrame({"index": indices}).to_csv(dataset_dir / f"{split_name}_indices.csv", index=False)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Curate OpenML multiclass tabular datasets using a curated fallback list.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-frac", "--train-prop", dest="train_frac", type=float, default=0.6)
    parser.add_argument("--calib-frac", "--calib-prop", dest="calib_frac", type=float, default=0.2)
    parser.add_argument("--test-frac", "--test-prop", dest="test_frac", type=float, default=0.2)
    parser.add_argument("--min-rows", type=int, default=1000)
    parser.add_argument("--max-rows", type=int, default=100000)
    parser.add_argument("--min-classes", type=int, default=3)
    parser.add_argument("--min-datasets", type=int, default=15)
    parser.add_argument("--max-datasets", type=int, default=20)
    parser.add_argument("--target-count", type=int, default=20)
    parser.add_argument("--max-missing-frac", "--max-missing-fraction", dest="max_missing_frac", type=float, default=0.2)
    parser.add_argument("--page-size", type=int, default=500)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--retries", type=int, default=3)
    return parser


def curate(args: argparse.Namespace) -> dict[str, Any]:
    project_root = Path(__file__).resolve().parent
    datasets_dir = project_root / "datasets"
    datasets_dir.mkdir(parents=True, exist_ok=True)

    selected: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    max_selected = max(args.min_datasets, min(args.max_datasets, args.target_count))

    for idx, dataset_name in enumerate(CANDIDATE_DATASETS, start=1):
        if len(selected) >= max_selected:
            break
        safe_print(f"Evaluating curated dataset {dataset_name} ({idx}/{len(CANDIDATE_DATASETS)})")
        try:
            frame, target_name, details = load_dataset(dataset_name)
            stats = build_quality_stats(frame, target_name)
            if stats["n_instances"] < args.min_rows or stats["n_instances"] > args.max_rows:
                errors.append({"dataset": dataset_name, "stage": "filter", "error": f"row_count={stats['n_instances']}"})
                continue
            if stats["n_classes"] < args.min_classes:
                errors.append({"dataset": dataset_name, "stage": "filter", "error": f"n_classes={stats['n_classes']}"})
                continue
            if stats["missing_fraction"] > args.max_missing_frac:
                errors.append({"dataset": dataset_name, "stage": "filter", "error": f"missing_fraction={stats['missing_fraction']:.4f}"})
                continue

            schema = build_feature_schema(frame, target_name)
            predictor_count = len(schema["numeric_columns"]) + len(schema["categorical_columns"])
            if predictor_count < 2:
                errors.append({"dataset": dataset_name, "stage": "filter", "error": "predictor_count<2"})
                continue

            split_map = split_indices(frame[target_name], args.seed, args.train_frac, args.calib_frac, args.test_frac)
            data_id = to_int(details.get("id")) or -(1000 + idx)
            dataset_slug = f"{data_id}-{slugify(details.get('name') or dataset_name)}"
            dataset_dir = datasets_dir / dataset_slug
            dataset_dir.mkdir(parents=True, exist_ok=True)
            save_split_files(dataset_dir, split_map)
            write_json(dataset_dir / "feature_schema.json", schema)

            record = {
                "task_id": -int(data_id),
                "data_id": int(data_id),
                "dataset_name": str(details.get("name") or dataset_name),
                "dataset_slug": dataset_slug,
                "target_name": target_name,
                "n_rows": int(len(frame)),
                "n_columns_total": int(frame.shape[1]),
                "n_features_used": int(predictor_count),
                "n_numeric_features": int(len(schema["numeric_columns"])),
                "n_categorical_features": int(len(schema["categorical_columns"])),
                "n_classes": int(stats["n_classes"]),
                "quality_stats": stats,
                "predictive_feature_count_metadata": int(predictor_count),
                "split_sizes": {k: len(v) for k, v in split_map.items()},
                "schema_path": str((dataset_dir / "feature_schema.json").relative_to(project_root)),
                "splits_path": str((dataset_dir / "splits.json").relative_to(project_root)),
                "format": details.get("format"),
                "status": details.get("status"),
                "version": to_int(details.get("version")),
                "url": details.get("url"),
            }
            write_json(dataset_dir / "metadata.json", record)
            selected.append(record)
            safe_print(f"Selected {dataset_slug} ({len(selected)}/{max_selected})")
        except Exception as exc:
            errors.append({"dataset": dataset_name, "stage": "load", "error": str(exc), "traceback": traceback.format_exc()})
            safe_print(f"Skipping {dataset_name}: {exc}")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "seed": args.seed,
        "split_proportions": {
            "train": args.train_frac,
            "calibration": args.calib_frac,
            "test": args.test_frac,
        },
        "selection_rules": {
            "min_rows": args.min_rows,
            "max_rows": args.max_rows,
            "min_classes": args.min_classes,
            "max_missing_fraction": args.max_missing_frac,
            "max_datasets": max_selected,
        },
        "datasets": selected,
        "errors": errors,
        "source": "curated_fetch_openml_name_fallback",
    }
    write_json(datasets_dir / "manifest.json", manifest)

    return {
        "project_root": str(project_root),
        "seed": args.seed,
        "selection_rules": {
            "min_rows": args.min_rows,
            "max_rows": args.max_rows,
            "min_classes": args.min_classes,
            "min_selected": args.min_datasets,
            "max_selected": max_selected,
            "max_missing_fraction": args.max_missing_frac,
            "target_count": args.target_count,
        },
        "split_proportions": {
            "train": args.train_frac,
            "calibration": args.calib_frac,
            "test": args.test_frac,
        },
        "selected_dataset_ids": [row["data_id"] for row in selected],
        "datasets": [
            {
                "task_id": row["task_id"],
                "data_id": row["data_id"],
                "dataset_slug": row["dataset_slug"],
                "n_rows": row["n_rows"],
                "n_classes": row["n_classes"],
                "split_sizes": row["split_sizes"],
            }
            for row in selected
        ],
        "errors": errors,
        "status": "success" if len(selected) >= args.min_datasets else "failed",
    }


def main() -> int:
    args = make_parser().parse_args()
    results_path = Path(__file__).resolve().parent / "results.json"
    try:
        if not math.isclose(args.train_frac + args.calib_frac + args.test_frac, 1.0, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError("train/calibration/test fractions must sum to 1.0")
        results = curate(args)
        write_json(results_path, results)
        if results["status"] != "success":
            safe_print(f"Only selected {len(results['selected_dataset_ids'])} datasets; minimum is {args.min_datasets}")
            return 1
        safe_print(f"Finished successfully with {len(results['selected_dataset_ids'])} datasets")
        return 0
    except Exception as exc:
        payload = {
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, payload)
        safe_print(f"Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
