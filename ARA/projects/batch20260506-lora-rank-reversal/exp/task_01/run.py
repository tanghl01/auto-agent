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
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import importlib.metadata as md

IMPORT_ERROR: Optional[BaseException] = None

try:
    import numpy as np
    import pandas as pd
    from datasets import Dataset, DatasetDict, Features, Value, ClassLabel, load_dataset
    from sklearn.model_selection import train_test_split
except BaseException as exc:
    IMPORT_ERROR = exc
    np = None  # type: ignore[assignment]
    pd = None  # type: ignore[assignment]
    Dataset = Any  # type: ignore[assignment,misc]
    DatasetDict = Any  # type: ignore[assignment,misc]
    Features = Any  # type: ignore[assignment,misc]
    Value = Any  # type: ignore[assignment,misc]
    ClassLabel = Any  # type: ignore[assignment,misc]
    load_dataset = None  # type: ignore[assignment]
    train_test_split = None  # type: ignore[assignment]


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


PROJECT_ROOT = Path(__file__).resolve().parent
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
HF_CACHE_DIR = ARTIFACTS_DIR / "hf_cache"
DATASETS_DIR = ARTIFACTS_DIR / "datasets"
MANIFESTS_DIR = ARTIFACTS_DIR / "manifests"
SLICES_DIR = ARTIFACTS_DIR / "few_shot_slices"
BUDGETS_DIR = ARTIFACTS_DIR / "budgets"
RESULTS_PATH = PROJECT_ROOT / "results.json"
RESEARCH_SEED_PATH = PROJECT_ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = PROJECT_ROOT / "research_seeds.json"

os.environ.setdefault("HF_DATASETS_CACHE", str(HF_CACHE_DIR.resolve()))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

EXAMPLES_PER_CLASS_GRID = [8, 16, 32, 64, 128]
RANK_GRID = [2, 4, 8, 16, 32, 64]
PILOT_DRAW_COUNT = 5
FULL_DRAW_COUNT = 10
GLOBAL_SEED = 91337
VAL_SPLIT_FRACTION = 0.1
MIN_VAL_PER_CLASS = 8
DESIRED_UPDATE_BUDGET = 65536
BASE_BATCH_SIZE = 16
TARGET_EFFECTIVE_BATCH_SIZE = 64
MODEL_NAME = "distilbert-base-uncased"
MODEL_FAMILY = "distilbert"
HIDDEN_SIZE = 768
TARGET_MODULE_COUNT = 4


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    slug: str
    hf_path: str
    hf_config: Optional[str]
    text_fields: Tuple[str, ...]
    label_field: str
    premise_field: Optional[str] = None
    hypothesis_field: Optional[str] = None
    train_split: str = "train"
    validation_split: Optional[str] = None
    test_split: Optional[str] = None
    loader_kwargs: Optional[Dict[str, Any]] = None


DATASET_SPECS: List[DatasetSpec] = [
    DatasetSpec(
        name="SST-2",
        slug="sst_2",
        hf_path="glue",
        hf_config="sst2",
        text_fields=("sentence",),
        label_field="label",
        train_split="train",
        validation_split="validation",
        test_split="test",
    ),
    DatasetSpec(
        name="TREC",
        slug="trec",
        hf_path="CogComp/trec",
        hf_config=None,
        text_fields=("text",),
        label_field="coarse_label",
        train_split="train",
        test_split="test",
    ),
    DatasetSpec(
        name="AG News",
        slug="ag_news",
        hf_path="ag_news",
        hf_config=None,
        text_fields=("text",),
        label_field="label",
        train_split="train",
        test_split="test",
    ),
    DatasetSpec(
        name="Emotion",
        slug="emotion",
        hf_path="dair-ai/emotion",
        hf_config="split",
        text_fields=("text",),
        label_field="label",
        train_split="train",
        validation_split="validation",
        test_split="test",
    ),
    DatasetSpec(
        name="CB",
        slug="cb",
        hf_path="super_glue",
        hf_config="cb",
        text_fields=(),
        label_field="label",
        premise_field="premise",
        hypothesis_field="hypothesis",
        train_split="train",
        validation_split="validation",
        test_split="test",
    ),
]


