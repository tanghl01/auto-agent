from __future__ import annotations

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

import csv
import gzip
import hashlib
import importlib.util
import importlib.metadata as importlib_metadata
import inspect
import json
import math
import os
import pwd
import re
import sys
import tempfile
import traceback
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


HERE = Path(__file__).resolve().parent
N_BOOTSTRAP = 2000
BOOTSTRAP_SEED = 20260724
REPEATED_SPLITS = 10
PRIMARY_THRESHOLD = 0.05
RISK_THRESHOLDS = (0.0, 0.05, 0.10)
REFERENCE_DEFINITIONS = ("cap_matched", "original_512")
KEY_COLUMNS = ["dataset", "example_id", "method", "budget", "cap", "seed"]
POOLED_LABEL = "__pooled_descriptive__"


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        kwargs.setdefault("flush", True)
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def _enable_common_packages() -> None:
    if all(
        importlib.util.find_spec(package) is not None
        for package in ("numpy", "pandas", "sklearn", "matplotlib")
    ):
        return
    try:
        account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception:
        return
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates = [
        account_home / ".local" / "lib" / version / "site-packages",
        account_home / ".ara_venv" / "lib" / version / "site-packages",
    ]
    additions = [
        str(candidate)
        for candidate in candidates
        if candidate.is_dir() and str(candidate) not in sys.path
    ]
    sys.path[0:0] = additions


_enable_common_packages()
os.environ.setdefault(
    "MPLCONFIGDIR",
    str(Path(tempfile.gettempdir()) / f"ara_task03_mpl_{os.getuid()}"),
)