def ensure_dirs() -> None:
    for path in [ARTIFACTS_DIR, HF_CACHE_DIR, DATASETS_DIR, MANIFESTS_DIR, SLICES_DIR, BUDGETS_DIR]:
        path.mkdir(parents=True, exist_ok=True)


def json_default(obj: Any) -> Any:
    if np is None:
        if isinstance(obj, Path):
            return str(obj)
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, default=json_default)


def inspect_environment() -> Dict[str, Any]:
    versions = {}
    for pkg in ["transformers", "datasets", "accelerate", "peft", "torch", "scikit-learn", "numpy", "pandas"]:
        try:
            versions[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            versions[pkg] = None
    load_dataset_signature = str(inspect.signature(load_dataset)) if load_dataset is not None else None
    return {
        "python_version": sys.version,
        "package_versions": versions,
        "api_signatures": {
            "datasets.load_dataset": load_dataset_signature,
        },
    }


def is_labeled_label(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (int, np.integer)):
        return int(value) >= 0
    if isinstance(value, float):
        return not math.isnan(value) and value >= 0
    return True


def label_name_map_from_feature(feature: Any) -> Dict[int, str]:
    if isinstance(feature, ClassLabel):
        return {idx: name for idx, name in enumerate(feature.names)}
    return {}


def normalize_text(record: Dict[str, Any], spec: DatasetSpec) -> str:
    if spec.premise_field and spec.hypothesis_field:
        premise = str(record.get(spec.premise_field, "")).strip()
        hypothesis = str(record.get(spec.hypothesis_field, "")).strip()
        return f"Premise: {premise}\nHypothesis: {hypothesis}"
    parts = []
    for field in spec.text_fields:
        value = str(record.get(field, "")).strip()
        if value:
            parts.append(value)
    return "\n\n".join(parts).strip()


def normalize_split(
    split_name: str,
    split_dataset: Dataset,
    spec: DatasetSpec,
    label_name_map: Dict[int, str],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for idx, record in enumerate(split_dataset):
        label_value = record.get(spec.label_field)
        if not is_labeled_label(label_value):
            continue
        text = normalize_text(record, spec)
        if not text:
            continue
        label_int = int(label_value)
        rows.append(
            {
                "record_id": f"{split_name}-{idx:07d}",
                "dataset": spec.name,
                "dataset_slug": spec.slug,
                "source_split": split_name,
                "source_index": idx,
                "text": text,
                "label": label_int,
                "label_text": label_name_map.get(label_int, str(label_int)),
            }
        )
    return rows


def stratified_partition(
    rows: List[Dict[str, Any]],
    validation_fraction: float,
    seed: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not rows:
        return [], []
    labels = [row["label"] for row in rows]
    label_counts = pd.Series(labels).value_counts().sort_index()
    per_class_val = max(MIN_VAL_PER_CLASS, int(round(len(rows) * validation_fraction / max(len(label_counts), 1))))
    target_val = int(per_class_val * len(label_counts))
    max_allowed = int(sum(max(count - 1, 0) for count in label_counts.tolist()))
    target_val = min(max(target_val, len(label_counts)), max_allowed)
    if target_val <= 0 or target_val >= len(rows):
        return rows, []
    try:
        train_idx, val_idx = train_test_split(
            np.arange(len(rows)),
            test_size=target_val,
            random_state=seed,
            shuffle=True,
            stratify=labels,
        )
    except ValueError:
        return rows, []
    train_rows = [rows[i] for i in sorted(train_idx.tolist())]
    val_rows = [rows[i] for i in sorted(val_idx.tolist())]
    return train_rows, val_rows


def rows_to_dataset(rows: List[Dict[str, Any]]) -> Dataset:
    data = {
        "record_id": [row["record_id"] for row in rows],
        "dataset": [row["dataset"] for row in rows],
        "dataset_slug": [row["dataset_slug"] for row in rows],
        "source_split": [row["source_split"] for row in rows],
        "source_index": [int(row["source_index"]) for row in rows],
        "text": [row["text"] for row in rows],
        "label": [int(row["label"]) for row in rows],
        "label_text": [row["label_text"] for row in rows],
    }
    features = Features(
        {
            "record_id": Value("string"),
            "dataset": Value("string"),
            "dataset_slug": Value("string"),
            "source_split": Value("string"),
            "source_index": Value("int64"),
            "text": Value("string"),
            "label": Value("int64"),
            "label_text": Value("string"),
        }
    )
    return Dataset.from_dict(data, features=features)


def summarize_rows(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    counts = pd.Series([row["label"] for row in rows]).value_counts().sort_index().to_dict() if rows else {}
    return {
        "num_rows": len(rows),
        "label_counts": {str(int(k)): int(v) for k, v in counts.items()},
    }


def choose_validation_and_test(
    normalized_splits: Dict[str, List[Dict[str, Any]]],
    spec: DatasetSpec,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    train_rows = list(normalized_splits.get(spec.train_split, []))
    val_rows = list(normalized_splits.get(spec.validation_split or "", [])) if spec.validation_split else []
    test_rows = list(normalized_splits.get(spec.test_split or "", [])) if spec.test_split else []
    notes: Dict[str, Any] = {
        "train_source": spec.train_split,
        "validation_source": spec.validation_split,
        "test_source": spec.test_split,
        "fallbacks": [],
    }

    if not train_rows:
        raise RuntimeError(f"{spec.name} train split produced zero normalized records")

    if not val_rows and not test_rows:
        train_rows, val_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 11)
        train_rows, test_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 29)
        notes["fallbacks"].append("derived_validation_and_test_from_train")
    elif not val_rows and test_rows:
        train_rows, val_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 11)
        notes["fallbacks"].append("derived_validation_from_train")
    elif val_rows and not test_rows:
        if spec.name in {"SST-2", "CB"}:
            test_rows = list(val_rows)
            train_rows, val_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 11)
            notes["fallbacks"].append("used_official_validation_as_test_and_derived_validation_from_train")
        else:
            train_rows, test_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 29)
            notes["fallbacks"].append("derived_test_from_train")

    if not val_rows:
        train_rows, val_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 17)
        notes["fallbacks"].append("late_validation_derivation")
    if not test_rows:
        train_rows, test_rows = stratified_partition(train_rows, VAL_SPLIT_FRACTION, GLOBAL_SEED + 31)
        notes["fallbacks"].append("late_test_derivation")

    if not train_rows or not val_rows or not test_rows:
        raise RuntimeError(
            f"{spec.name} final split assembly failed: "
            f"train={len(train_rows)} val={len(val_rows)} test={len(test_rows)}"
        )

    return train_rows, val_rows, test_rows, notes


def load_and_prepare_dataset(spec: DatasetSpec) -> Dict[str, Any]:
    safe_print(f"[load] {spec.name}")
    load_kwargs: Dict[str, Any] = {
        "path": spec.hf_path,
        "name": spec.hf_config,
        "cache_dir": str(HF_CACHE_DIR.resolve()),
    }
    if spec.loader_kwargs:
        load_kwargs.update(spec.loader_kwargs)
    dataset_dict = load_dataset(**load_kwargs)
    if not isinstance(dataset_dict, DatasetDict):
        raise RuntimeError(f"{spec.name} did not load as a DatasetDict")

    label_feature = None
    for split in dataset_dict.keys():
        split_features = dataset_dict[split].features
        if spec.label_field in split_features:
            label_feature = split_features[spec.label_field]
            break
    label_name_map = label_name_map_from_feature(label_feature)

    normalized_splits: Dict[str, List[Dict[str, Any]]] = {}
    for split_name, split_dataset in dataset_dict.items():
        normalized_splits[split_name] = normalize_split(split_name, split_dataset, spec, label_name_map)

    train_rows, val_rows, test_rows, notes = choose_validation_and_test(normalized_splits, spec)

    combined_labels = sorted({row["label"] for row in train_rows + val_rows + test_rows})
    for label in combined_labels:
        label_name_map.setdefault(label, str(label))

    dataset_dir = DATASETS_DIR / spec.slug
    dataset_dir.mkdir(parents=True, exist_ok=True)
    normalized_dataset = DatasetDict(
        {
            "train": rows_to_dataset(train_rows),
            "validation": rows_to_dataset(val_rows),
            "test": rows_to_dataset(test_rows),
        }
    )
    normalized_dataset.save_to_disk(str(dataset_dir))

    split_dir = MANIFESTS_DIR / spec.slug / "splits"
    split_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows = []
    summaries = {}
    for split_name, rows in [("train", train_rows), ("validation", val_rows), ("test", test_rows)]:
        frame = pd.DataFrame(rows)
        frame.to_csv(split_dir / f"{split_name}.csv", index=False)
        write_json(split_dir / f"{split_name}.json", rows)
        summary = summarize_rows(rows)
        summary["path_csv"] = str((split_dir / f"{split_name}.csv").relative_to(PROJECT_ROOT))
        summary["path_json"] = str((split_dir / f"{split_name}.json").relative_to(PROJECT_ROOT))
        summaries[split_name] = summary
        for row in rows:
            manifest_rows.append(
                {
                    "split": split_name,
                    "record_id": row["record_id"],
                    "label": row["label"],
                    "label_text": row["label_text"],
                    "source_split": row["source_split"],
                    "source_index": row["source_index"],
                }
            )
    pd.DataFrame(manifest_rows).to_csv(split_dir / "manifest.csv", index=False)
    split_summary = {
        "dataset_name": spec.name,
        "dataset_slug": spec.slug,
        "hf_path": spec.hf_path,
        "hf_config": spec.hf_config,
        "text_fields": list(spec.text_fields),
        "label_field": spec.label_field,
        "label_name_map": {str(k): v for k, v in sorted(label_name_map.items())},
        "available_raw_splits": list(dataset_dict.keys()),
        "saved_dataset_dir": str(dataset_dir.relative_to(PROJECT_ROOT)),
        "splits": summaries,
        "partition_notes": notes,
    }
    write_json(split_dir / "summary.json", split_summary)
    safe_print(f"[manifest] {spec.name} splits")
    return {
        "spec": spec,
        "dataset_dir": dataset_dir,
        "split_dir": split_dir,
        "train_rows": train_rows,
        "validation_rows": val_rows,
        "test_rows": test_rows,
        "label_name_map": label_name_map,
        "summary": split_summary,
    }