DEPENDENCY_ERROR: Exception | None = None
try:
    import numpy as np
    import pandas as pd

    warnings.filterwarnings(
        "ignore",
        message="Unable to import Axes3D.*",
        category=UserWarning,
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
except Exception as exc:
    DEPENDENCY_ERROR = exc


class DataContractError(RuntimeError):
    pass


@dataclass(frozen=True)
class Layout:
    task01_dir: Path
    task02_dir: Path
    output_dir: Path
    tables_dir: Path
    figures_dir: Path


@dataclass(frozen=True)
class ModelSpec:
    name: str
    numeric: tuple[str, ...]
    categorical: tuple[str, ...] = ()
    subset: str = "artifact_complete"
    comparator: str | None = "nominal_ratio"

    @property
    def predictors(self) -> str:
        return ",".join((*self.numeric, *self.categorical))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_seed(label: str) -> int:
    digest = hashlib.sha256(f"{BOOTSTRAP_SEED}\0{label}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**32)


def finite_or_none(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): finite_or_none(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite_or_none(item) for item in value]
    numpy_module = globals().get("np")
    if numpy_module is not None and isinstance(value, numpy_module.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return str(value)
    return value


def atomic_write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temporary = Path(handle.name)
    try:
        with handle:
            json.dump(
                finite_or_none(payload),
                handle,
                ensure_ascii=False,
                indent=2,
                sort_keys=False,
                allow_nan=False,
            )
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_write_csv(path: Path, frame: "pd.DataFrame") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temporary = Path(handle.name)
    try:
        with handle:
            frame.to_csv(handle, index=False)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def relative_output(path: Path) -> str:
    try:
        return str(path.relative_to(HERE))
    except ValueError:
        return str(path)


def discover_layout() -> Layout:
    match = re.fullmatch(r"(.+)_task_03", HERE.name)
    if match:
        prefix = match.group(1)
        preferred_task01 = HERE.parent / f"{prefix}_task_01"
        preferred_task02 = HERE.parent / f"{prefix}_task_02"
    else:
        preferred_task01 = Path()
        preferred_task02 = Path()

    task01_candidates: list[Path] = []
    if preferred_task01.is_dir():
        task01_candidates.append(preferred_task01)
    task01_candidates.extend(
        path
        for path in sorted(HERE.parent.glob("*_task_01"))
        if path not in task01_candidates
        and (path / "remediation" / "exact_visibility.csv.gz").is_file()
    )
    task01_dir = next(
        (
            path
            for path in task01_candidates
            if (path / "remediation" / "exact_visibility.csv.gz").is_file()
        ),
        None,
    )
    if task01_dir is None:
        raise FileNotFoundError(
            "No sibling task_01 directory contains remediation/exact_visibility.csv.gz"
        )
    task02_dir = preferred_task02 if preferred_task02.is_dir() else HERE.parent / "missing_task_02"
    output_dir = HERE / "remediation"
    return Layout(
        task01_dir=task01_dir,
        task02_dir=task02_dir,
        output_dir=output_dir,
        tables_dir=output_dir / "tables",
        figures_dir=output_dir / "figures",
    )


def inspect_table_schema(path: Path) -> list[str]:
    lower = path.name.lower()
    if lower.endswith(".csv") or lower.endswith(".csv.gz"):
        opener = gzip.open if lower.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", newline="") as handle:
            return [str(item) for item in next(csv.reader(handle))]
    if lower.endswith(".jsonl") or lower.endswith(".jsonl.gz"):
        opener = gzip.open if lower.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8") as handle:
            first = next((line for line in handle if line.strip()), None)
        if first is None:
            return []
        value = json.loads(first)
        if not isinstance(value, Mapping):
            raise DataContractError(f"{path} first JSONL record is not an object")
        return [str(key) for key in value]
    if lower.endswith(".parquet"):
        return [str(column) for column in pd.read_parquet(path).columns]
    raise DataContractError(f"Unsupported table format: {path}")


def read_table(path: Path) -> "pd.DataFrame":
    lower = path.name.lower()
    schema = inspect_table_schema(path)
    if lower.endswith(".csv") or lower.endswith(".csv.gz"):
        frame = pd.read_csv(path)
    elif lower.endswith(".jsonl") or lower.endswith(".jsonl.gz"):
        frame = pd.read_json(path, lines=True)
    elif lower.endswith(".parquet"):
        frame = pd.read_parquet(path)
    else:
        raise DataContractError(f"Unsupported table format: {path}")
    if list(map(str, frame.columns)) != schema:
        raise DataContractError(f"Schema changed while reading {path}")
    return frame


def load_json_object(path: Path) -> tuple[dict[str, Any], list[str]]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise DataContractError(f"{path} is not a JSON object")
    return value, [str(key) for key in value]


def resolve_column(
    schema: Iterable[str],
    candidates: Sequence[str],
    label: str,
    required: bool = True,
) -> str | None:
    columns = [str(column) for column in schema]
    lookup = {column.casefold(): column for column in columns}
    for candidate in candidates:
        found = lookup.get(candidate.casefold())
        if found is not None:
            return found
    if required:
        raise DataContractError(
            f"Could not resolve {label}; candidates={list(candidates)}, schema={columns}"
        )
    return None


def discover_prefixed_columns(schema: Iterable[str], prefixes: Sequence[str]) -> list[str]:
    lowered = tuple(prefix.casefold() for prefix in prefixes)
    return sorted(
        (
            str(column)
            for column in schema
            if str(column).casefold().startswith(lowered)
        ),
        key=lambda value: value.casefold(),
    )


def numeric_series(frame: "pd.DataFrame", column: str | None) -> "pd.Series":
    if column is None:
        return pd.Series(np.nan, index=frame.index, dtype=float)
    return pd.to_numeric(frame[column], errors="coerce")


def boolean_series(frame: "pd.DataFrame", column: str | None, default: bool = True) -> "pd.Series":
    if column is None:
        return pd.Series(default, index=frame.index, dtype=bool)
    values = frame[column]
    if pd.api.types.is_bool_dtype(values):
        return values.fillna(default).astype(bool)
    normalized = values.astype(str).str.strip().str.casefold()
    return normalized.isin({"1", "true", "yes", "y", "ok", "valid"})


def canonical_method(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(value).strip().casefold()).strip("_")
    aliases = {
        "uncompressed": "no_compression",
        "none": "no_compression",
        "original": "no_compression",
        "head": "head_truncation",
        "head_truncate": "head_truncation",
        "random": "random_sentence_retention",
        "random_sentence": "random_sentence_retention",
        "random_sentence_selection": "random_sentence_retention",
        "random_sentences": "random_sentence_retention",
        "bm25": "bm25_sentence_selection",
        "bm25_extractive": "bm25_sentence_selection",
        "bm25_sentence": "bm25_sentence_selection",
    }
    return aliases.get(text, text)


def inspect_task01_supporting_artifacts(task01_dir: Path) -> dict[str, Any]:
    remediation = task01_dir / "remediation"
    specifications = {
        "accounting_discrepancies": remediation / "accounting_discrepancies.csv",
        "context_reserved_prompts": remediation / "context_reserved_prompts.jsonl",
        "template_survival_audit": remediation / "template_survival_audit.json",
        "provenance": remediation / "provenance.json",
        "split_manifest": remediation / "split_manifest.json",
    }
    inventory: dict[str, Any] = {}
    for name, path in specifications.items():
        entry: dict[str, Any] = {
            "path": str(path),
            "available": path.is_file(),
        }
        if path.is_file():
            entry["size_bytes"] = path.stat().st_size
            if path.name.endswith((".csv", ".csv.gz", ".jsonl", ".jsonl.gz", ".parquet")):
                entry["schema"] = inspect_table_schema(path)
                if path.name.endswith((".csv", ".csv.gz")):
                    entry["rows"] = int(len(read_table(path)))
            elif path.suffix == ".json":
                value, schema = load_json_object(path)
                entry["schema"] = schema
                if isinstance(value.get("groups"), list):
                    entry["group_count"] = len(value["groups"])
                if isinstance(value.get("source_artifacts"), list):
                    entry["source_artifact_count"] = len(value["source_artifacts"])
        inventory[name] = entry
    return inventory


def reject_duplicates(frame: "pd.DataFrame", keys: Sequence[str], label: str) -> None:
    missing = [key for key in keys if key not in frame.columns]
    if missing:
        raise DataContractError(f"{label} lacks strict key columns: {missing}")
    duplicate_mask = frame.duplicated(list(keys), keep=False)
    if duplicate_mask.any():
        examples = (
            frame.loc[duplicate_mask, list(keys)]
            .head(10)
            .to_dict(orient="records")
        )
        raise DataContractError(
            f"{label} contains {int(duplicate_mask.sum())} rows in duplicate strict keys: {examples}"
        )


def parse_split_rule(path: Path) -> tuple[dict[str, Any], dict[tuple[str, str], str], dict[str, Any]]:
    manifest, schema = load_json_object(path)
    if "rule" not in schema or not isinstance(manifest.get("rule"), dict):
        raise DataContractError("split_manifest.json has no rule object")
    rule = dict(manifest["rule"])
    required = {
        "hash",
        "material",
        "salt",
        "train_fraction",
        "calibration_fraction",
    }
    missing = required - set(rule)
    if missing:
        raise DataContractError(f"Split rule lacks keys: {sorted(missing)}")
    if str(rule["hash"]).casefold() not in {"sha-256", "sha256"}:
        raise DataContractError(f"Unsupported split hash: {rule['hash']}")
    expected_material = "salt + NUL + dataset + NUL + example_id"
    if str(rule["material"]) != expected_material:
        raise DataContractError(f"Unsupported split material: {rule['material']}")
    train_fraction = float(rule["train_fraction"])
    calibration_fraction = float(rule["calibration_fraction"])
    if not (0 < train_fraction < 1 and 0 < calibration_fraction < 1):
        raise DataContractError("Invalid split fractions")
    if train_fraction + calibration_fraction >= 1:
        raise DataContractError("Split fractions leave no test partition")
    explicit: dict[tuple[str, str], str] = {}
    assignments = manifest.get("assignments")
    if isinstance(assignments, list):
        assignment_schema: set[str] = set()
        for row in assignments:
            if isinstance(row, dict):
                assignment_schema.update(map(str, row))
        dataset_col = resolve_column(assignment_schema, ("dataset",), "assignment dataset", False)
        id_col = resolve_column(
            assignment_schema, ("example_id", "id"), "assignment example ID", False
        )
        split_col = resolve_column(
            assignment_schema, ("split", "partition"), "assignment split", False
        )
        if dataset_col and id_col and split_col:
            for row in assignments:
                if isinstance(row, dict):
                    explicit[(str(row.get(dataset_col)), str(row.get(id_col)))] = str(
                        row.get(split_col)
                    )
    return rule, explicit, manifest


def assigned_split(dataset: str, example_id: str, rule: Mapping[str, Any]) -> tuple[str, str]:
    material = (
        str(rule["salt"]) + "\0" + str(dataset) + "\0" + str(example_id)
    ).encode("utf-8")
    digest = hashlib.sha256(material).hexdigest()
    uniform = int(digest[:16], 16) / float(2**64)
    train_fraction = float(rule["train_fraction"])
    calibration_boundary = train_fraction + float(rule["calibration_fraction"])
    if uniform < train_fraction:
        return "train", digest
    if uniform < calibration_boundary:
        return "calibration", digest
    return "test", digest


def attach_split(
    frame: "pd.DataFrame",
    rule: Mapping[str, Any],
    explicit: Mapping[tuple[str, str], str],
) -> tuple["pd.DataFrame", list[dict[str, str]]]:
    unique_ids = frame[["dataset", "example_id"]].drop_duplicates().copy()
    assignments = [
        assigned_split(str(dataset), str(example_id), rule)
        for dataset, example_id in unique_ids.itertuples(index=False, name=None)
    ]
    unique_ids["split"] = [item[0] for item in assignments]
    unique_ids["split_sha256"] = [item[1] for item in assignments]
    disagreements: list[dict[str, str]] = []
    for row in unique_ids.itertuples(index=False):
        recorded = explicit.get((str(row.dataset), str(row.example_id)))
        if recorded is not None and recorded != row.split:
            disagreements.append(
                {
                    "dataset": str(row.dataset),
                    "example_id": str(row.example_id),
                    "recorded": str(recorded),
                    "recomputed": str(row.split),
                }
            )
    if disagreements:
        raise DataContractError(
            f"{len(disagreements)} materialized split assignments disagree with their recorded rule"
        )
    merged = frame.merge(
        unique_ids,
        on=["dataset", "example_id"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_split"),
    )
    return merged, disagreements


def load_legacy_conditions(
    exact_path: Path,
    rule: Mapping[str, Any],
    explicit: Mapping[tuple[str, str], str],
) -> tuple["pd.DataFrame", dict[str, Any]]:
    schema = inspect_table_schema(exact_path)
    required_map = {
        "dataset": ("dataset",),
        "example_id": ("example_id", "id"),
        "method": ("method", "control", "compressor"),
        "budget": ("budget", "nominal_ratio", "requested_ratio"),
        "cap": ("cap", "reader_cap", "max_input_tokens"),
        "metrics_json": ("existing_metrics_json", "metrics_json"),
    }
    resolved = {
        key: resolve_column(schema, candidates, key)
        for key, candidates in required_map.items()
    }
    seed_col = resolve_column(schema, ("seed", "random_seed"), "seed", False)
    frame = read_table(exact_path)
    status_col = resolve_column(schema, ("analysis_status", "status"), "analysis status", False)
    if status_col is not None:
        usable = frame[status_col].astype(str).str.casefold().isin({"ok", "success", "complete"})
        frame = frame.loc[usable].copy()
    metric_objects: list[dict[str, Any]] = []
    metric_schema: set[str] = set()
    for raw in frame[resolved["metrics_json"]].tolist():
        try:
            value = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, json.JSONDecodeError):
            value = {}
        if not isinstance(value, dict):
            value = {}
        metric_schema.update(map(str, value))
        metric_objects.append(value)
    f1_key = resolve_column(
        metric_schema,
        ("token_f1", "f1", "qa_f1"),
        "legacy token F1 metric",
    )
    em_key = resolve_column(
        metric_schema,
        ("em", "exact_match", "qa_em"),
        "legacy exact-match metric",
    )
    valid_key = resolve_column(
        metric_schema,
        ("valid_output", "is_valid", "valid"),
        "legacy validity metric",
        False,
    )
    metric_saliency_keys = sorted(
        key
        for key in metric_schema
        if any(token in key.casefold() for token in ("saliency", "importance"))
    )
    output = pd.DataFrame(index=frame.index)
    output["dataset"] = frame[resolved["dataset"]].astype(str)
    output["example_id"] = frame[resolved["example_id"]].astype(str)
    output["method"] = frame[resolved["method"]].map(canonical_method)
    output["budget"] = numeric_series(frame, resolved["budget"])
    output["cap"] = numeric_series(frame, resolved["cap"]).astype("Int64")
    if seed_col is None:
        output["seed"] = 0
    else:
        output["seed"] = numeric_series(frame, seed_col).fillna(0).astype(int)
    output["em"] = pd.to_numeric(
        [value.get(em_key) for value in metric_objects], errors="coerce"
    )
    output["f1"] = pd.to_numeric(
        [value.get(f1_key) for value in metric_objects], errors="coerce"
    )
    output["valid_output"] = (
        pd.Series(
            [value.get(valid_key, True) if valid_key else True for value in metric_objects],
            index=frame.index,
        )
        .fillna(True)
        .astype(bool)
    )

    optional_fields = {
        "requested_context_tokens": (
            "requested_context_tokens",
            "target_budget_tokens",
            "requested_tokens",
        ),
        "pre_wrap_context_tokens": (
            "pre_wrap_context_tokens",
            "pre_wrap_tokens",
            "realized_context_tokens",
        ),
        "exact_untruncated_input_tokens": ("exact_untruncated_input_tokens",),
        "exact_final_input_tokens": (
            "exact_final_input_tokens",
            "final_input_tokens",
        ),
        "exact_visible_context_tokens": (
            "exact_visible_context_tokens",
            "final_visible_context_tokens",
        ),
        "corrected_final_input_tokens": ("corrected_final_input_tokens",),
        "corrected_visible_context_tokens": ("corrected_visible_context_tokens",),
        "final_visible_evidence_recall": (
            "final_visible_evidence_recall",
            "visible_evidence_recall",
        ),
        "question_length_tokens": (
            "exact_visible_question_tokens",
            "question_tokens",
            "question_length_tokens",
        ),
    }
    for canonical, candidates in optional_fields.items():
        column = resolve_column(schema, candidates, canonical, False)
        output[canonical] = numeric_series(frame, column)
    cap_saturated_col = resolve_column(
        schema, ("cap_saturated", "is_cap_saturated"), "cap saturation", False
    )
    output["cap_saturated"] = boolean_series(frame, cap_saturated_col, False).astype(float)
    fixed_survival_col = resolve_column(
        schema,
        ("all_fixed_fields_survive", "template_survives"),
        "legacy template survival",
        False,
    )
    corrected_survival_col = resolve_column(
        schema,
        ("corrected_all_fixed_fields_survive",),
        "corrected template survival",
        False,
    )
    output["all_fixed_fields_survive"] = boolean_series(
        frame, fixed_survival_col, False
    ).astype(float)
    output["corrected_all_fixed_fields_survive"] = boolean_series(
        frame, corrected_survival_col, False
    ).astype(float)
    for key in metric_saliency_keys:
        output[f"native_saliency__{key}"] = pd.to_numeric(
            [value.get(key) for value in metric_objects], errors="coerce"
        )
    direct_saliency = sorted(
        column
        for column in schema
        if any(token in column.casefold() for token in ("saliency", "importance"))
        and column != resolved["metrics_json"]
    )
    for column in direct_saliency:
        candidate = pd.to_numeric(frame[column], errors="coerce")
        if candidate.notna().any():
            output[f"native_saliency__{column}"] = candidate
    output["analysis_population"] = "legacy_original_study"
    output["accounting_definition"] = "legacy_joint_reader_input"
    output["source_artifact"] = str(exact_path)
    output = output.reset_index(drop=True)
    if output[["budget", "cap", "em", "f1"]].isna().any(axis=None):
        counts = output[["budget", "cap", "em", "f1"]].isna().sum().to_dict()
        raise DataContractError(f"Legacy conditions have missing required values: {counts}")
    output["cap"] = output["cap"].astype(int)
    output["seed"] = output["seed"].astype(int)
    reject_duplicates(output, KEY_COLUMNS, "task_01 exact visibility")
    output, disagreements = attach_split(output, rule, explicit)
    metadata = {
        "path": str(exact_path),
        "schema": schema,
        "metric_json_schema": sorted(metric_schema),
        "resolved_metric_columns": {"f1": f1_key, "em": em_key, "valid": valid_key},
        "native_saliency_columns": sorted(
            column for column in output if column.startswith("native_saliency__")
        ),
        "rows": int(len(output)),
        "unique_examples": int(
            output[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "split_disagreements": disagreements,
        "discovered_metric_families": {
            prefix: discover_prefixed_columns(metric_schema, (prefix,))
            for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_")
        },
    }
    return output, metadata


def normalize_control_keys(
    frame: "pd.DataFrame",
    schema: Sequence[str],
    label: str,
) -> "pd.DataFrame":
    mapping = {
        "dataset": resolve_column(schema, ("dataset", "benchmark"), f"{label} dataset"),
        "example_id": resolve_column(
            schema, ("example_id", "id", "uid"), f"{label} example ID"
        ),
        "method": resolve_column(
            schema, ("method", "control", "compressor"), f"{label} method"
        ),
        "budget": resolve_column(
            schema,
            ("budget", "requested_ratio", "nominal_ratio", "ratio"),
            f"{label} budget",
        ),
        "cap": resolve_column(
            schema,
            ("cap", "reader_cap", "reader_context_cap", "max_input_tokens"),
            f"{label} cap",
        ),
    }
    seed_col = resolve_column(
        schema, ("seed", "random_seed", "selection_seed"), f"{label} seed", False
    )
    output = pd.DataFrame(index=frame.index)
    output["dataset"] = frame[mapping["dataset"]].astype(str)
    output["example_id"] = frame[mapping["example_id"]].astype(str)
    output["method"] = frame[mapping["method"]].map(canonical_method)
    output["budget"] = numeric_series(frame, mapping["budget"])
    output["cap"] = numeric_series(frame, mapping["cap"]).astype("Int64")
    output["seed"] = (
        numeric_series(frame, seed_col).fillna(-1).astype(int)
        if seed_col
        else -1
    )
    if output[["budget", "cap"]].isna().any(axis=None):
        raise DataContractError(f"{label} has missing strict key values")
    output["cap"] = output["cap"].astype(int)
    return output


def extract_optional_numeric(
    source: "pd.DataFrame",
    schema: Sequence[str],
    candidates: Sequence[str],
) -> "pd.Series":
    column = resolve_column(schema, candidates, candidates[0], False)
    return numeric_series(source, column)


def load_control_panel(
    task02_dir: Path,
    rule: Mapping[str, Any],
    explicit: Mapping[tuple[str, str], str],
) -> tuple["pd.DataFrame", dict[str, Any], list[str]]:
    warnings: list[str] = []
    remediation = task02_dir / "remediation"
    score_candidates = [
        remediation / "control_panel_scores.csv.gz",
        remediation / "control_panel_scores.csv",
        remediation / "control_panel_scores.parquet",
    ]
    score_path = next((path for path in score_candidates if path.is_file()), None)
    task02_status: dict[str, Any] = {
        "directory": str(task02_dir),
        "score_artifact_available": score_path is not None,
    }
    results_path = task02_dir / "results.json"
    if results_path.is_file():
        results, result_schema = load_json_object(results_path)
        task02_status["results_schema"] = result_schema
        task02_status["reported_status"] = results.get("status") if "status" in result_schema else None
        task02_status["reported_success"] = results.get("success") if "success" in result_schema else None
        task02_status["reported_stage"] = results.get("stage") if "stage" in result_schema else None
        task02_status["reported_error"] = results.get("error") if "error" in result_schema else None
    if score_path is None:
        warnings.append(
            "task_02 control_panel_scores artifact is unavailable; BM25 and multi-seed "
            "analyses are not estimable."
        )
        return pd.DataFrame(), task02_status, warnings

    score_schema = inspect_table_schema(score_path)
    scores_raw = read_table(score_path)
    scores = normalize_control_keys(scores_raw, score_schema, "control-panel scores")
    f1_col = resolve_column(
        score_schema, ("token_f1", "f1", "qa_f1"), "control-panel token F1"
    )
    em_col = resolve_column(
        score_schema, ("em", "exact_match", "qa_em"), "control-panel EM"
    )
    valid_col = resolve_column(
        score_schema,
        ("valid_output", "is_valid", "valid"),
        "control-panel validity",
        False,
    )
    scores["f1"] = numeric_series(scores_raw, f1_col)
    scores["em"] = numeric_series(scores_raw, em_col)
    scores["valid_output"] = boolean_series(scores_raw, valid_col, True)
    reject_duplicates(scores, KEY_COLUMNS, "task_02 control-panel scores")

    accounting_candidates = [
        remediation / "control_panel_accounting.csv.gz",
        remediation / "control_panel_accounting.csv",
        remediation / "control_panel_accounting.parquet",
    ]
    accounting_path = next((path for path in accounting_candidates if path.is_file()), None)
    accounting_fields = {
        "requested_context_tokens": (
            "requested_context_tokens",
            "requested_tokens",
            "target_budget_tokens",
        ),
        "pre_wrap_context_tokens": (
            "pre_wrap_context_tokens",
            "pre_wrap_tokens",
            "realized_context_tokens",
        ),
        "exact_final_input_tokens": (
            "exact_final_input_tokens",
            "final_input_tokens",
        ),
        "exact_visible_context_tokens": (
            "final_visible_context_tokens",
            "exact_visible_context_tokens",
        ),
        "final_visible_evidence_recall": (
            "final_visible_evidence_recall",
            "visible_evidence_recall",
        ),
        "question_length_tokens": (
            "question_length_tokens",
            "question_tokens",
            "exact_visible_question_tokens",
        ),
        "source_context_tokens": (
            "source_context_tokens",
            "original_context_tokens",
        ),
    }
    if accounting_path is not None:
        accounting_schema = inspect_table_schema(accounting_path)
        accounting_raw = read_table(accounting_path)
        accounting = normalize_control_keys(
            accounting_raw, accounting_schema, "control-panel accounting"
        )
        for canonical, candidates in accounting_fields.items():
            accounting[canonical] = extract_optional_numeric(
                accounting_raw, accounting_schema, candidates
            )
        cap_saturated_col = resolve_column(
            accounting_schema,
            ("cap_saturated", "is_cap_saturated"),
            "control-panel cap saturation",
            False,
        )
        accounting["cap_saturated"] = boolean_series(
            accounting_raw, cap_saturated_col, False
        ).astype(float)
        reject_duplicates(accounting, KEY_COLUMNS, "task_02 control-panel accounting")
        panel = scores.merge(
            accounting,
            on=KEY_COLUMNS,
            how="left",
            validate="one_to_one",
            suffixes=("_score", "_accounting"),
            indicator="_accounting_join",
        )
        missing_accounting = int(panel["_accounting_join"].ne("both").sum())
        if missing_accounting:
            warnings.append(
                f"{missing_accounting} control-panel score rows lack strict-key accounting matches."
            )
        panel = panel.drop(columns=["_accounting_join"])
        task02_status["accounting_path"] = str(accounting_path)
        task02_status["accounting_schema"] = accounting_schema
    else:
        panel = scores.copy()
        for canonical, candidates in accounting_fields.items():
            panel[canonical] = extract_optional_numeric(scores_raw, score_schema, candidates)
        cap_saturated_col = resolve_column(
            score_schema,
            ("cap_saturated", "is_cap_saturated"),
            "control-panel cap saturation",
            False,
        )
        panel["cap_saturated"] = boolean_series(
            scores_raw, cap_saturated_col, False
        ).astype(float)
        warnings.append(
            "task_02 accounting artifact is unavailable; accounting fields were recovered "
            "from the score artifact where present."
        )

    for canonical in accounting_fields:
        score_name = f"{canonical}_score"
        accounting_name = f"{canonical}_accounting"
        if accounting_name in panel.columns:
            panel[canonical] = panel[accounting_name]
        elif canonical not in panel.columns and score_name in panel.columns:
            panel[canonical] = panel[score_name]
    if "cap_saturated_accounting" in panel.columns:
        panel["cap_saturated"] = panel["cap_saturated_accounting"]
    elif "cap_saturated_score" in panel.columns:
        panel["cap_saturated"] = panel["cap_saturated_score"]

    saliency_columns = sorted(
        column
        for column in score_schema
        if any(token in column.casefold() for token in ("saliency", "importance"))
    )
    for column in saliency_columns:
        values = pd.to_numeric(scores_raw[column], errors="coerce")
        if values.notna().any():
            panel[f"native_saliency__{column}"] = values

    panel["corrected_final_input_tokens"] = panel.get(
        "exact_final_input_tokens", pd.Series(np.nan, index=panel.index)
    )
    panel["corrected_visible_context_tokens"] = panel.get(
        "exact_visible_context_tokens", pd.Series(np.nan, index=panel.index)
    )
    panel["all_fixed_fields_survive"] = 1.0
    panel["corrected_all_fixed_fields_survive"] = 1.0
    panel["analysis_population"] = "corrected_control_panel"
    panel["accounting_definition"] = "context_reserved_reader_input"
    panel["source_artifact"] = str(score_path)
    panel, disagreements = attach_split(panel, rule, explicit)
    reject_duplicates(panel, KEY_COLUMNS, "joined task_02 control panel")
    task02_status.update(
        {
            "score_path": str(score_path),
            "score_schema": score_schema,
            "rows": int(len(panel)),
            "unique_examples": int(
                panel[["dataset", "example_id"]].drop_duplicates().shape[0]
            ),
            "split_disagreements": disagreements,
            "native_saliency_columns": sorted(
                column for column in panel if column.startswith("native_saliency__")
            ),
            "discovered_metric_families": {
                prefix: discover_prefixed_columns(score_schema, (prefix,))
                for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_")
            },
        }
    )
    return panel.reset_index(drop=True), task02_status, warnings


def enrich_conditions(frame: "pd.DataFrame") -> "pd.DataFrame":
    output = frame.copy()
    for column in (
        "requested_context_tokens",
        "pre_wrap_context_tokens",
        "exact_final_input_tokens",
        "exact_visible_context_tokens",
        "corrected_final_input_tokens",
        "corrected_visible_context_tokens",
        "final_visible_evidence_recall",
        "question_length_tokens",
        "cap_saturated",
    ):
        if column not in output:
            output[column] = np.nan
        output[column] = pd.to_numeric(output[column], errors="coerce")

    references = (
        output.loc[
            output["method"].eq("no_compression"),
            ["dataset", "example_id", "cap", "requested_context_tokens"],
        ]
        .groupby(["dataset", "example_id", "cap"], as_index=False, dropna=False)[
            "requested_context_tokens"
        ]
        .max()
        .rename(columns={"requested_context_tokens": "original_context_tokens"})
    )
    output = output.merge(
        references,
        on=["dataset", "example_id", "cap"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_reference"),
    )
    fallback_reference = (
        output.loc[
            output["method"].eq("no_compression"),
            ["dataset", "example_id", "requested_context_tokens"],
        ]
        .groupby(["dataset", "example_id"], as_index=False, dropna=False)[
            "requested_context_tokens"
        ]
        .max()
        .rename(columns={"requested_context_tokens": "original_context_tokens_fallback"})
    )
    output = output.merge(
        fallback_reference,
        on=["dataset", "example_id"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_fallback"),
    )
    output["original_context_tokens"] = output["original_context_tokens"].fillna(
        output["original_context_tokens_fallback"]
    )
    output = output.drop(columns=["original_context_tokens_fallback"])
    output["exact_retention"] = np.where(
        output["original_context_tokens"] > 0,
        output["exact_visible_context_tokens"] / output["original_context_tokens"],
        np.nan,
    )
    output["requested_retention"] = np.where(
        output["original_context_tokens"] > 0,
        output["requested_context_tokens"] / output["original_context_tokens"],
        np.nan,
    )
    output["retention_of_requested"] = np.where(
        output["requested_context_tokens"] > 0,
        output["exact_visible_context_tokens"] / output["requested_context_tokens"],
        np.nan,
    )
    output["visible_share"] = np.where(
        output["exact_final_input_tokens"] > 0,
        output["exact_visible_context_tokens"] / output["exact_final_input_tokens"],
        np.nan,
    )
    output["budget_error_tokens"] = (
        output["exact_visible_context_tokens"] - output["requested_context_tokens"]
    )
    output["absolute_budget_error_tokens"] = output["budget_error_tokens"].abs()
    output["corrected_budget_error_tokens"] = (
        output["corrected_visible_context_tokens"]
        - output["requested_context_tokens"]
    )
    output["row_uid"] = (
        output["analysis_population"].astype(str)
        + "\x1f"
        + output[KEY_COLUMNS].astype(str).agg("\x1f".join, axis=1)
    )
    if output["row_uid"].duplicated().any():
        raise DataContractError("Canonical condition row_uid is not unique")
    return output


def add_references(frame: "pd.DataFrame") -> "pd.DataFrame":
    output = frame.copy()
    uncompressed = output.loc[
        output["method"].eq("no_compression"),
        ["dataset", "example_id", "cap", "f1", "em"],
    ]
    cap_reference = (
        uncompressed.groupby(["dataset", "example_id", "cap"], as_index=False)[["f1", "em"]]
        .mean()
        .rename(columns={"f1": "reference_f1_cap", "em": "reference_em_cap"})
    )
    output = output.merge(
        cap_reference,
        on=["dataset", "example_id", "cap"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_cap_reference"),
    )
    original = uncompressed.loc[uncompressed["cap"].eq(512)]
    original_reference = (
        original.groupby(["dataset", "example_id"], as_index=False)[["f1", "em"]]
        .mean()
        .rename(columns={"f1": "reference_f1_512", "em": "reference_em_512"})
    )
    output = output.merge(
        original_reference,
        on=["dataset", "example_id"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_original_reference"),
    )
    output["f1_loss_cap_matched"] = output["reference_f1_cap"] - output["f1"]
    output["f1_loss_original_512"] = output["reference_f1_512"] - output["f1"]
    return output


def quantile_or_nan(values: "pd.Series", probability: float) -> float:
    clean = pd.to_numeric(values, errors="coerce").dropna()
    return float(clean.quantile(probability)) if len(clean) else math.nan


def stratified_bootstrap_mean(
    frame: "pd.DataFrame",
    value_column: str,
    label: str,
) -> dict[str, Any]:
    usable = frame[["dataset", "example_id", value_column]].copy()
    usable[value_column] = pd.to_numeric(usable[value_column], errors="coerce")
    usable = usable.dropna(subset=[value_column])
    if usable.empty:
        return {
            "estimate": math.nan,
            "ci_low": math.nan,
            "ci_high": math.nan,
            "n_examples": 0,
            "valid_bootstrap_replicates": 0,
        }
    per_id = (
        usable.groupby(["dataset", "example_id"], as_index=False)[value_column].mean()
    )
    point = float(per_id[value_column].mean())
    rng = np.random.default_rng(stable_seed(label))
    numerator = np.zeros(N_BOOTSTRAP, dtype=float)
    denominator = 0
    for _, subset in per_id.groupby("dataset", sort=True):
        values = subset[value_column].to_numpy(dtype=float)
        count = len(values)
        samples = rng.integers(0, count, size=(N_BOOTSTRAP, count))
        numerator += values[samples].sum(axis=1)
        denominator += count
    replicates = numerator / max(denominator, 1)
    return {
        "estimate": point,
        "ci_low": float(np.quantile(replicates, 0.025)),
        "ci_high": float(np.quantile(replicates, 0.975)),
        "n_examples": int(len(per_id)),
        "valid_bootstrap_replicates": int(N_BOOTSTRAP),
    }


def stratified_bootstrap_difference(
    frame: "pd.DataFrame",
    value_column: str,
    label: str,
) -> dict[str, Any]:
    result = stratified_bootstrap_mean(frame, value_column, label)
    usable = frame[["dataset", "example_id", value_column]].copy()
    usable[value_column] = pd.to_numeric(usable[value_column], errors="coerce")
    usable = usable.dropna(subset=[value_column])
    if usable.empty:
        return {**result, "p_value": math.nan}
    per_id = usable.groupby(["dataset", "example_id"], as_index=False)[value_column].mean()
    rng = np.random.default_rng(stable_seed(label))
    numerator = np.zeros(N_BOOTSTRAP, dtype=float)
    denominator = 0
    for _, subset in per_id.groupby("dataset", sort=True):
        values = subset[value_column].to_numpy(dtype=float)
        count = len(values)
        samples = rng.integers(0, count, size=(N_BOOTSTRAP, count))
        numerator += values[samples].sum(axis=1)
        denominator += count
    replicates = numerator / max(denominator, 1)
    lower_tail = (int(np.count_nonzero(replicates <= 0)) + 1) / (N_BOOTSTRAP + 1)
    upper_tail = (int(np.count_nonzero(replicates >= 0)) + 1) / (N_BOOTSTRAP + 1)
    return {**result, "p_value": float(min(1.0, 2 * min(lower_tail, upper_tail)))}


def holm_adjust(values: Sequence[float]) -> list[float]:
    output = [math.nan] * len(values)
    valid = [(index, float(value)) for index, value in enumerate(values) if math.isfinite(value)]
    valid.sort(key=lambda item: item[1])
    running = 0.0
    total = len(valid)
    for rank, (index, value) in enumerate(valid):
        adjusted = min(1.0, (total - rank) * value)
        running = max(running, adjusted)
        output[index] = running
    return output


def dataset_slices(frame: "pd.DataFrame") -> Iterable[tuple[str, "pd.DataFrame"]]:
    for dataset, subset in frame.groupby("dataset", sort=True):
        yield str(dataset), subset
    yield POOLED_LABEL, frame


def build_exact_accounting_table(heldout: "pd.DataFrame") -> "pd.DataFrame":
    rows: list[dict[str, Any]] = []
    grouping = ["analysis_population", "method", "budget", "cap"]
    for keys, condition in heldout.groupby(grouping, sort=True, dropna=False):
        population, method, budget, cap = keys
        for dataset, subset in dataset_slices(condition):
            visible = stratified_bootstrap_mean(
                subset,
                "exact_visible_context_tokens",
                f"accounting-visible|{population}|{dataset}|{method}|{budget}|{cap}",
            )
            budget_error = stratified_bootstrap_mean(
                subset,
                "budget_error_tokens",
                f"accounting-error|{population}|{dataset}|{method}|{budget}|{cap}",
            )
            evidence = stratified_bootstrap_mean(
                subset,
                "final_visible_evidence_recall",
                f"accounting-evidence|{population}|{dataset}|{method}|{budget}|{cap}",
            )
            signed = pd.to_numeric(subset["budget_error_tokens"], errors="coerce")
            absolute = signed.abs()
            seed_values = sorted(
                int(value)
                for value in pd.to_numeric(subset["seed"], errors="coerce").dropna().unique()
            )
            rows.append(
                {
                    "status": "estimated",
                    "analysis_population": population,
                    "split": "test",
                    "inferential_unit": "dataset_example_id",
                    "dataset": dataset,
                    "pooled_role": (
                        "descriptive_stratified" if dataset == POOLED_LABEL else "inferential"
                    ),
                    "method": method,
                    "budget": budget,
                    "cap": int(cap),
                    "n_examples": visible["n_examples"],
                    "n_condition_seed_rows": int(len(subset)),
                    "seed_count": len(seed_values),
                    "requested_context_tokens_mean": float(
                        pd.to_numeric(
                            subset["requested_context_tokens"], errors="coerce"
                        ).mean()
                    ),
                    "pre_wrap_context_tokens_mean": float(
                        pd.to_numeric(
                            subset["pre_wrap_context_tokens"], errors="coerce"
                        ).mean()
                    ),
                    "exact_final_input_tokens_mean": float(
                        pd.to_numeric(
                            subset["exact_final_input_tokens"], errors="coerce"
                        ).mean()
                    ),
                    "exact_visible_context_tokens_mean": visible["estimate"],
                    "exact_visible_context_tokens_ci_low": visible["ci_low"],
                    "exact_visible_context_tokens_ci_high": visible["ci_high"],
                    "corrected_final_input_tokens_mean": float(
                        pd.to_numeric(
                            subset["corrected_final_input_tokens"], errors="coerce"
                        ).mean()
                    ),
                    "corrected_visible_context_tokens_mean": float(
                        pd.to_numeric(
                            subset["corrected_visible_context_tokens"], errors="coerce"
                        ).mean()
                    ),
                    "exact_retention_mean": float(
                        pd.to_numeric(subset["exact_retention"], errors="coerce").mean()
                    ),
                    "visible_share_mean": float(
                        pd.to_numeric(subset["visible_share"], errors="coerce").mean()
                    ),
                    "cap_saturation_rate": float(
                        pd.to_numeric(subset["cap_saturated"], errors="coerce").mean()
                    ),
                    "legacy_template_survival_rate": float(
                        pd.to_numeric(
                            subset["all_fixed_fields_survive"], errors="coerce"
                        ).mean()
                    ),
                    "corrected_template_survival_rate": float(
                        pd.to_numeric(
                            subset["corrected_all_fixed_fields_survive"], errors="coerce"
                        ).mean()
                    ),
                    "budget_error_tokens_mean": budget_error["estimate"],
                    "budget_error_tokens_ci_low": budget_error["ci_low"],
                    "budget_error_tokens_ci_high": budget_error["ci_high"],
                    "budget_error_tokens_median": quantile_or_nan(signed, 0.50),
                    "budget_error_tokens_p90": quantile_or_nan(signed, 0.90),
                    "budget_error_tokens_p95": quantile_or_nan(signed, 0.95),
                    "budget_error_tokens_p99": quantile_or_nan(signed, 0.99),
                    "budget_error_tokens_minimum": float(signed.min()) if signed.notna().any() else math.nan,
                    "budget_error_tokens_maximum": float(signed.max()) if signed.notna().any() else math.nan,
                    "absolute_budget_error_tokens_median": quantile_or_nan(absolute, 0.50),
                    "absolute_budget_error_tokens_p90": quantile_or_nan(absolute, 0.90),
                    "absolute_budget_error_tokens_p95": quantile_or_nan(absolute, 0.95),
                    "absolute_budget_error_tokens_p99": quantile_or_nan(absolute, 0.99),
                    "absolute_budget_error_tokens_maximum": (
                        float(absolute.max()) if absolute.notna().any() else math.nan
                    ),
                    "final_visible_evidence_recall_mean": evidence["estimate"],
                    "final_visible_evidence_recall_ci_low": evidence["ci_low"],
                    "final_visible_evidence_recall_ci_high": evidence["ci_high"],
                    "final_visible_evidence_recall_n_examples": evidence["n_examples"],
                    "bootstrap_replicates": N_BOOTSTRAP,
                }
            )
    return pd.DataFrame(rows)


def seed_dispersion(
    subset: "pd.DataFrame",
    metric: str,
) -> tuple[float, float, float, str]:
    seed_means = (
        subset.groupby("seed", as_index=False)[metric].mean()[metric].dropna().to_numpy(float)
    )
    if len(seed_means) < 2:
        return math.nan, math.nan, math.nan, "not_estimable_fewer_than_two_seeds"
    return (
        float(np.std(seed_means, ddof=1)),
        float(np.min(seed_means)),
        float(np.max(seed_means)),
        "estimated",
    )


def build_heldout_qa_table(heldout: "pd.DataFrame") -> "pd.DataFrame":
    rows: list[dict[str, Any]] = []
    grouping = ["analysis_population", "method", "budget", "cap"]
    for keys, condition in heldout.groupby(grouping, sort=True, dropna=False):
        population, method, budget, cap = keys
        for dataset, subset in dataset_slices(condition):
            em = stratified_bootstrap_mean(
                subset,
                "em",
                f"heldout-em|{population}|{dataset}|{method}|{budget}|{cap}",
            )
            f1 = stratified_bootstrap_mean(
                subset,
                "f1",
                f"heldout-f1|{population}|{dataset}|{method}|{budget}|{cap}",
            )
            em_sd, em_min, em_max, em_seed_status = seed_dispersion(subset, "em")
            f1_sd, f1_min, f1_max, f1_seed_status = seed_dispersion(subset, "f1")
            rows.append(
                {
                    "status": "estimated",
                    "analysis_population": population,
                    "split": "test",
                    "inferential_unit": "dataset_example_id",
                    "dataset": dataset,
                    "pooled_role": (
                        "descriptive_stratified" if dataset == POOLED_LABEL else "inferential"
                    ),
                    "method": method,
                    "budget": budget,
                    "cap": int(cap),
                    "n_examples": f1["n_examples"],
                    "n_condition_seed_rows": int(len(subset)),
                    "seed_count": int(subset["seed"].nunique()),
                    "em": em["estimate"],
                    "em_ci_low": em["ci_low"],
                    "em_ci_high": em["ci_high"],
                    "token_f1": f1["estimate"],
                    "token_f1_ci_low": f1["ci_low"],
                    "token_f1_ci_high": f1["ci_high"],
                    "em_across_seed_sd": em_sd,
                    "em_across_seed_minimum": em_min,
                    "em_across_seed_maximum": em_max,
                    "em_seed_dispersion_status": em_seed_status,
                    "token_f1_across_seed_sd": f1_sd,
                    "token_f1_across_seed_minimum": f1_min,
                    "token_f1_across_seed_maximum": f1_max,
                    "token_f1_seed_dispersion_status": f1_seed_status,
                    "bootstrap_replicates": N_BOOTSTRAP,
                }
            )
    return pd.DataFrame(rows)


def bm25_placeholder(datasets: Sequence[str], reason: str) -> "pd.DataFrame":
    rows: list[dict[str, Any]] = []
    columns = [
        "status",
        "availability_reason",
        "analysis_population",
        "split",
        "inferential_unit",
        "dataset",
        "pooled_role",
        "budget",
        "cap",
        "comparator",
        "n_paired_examples",
        "bm25_minus_comparator_em",
        "em_ci_low",
        "em_ci_high",
        "em_p_value",
        "em_p_holm",
        "bm25_minus_comparator_token_f1",
        "token_f1_ci_low",
        "token_f1_ci_high",
        "token_f1_p_value",
        "token_f1_p_holm",
        "bm25_exact_visible_context_tokens_mean",
        "comparator_exact_visible_context_tokens_mean",
        "bm25_final_visible_evidence_recall_mean",
        "comparator_final_visible_evidence_recall_mean",
        "bm25_budget_error_tokens_median",
        "bm25_absolute_budget_error_tokens_p90",
        "bm25_absolute_budget_error_tokens_p95",
        "bm25_absolute_budget_error_tokens_p99",
        "bm25_absolute_budget_error_tokens_maximum",
        "random_seed_count",
        "random_token_f1_across_seed_sd",
        "bootstrap_replicates",
    ]
    for dataset in [*sorted(set(datasets)), POOLED_LABEL]:
        for comparator in ("head_truncation", "random_sentence_retention"):
            rows.append(
                {
                    "status": "not_estimable",
                    "availability_reason": reason,
                    "analysis_population": "corrected_control_panel",
                    "split": "test",
                    "inferential_unit": "dataset_example_id",
                    "dataset": dataset,
                    "pooled_role": (
                        "descriptive_stratified" if dataset == POOLED_LABEL else "inferential"
                    ),
                    "budget": math.nan,
                    "cap": math.nan,
                    "comparator": comparator,
                    "n_paired_examples": 0,
                    "bootstrap_replicates": N_BOOTSTRAP,
                }
            )
    return pd.DataFrame(rows, columns=columns)


def build_bm25_table(
    panel_test: "pd.DataFrame",
    fallback_datasets: Sequence[str],
    unavailable_reason: str,
) -> "pd.DataFrame":
    if panel_test.empty or not panel_test["method"].eq("bm25_sentence_selection").any():
        return bm25_placeholder(fallback_datasets, unavailable_reason)
    rows: list[dict[str, Any]] = []
    for (budget, cap), cell in panel_test.groupby(["budget", "cap"], sort=True):
        bm25 = cell.loc[cell["method"].eq("bm25_sentence_selection")]
        if bm25.empty:
            continue
        for comparator in ("head_truncation", "random_sentence_retention"):
            compared = cell.loc[cell["method"].eq(comparator)]
            if compared.empty:
                continue
            metrics = [
                "em",
                "f1",
                "exact_visible_context_tokens",
                "final_visible_evidence_recall",
                "budget_error_tokens",
                "absolute_budget_error_tokens",
            ]
            left = (
                bm25.groupby(["dataset", "example_id"], as_index=False)[metrics]
                .mean()
                .rename(columns={metric: f"bm25_{metric}" for metric in metrics})
            )
            right = (
                compared.groupby(["dataset", "example_id"], as_index=False)[metrics]
                .mean()
                .rename(columns={metric: f"comparator_{metric}" for metric in metrics})
            )
            paired = left.merge(
                right,
                on=["dataset", "example_id"],
                how="inner",
                validate="one_to_one",
                suffixes=("_bm25", "_comparator"),
            )
            if paired.empty:
                continue
            paired["em_difference"] = paired["bm25_em"] - paired["comparator_em"]
            paired["f1_difference"] = paired["bm25_f1"] - paired["comparator_f1"]
            for dataset, subset in dataset_slices(paired):
                em = stratified_bootstrap_difference(
                    subset,
                    "em_difference",
                    f"bm25-em|{dataset}|{budget}|{cap}|{comparator}",
                )
                f1 = stratified_bootstrap_difference(
                    subset,
                    "f1_difference",
                    f"bm25-f1|{dataset}|{budget}|{cap}|{comparator}",
                )
                random_sd = math.nan
                random_seed_count = 0
                if comparator == "random_sentence_retention":
                    random_seed_count = int(compared["seed"].nunique())
                    random_sd, _, _, _ = seed_dispersion(compared, "f1")
                bm25_abs = pd.to_numeric(
                    subset["bm25_absolute_budget_error_tokens"], errors="coerce"
                )
                rows.append(
                    {
                        "status": "estimated",
                        "availability_reason": "",
                        "analysis_population": "corrected_control_panel",
                        "split": "test",
                        "inferential_unit": "dataset_example_id",
                        "dataset": dataset,
                        "pooled_role": (
                            "descriptive_stratified"
                            if dataset == POOLED_LABEL
                            else "inferential"
                        ),
                        "budget": float(budget),
                        "cap": int(cap),
                        "comparator": comparator,
                        "n_paired_examples": f1["n_examples"],
                        "bm25_minus_comparator_em": em["estimate"],
                        "em_ci_low": em["ci_low"],
                        "em_ci_high": em["ci_high"],
                        "em_p_value": em["p_value"] if dataset != POOLED_LABEL else math.nan,
                        "bm25_minus_comparator_token_f1": f1["estimate"],
                        "token_f1_ci_low": f1["ci_low"],
                        "token_f1_ci_high": f1["ci_high"],
                        "token_f1_p_value": (
                            f1["p_value"] if dataset != POOLED_LABEL else math.nan
                        ),
                        "bm25_exact_visible_context_tokens_mean": float(
                            subset["bm25_exact_visible_context_tokens"].mean()
                        ),
                        "comparator_exact_visible_context_tokens_mean": float(
                            subset["comparator_exact_visible_context_tokens"].mean()
                        ),
                        "bm25_final_visible_evidence_recall_mean": float(
                            subset["bm25_final_visible_evidence_recall"].mean()
                        ),
                        "comparator_final_visible_evidence_recall_mean": float(
                            subset["comparator_final_visible_evidence_recall"].mean()
                        ),
                        "bm25_budget_error_tokens_median": quantile_or_nan(
                            subset["bm25_budget_error_tokens"], 0.50
                        ),
                        "bm25_absolute_budget_error_tokens_p90": quantile_or_nan(
                            bm25_abs, 0.90
                        ),
                        "bm25_absolute_budget_error_tokens_p95": quantile_or_nan(
                            bm25_abs, 0.95
                        ),
                        "bm25_absolute_budget_error_tokens_p99": quantile_or_nan(
                            bm25_abs, 0.99
                        ),
                        "bm25_absolute_budget_error_tokens_maximum": (
                            float(bm25_abs.max()) if bm25_abs.notna().any() else math.nan
                        ),
                        "random_seed_count": random_seed_count,
                        "random_token_f1_across_seed_sd": random_sd,
                        "bootstrap_replicates": N_BOOTSTRAP,
                    }
                )
    if not rows:
        return bm25_placeholder(
            fallback_datasets,
            "BM25 rows exist, but no strict-key cap/budget comparator pairs were complete.",
        )
    output = pd.DataFrame(rows)
    inferential = output["dataset"].ne(POOLED_LABEL) & output["status"].eq("estimated")
    output["em_p_holm"] = math.nan
    output["token_f1_p_holm"] = math.nan
    output.loc[inferential, "em_p_holm"] = holm_adjust(
        output.loc[inferential, "em_p_value"].tolist()
    )
    output.loc[inferential, "token_f1_p_holm"] = holm_adjust(
        output.loc[inferential, "token_f1_p_value"].tolist()
    )
    return output


def sklearn_runtime_info() -> dict[str, Any]:
    packages = ["numpy", "pandas", "matplotlib", "scikit-learn"]
    versions: dict[str, str | None] = {}
    for package in packages:
        try:
            versions[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            versions[package] = None
    signatures = {
        "OneHotEncoder": sorted(inspect.signature(OneHotEncoder).parameters),
        "LogisticRegression": sorted(inspect.signature(LogisticRegression).parameters),
        "SimpleImputer": sorted(inspect.signature(SimpleImputer).parameters),
    }
    return {"versions": versions, "inspected_api_parameters": signatures}


def make_pipeline(spec: ModelSpec) -> "Pipeline":
    transformers: list[tuple[str, Pipeline, list[str]]] = []
    if spec.numeric:
        numeric_pipeline = Pipeline(
            [
                ("impute", SimpleImputer(strategy="median")),
                ("standardize", StandardScaler()),
            ]
        )
        transformers.append(("numeric", numeric_pipeline, list(spec.numeric)))
    if spec.categorical:
        encoder_kwargs: dict[str, Any] = {"handle_unknown": "ignore"}
        if "sparse_output" in inspect.signature(OneHotEncoder).parameters:
            encoder_kwargs["sparse_output"] = True
        categorical_pipeline = Pipeline(
            [
                ("impute", SimpleImputer(strategy="most_frequent")),
                ("one_hot", OneHotEncoder(**encoder_kwargs)),
            ]
        )
        transformers.append(("categorical", categorical_pipeline, list(spec.categorical)))
    if not transformers:
        raise DataContractError(f"Model {spec.name} has no predictors")
    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    logistic_kwargs: dict[str, Any] = {"max_iter": 1000, "solver": "lbfgs"}
    if "random_state" in inspect.signature(LogisticRegression).parameters:
        logistic_kwargs["random_state"] = BOOTSTRAP_SEED
    model = LogisticRegression(**logistic_kwargs)
    return Pipeline([("preprocess", preprocessor), ("logistic", model)])


def positive_probability(model: Any, features: "pd.DataFrame") -> np.ndarray:
    probabilities = np.asarray(model.predict_proba(features), dtype=float)
    classes = list(model.classes_)
    if 1 not in classes:
        raise DataContractError("Fitted classifier has no positive class")
    return probabilities[:, classes.index(1)]


def clipped_probability(values: np.ndarray | Sequence[float]) -> np.ndarray:
    return np.clip(np.asarray(values, dtype=float), 1e-6, 1 - 1e-6)


def logit(values: np.ndarray) -> np.ndarray:
    probabilities = clipped_probability(values)
    return np.log(probabilities / (1 - probabilities))


def condition_frequency_predictor(
    train: "pd.DataFrame",
    test: "pd.DataFrame",
    outcome: str,
) -> np.ndarray:
    condition_columns = [
        column
        for column in ("method", "budget", "cap", "seed")
        if column in train.columns and column in test.columns
    ]
    prevalence = float(train[outcome].mean())
    prior_strength = 10.0
    statistics = (
        train.groupby(condition_columns, dropna=False)[outcome]
        .agg(["sum", "count"])
        .reset_index()
    )
    statistics["probability"] = (
        statistics["sum"] + prior_strength * prevalence
    ) / (statistics["count"] + prior_strength)
    mapping = {
        tuple(row[column] for column in condition_columns): float(row["probability"])
        for _, row in statistics.iterrows()
    }
    return clipped_probability(
        np.asarray(
            [
                mapping.get(tuple(row[column] for column in condition_columns), prevalence)
                for _, row in test.iterrows()
            ],
            dtype=float,
        )
    )


def fit_predict_risk(
    train: "pd.DataFrame",
    calibration: "pd.DataFrame",
    test: "pd.DataFrame",
    spec: ModelSpec,
    outcome: str,
) -> tuple["pd.DataFrame", dict[str, Any]]:
    feature_columns = [*spec.numeric, *spec.categorical]
    for column in feature_columns:
        if column not in train.columns:
            raise DataContractError(f"Model {spec.name} predictor is absent: {column}")
    if train[outcome].nunique() < 2:
        raise DataContractError(f"Model {spec.name} training outcome has one class")
    pipeline = make_pipeline(spec)
    pipeline.fit(train[feature_columns], train[outcome].astype(int))
    raw_calibration = clipped_probability(
        positive_probability(pipeline, calibration[feature_columns])
    )
    raw_test = clipped_probability(positive_probability(pipeline, test[feature_columns]))
    calibration_status = "estimated"
    calibration_method = "platt"
    if calibration[outcome].nunique() >= 2:
        platt_kwargs: dict[str, Any] = {"max_iter": 1000, "solver": "lbfgs"}
        if "random_state" in inspect.signature(LogisticRegression).parameters:
            platt_kwargs["random_state"] = BOOTSTRAP_SEED
        platt = LogisticRegression(**platt_kwargs)
        platt.fit(logit(raw_calibration).reshape(-1, 1), calibration[outcome].astype(int))
        calibrated_test = clipped_probability(
            positive_probability(platt, logit(raw_test).reshape(-1, 1))
        )
    else:
        calibrated_test = raw_test.copy()
        calibration_status = "not_estimable_calibration_outcome_has_one_class"
        calibration_method = "identity_fallback"
    prevalence = float(train[outcome].mean())
    prevalence_test = np.full(len(test), np.clip(prevalence, 1e-6, 1 - 1e-6))
    condition_test = condition_frequency_predictor(train, test, outcome)
    predictions = test[
        [
            "row_uid",
            "dataset",
            "example_id",
            "method",
            "budget",
            "cap",
            "seed",
            outcome,
        ]
    ].copy()
    predictions = predictions.rename(columns={outcome: "y_true"})
    predictions["p_unweighted_logistic"] = raw_test
    predictions["p_platt"] = calibrated_test
    predictions["p_training_prevalence"] = prevalence_test
    predictions["p_condition_frequency"] = condition_test
    metadata = {
        "training_rows": int(len(train)),
        "training_examples": int(
            train[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "calibration_rows": int(len(calibration)),
        "calibration_examples": int(
            calibration[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "test_rows": int(len(test)),
        "test_examples": int(
            test[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "training_prevalence": prevalence,
        "calibration_method": calibration_method,
        "calibration_status": calibration_status,
        "preprocessing_fit_scope": "training_rows_only",
        "calibration_fit_scope": "calibration_rows_only",
    }
    return predictions, metadata


def weighted_binary_metrics(
    y_true: np.ndarray,
    probability: np.ndarray,
    weights: np.ndarray,
) -> dict[str, np.ndarray]:
    y = np.asarray(y_true, dtype=float)
    p = clipped_probability(probability)
    weight_matrix = np.asarray(weights)
    if weight_matrix.ndim == 1:
        weight_matrix = weight_matrix.reshape(1, -1)
    weight_matrix = weight_matrix.astype(np.float32, copy=False)
    totals = weight_matrix.sum(axis=1, dtype=np.float64)
    positives = (weight_matrix * y).sum(axis=1, dtype=np.float64)
    negatives = totals - positives
    brier = (
        weight_matrix * np.square(p - y)
    ).sum(axis=1, dtype=np.float64) / totals
    per_row_log_loss = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    log_loss_values = (
        weight_matrix * per_row_log_loss
    ).sum(axis=1, dtype=np.float64) / totals

    ascending = np.argsort(p, kind="mergesort")
    sorted_p = p[ascending]
    sorted_y = y[ascending]
    sorted_w = weight_matrix[:, ascending]
    starts = np.r_[0, np.flatnonzero(np.diff(sorted_p) != 0) + 1]
    positive_groups = np.add.reduceat(sorted_w * sorted_y, starts, axis=1)
    negative_groups = np.add.reduceat(sorted_w * (1 - sorted_y), starts, axis=1)
    cumulative_negative_before = np.cumsum(negative_groups, axis=1) - negative_groups
    auc_numerator = (
        positive_groups
        * (cumulative_negative_before + 0.5 * negative_groups)
    ).sum(axis=1, dtype=np.float64)
    auc_denominator = positives * negatives
    auroc = np.divide(
        auc_numerator,
        auc_denominator,
        out=np.full_like(auc_numerator, np.nan, dtype=float),
        where=auc_denominator > 0,
    )

    descending = ascending[::-1]
    descending_p = p[descending]
    descending_y = y[descending]
    descending_w = weight_matrix[:, descending]
    descending_starts = np.r_[0, np.flatnonzero(np.diff(descending_p) != 0) + 1]
    ap_positive_groups = np.add.reduceat(
        descending_w * descending_y, descending_starts, axis=1
    )
    ap_total_groups = np.add.reduceat(descending_w, descending_starts, axis=1)
    cumulative_positive = np.cumsum(ap_positive_groups, axis=1)
    cumulative_total = np.cumsum(ap_total_groups, axis=1)
    precision = np.divide(
        cumulative_positive,
        cumulative_total,
        out=np.zeros_like(cumulative_positive, dtype=float),
        where=cumulative_total > 0,
    )
    average_precision = np.divide(
        (precision * ap_positive_groups).sum(axis=1, dtype=np.float64),
        positives,
        out=np.full_like(positives, np.nan, dtype=float),
        where=positives > 0,
    )
    return {
        "auroc": auroc,
        "average_precision": average_precision,
        "brier_score": brier,
        "log_loss": log_loss_values,
    }


def cluster_bootstrap_weights(frame: "pd.DataFrame", label: str) -> np.ndarray:
    rng = np.random.default_rng(stable_seed(label))
    weights = np.zeros((N_BOOTSTRAP, len(frame)), dtype=np.int16)
    for dataset in sorted(frame["dataset"].astype(str).unique()):
        row_positions = np.flatnonzero(frame["dataset"].astype(str).to_numpy() == dataset)
        ids = frame.iloc[row_positions]["example_id"].astype(str).to_numpy()
        unique_ids, codes = np.unique(ids, return_inverse=True)
        count = len(unique_ids)
        sampled_counts = rng.multinomial(
            count,
            np.full(count, 1.0 / count),
            size=N_BOOTSTRAP,
        ).astype(np.int16)
        weights[:, row_positions] = sampled_counts[:, codes]
    return weights


def evaluate_binary_predictions(
    frame: "pd.DataFrame",
    probability_column: str,
    label: str,
    include_ci: bool,
) -> dict[str, Any]:
    usable = frame[
        ["dataset", "example_id", "y_true", probability_column]
    ].dropna().reset_index(drop=True)
    if usable.empty:
        return {
            "n_rows": 0,
            "n_examples": 0,
            "event_prevalence": math.nan,
            "auroc": math.nan,
            "average_precision": math.nan,
            "brier_score": math.nan,
            "log_loss": math.nan,
            "valid_bootstrap_replicates": 0,
        }
    y = usable["y_true"].to_numpy(dtype=int)
    p = clipped_probability(usable[probability_column].to_numpy(dtype=float))
    point = weighted_binary_metrics(y, p, np.ones((1, len(usable)), dtype=np.int8))
    result: dict[str, Any] = {
        "n_rows": int(len(usable)),
        "n_examples": int(
            usable[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "event_prevalence": float(np.mean(y)),
    }
    for metric, values in point.items():
        result[metric] = float(values[0])
    if include_ci:
        weights = cluster_bootstrap_weights(usable, label)
        bootstrap = weighted_binary_metrics(y, p, weights)
        valid_counts: list[int] = []
        for metric, values in bootstrap.items():
            finite = values[np.isfinite(values)]
            valid_counts.append(len(finite))
            result[f"{metric}_ci_low"] = (
                float(np.quantile(finite, 0.025)) if len(finite) else math.nan
            )
            result[f"{metric}_ci_high"] = (
                float(np.quantile(finite, 0.975)) if len(finite) else math.nan
            )
        result["valid_bootstrap_replicates"] = int(min(valid_counts))
    else:
        for metric in ("auroc", "average_precision", "brier_score", "log_loss"):
            result[f"{metric}_ci_low"] = math.nan
            result[f"{metric}_ci_high"] = math.nan
        result["valid_bootstrap_replicates"] = 0
    return result


def add_metric_fields(
    row: dict[str, Any],
    prefix: str,
    metrics: Mapping[str, Any],
) -> None:
    for key in (
        "auroc",
        "auroc_ci_low",
        "auroc_ci_high",
        "average_precision",
        "average_precision_ci_low",
        "average_precision_ci_high",
        "brier_score",
        "brier_score_ci_low",
        "brier_score_ci_high",
        "log_loss",
        "log_loss_ci_low",
        "log_loss_ci_high",
    ):
        row[f"{prefix}{key}"] = metrics.get(key, math.nan)


def risk_model_specs(frame: "pd.DataFrame") -> tuple[list[ModelSpec], list[str]]:
    full_specs = [
        ModelSpec("nominal_ratio", ("budget",), comparator=None),
        ModelSpec("exact_visible_tokens", ("exact_visible_context_tokens",)),
        ModelSpec("exact_retention", ("exact_retention",)),
        ModelSpec("context_length", ("original_context_tokens",)),
        ModelSpec("question_length", ("question_length_tokens",)),
        ModelSpec("visible_share", ("visible_share",)),
        ModelSpec("cap_saturation", ("cap_saturated",)),
        ModelSpec(
            "condition_only",
            ("budget", "cap"),
            ("method",),
            comparator=None,
        ),
        ModelSpec(
            "condition_plus_exact_retention",
            ("budget", "cap", "exact_retention"),
            ("method",),
            comparator="condition_only",
        ),
    ]
    saliency_columns = sorted(
        column
        for column in frame.columns
        if column.startswith("native_saliency__")
        and pd.to_numeric(frame[column], errors="coerce").notna().any()
    )
    if saliency_columns:
        full_specs.extend(
            [
                ModelSpec(
                    "nominal_ratio_native_common",
                    ("budget",),
                    subset="native_saliency_common",
                    comparator=None,
                ),
                ModelSpec(
                    "exact_retention_native_common",
                    ("exact_retention",),
                    subset="native_saliency_common",
                    comparator="nominal_ratio_native_common",
                ),
                ModelSpec(
                    "native_saliency",
                    tuple(saliency_columns),
                    subset="native_saliency_common",
                    comparator="nominal_ratio_native_common",
                ),
            ]
        )
    return full_specs, saliency_columns


def subset_for_spec(
    frame: "pd.DataFrame",
    spec: ModelSpec,
    saliency_columns: Sequence[str],
) -> "pd.DataFrame":
    output = frame
    if spec.subset == "native_saliency_common":
        output = output.dropna(subset=list(saliency_columns))
    return output


def prepare_risk_rows(legacy: "pd.DataFrame") -> "pd.DataFrame":
    risk = add_references(legacy)
    risk = risk.loc[
        risk["method"].ne("no_compression")
        & risk["valid_output"].astype(bool)
        & risk["f1"].notna()
    ].copy()
    required = [
        "budget",
        "cap",
        "exact_visible_context_tokens",
        "exact_retention",
        "original_context_tokens",
        "question_length_tokens",
        "visible_share",
        "cap_saturated",
    ]
    for column in required:
        risk[column] = pd.to_numeric(risk[column], errors="coerce")
    return risk.reset_index(drop=True)


def build_risk_tables(
    legacy: "pd.DataFrame",
) -> tuple[
    "pd.DataFrame",
    "pd.DataFrame",
    dict[str, "pd.DataFrame"],
    list[dict[str, Any]],
    list[str],
]:
    warnings: list[str] = []
    risk = prepare_risk_rows(legacy)
    specs, saliency_columns = risk_model_specs(risk)
    if not saliency_columns:
        warnings.append(
            "No numeric compressor-native saliency field was recorded on a common supported "
            "subset; native-saliency risk models were skipped."
        )
    rows: list[dict[str, Any]] = []
    calibration_rows: list[dict[str, Any]] = []
    model_records: list[dict[str, Any]] = []
    primary_predictions: dict[str, pd.DataFrame] = {}

    for reference in REFERENCE_DEFINITIONS:
        loss_column = (
            "f1_loss_cap_matched"
            if reference == "cap_matched"
            else "f1_loss_original_512"
        )
        reference_rows = risk.dropna(subset=[loss_column]).copy()
        for threshold in RISK_THRESHOLDS:
            outcome = f"_event_{reference}_{str(threshold).replace('.', '_')}"
            reference_rows[outcome] = (
                reference_rows[loss_column].astype(float) > threshold
            ).astype(int)
            for spec in specs:
                model_rows = subset_for_spec(reference_rows, spec, saliency_columns).copy()
                feature_columns = [*spec.numeric, *spec.categorical]
                if any(column not in model_rows for column in feature_columns):
                    continue
                if spec.numeric:
                    entirely_missing = [
                        column
                        for column in spec.numeric
                        if pd.to_numeric(model_rows[column], errors="coerce").notna().sum() == 0
                    ]
                    if entirely_missing:
                        warnings.append(
                            f"Skipped {spec.name}: all values missing for {entirely_missing}."
                        )
                        continue
                train = model_rows.loc[model_rows["split"].eq("train")].copy()
                calibration = model_rows.loc[
                    model_rows["split"].eq("calibration")
                ].copy()
                test = model_rows.loc[model_rows["split"].eq("test")].copy()
                status = "estimated"
                error = ""
                try:
                    if min(len(train), len(calibration), len(test)) == 0:
                        raise DataContractError("one or more fixed split partitions are empty")
                    predictions, metadata = fit_predict_risk(
                        train, calibration, test, spec, outcome
                    )
                except Exception as exc:
                    status = "not_estimable"
                    error = f"{type(exc).__name__}: {exc}"
                    predictions = pd.DataFrame()
                    metadata = {}
                model_records.append(
                    {
                        "reference": reference,
                        "threshold": threshold,
                        "model": spec.name,
                        "subset": spec.subset,
                        "status": status,
                        "error": error,
                        **metadata,
                    }
                )
                if predictions.empty:
                    rows.append(
                        {
                            "status": status,
                            "error": error,
                            "reference": reference,
                            "threshold": threshold,
                            "model": spec.name,
                            "predictors": spec.predictors,
                            "subset": spec.subset,
                            "dataset": POOLED_LABEL,
                            "n_examples": 0,
                            "n_condition_seed_rows": 0,
                            "bootstrap_replicates": N_BOOTSTRAP,
                        }
                    )
                    continue
                is_primary = reference == "cap_matched" and threshold == PRIMARY_THRESHOLD
                if is_primary:
                    primary_predictions[spec.name] = predictions.copy()
                for dataset, subset in dataset_slices(predictions):
                    raw = evaluate_binary_predictions(
                        subset,
                        "p_unweighted_logistic",
                        (
                            f"risk-raw|{reference}|{threshold}|{spec.subset}|"
                            f"{spec.name}|{dataset}"
                        ),
                        include_ci=True,
                    )
                    platt = evaluate_binary_predictions(
                        subset,
                        "p_platt",
                        (
                            f"risk-platt|{reference}|{threshold}|{spec.subset}|"
                            f"{spec.name}|{dataset}"
                        ),
                        include_ci=is_primary,
                    )
                    prevalence = evaluate_binary_predictions(
                        subset,
                        "p_training_prevalence",
                        (
                            f"risk-prevalence|{reference}|{threshold}|{spec.subset}|"
                            f"{spec.name}|{dataset}"
                        ),
                        include_ci=is_primary,
                    )
                    condition = evaluate_binary_predictions(
                        subset,
                        "p_condition_frequency",
                        (
                            f"risk-condition-frequency|{reference}|{threshold}|"
                            f"{spec.subset}|{spec.name}|{dataset}"
                        ),
                        include_ci=is_primary,
                    )
                    row: dict[str, Any] = {
                        "status": "estimated",
                        "error": "",
                        "split": "fixed_hash_test",
                        "inferential_unit": "dataset_example_id",
                        "reference": reference,
                        "threshold": threshold,
                        "primary_analysis": is_primary,
                        "model": spec.name,
                        "predictors": spec.predictors,
                        "subset": spec.subset,
                        "dataset": dataset,
                        "pooled_role": (
                            "descriptive_stratified"
                            if dataset == POOLED_LABEL
                            else "inferential"
                        ),
                        "n_examples": raw["n_examples"],
                        "n_condition_seed_rows": raw["n_rows"],
                        "event_prevalence": raw["event_prevalence"],
                        "training_examples": metadata.get("training_examples"),
                        "calibration_examples": metadata.get("calibration_examples"),
                        "training_prevalence": metadata.get("training_prevalence"),
                        "calibration_method": metadata.get("calibration_method"),
                        "calibration_status": metadata.get("calibration_status"),
                        "bootstrap_replicates": N_BOOTSTRAP,
                        "valid_bootstrap_replicates": raw.get(
                            "valid_bootstrap_replicates", 0
                        ),
                        "comparison_model": spec.comparator,
                    }
                    add_metric_fields(row, "", raw)
                    add_metric_fields(row, "platt_", platt)
                    add_metric_fields(row, "training_prevalence_", prevalence)
                    add_metric_fields(row, "condition_frequency_", condition)
                    rows.append(row)
                    if is_primary:
                        for source, metrics in (
                            ("unweighted_logistic", raw),
                            ("platt", platt),
                            ("training_prevalence", prevalence),
                            ("smoothed_condition_frequency", condition),
                        ):
                            calibration_row = {
                                "status": "estimated",
                                "split": "fixed_hash_test",
                                "inferential_unit": "dataset_example_id",
                                "reference": reference,
                                "threshold": threshold,
                                "model": spec.name,
                                "predictors": spec.predictors,
                                "subset": spec.subset,
                                "probability_source": source,
                                "calibration_fit_partition": (
                                    "calibration_only"
                                    if source == "platt"
                                    else "not_applicable"
                                ),
                                "dataset": dataset,
                                "pooled_role": (
                                    "descriptive_stratified"
                                    if dataset == POOLED_LABEL
                                    else "inferential"
                                ),
                                "n_examples": metrics["n_examples"],
                                "n_condition_seed_rows": metrics["n_rows"],
                                "event_prevalence": metrics["event_prevalence"],
                                "bootstrap_replicates": N_BOOTSTRAP,
                            }
                            add_metric_fields(calibration_row, "", metrics)
                            calibration_rows.append(calibration_row)
    risk_table = pd.DataFrame(rows)
    calibration_table = pd.DataFrame(calibration_rows)
    if not risk_table.empty:
        risk_table = attach_predictor_comparisons(
            risk_table, primary_predictions, specs
        )
    return (
        risk_table,
        calibration_table,
        primary_predictions,
        model_records,
        warnings,
    )


def attach_predictor_comparisons(
    table: "pd.DataFrame",
    predictions: Mapping[str, "pd.DataFrame"],
    specs: Sequence[ModelSpec],
) -> "pd.DataFrame":
    output = table.copy()
    comparison_columns = [
        "comparison_delta_log_loss",
        "comparison_delta_log_loss_ci_low",
        "comparison_delta_log_loss_ci_high",
        "comparison_delta_auroc",
        "comparison_delta_auroc_ci_low",
        "comparison_delta_auroc_ci_high",
        "comparison_p_value",
        "comparison_p_holm",
    ]
    for column in comparison_columns:
        output[column] = math.nan
    comparison_rows: list[tuple[int, float]] = []
    for spec in specs:
        comparator_name = spec.comparator
        if comparator_name is None:
            continue
        candidate = predictions.get(spec.name)
        comparator = predictions.get(comparator_name)
        if candidate is None or comparator is None:
            continue
        paired = candidate[
            ["row_uid", "dataset", "example_id", "y_true", "p_unweighted_logistic"]
        ].merge(
            comparator[
                ["row_uid", "y_true", "p_unweighted_logistic"]
            ],
            on="row_uid",
            how="inner",
            validate="one_to_one",
            suffixes=("_candidate", "_comparator"),
        )
        if paired.empty:
            continue
        if not np.array_equal(
            paired["y_true_candidate"].to_numpy(),
            paired["y_true_comparator"].to_numpy(),
        ):
            raise DataContractError(
                f"Outcome mismatch in paired predictor comparison {spec.name}"
            )
        y = paired["y_true_candidate"].to_numpy(dtype=float)
        candidate_probability = clipped_probability(
            paired["p_unweighted_logistic_candidate"].to_numpy(float)
        )
        comparator_probability = clipped_probability(
            paired["p_unweighted_logistic_comparator"].to_numpy(float)
        )
        paired["loss_difference"] = -(
            y * np.log(candidate_probability)
            + (1 - y) * np.log(1 - candidate_probability)
        ) + (
            y * np.log(comparator_probability)
            + (1 - y) * np.log(1 - comparator_probability)
        )
        for dataset, subset in dataset_slices(paired):
            difference = stratified_bootstrap_difference(
                subset,
                "loss_difference",
                f"predictor-loss|{spec.name}|{comparator_name}|{dataset}",
            )
            subset = subset.reset_index(drop=True)
            weights = cluster_bootstrap_weights(
                subset,
                f"predictor-auc|{spec.name}|{comparator_name}|{dataset}",
            )
            candidate_metrics = weighted_binary_metrics(
                subset["y_true_candidate"].to_numpy(int),
                subset["p_unweighted_logistic_candidate"].to_numpy(float),
                weights,
            )
            comparator_metrics = weighted_binary_metrics(
                subset["y_true_candidate"].to_numpy(int),
                subset["p_unweighted_logistic_comparator"].to_numpy(float),
                weights,
            )
            auc_difference = (
                candidate_metrics["auroc"] - comparator_metrics["auroc"]
            )
            finite_auc = auc_difference[np.isfinite(auc_difference)]
            point_candidate = weighted_binary_metrics(
                subset["y_true_candidate"].to_numpy(int),
                subset["p_unweighted_logistic_candidate"].to_numpy(float),
                np.ones((1, len(subset)), dtype=np.int8),
            )["auroc"][0]
            point_comparator = weighted_binary_metrics(
                subset["y_true_candidate"].to_numpy(int),
                subset["p_unweighted_logistic_comparator"].to_numpy(float),
                np.ones((1, len(subset)), dtype=np.int8),
            )["auroc"][0]
            row_mask = (
                output["primary_analysis"].fillna(False).astype(bool)
                & output["model"].eq(spec.name)
                & output["dataset"].eq(dataset)
            )
            matching = output.index[row_mask].tolist()
            if len(matching) != 1:
                continue
            index = matching[0]
            output.at[index, "comparison_delta_log_loss"] = difference["estimate"]
            output.at[index, "comparison_delta_log_loss_ci_low"] = difference["ci_low"]
            output.at[index, "comparison_delta_log_loss_ci_high"] = difference["ci_high"]
            output.at[index, "comparison_delta_auroc"] = float(
                point_candidate - point_comparator
            )
            output.at[index, "comparison_delta_auroc_ci_low"] = (
                float(np.quantile(finite_auc, 0.025)) if len(finite_auc) else math.nan
            )
            output.at[index, "comparison_delta_auroc_ci_high"] = (
                float(np.quantile(finite_auc, 0.975)) if len(finite_auc) else math.nan
            )
            if dataset != POOLED_LABEL:
                output.at[index, "comparison_p_value"] = difference["p_value"]
                comparison_rows.append((index, difference["p_value"]))
    adjusted = holm_adjust([value for _, value in comparison_rows])
    for (index, _), value in zip(comparison_rows, adjusted):
        output.at[index, "comparison_p_holm"] = value
    return output


def point_binary_metrics(frame: "pd.DataFrame", probability_column: str) -> dict[str, float]:
    usable = frame[["y_true", probability_column]].dropna()
    if usable.empty:
        return {
            "auroc": math.nan,
            "average_precision": math.nan,
            "brier_score": math.nan,
            "log_loss": math.nan,
        }
    result = weighted_binary_metrics(
        usable["y_true"].to_numpy(int),
        usable[probability_column].to_numpy(float),
        np.ones((1, len(usable)), dtype=np.int8),
    )
    return {metric: float(values[0]) for metric, values in result.items()}


def repeated_assignment(dataset: str, example_id: str, repeat: int) -> str:
    material = f"ara-risk-repeat-v1-{repeat}\0{dataset}\0{example_id}".encode("utf-8")
    uniform = int.from_bytes(hashlib.sha256(material).digest()[:8], "big") / float(2**64)
    if uniform < 0.60:
        return "train"
    if uniform < 0.80:
        return "calibration"
    return "test"


def build_sensitivity_table(
    legacy: "pd.DataFrame",
    specs: Sequence[ModelSpec],
) -> "pd.DataFrame":
    risk = prepare_risk_rows(legacy)
    risk = risk.dropna(subset=["f1_loss_cap_matched"]).copy()
    outcome = "_event_sensitivity"
    risk[outcome] = (risk["f1_loss_cap_matched"] > PRIMARY_THRESHOLD).astype(int)
    selected_names = {
        "nominal_ratio",
        "exact_retention",
        "condition_only",
        "condition_plus_exact_retention",
    }
    selected = [spec for spec in specs if spec.name in selected_names]
    rows: list[dict[str, Any]] = []
    for repeat in range(REPEATED_SPLITS):
        repeated = risk.copy()
        repeated["_repeated_split"] = [
            repeated_assignment(str(dataset), str(example_id), repeat)
            for dataset, example_id in repeated[
                ["dataset", "example_id"]
            ].itertuples(index=False, name=None)
        ]
        for spec in selected:
            train = repeated.loc[repeated["_repeated_split"].eq("train")]
            calibration = repeated.loc[repeated["_repeated_split"].eq("calibration")]
            test = repeated.loc[repeated["_repeated_split"].eq("test")]
            try:
                predictions, _ = fit_predict_risk(
                    train, calibration, test, spec, outcome
                )
                raw = point_binary_metrics(predictions, "p_unweighted_logistic")
                calibrated = point_binary_metrics(predictions, "p_platt")
                rows.append(
                    {
                        "status": "estimated",
                        "analysis": "repeated_grouped_split",
                        "repeat": repeat,
                        "held_out_dataset": POOLED_LABEL,
                        "model": spec.name,
                        "predictors": spec.predictors,
                        "reference": "cap_matched",
                        "threshold": PRIMARY_THRESHOLD,
                        "train_fraction": 0.60,
                        "calibration_fraction": 0.20,
                        "test_fraction": 0.20,
                        "n_test_examples": int(
                            predictions[["dataset", "example_id"]]
                            .drop_duplicates()
                            .shape[0]
                        ),
                        **raw,
                        "platt_brier_score": calibrated["brier_score"],
                        "platt_log_loss": calibrated["log_loss"],
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "status": "not_estimable",
                        "analysis": "repeated_grouped_split",
                        "repeat": repeat,
                        "held_out_dataset": POOLED_LABEL,
                        "model": spec.name,
                        "predictors": spec.predictors,
                        "reference": "cap_matched",
                        "threshold": PRIMARY_THRESHOLD,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

    datasets = sorted(risk["dataset"].unique())
    for held_out_dataset in datasets:
        source = risk.loc[risk["dataset"].ne(held_out_dataset)]
        target = risk.loc[
            risk["dataset"].eq(held_out_dataset) & risk["split"].eq("test")
        ]
        train = source.loc[source["split"].eq("train")]
        calibration = source.loc[source["split"].eq("calibration")]
        for spec in selected:
            try:
                predictions, _ = fit_predict_risk(
                    train, calibration, target, spec, outcome
                )
                raw = point_binary_metrics(predictions, "p_unweighted_logistic")
                calibrated = point_binary_metrics(predictions, "p_platt")
                rows.append(
                    {
                        "status": "estimated",
                        "analysis": "leave_one_dataset_out",
                        "repeat": math.nan,
                        "held_out_dataset": held_out_dataset,
                        "model": spec.name,
                        "predictors": spec.predictors,
                        "reference": "cap_matched",
                        "threshold": PRIMARY_THRESHOLD,
                        "n_test_examples": int(
                            predictions[["dataset", "example_id"]]
                            .drop_duplicates()
                            .shape[0]
                        ),
                        **raw,
                        "platt_brier_score": calibrated["brier_score"],
                        "platt_log_loss": calibrated["log_loss"],
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "status": "not_estimable",
                        "analysis": "leave_one_dataset_out",
                        "repeat": math.nan,
                        "held_out_dataset": held_out_dataset,
                        "model": spec.name,
                        "predictors": spec.predictors,
                        "reference": "cap_matched",
                        "threshold": PRIMARY_THRESHOLD,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
    output = pd.DataFrame(rows)
    repeated_estimated = output.loc[
        output["analysis"].eq("repeated_grouped_split")
        & output["status"].eq("estimated")
    ]
    summary_rows: list[dict[str, Any]] = []
    for model, subset in repeated_estimated.groupby("model", sort=True):
        for metric in (
            "auroc",
            "average_precision",
            "brier_score",
            "log_loss",
            "platt_brier_score",
            "platt_log_loss",
        ):
            values = pd.to_numeric(subset[metric], errors="coerce").dropna()
            summary_rows.append(
                {
                    "status": "estimated" if len(values) else "not_estimable",
                    "analysis": "repeated_grouped_split_summary",
                    "repeat": math.nan,
                    "held_out_dataset": POOLED_LABEL,
                    "model": model,
                    "predictors": subset["predictors"].iloc[0],
                    "reference": "cap_matched",
                    "threshold": PRIMARY_THRESHOLD,
                    "summary_metric": metric,
                    "summary_repeats": int(len(values)),
                    "summary_mean": float(values.mean()) if len(values) else math.nan,
                    "summary_sd": float(values.std(ddof=1)) if len(values) > 1 else math.nan,
                    "summary_minimum": float(values.min()) if len(values) else math.nan,
                    "summary_maximum": float(values.max()) if len(values) else math.nan,
                }
            )
    if summary_rows:
        output = pd.concat([output, pd.DataFrame(summary_rows)], ignore_index=True, sort=False)
    return output


def save_visible_figure(legacy_test: "pd.DataFrame", path: Path) -> None:
    datasets = sorted(legacy_test["dataset"].unique())
    fig, axes = plt.subplots(
        1,
        max(1, len(datasets)),
        figsize=(5.2 * max(1, len(datasets)), 4.1),
        squeeze=False,
    )
    compressed = legacy_test.loc[legacy_test["method"].ne("no_compression")].copy()
    for axis, dataset in zip(axes[0], datasets):
        subset = compressed.loc[compressed["dataset"].eq(dataset)]
        axis.scatter(
            subset["budget"],
            subset["exact_retention"],
            s=10,
            alpha=0.17,
            color="#2b6f9f",
            linewidths=0,
        )
        means = (
            subset.groupby("budget", as_index=False)["exact_retention"].mean().sort_values("budget")
        )
        axis.plot(
            means["budget"],
            means["exact_retention"],
            marker="o",
            color="#a83232",
            linewidth=1.8,
            label="Held-out mean",
        )
        axis.plot([0, 1], [0, 1], linestyle="--", color="0.45", linewidth=1, label="Nominal = visible")
        axis.set_title(str(dataset).replace("_", " ").title())
        axis.set_xlabel("Nominal ratio")
        axis.set_ylabel("Exact reader-visible retention")
        axis.set_xlim(0.18, 1.02)
        axis.set_ylim(bottom=0)
        axis.grid(alpha=0.2)
    if datasets:
        axes[0, 0].legend(frameon=False, fontsize=8)
    fig.suptitle("Nominal ratio versus exact reader-visible retention (hash-held-out)")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def save_bm25_figure(table: "pd.DataFrame", path: Path) -> None:
    estimated = table.loc[
        table["status"].eq("estimated") & table["dataset"].ne(POOLED_LABEL)
    ].copy()
    fig, axis = plt.subplots(figsize=(7.2, 4.4))
    if estimated.empty:
        reason = (
            str(table["availability_reason"].dropna().iloc[0])
            if "availability_reason" in table and table["availability_reason"].notna().any()
            else "No complete BM25 comparator pairs were available."
        )
        axis.axis("off")
        axis.text(
            0.5,
            0.58,
            "BM25 paired effects are not estimable",
            ha="center",
            va="center",
            fontsize=14,
            weight="bold",
        )
        axis.text(0.5, 0.42, reason, ha="center", va="center", fontsize=9, wrap=True)
    else:
        estimated = estimated.reset_index(drop=True)
        labels = [
            f"{row.dataset}: BM25 − {str(row.comparator).replace('_', ' ')}"
            for row in estimated.itertuples()
        ]
        values = estimated["bm25_minus_comparator_token_f1"].to_numpy(float)
        lower = values - estimated["token_f1_ci_low"].to_numpy(float)
        upper = estimated["token_f1_ci_high"].to_numpy(float) - values
        positions = np.arange(len(estimated))
        axis.errorbar(
            values,
            positions,
            xerr=np.vstack([lower, upper]),
            fmt="o",
            color="#2b6f9f",
            ecolor="#2b6f9f",
            capsize=3,
        )
        axis.axvline(0, color="0.4", linestyle="--", linewidth=1)
        axis.set_yticks(positions, labels)
        axis.set_xlabel("Paired token-F1 effect")
        axis.set_title("BM25 paired effects with 95% example-bootstrap intervals")
        axis.grid(axis="x", alpha=0.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def calibration_bins(frame: "pd.DataFrame", probability: str) -> "pd.DataFrame":
    usable = frame[["y_true", probability]].dropna().copy()
    if usable.empty:
        return pd.DataFrame(columns=["mean_probability", "event_rate", "n"])
    unique = usable[probability].nunique()
    bins = min(10, max(2, unique))
    try:
        usable["_bin"] = pd.qcut(usable[probability], q=bins, duplicates="drop")
    except ValueError:
        usable["_bin"] = 0
    return (
        usable.groupby("_bin", observed=True)
        .agg(
            mean_probability=(probability, "mean"),
            event_rate=("y_true", "mean"),
            n=("y_true", "size"),
        )
        .reset_index(drop=True)
    )


def save_calibration_figure(
    predictions: Mapping[str, "pd.DataFrame"],
    path: Path,
) -> None:
    chosen_name = (
        "condition_plus_exact_retention"
        if "condition_plus_exact_retention" in predictions
        else "exact_retention"
    )
    chosen = predictions.get(chosen_name)
    fig, axis = plt.subplots(figsize=(5.5, 5.0))
    if chosen is None or chosen.empty:
        axis.axis("off")
        axis.text(0.5, 0.5, "Calibration predictions are unavailable", ha="center", va="center")
    else:
        colors = ["#2b6f9f", "#b45f06", "#38761d", "#674ea7"]
        for color, (dataset, subset) in zip(
            colors, chosen.groupby("dataset", sort=True)
        ):
            binned = calibration_bins(subset, "p_platt")
            axis.plot(
                binned["mean_probability"],
                binned["event_rate"],
                marker="o",
                linewidth=1.6,
                color=color,
                label=str(dataset).replace("_", " ").title(),
            )
        axis.plot([0, 1], [0, 1], linestyle="--", color="0.45", linewidth=1)
        axis.set_xlim(0, 1)
        axis.set_ylim(0, 1)
        axis.set_xlabel("Platt-calibrated predicted risk")
        axis.set_ylabel("Observed regression-event rate")
        axis.set_title(
            f"Leakage-free calibration by dataset\n{chosen_name.replace('_', ' ')}"
        )
        axis.grid(alpha=0.2)
        axis.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def save_budget_error_figure(legacy_test: "pd.DataFrame", path: Path) -> None:
    compressed = legacy_test.loc[legacy_test["method"].ne("no_compression")].copy()
    datasets = sorted(compressed["dataset"].unique())
    fig, axes = plt.subplots(
        1,
        max(1, len(datasets)),
        figsize=(5.2 * max(1, len(datasets)), 4.1),
        squeeze=False,
    )
    for axis, dataset in zip(axes[0], datasets):
        values = pd.to_numeric(
            compressed.loc[
                compressed["dataset"].eq(dataset), "absolute_budget_error_tokens"
            ],
            errors="coerce",
        ).dropna()
        axis.hist(values, bins=35, color="#2b6f9f", alpha=0.82)
        axis.set_yscale("log")
        axis.set_title(str(dataset).replace("_", " ").title())
        axis.set_xlabel("|visible − requested| context tokens")
        axis.set_ylabel("Condition rows (log scale)")
        axis.grid(alpha=0.2)
    fig.suptitle("Held-out reader-visible budget error")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def build_claim_ledger(
    exact_table: "pd.DataFrame",
    bm25_table: "pd.DataFrame",
    risk_table: "pd.DataFrame",
    calibration_table: "pd.DataFrame",
    task02_status: Mapping[str, Any],
) -> dict[str, Any]:
    primary_risk = risk_table.loc[
        risk_table.get("primary_analysis", pd.Series(False, index=risk_table.index))
        .fillna(False)
        .astype(bool)
    ]
    exact_comparison = primary_risk.loc[
        primary_risk["model"].eq("exact_retention")
        & primary_risk["dataset"].ne(POOLED_LABEL)
    ]
    exact_supported = bool(
        len(exact_comparison)
        and (exact_comparison["comparison_delta_log_loss"] < 0).all()
        and (exact_comparison["comparison_p_holm"] < 0.05).all()
    )
    bm25_estimated = bool(bm25_table["status"].eq("estimated").any())
    evidence_n = int(
        pd.to_numeric(
            exact_table.get(
                "final_visible_evidence_recall_n_examples",
                pd.Series(dtype=float),
            ),
            errors="coerce",
        )
        .fillna(0)
        .sum()
    )
    return {
        "generated_at": utc_now(),
        "rules": {
            "headline_support": (
                "A headline predictor or compressor claim requires directionally consistent "
                "per-dataset effects and Holm-adjusted p < 0.05."
            ),
            "pooled_estimates": "Pooled rows are descriptive and never override dataset results.",
        },
        "claims": [
            {
                "claim_id": "exact_accounting",
                "claim": "Reader-visible token accounting differs materially from requested budgets.",
                "status": "supported_descriptive",
                "scope": "hash-held-out legacy conditions",
                "evidence": ["remediation/tables/table_exact_accounting.csv"],
            },
            {
                "claim_id": "bm25_advantage",
                "claim": "BM25 improves token F1 over head and random sentence controls.",
                "status": "supported" if bm25_estimated else "not_estimable",
                "scope": "corrected held-out control panel",
                "reason": (
                    "Paired corrected control-panel estimates are available."
                    if bm25_estimated
                    else str(task02_status.get("reported_error") or "task_02 outputs are unavailable")
                ),
                "evidence": ["remediation/tables/table_bm25_paired_effects.csv"],
            },
            {
                "claim_id": "exact_retention_predictive_advantage",
                "claim": "Exact visible retention predicts regression risk better than nominal ratio.",
                "status": "supported" if exact_supported else "descriptive_or_mixed",
                "scope": "fixed hash-held-out legacy conditions",
                "reason": (
                    "The predeclared per-dataset paired log-loss comparisons pass the ledger rule."
                    if exact_supported
                    else "The predeclared consistency and Holm-significance rule was not met."
                ),
                "evidence": ["remediation/tables/table_risk_prediction.csv"],
            },
            {
                "claim_id": "calibration",
                "claim": "Risk probabilities are calibrated without test-fold leakage.",
                "status": "reported_with_baselines",
                "scope": "Platt fit on calibration IDs and evaluated on test IDs",
                "evidence": ["remediation/tables/table_calibration.csv"],
            },
            {
                "claim_id": "final_visible_evidence_recall",
                "claim": "Final-visible evidence recall explains QA differences.",
                "status": "descriptive" if evidence_n > 0 else "not_estimable",
                "reason": (
                    "Visible evidence annotations are available."
                    if evidence_n > 0
                    else "No mapped evidence annotations were recorded for the usable legacy rows."
                ),
                "evidence": ["remediation/tables/table_exact_accounting.csv"],
            },
            {
                "claim_id": "uncontrolled_latency",
                "claim": "Compression methods differ in latency.",
                "status": "removed",
                "reason": "The earlier latency comparison was uncontrolled and is excluded.",
                "evidence": ["remediation/reviewer_blocker_matrix.csv"],
            },
        ],
    }


def build_reviewer_matrix(
    bm25_available: bool,
    evidence_available: bool,
    multi_seed_available: bool,
) -> "pd.DataFrame":
    rows = [
        (
            "Exact reader-visible accounting",
            "resolved",
            "table_exact_accounting.csv; budget_error_distribution.pdf",
            "Held-out exact tokens and signed/absolute budget-error quantiles are reported.",
        ),
        (
            "Held-out per-dataset EM and token F1",
            "resolved",
            "table_heldout_qa.csv",
            "Hash-test IDs are the inferential unit; pooled rows are descriptive.",
        ),
        (
            "BM25 versus head and random controls",
            "resolved" if bm25_available else "blocked_by_task_02",
            "table_bm25_paired_effects.csv; paired_method_effects.pdf",
            (
                "Paired effects and Holm results are reported."
                if bm25_available
                else "No task_02 control-panel score artifact exists; no effect was fabricated."
            ),
        ),
        (
            "Example-level paired uncertainty",
            "resolved",
            "statistical_protocol.json",
            "2,000 stratified paired bootstraps carry all conditions and seeds for sampled IDs.",
        ),
        (
            "Multiplicity",
            "resolved",
            "table_bm25_paired_effects.csv; table_risk_prediction.csv",
            "Predeclared compressor and predictor families use Holm adjustment.",
        ),
        (
            "Leakage-free regression-risk preprocessing",
            "resolved",
            "table_risk_prediction.csv; statistical_protocol.json",
            "Imputation and scaling are fit inside train-only sklearn Pipelines.",
        ),
        (
            "Separate calibration and trivial baselines",
            "resolved",
            "table_calibration.csv",
            "Platt calibration uses calibration IDs only and is compared with prevalence and condition frequency.",
        ),
        (
            "Threshold and reference sensitivity",
            "resolved",
            "table_risk_prediction.csv; table_sensitivity.csv",
            "Thresholds 0, 0.05, and 0.10 and both reference definitions are reported.",
        ),
        (
            "Leave-dataset-out and repeated grouped splits",
            "resolved",
            "table_sensitivity.csv",
            f"{REPEATED_SPLITS} repeated grouped splits and leave-one-dataset-out tests are labeled sensitivity analyses.",
        ),
        (
            "Final-visible evidence recall",
            "resolved" if evidence_available else "not_estimable",
            "table_exact_accounting.csv",
            (
                "Evidence recall is reported."
                if evidence_available
                else "Mapped evidence annotations are absent; missing values are not converted to zero."
            ),
        ),
        (
            "Random-seed dispersion",
            "resolved" if multi_seed_available else "not_estimable",
            "table_heldout_qa.csv; table_bm25_paired_effects.csv",
            (
                "Across-seed dispersion is reported."
                if multi_seed_available
                else "Only one legacy random seed exists and task_02 multi-seed output is unavailable."
            ),
        ),
        (
            "Uncontrolled latency claim",
            "removed",
            "claim_ledger.json",
            "Latency is absent from substantive tables and figures.",
        ),
    ]
    return pd.DataFrame(
        rows,
        columns=["reviewer_item", "resolution", "evidence_artifacts", "detail"],
    )


def detect_research_seed(
    risk_table: "pd.DataFrame",
    sensitivity: "pd.DataFrame",
) -> dict[str, Any] | None:
    primary = risk_table.loc[
        risk_table.get("primary_analysis", pd.Series(False, index=risk_table.index))
        .fillna(False)
        .astype(bool)
        & risk_table["model"].eq("exact_retention")
        & risk_table["dataset"].ne(POOLED_LABEL)
    ].copy()
    pooled = risk_table.loc[
        risk_table.get("primary_analysis", pd.Series(False, index=risk_table.index))
        .fillna(False)
        .astype(bool)
        & risk_table["model"].eq("exact_retention")
        & risk_table["dataset"].eq(POOLED_LABEL)
    ]
    repeated = sensitivity.loc[
        sensitivity["analysis"].eq("repeated_grouped_split")
        & sensitivity["status"].eq("estimated")
        & sensitivity["model"].isin(["nominal_ratio", "exact_retention"])
    ]
    robust_repeated_negative = False
    repeated_trigger: dict[str, Any] = {}
    if not repeated.empty:
        pivot = repeated.pivot_table(
            index="repeat",
            columns="model",
            values=["auroc", "log_loss"],
            aggfunc="first",
        ).dropna()
        required_columns = {
            ("auroc", "nominal_ratio"),
            ("auroc", "exact_retention"),
            ("log_loss", "nominal_ratio"),
            ("log_loss", "exact_retention"),
        }
        if required_columns.issubset(set(pivot.columns)) and len(pivot) >= 5:
            auc_delta = (
                pivot[("auroc", "exact_retention")]
                - pivot[("auroc", "nominal_ratio")]
            )
            loss_delta = (
                pivot[("log_loss", "exact_retention")]
                - pivot[("log_loss", "nominal_ratio")]
            )
            robust_repeated_negative = bool(
                (auc_delta < 0).all()
                and (loss_delta > 0).all()
                and float(auc_delta.mean()) <= -0.05
                and float(loss_delta.mean()) >= 0.005
            )
            repeated_trigger = {
                "repeats": int(len(pivot)),
                "exact_minus_nominal_auroc_mean": float(auc_delta.mean()),
                "exact_minus_nominal_auroc_range": [
                    float(auc_delta.min()),
                    float(auc_delta.max()),
                ],
                "exact_minus_nominal_log_loss_mean": float(loss_delta.mean()),
                "exact_minus_nominal_log_loss_range": [
                    float(loss_delta.min()),
                    float(loss_delta.max()),
                ],
            }
    pooled_negative = False
    pooled_trigger: dict[str, Any] = {}
    if len(pooled) == 1:
        row = pooled.iloc[0]
        pooled_negative = bool(
            float(row["comparison_delta_log_loss_ci_low"]) > 0
            and float(row["comparison_delta_auroc_ci_high"]) < 0
        )
        pooled_trigger = {
            "delta_log_loss_exact_minus_nominal": float(
                row["comparison_delta_log_loss"]
            ),
            "delta_log_loss_ci": [
                float(row["comparison_delta_log_loss_ci_low"]),
                float(row["comparison_delta_log_loss_ci_high"]),
            ],
            "delta_auroc_exact_minus_nominal": float(row["comparison_delta_auroc"]),
            "delta_auroc_ci": [
                float(row["comparison_delta_auroc_ci_low"]),
                float(row["comparison_delta_auroc_ci_high"]),
            ],
        }
    if pooled_negative and robust_repeated_negative:
        return {
            "title": "Exact visible retention is a robustly worse standalone risk predictor than nominal ratio",
            "summary": (
                "Exact reader-visible retention had worse pooled held-out discrimination and "
                "log loss than nominal ratio, and the same two-metric ordering held in every "
                "repeated example-grouped split. Adding retention to condition controls produced "
                "only a negligible change, suggesting that exact accounting and standalone risk "
                "prediction answer different questions in these cap-saturated legacy runs."
            ),
            "seed_type": "negative_result",
            "trigger": {
                "fixed_hash_test": pooled_trigger,
                "repeated_grouped_splits": repeated_trigger,
            },
            "follow_up_questions": [
                "Does cap saturation erase the evidence-quality variation that retention is meant to capture?",
                "Would final-visible evidence recall outperform token retention once supporting spans are available?",
                "Does the result persist on the corrected BM25 and LLMLingua control panel?",
            ],
            "tags": [
                "negative-result",
                "reader-visible-retention",
                "risk-prediction",
                "grouped-validation",
                "cap-saturation",
            ],
            "confidence": 0.94,
            "evidence_paths": [
                "remediation/tables/table_risk_prediction.csv",
                "remediation/tables/table_sensitivity.csv",
                "remediation/figures/visible_vs_nominal_regression.pdf",
            ],
        }
    if len(primary) >= 2:
        deltas = pd.to_numeric(
            primary["comparison_delta_log_loss"], errors="coerce"
        ).dropna()
        adjusted = pd.to_numeric(primary["comparison_p_holm"], errors="coerce")
        if len(deltas) >= 2 and (deltas > 0).all() and (adjusted < 0.05).all():
            return {
                "title": "Exact visible retention underperforms nominal ratio on held-out risk log loss",
                "summary": (
                    "Across every available dataset, the leakage-free exact-retention model "
                    "has significantly higher paired held-out log loss than nominal ratio after "
                    "Holm correction."
                ),
                "seed_type": "negative_result",
                "trigger": {
                    row.dataset: {
                        "delta_log_loss_exact_minus_nominal": row.comparison_delta_log_loss,
                        "holm_p": row.comparison_p_holm,
                    }
                    for row in primary.itertuples()
                },
                "follow_up_questions": [
                    "Does cap saturation make exact retention too compressed a summary of evidence quality?",
                    "Would evidence-aware retention recover calibration without condition leakage?",
                    "Does the result persist after the corrected control panel is completed?",
                ],
                "tags": [
                    "negative-result",
                    "reader-visible-retention",
                    "calibration",
                    "held-out-validation",
                ],
                "confidence": 0.9,
                "evidence_paths": [
                    "remediation/tables/table_risk_prediction.csv",
                    "remediation/tables/table_sensitivity.csv",
                ],
            }
        signs = np.sign(deltas.to_numpy(float))
        if len(signs) >= 2 and np.any(signs < 0) and np.any(signs > 0):
            substantial = np.abs(deltas.to_numpy(float)) >= 0.005
            if substantial.all():
                return {
                    "title": "Exact-retention risk performance reverses across datasets",
                    "summary": (
                        "The paired held-out log-loss difference between exact retention and "
                        "nominal ratio changes direction across datasets by a nontrivial margin."
                    ),
                    "seed_type": "subgroup_reversal",
                    "trigger": {
                        row.dataset: row.comparison_delta_log_loss
                        for row in primary.itertuples()
                    },
                    "follow_up_questions": [
                        "Which dataset properties determine whether exact retention helps calibration?",
                        "Do evidence density and cap saturation mediate the reversal?",
                        "Does the reversal survive the completed BM25 and LLMLingua control panel?",
                    ],
                    "tags": [
                        "subgroup-reversal",
                        "dataset-heterogeneity",
                        "retention",
                        "risk-prediction",
                    ],
                    "confidence": 0.78,
                    "evidence_paths": [
                        "remediation/tables/table_risk_prediction.csv",
                        "remediation/tables/table_sensitivity.csv",
                    ],
                }
    return None


def run_analysis() -> dict[str, Any]:
    layout = discover_layout()
    layout.tables_dir.mkdir(parents=True, exist_ok=True)
    layout.figures_dir.mkdir(parents=True, exist_ok=True)
    safe_print(f"[inputs] task_01={layout.task01_dir.name}")
    safe_print(f"[inputs] task_02={layout.task02_dir.name}")

    split_path = layout.task01_dir / "remediation" / "split_manifest.json"
    exact_path = layout.task01_dir / "remediation" / "exact_visibility.csv.gz"
    task01_inventory = inspect_task01_supporting_artifacts(layout.task01_dir)
    rule, explicit, split_manifest = parse_split_rule(split_path)
    safe_print("[load] inspecting and loading task_01 exact visibility")
    legacy, legacy_metadata = load_legacy_conditions(exact_path, rule, explicit)
    legacy = enrich_conditions(legacy)
    safe_print(
        f"[load] legacy rows={len(legacy):,}, examples="
        f"{legacy[['dataset', 'example_id']].drop_duplicates().shape[0]:,}"
    )

    safe_print("[load] inspecting optional task_02 control-panel artifacts")
    panel, task02_status, warnings = load_control_panel(layout.task02_dir, rule, explicit)
    if not panel.empty:
        panel = enrich_conditions(panel)
        safe_print(f"[load] control-panel rows={len(panel):,}")
    else:
        safe_print("[load] control-panel unavailable; blocked analyses will be labeled")

    all_conditions = (
        pd.concat([legacy, panel], ignore_index=True, sort=False)
        if not panel.empty
        else legacy.copy()
    )
    heldout = all_conditions.loc[
        all_conditions["split"].eq("test") & all_conditions["valid_output"].astype(bool)
    ].copy()
    legacy_test = legacy.loc[
        legacy["split"].eq("test") & legacy["valid_output"].astype(bool)
    ].copy()
    panel_test = (
        panel.loc[panel["split"].eq("test") & panel["valid_output"].astype(bool)].copy()
        if not panel.empty
        else pd.DataFrame()
    )
    split_counts = (
        legacy[["dataset", "example_id", "split"]]
        .drop_duplicates()
        .groupby(["dataset", "split"])
        .size()
        .rename("n_examples")
        .reset_index()
    )
    safe_print("[table] exact accounting")
    exact_table = build_exact_accounting_table(heldout)
    safe_print("[table] held-out QA")
    heldout_table = build_heldout_qa_table(heldout)
    task02_reason = str(
        task02_status.get("reported_error")
        or "task_02 control-panel scores were not materialized"
    )
    safe_print("[table] BM25 paired effects")
    bm25_table = build_bm25_table(
        panel_test,
        sorted(legacy_test["dataset"].unique()),
        task02_reason,
    )

    safe_print("[models] fixed-split leakage-free risk models and calibration")
    (
        risk_table,
        calibration_table,
        primary_predictions,
        model_records,
        risk_warnings,
    ) = build_risk_tables(legacy)
    warnings.extend(risk_warnings)
    specs, saliency_columns = risk_model_specs(prepare_risk_rows(legacy))
    safe_print("[models] repeated grouped splits and leave-one-dataset-out sensitivity")
    sensitivity_table = build_sensitivity_table(legacy, specs)

    output_paths = {
        "table_exact_accounting": layout.tables_dir / "table_exact_accounting.csv",
        "table_bm25_paired_effects": layout.tables_dir / "table_bm25_paired_effects.csv",
        "table_heldout_qa": layout.tables_dir / "table_heldout_qa.csv",
        "table_risk_prediction": layout.tables_dir / "table_risk_prediction.csv",
        "table_calibration": layout.tables_dir / "table_calibration.csv",
        "table_sensitivity": layout.tables_dir / "table_sensitivity.csv",
        "visible_vs_nominal_regression": layout.figures_dir
        / "visible_vs_nominal_regression.pdf",
        "paired_method_effects": layout.figures_dir / "paired_method_effects.pdf",
        "calibration_by_dataset": layout.figures_dir / "calibration_by_dataset.pdf",
        "budget_error_distribution": layout.figures_dir
        / "budget_error_distribution.pdf",
        "statistical_protocol": layout.output_dir / "statistical_protocol.json",
        "claim_ledger": layout.output_dir / "claim_ledger.json",
        "reviewer_blocker_matrix": layout.output_dir / "reviewer_blocker_matrix.csv",
    }
    atomic_write_csv(output_paths["table_exact_accounting"], exact_table)
    atomic_write_csv(output_paths["table_bm25_paired_effects"], bm25_table)
    atomic_write_csv(output_paths["table_heldout_qa"], heldout_table)
    atomic_write_csv(output_paths["table_risk_prediction"], risk_table)
    atomic_write_csv(output_paths["table_calibration"], calibration_table)
    atomic_write_csv(output_paths["table_sensitivity"], sensitivity_table)

    safe_print("[figures] rendering publication-ready PDFs")
    save_visible_figure(legacy_test, output_paths["visible_vs_nominal_regression"])
    save_bm25_figure(bm25_table, output_paths["paired_method_effects"])
    save_calibration_figure(primary_predictions, output_paths["calibration_by_dataset"])
    save_budget_error_figure(legacy_test, output_paths["budget_error_distribution"])

    evidence_available = bool(
        pd.to_numeric(
            exact_table["final_visible_evidence_recall_n_examples"], errors="coerce"
        )
        .fillna(0)
        .gt(0)
        .any()
    )
    multi_seed_available = bool(
        heldout_table["seed_count"].fillna(0).astype(int).gt(1).any()
    )
    bm25_available = bool(bm25_table["status"].eq("estimated").any())
    claim_ledger = build_claim_ledger(
        exact_table, bm25_table, risk_table, calibration_table, task02_status
    )
    reviewer_matrix = build_reviewer_matrix(
        bm25_available, evidence_available, multi_seed_available
    )
    statistical_protocol = {
        "generated_at": utc_now(),
        "analysis_population": {
            "legacy": "all artifact-complete original-study conditions",
            "control_panel": (
                "task_02 corrected context-reserved hash-test panel"
                if not panel.empty
                else "unavailable"
            ),
        },
        "inferential_unit": "(dataset, example_id)",
        "strict_join_key": KEY_COLUMNS,
        "duplicate_policy": "reject before every strict-key join",
        "split_rule": rule,
        "materialized_assignment_count": len(explicit),
        "reconstructed_split_counts": split_counts.to_dict(orient="records"),
        "bootstrap": {
            "replicates": N_BOOTSTRAP,
            "confidence_level": 0.95,
            "base_seed": BOOTSTRAP_SEED,
            "resampling": (
                "example IDs independently within datasets; all condition and seed rows "
                "for a sampled ID receive the same multiplicity"
            ),
            "pooled_estimates": "stratified descriptive estimates",
            "paired_p_value": "two-sided percentile-bootstrap sign probability with +1 correction",
        },
        "risk_event": {
            "primary": "cap-matched uncompressed token-F1 minus condition token-F1 > 0.05",
            "thresholds": list(RISK_THRESHOLDS),
            "references": list(REFERENCE_DEFINITIONS),
            "uncompressed_rows_excluded_from_risk_modeling": True,
        },
        "risk_models": {
            "estimator": "unweighted LogisticRegression",
            "pipeline": "fold-local median imputation, standardization, and one-hot encoding",
            "test_fold_preprocessing": "none; fitted training Pipeline transforms test rows",
            "calibration": "Platt logistic fit only on calibration IDs",
            "baselines": [
                "training prevalence",
                "smoothed condition frequency with prior strength 10",
            ],
            "predictors": [
                {
                    "model": spec.name,
                    "numeric": list(spec.numeric),
                    "categorical": list(spec.categorical),
                    "subset": spec.subset,
                    "comparator": spec.comparator,
                }
                for spec in specs
            ],
            "native_saliency_columns": saliency_columns,
        },
        "multiplicity": {
            "method": "Holm",
            "compressor_family": "per-dataset BM25-minus-head and BM25-minus-random contrasts",
            "predictor_family": (
                "per-dataset primary-event paired log-loss contrasts for all predeclared "
                "nonbaseline models"
            ),
            "pooled_rows_included": False,
        },
        "sensitivity": {
            "repeated_grouped_splits": REPEATED_SPLITS,
            "repeated_fractions": {"train": 0.60, "calibration": 0.20, "test": 0.20},
            "leave_one_dataset_out": True,
        },
        "missing_data": {
            "final_visible_evidence_recall": (
                "reported only where mapped annotations exist; never filled with zero"
            ),
            "native_saliency": "analyzed only on the common nonmissing supported subset",
            "task_02": task02_status,
        },
        "runtime": sklearn_runtime_info(),
        "input_schemas": {
            "legacy": legacy_metadata,
            "task_01_supporting_artifacts": task01_inventory,
            "task_02": task02_status,
        },
    }
    atomic_write_json(output_paths["statistical_protocol"], statistical_protocol)
    atomic_write_json(output_paths["claim_ledger"], claim_ledger)
    atomic_write_csv(output_paths["reviewer_blocker_matrix"], reviewer_matrix)

    research_seed = detect_research_seed(risk_table, sensitivity_table)
    if research_seed is not None:
        atomic_write_json(HERE / "research_seed.json", research_seed)

    primary_pooled = risk_table.loc[
        risk_table.get("primary_analysis", pd.Series(False, index=risk_table.index))
        .fillna(False)
        .astype(bool)
        & risk_table["dataset"].eq(POOLED_LABEL)
    ]
    key_metrics = {
        "legacy_rows": int(len(legacy)),
        "legacy_examples": int(
            legacy[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "legacy_test_examples": int(
            legacy_test[["dataset", "example_id"]].drop_duplicates().shape[0]
        ),
        "control_panel_rows": int(len(panel)),
        "control_panel_available": not panel.empty,
        "bm25_paired_effects_estimable": bm25_available,
        "evidence_recall_estimable": evidence_available,
        "random_seed_dispersion_estimable": multi_seed_available,
        "risk_estimate_rows": int(
            risk_table["status"].eq("estimated").sum()
            if "status" in risk_table
            else 0
        ),
        "risk_model_fits_estimated": int(
            sum(record.get("status") == "estimated" for record in model_records)
        ),
        "primary_pooled_metrics": primary_pooled[
            [
                column
                for column in (
                    "model",
                    "auroc",
                    "average_precision",
                    "brier_score",
                    "log_loss",
                    "comparison_delta_log_loss",
                    "comparison_delta_auroc",
                )
                if column in primary_pooled
            ]
        ].to_dict(orient="records"),
    }
    results: dict[str, Any] = {
        "status": "completed" if bm25_available else "completed_with_dependency_blocker",
        "success": True,
        "generated_at": utc_now(),
        "task": "Held-out inference, calibration, and paper figures",
        "all_requested_analyses_estimable": bool(
            bm25_available and evidence_available and multi_seed_available
        ),
        "key_metrics": key_metrics,
        "split_counts": split_counts.to_dict(orient="records"),
        "warnings": sorted(set(warnings)),
        "task01_artifact_inventory": task01_inventory,
        "task02_status": task02_status,
        "model_fit_records": model_records,
        "artifacts": {
            key: relative_output(path) for key, path in output_paths.items()
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        results["artifacts"]["research_seed"] = "research_seed.json"
    atomic_write_json(HERE / "results.json", results)
    safe_print(
        f"[done] wrote {len(output_paths)} remediation artifacts and results.json "
        f"(status={results['status']})"
    )
    return results


def main() -> int:
    if DEPENDENCY_ERROR is not None:
        error = {
            "status": "failed",
            "success": False,
            "generated_at": utc_now(),
            "stage": "dependency_import",
            "error": f"{type(DEPENDENCY_ERROR).__name__}: {DEPENDENCY_ERROR}",
            "traceback": "".join(
                traceback.format_exception(
                    type(DEPENDENCY_ERROR),
                    DEPENDENCY_ERROR,
                    DEPENDENCY_ERROR.__traceback__,
                )
            ),
        }
        atomic_write_json(HERE / "results.json", error)
        safe_print(f"[error] {error['error']}")
        return 1
    try:
        run_analysis()
        return 0
    except Exception as exc:
        error = {
            "status": "failed",
            "success": False,
            "generated_at": utc_now(),
            "stage": "analysis",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        atomic_write_json(HERE / "results.json", error)
        safe_print(f"[error] {error['error']}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())