def build_few_shot_slices(prepared: Dict[str, Any]) -> Dict[str, Any]:
    spec: DatasetSpec = prepared["spec"]
    train_rows: List[Dict[str, Any]] = prepared["train_rows"]
    label_name_map: Dict[int, str] = prepared["label_name_map"]
    safe_print(f"[slices] {spec.name}")
    by_label: Dict[int, List[Dict[str, Any]]] = {}
    for row in train_rows:
        by_label.setdefault(int(row["label"]), []).append(row)
    labels = sorted(by_label.keys())

    dataset_slice_dir = SLICES_DIR / spec.slug
    dataset_slice_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows: List[Dict[str, Any]] = []
    summary_payload = {
        "dataset": spec.name,
        "dataset_slug": spec.slug,
        "num_classes": len(labels),
        "examples_per_class_grid": EXAMPLES_PER_CLASS_GRID,
        "draw_count_full": FULL_DRAW_COUNT,
        "draw_count_pilot": PILOT_DRAW_COUNT,
        "slices": [],
    }

    for epc in EXAMPLES_PER_CLASS_GRID:
        feasible = all(len(by_label[label]) >= epc for label in labels)
        for draw_id in range(FULL_DRAW_COUNT):
            seed = GLOBAL_SEED + (hash((spec.slug, epc, draw_id)) & 0xFFFFFFFF)
            rng = np.random.default_rng(seed)
            selected_rows: List[Dict[str, Any]] = []
            label_entries: List[Dict[str, Any]] = []
            for label in labels:
                candidates = by_label[label]
                sample_size = min(epc, len(candidates))
                chosen_indices = rng.choice(len(candidates), size=sample_size, replace=False)
                chosen_rows = [candidates[int(i)] for i in sorted(chosen_indices.tolist())]
                selected_rows.extend(chosen_rows)
                label_entries.append(
                    {
                        "label": int(label),
                        "label_text": label_name_map.get(label, str(label)),
                        "available_in_train": len(candidates),
                        "num_selected": sample_size,
                    }
                )
            selected_rows = sorted(selected_rows, key=lambda row: row["record_id"])
            payload = {
                "dataset": spec.name,
                "dataset_slug": spec.slug,
                "examples_per_class": epc,
                "requested_examples_per_class": epc,
                "draw_id": draw_id,
                "draw_seed": int(seed),
                "feasible": bool(feasible),
                "labels": label_entries,
                "num_examples": len(selected_rows),
                "slice_indices": [int(row["source_index"]) for row in selected_rows],
                "slice_record_ids": [row["record_id"] for row in selected_rows],
            }
            slice_path = dataset_slice_dir / f"epc_{epc:03d}_draw_{draw_id:02d}.json"
            write_json(slice_path, payload)
            manifest_rows.append(
                {
                    "dataset": spec.name,
                    "dataset_slug": spec.slug,
                    "examples_per_class": epc,
                    "draw_id": draw_id,
                    "draw_seed": int(seed),
                    "feasible": bool(feasible),
                    "num_examples": len(selected_rows),
                    "num_classes": len(labels),
                    "slice_path": str(slice_path.relative_to(PROJECT_ROOT)),
                }
            )
            summary_payload["slices"].append(
                {
                    "examples_per_class": epc,
                    "draw_id": draw_id,
                    "feasible": bool(feasible),
                    "num_examples": len(selected_rows),
                    "slice_path": str(slice_path.relative_to(PROJECT_ROOT)),
                }
            )

    pd.DataFrame(manifest_rows).to_csv(dataset_slice_dir / "slice_manifest.csv", index=False)
    write_json(dataset_slice_dir / "slice_summary.json", summary_payload)
    return {
        "dataset": spec.name,
        "dataset_slug": spec.slug,
        "num_classes": len(labels),
        "manifest_rows": manifest_rows,
        "summary_path": str((dataset_slice_dir / "slice_summary.json").relative_to(PROJECT_ROOT)),
        "manifest_path": str((dataset_slice_dir / "slice_manifest.csv").relative_to(PROJECT_ROOT)),
    }


def compute_budget_rows(dataset_slice_summaries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for dataset_info in dataset_slice_summaries:
        dataset_name = dataset_info["dataset"]
        dataset_slug = dataset_info["dataset_slug"]
        num_classes = int(dataset_info["num_classes"])
        for manifest_row in dataset_info["manifest_rows"]:
            epc = int(manifest_row["examples_per_class"])
            draw_id = int(manifest_row["draw_id"])
            slice_num_examples = int(manifest_row["num_examples"])
            feasible = bool(manifest_row["feasible"])
            for rank in RANK_GRID:
                batch_size = BASE_BATCH_SIZE
                grad_accum = max(1, TARGET_EFFECTIVE_BATCH_SIZE // batch_size)
                effective_batch_size = batch_size * grad_accum
                epoch_steps = max(1, math.ceil(slice_num_examples / effective_batch_size))
                max_steps = max(1, int(round(DESIRED_UPDATE_BUDGET / max(rank, 1))))
                approx_epochs = round(max_steps / epoch_steps, 4)
                approx_compute_units = int(max_steps * slice_num_examples * HIDDEN_SIZE * TARGET_MODULE_COUNT)
                rows.append(
                    {
                        "dataset": dataset_name,
                        "dataset_slug": dataset_slug,
                        "model_name": MODEL_NAME,
                        "model_family": MODEL_FAMILY,
                        "rank": rank,
                        "examples_per_class": epc,
                        "draw_id": draw_id,
                        "feasible_slice": feasible,
                        "pilot_grid_complete": bool(draw_id < PILOT_DRAW_COUNT and feasible and epc in [8, 16, 32]),
                        "slice_num_examples": slice_num_examples,
                        "num_classes": num_classes,
                        "batch_size": batch_size,
                        "effective_batch_size": effective_batch_size,
                        "gradient_accumulation_steps": grad_accum,
                        "epoch_steps": epoch_steps,
                        "max_steps": max_steps,
                        "approx_epochs": approx_epochs,
                        "hidden_size": HIDDEN_SIZE,
                        "target_module_count": TARGET_MODULE_COUNT,
                        "approx_compute_units": approx_compute_units,
                        "slice_definition_path": manifest_row["slice_path"],
                    }
                )
    return rows


def detect_research_seed(dataset_summaries: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    evidence_paths = []
    undersupplied = []
    for info in dataset_summaries:
        for row in info["manifest_rows"]:
            if not row["feasible"]:
                undersupplied.append(
                    {
                        "dataset": row["dataset"],
                        "dataset_slug": row["dataset_slug"],
                        "examples_per_class": row["examples_per_class"],
                        "draw_id": row["draw_id"],
                        "slice_path": row["slice_path"],
                    }
                )
                evidence_paths.append(row["slice_path"])
                break
    if not undersupplied:
        return None
    return {
        "title": "Class support limits cap nominally balanced few-shot grids",
        "summary": "At least one requested dataset could not supply the requested examples-per-class for every class, so nominally balanced few-shot settings become partially infeasible before any training begins.",
        "seed_type": "broken_assumption",
        "trigger": undersupplied,
        "follow_up_questions": [
            "Do low-resource labels create systematic rank comparisons that look worse only because balanced slices are unattainable?",
            "Would conditioning compute budgets on feasible support rather than nominal support change rank ordering stability?",
        ],
        "tags": ["few-shot", "data-support", "class-imbalance", "experimental-design"],
        "confidence": 0.79,
        "evidence_paths": evidence_paths,
    }


def main() -> int:
    ensure_dirs()
    if IMPORT_ERROR is not None:
        results = {
            "status": "error",
            "project_root": str(PROJECT_ROOT),
            "artifacts_dir": str(ARTIFACTS_DIR.relative_to(PROJECT_ROOT)),
            "error": f"Required dependency import failed: {IMPORT_ERROR}",
            "environment": inspect_environment(),
        }
        write_json(RESULTS_PATH, results)
        safe_print(f"[fatal] {results['error']}")
        return 1
    results: Dict[str, Any] = {
        "status": "started",
        "project_root": str(PROJECT_ROOT),
        "artifacts_dir": str(ARTIFACTS_DIR.relative_to(PROJECT_ROOT)),
        "environment": inspect_environment(),
        "datasets": [],
        "errors": [],
    }
    safe_print("[env] inspected package versions and API signatures")

    prepared_datasets: List[Dict[str, Any]] = []
    for spec in DATASET_SPECS:
        try:
            prepared = load_and_prepare_dataset(spec)
            prepared_datasets.append(prepared)
            results["datasets"].append(
                {
                    "dataset": spec.name,
                    "dataset_slug": spec.slug,
                    "status": "ok",
                    "saved_dataset_dir": str(prepared["dataset_dir"].relative_to(PROJECT_ROOT)),
                    "split_summary_path": str((prepared["split_dir"] / "summary.json").relative_to(PROJECT_ROOT)),
                    "split_sizes": {
                        "train": len(prepared["train_rows"]),
                        "validation": len(prepared["validation_rows"]),
                        "test": len(prepared["test_rows"]),
                    },
                }
            )
        except Exception as exc:
            results["datasets"].append(
                {
                    "dataset": spec.name,
                    "dataset_slug": spec.slug,
                    "status": "error",
                    "error": str(exc),
                }
            )
            results["errors"].append({"dataset": spec.name, "error": str(exc)})
            safe_print(f"[error] {spec.name}: {exc}")

    slice_summaries: List[Dict[str, Any]] = []
    for prepared in prepared_datasets:
        try:
            slice_summaries.append(build_few_shot_slices(prepared))
        except Exception as exc:
            spec = prepared["spec"]
            results["errors"].append({"dataset": spec.name, "error": str(exc), "stage": "slice_build"})
            safe_print(f"[error] {spec.name} slices: {exc}")

    budget_rows = compute_budget_rows(slice_summaries)
    budget_frame = pd.DataFrame(budget_rows)
    if not budget_frame.empty:
        budget_frame.to_csv(BUDGETS_DIR / "condition_budget_table.csv", index=False)
        write_json(BUDGETS_DIR / "condition_budget_table.json", budget_rows)
        pilot_rows = budget_frame[
            (budget_frame["draw_id"] < PILOT_DRAW_COUNT)
            & (budget_frame["examples_per_class"].isin([8, 16, 32]))
        ]
        full_rows = budget_frame.copy()
        write_json(BUDGETS_DIR / "pilot_condition_manifest.json", pilot_rows.to_dict(orient="records"))
        write_json(BUDGETS_DIR / "full_condition_manifest.json", full_rows.to_dict(orient="records"))

    expected_pilot = len(DATASET_SPECS) * len([8, 16, 32]) * PILOT_DRAW_COUNT * len(RANK_GRID)
    results["budget_summary"] = {
        "condition_budget_table_csv": str((BUDGETS_DIR / "condition_budget_table.csv").relative_to(PROJECT_ROOT)),
        "condition_budget_table_json": str((BUDGETS_DIR / "condition_budget_table.json").relative_to(PROJECT_ROOT)),
        "pilot_condition_manifest": str((BUDGETS_DIR / "pilot_condition_manifest.json").relative_to(PROJECT_ROOT)),
        "full_condition_manifest": str((BUDGETS_DIR / "full_condition_manifest.json").relative_to(PROJECT_ROOT)),
        "num_budget_rows": int(len(budget_rows)),
        "expected_pilot_rows": int(expected_pilot),
        "actual_pilot_rows": int(
            len(
                [
                    row
                    for row in budget_rows
                    if row["draw_id"] < PILOT_DRAW_COUNT and row["examples_per_class"] in [8, 16, 32]
                ]
            )
        ),
    }

    research_seed = detect_research_seed(slice_summaries)
    if research_seed is not None:
        write_json(RESEARCH_SEED_PATH, research_seed)
        results["research_seed"] = research_seed

    if results["errors"]:
        results["status"] = "partial_ok" if prepared_datasets else "error"
    else:
        results["status"] = "ok"
    write_json(RESULTS_PATH, results)
    safe_print(f"[done] status={results['status']}")
    return 0 if prepared_datasets else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(RESULTS_PATH, error_payload)
        safe_print(f"[fatal] {exc}")
        raise SystemExit(1)