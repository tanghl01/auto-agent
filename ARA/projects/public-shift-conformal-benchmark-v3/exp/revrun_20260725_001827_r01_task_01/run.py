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

import argparse
import csv
import gzip
import hashlib
import importlib.metadata
import inspect
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

try:
    import numpy as np
except Exception as exc:
    np = None
    NUMPY_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"
else:
    NUMPY_IMPORT_ERROR = None


SCRIPT_VERSION = "2.0.0"
ALPHA = 0.10
NOMINAL_COVERAGE = 0.90
BUDGETS = (0.005, 0.01, 0.02, 0.05, 0.10, 0.20)
N_REPLICATES = 100
EXPECTED_SHIFTS = 12
EXPECTED_SEEDS_PER_SHIFT = 5
EXPECTED_SHIFT_SEED_PAIRS = 60
MIN_SUBGROUP_N = 50

SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent

ALIASES: dict[str, tuple[str, ...]] = {
    "dataset": ("dataset", "dataset_name", "cohort", "cohort_name", "data_source"),
    "shift": ("shift", "shift_name", "shift_id", "deployment_shift", "condition"),
    "seed": ("seed", "model_seed", "random_seed", "split_seed", "run_seed"),
    "row_id": (
        "row_id",
        "rowid",
        "record_id",
        "sample_id",
        "example_id",
        "observation_id",
        "instance_id",
        "stable_row_id",
        "row_identifier",
        "record_identifier",
        "id",
    ),
    "role": (
        "role",
        "split_role",
        "partition_role",
        "partition",
        "split",
        "subset",
        "set_role",
    ),
    "label": (
        "label",
        "y",
        "y_true",
        "true_label",
        "target",
        "outcome",
        "class_label",
        "outcome_label",
    ),
    "setting": ("setting", "shift_setting", "evaluation_setting"),
    "candidate_label": (
        "candidate_label",
        "candidate_class",
        "label_candidate",
        "class_candidate",
    ),
    "prob_0": (
        "prob_0",
        "prob0",
        "p0",
        "proba_0",
        "probability_0",
        "class_0_probability",
        "class0_probability",
        "negative_probability",
        "prob_negative",
    ),
    "prob_1": (
        "prob_1",
        "prob1",
        "p1",
        "proba_1",
        "probability_1",
        "class_1_probability",
        "class1_probability",
        "positive_probability",
        "prob_positive",
        "predicted_probability",
        "predicted_positive_probability",
        "probability_positive",
        "positive_class_probability",
    ),
    "probability_value": (
        "candidate_probability",
        "class_probability",
        "probability",
        "predicted_probability_value",
    ),
    "score_0": (
        "score_0",
        "score0",
        "candidate_score_0",
        "candidate_label_score_0",
        "nonconformity_0",
        "nonconformity_score_0",
        "class_0_nonconformity",
        "nonconf_0",
    ),
    "score_1": (
        "score_1",
        "score1",
        "candidate_score_1",
        "candidate_label_score_1",
        "nonconformity_1",
        "nonconformity_score_1",
        "class_1_nonconformity",
        "nonconf_1",
    ),
    "score_value": (
        "candidate_nonconformity",
        "nonconformity_score",
        "candidate_score",
    ),
    "group_col": ("group_col", "shift_group_col", "defining_group_col"),
}

ROLE_ALIASES: dict[str, set[str]] = {
    "source_calibration": {
        "source_calibration",
        "source_calib",
        "source_cal",
        "calibration_source",
        "source_holdout_calibration",
        "source_validation",
    },
    "target_calibration_pool": {
        "target_calibration_pool",
        "target_cal_pool",
        "target_pool",
        "target_calibration",
        "calibration_target_pool",
    },
    "target_test": {
        "target_test",
        "test_target",
        "deployment_test",
        "target_evaluation",
        "target_holdout_test",
    },
}

IGNORED_ROLE_ALIASES = {
    "train",
    "training",
    "source_train",
    "source_training",
    "model_train",
    "model_training",
    "development",
    "dev",
}

PATH_KEYS = {
    "path",
    "file",
    "filename",
    "uri",
    "prediction_path",
    "predictions_path",
    "score_path",
    "scores_path",
    "split_path",
    "manifest_path",
    "labels_path",
    "subgroups_path",
    "registry_path",
}

SUPPORTED_SUFFIXES = {
    ".csv",
    ".csv.gz",
    ".json",
    ".jsonl",
    ".ndjson",
    ".npy",
    ".npz",
    ".parquet",
}

BASE_METRICS = (
    "coverage",
    "coverage_shortfall",
    "mean_set_size",
    "empty_set_rate",
    "singleton_rate",
    "full_set_rate",
    "class_0_coverage",
    "class_1_coverage",
    "class_coverage_gap",
    "min_subgroup_coverage",
    "max_subgroup_coverage",
    "max_subgroup_abs_deviation",
    "max_subgroup_coverage_gap",
    "auroc",
    "auprc",
    "prevalence",
    "n_target_test",
    "n_calibration",
    "qhat_0",
    "qhat_1",
)

DELTA_METRICS = (
    "coverage",
    "coverage_shortfall",
    "mean_set_size",
    "singleton_rate",
    "full_set_rate",
    "class_coverage_gap",
    "max_subgroup_coverage_gap",
)

DYNAMIC_METRIC_PREFIXES = (
    "risk_at_cov_",
    "coverage_",
    "threshold_",
    "delta_",
)


class AuditError(RuntimeError):
    def __init__(
        self,
        message: str,
        error_type: str = "audit_error",
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.details = dict(details or {})


@dataclass
class InputRef:
    path: Path
    source: str
    explicit: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    schema: dict[str, Any] = field(default_factory=dict)
    selected_reason: str = ""


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        return
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_name(value: Any) -> str:
    text = str(value).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def canonical_scalar(value: Any) -> str:
    if value is None:
        return ""
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return format(value, ".17g")
    text = str(value).strip()
    if not text or normalize_name(text) in {"nan", "none", "null", "na"}:
        return ""
    return text


def json_clean(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_clean(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if np is not None:
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            value = float(value)
        if isinstance(value, np.bool_):
            return bool(value)
        if isinstance(value, np.ndarray):
            return json_clean(value.tolist())
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
    return value


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(json_clean(payload), handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
    os.replace(temporary, path)


def ordered_columns(rows: Sequence[Mapping[str, Any]], preferred: Sequence[str]) -> list[str]:
    present: set[str] = set()
    for row in rows:
        present.update(map(str, row.keys()))
    output: list[str] = []
    for column in preferred:
        if column in present and column not in output:
            output.append(column)
    output.extend(sorted(present - set(output)))
    return output


def csv_value(value: Any) -> Any:
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return value


def atomic_write_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    fieldnames: Sequence[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: csv_value(row.get(name)) for name in fieldnames})
    os.replace(temporary, path)


def find_project_root(script_path: Path) -> Path:
    for candidate in (script_path.parent, *script_path.parents):
        has_exp = (candidate / "exp").is_dir()
        has_release = (candidate / "benchmark_release").is_dir()
        has_benchmark = (candidate / "exp" / "tasks" / "v3_benchmark").is_dir()
        if has_exp and (has_release or has_benchmark):
            return candidate.resolve()
    return script_path.parent.resolve()


def relative_display(path: Path, project_root: Path, output_root: Path) -> str:
    resolved = path.resolve()
    for root in (output_root.resolve(), project_root.resolve()):
        try:
            return str(resolved.relative_to(root))
        except ValueError:
            continue
    return str(resolved)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def effective_suffix(path: Path) -> str:
    lower = path.name.lower()
    if lower.endswith(".csv.gz"):
        return ".csv.gz"
    return path.suffix.lower()


def is_supported_file(path: Path) -> bool:
    return path.is_file() and effective_suffix(path) in SUPPORTED_SUFFIXES


def is_excluded_path(path: Path, output_root: Path) -> bool:
    parts = {normalize_name(part) for part in path.parts}
    if parts & {"git", "pycache", "node_modules", "site_packages"}:
        return True
    resolved = path.resolve()
    remediation_dir = (output_root / "artifacts" / "remediation" / "task_01").resolve()
    try:
        resolved.relative_to(remediation_dir)
        return True
    except ValueError:
        pass
    if resolved in {
        (output_root / "results.json").resolve(),
        (output_root / "research_seed.json").resolve(),
        (output_root / "research_seeds.json").resolve(),
    }:
        return True
    normalized_path = normalize_name(str(path))
    if "revrun_" in normalized_path and "artifacts_remediation" in normalized_path:
        return True
    return False


def build_protocol(project_root: Path) -> dict[str, Any]:
    runtime_packages: dict[str, Any] = {}
    for package in ("numpy", "pandas", "pyarrow"):
        try:
            version = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            version = None
        runtime_packages[package] = {"installed": version is not None, "version": version}
    numpy_signature = None
    if np is not None:
        try:
            numpy_signature = str(inspect.signature(np.load))
        except (TypeError, ValueError):
            numpy_signature = "unavailable"
    return {
        "schema_version": "remediation.task_01.protocol.v2",
        "script_version": SCRIPT_VERSION,
        "created_at_utc": utc_now(),
        "project_root": str(project_root),
        "runtime": {
            "python": sys.version,
            "python_executable": sys.executable,
            "packages": runtime_packages,
            "api_signatures": {"numpy.load": numpy_signature},
        },
        "estimand": {
            "population": (
                "Capped, unweighted analytic benchmark rows in each held-out "
                "target-test partition; not the survey-weighted BRFSS or NHANES populations."
            ),
            "unit": "target-test row",
            "nominal_marginal_coverage": NOMINAL_COVERAGE,
            "alpha": ALPHA,
        },
        "partitions": {
            "required_roles": sorted(ROLE_ALIASES),
            "validation": (
                "Stable row IDs are resolved at dataset-shift-seed level and must be "
                "pairwise disjoint across source calibration, target calibration pool, "
                "and target test."
            ),
            "pseudo_controls": (
                "Pseudo-random and random-exchangeable controls are excluded from the "
                "12-shift estimand and retained only as descriptive references."
            ),
        },
        "score_and_sets": {
            "supported_inputs": [
                "fixed candidate-label probabilities",
                "candidate-label nonconformity scores with declared orientation",
            ],
            "probability_transformation": "s(x,c) = 1 - P(Y=c|x)",
            "point_model_score": (
                "Use fixed class-1 probability when present; otherwise use s(x,0)-s(x,1), "
                "which preserves the class-1 ranking."
            ),
            "true_label_calibration_score": "s_i = s(x_i, y_i)",
            "finite_sample_rank": "k = ceil((n + 1) * (1 - alpha)), one-based",
            "rank_overflow": "qhat = +infinity when k > n",
            "tie_handling": "include candidate c exactly when s(x,c) <= qhat_c",
            "empty_set_handling": "no argmax fallback",
            "mondrian": (
                "Compute the finite-sample rank separately in each true-label calibration "
                "stratum; a missing or rank-overflow stratum receives +infinity."
            ),
        },
        "target_calibration": {
            "budget_fractions": list(BUDGETS),
            "budget_denominator": "n_target_calibration_pool + n_target_test",
            "absolute_count_rule": (
                "max(1, floor(fraction * target-domain size + 0.5)); fail if the pool "
                "cannot supply the requested count"
            ),
            "replicates_per_shift_seed_budget": N_REPLICATES,
            "sampling": "simple random sampling without replacement and without stratification",
            "randomness": (
                "SHA-256-derived deterministic seed from dataset, shift, model seed, "
                "budget, replicate, and script version"
            ),
        },
        "metrics": {
            "set_metrics": [
                "coverage",
                "coverage_shortfall",
                "mean_set_size",
                "empty_set_rate",
                "singleton_rate",
                "full_set_rate",
            ],
            "class_metrics": [
                "class_0_coverage",
                "class_1_coverage",
                "class_coverage_gap",
            ],
            "subgroups": {
                "minimum_target_test_rows": MIN_SUBGROUP_N,
                "reported": [
                    "minimum and maximum eligible subgroup coverage",
                    "maximum absolute deviation from 0.90",
                    "maximum within-axis coverage range",
                ],
            },
            "fixed_model_utility": ["AUROC", "AUPRC", "prevalence", "target-test size"],
            "failure_probabilities": [
                "fraction of calibration draws with coverage below 0.90",
                "fraction of calibration draws with coverage below 0.85",
            ],
        },
        "aggregation": {
            "point_estimates": (
                "Average calibration draws within model seed, then average model seeds "
                "within shift."
            ),
            "algorithmic_variability_interval": (
                "Empirical nearest-rank 5th-95th percentiles of shift-specific seed/draw "
                "realizations; not population confidence intervals."
            ),
            "dataset_summary": (
                "Average shift point estimates within dataset, then average datasets "
                "with equal dataset weight."
            ),
            "leave_one_dataset_out": (
                "Recompute the equal-dataset descriptive mean after omitting each dataset."
            ),
            "inference": (
                "Seeds and calibration draws are algorithmic variability, overlapping "
                "shifts are not independent deployments, and no pooled shift-level p-values "
                "are computed."
            ),
        },
        "threshold_diagnostic": {
            "predictor": (
                "Target-calibration-only marginal qhat minus source-calibration marginal "
                "qhat, averaged over draws within shift-seed."
            ),
            "response": "source-split shortfall on disjoint target-test rows",
            "reporting": (
                "Shift-level and dataset-specific descriptive Pearson and Spearman "
                "associations without p-values."
            ),
        },
        "fallback_policy": {
            "aggregate_release": (
                "If row-level artifacts are genuinely absent, summarize archived run-level "
                "metrics without fabricating row IDs, leakage results, calibration class "
                "counts, thresholds, or repeated draws."
            )
        },
    }


def flatten_scalar_metadata(
    node: Mapping[str, Any],
    inherited: Mapping[str, Any],
) -> dict[str, Any]:
    metadata = dict(inherited)
    for key, value in node.items():
        normalized = normalize_name(key)
        if normalized in PATH_KEYS:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            metadata[normalized] = value
        elif isinstance(value, list) and all(
            isinstance(item, (str, int, float, bool)) or item is None for item in value
        ):
            metadata[normalized] = value
        elif isinstance(value, dict) and normalized in {
            "column_map",
            "column_mapping",
            "column_aliases",
            "columns",
            "schema",
        }:
            metadata[normalized] = value
    return metadata


def resolve_reference(value: str, manifest_path: Path, project_root: Path) -> list[Path]:
    if re.match(r"^[a-z][a-z0-9+.-]*://", value.strip(), flags=re.IGNORECASE):
        return []
    raw = Path(value).expanduser()
    candidates: list[Path] = []
    if raw.is_absolute():
        candidates.append(raw)
    else:
        candidates.extend((manifest_path.parent / raw, project_root / raw, SCRIPT_DIR / raw))
    output: list[Path] = []
    for candidate in candidates:
        text = str(candidate)
        if any(char in text for char in "*?["):
            parent = candidate.parent
            if parent.is_dir():
                output.extend(path.resolve() for path in parent.glob(candidate.name) if path.is_file())
        elif candidate.is_file():
            output.append(candidate.resolve())
    return sorted(set(output))


def extract_manifest_refs(
    node: Any,
    manifest_path: Path,
    project_root: Path,
    inherited: Mapping[str, Any] | None = None,
) -> list[InputRef]:
    inherited = dict(inherited or {})
    output: list[InputRef] = []
    if isinstance(node, dict):
        metadata = flatten_scalar_metadata(node, inherited)
        for key, value in node.items():
            normalized = normalize_name(key)
            if normalized in PATH_KEYS and isinstance(value, str):
                for path in resolve_reference(value, manifest_path, project_root):
                    if is_supported_file(path):
                        output.append(
                            InputRef(
                                path=path,
                                source=f"manifest:{manifest_path}",
                                explicit=True,
                                metadata=dict(metadata),
                            )
                        )
            elif isinstance(value, (dict, list)):
                output.extend(
                    extract_manifest_refs(
                        value,
                        manifest_path,
                        project_root,
                        metadata,
                    )
                )
    elif isinstance(node, list):
        for value in node:
            output.extend(
                extract_manifest_refs(value, manifest_path, project_root, inherited)
            )
    return output


def read_json_safely(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def discover_manifest_paths(
    project_root: Path,
    output_root: Path,
    requested_manifest: Path | None,
) -> list[Path]:
    found: set[Path] = set()
    exact = [
        project_root / "remediation_inputs.json",
        project_root / "artifact_index.json",
        project_root / "artifact_index.ara-local.json",
        SCRIPT_DIR / "remediation_inputs.json",
        SCRIPT_DIR / "input_manifest.json",
    ]
    if requested_manifest is not None:
        exact.append(requested_manifest)
    environment_manifest = os.environ.get("REMEDIATION_ARTIFACT_MANIFEST", "").strip()
    if environment_manifest:
        candidate = Path(environment_manifest).expanduser()
        if not candidate.is_absolute():
            candidate = SCRIPT_DIR / candidate
        exact.append(candidate)
    for path in exact:
        if path.is_file() and not is_excluded_path(path, output_root):
            found.add(path.resolve())
    patterns = (
        "**/remediation_inputs.json",
        "**/artifact_index*.json",
        "**/*prediction*manifest*.json",
        "**/*score*manifest*.json",
        "**/*split*manifest*.json",
        "**/*artifact*manifest*.json",
        "**/*shift*registry*.json",
    )
    for pattern in patterns:
        for path in project_root.glob(pattern):
            if path.is_file() and not is_excluded_path(path, output_root):
                found.add(path.resolve())
    return sorted(found)


def scan_candidate_paths(
    project_root: Path,
    output_root: Path,
    requested_input_dir: Path | None,
) -> list[InputRef]:
    refs: list[InputRef] = []
    environment_dir = os.environ.get("REMEDIATION_INPUT_DIR", "").strip()
    external_dirs: list[Path] = []
    if requested_input_dir is not None:
        external_dirs.append(requested_input_dir)
    if environment_dir:
        candidate = Path(environment_dir).expanduser()
        if not candidate.is_absolute():
            candidate = SCRIPT_DIR / candidate
        external_dirs.append(candidate)
    for directory in external_dirs:
        if directory.is_file() and is_supported_file(directory):
            refs.append(
                InputRef(
                    path=directory.resolve(),
                    source="explicit_input_path",
                    explicit=True,
                )
            )
            continue
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if is_supported_file(path) and not is_excluded_path(path, output_root):
                refs.append(
                    InputRef(
                        path=path.resolve(),
                        source=f"explicit_input_dir:{directory.resolve()}",
                        explicit=True,
                    )
                )
    bases = [
        project_root / "artifacts",
        project_root / "predictions",
        project_root / "scores",
        project_root / "splits",
        project_root / "data",
        project_root / "results",
        project_root / "exp",
        project_root / "benchmark_release",
        SCRIPT_DIR,
    ]
    name_tokens = {
        "prediction",
        "predictions",
        "score",
        "scores",
        "split",
        "splits",
        "partition",
        "partitions",
        "manifest",
        "label",
        "labels",
        "subgroup",
        "registry",
        "audit",
        "conformal",
    }
    seen_scan: set[Path] = set()
    for base in bases:
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not is_supported_file(path) or is_excluded_path(path, output_root):
                continue
            resolved = path.resolve()
            if resolved in seen_scan:
                continue
            tokens = set(normalize_name(path.stem).split("_"))
            if not tokens.intersection(name_tokens):
                continue
            seen_scan.add(resolved)
            refs.append(InputRef(path=resolved, source=f"scoped_scan:{base}", explicit=False))
    return refs


def open_text_table(path: Path):
    if effective_suffix(path) == ".csv.gz":
        return gzip.open(path, "rt", encoding="utf-8-sig", newline="")
    return path.open("r", encoding="utf-8-sig", newline="")


def json_table_records(payload: Any) -> list[dict[str, Any]] | None:
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return [dict(item) for item in payload]
    if isinstance(payload, dict):
        for key in ("records", "rows", "data", "predictions", "scores"):
            value = payload.get(key)
            if isinstance(value, list) and all(isinstance(item, dict) for item in value):
                return [dict(item) for item in value]
        vector_items = {
            key: value
            for key, value in payload.items()
            if isinstance(value, list)
        }
        if vector_items:
            lengths = {len(value) for value in vector_items.values()}
            if len(lengths) == 1:
                length = next(iter(lengths))
                scalars = {
                    key: value
                    for key, value in payload.items()
                    if not isinstance(value, (dict, list))
                }
                return [
                    {
                        **scalars,
                        **{key: value[index] for key, value in vector_items.items()},
                    }
                    for index in range(length)
                ]
    return None


def inspect_schema(path: Path) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "format": effective_suffix(path),
        "size_bytes": path.stat().st_size,
        "columns": [],
        "row_count": None,
        "inspection_error": None,
    }
    suffix = effective_suffix(path)
    try:
        if suffix in {".csv", ".csv.gz"}:
            with open_text_table(path) as handle:
                reader = csv.reader(handle)
                header = next(reader, [])
            schema["columns"] = [str(value).strip() for value in header]
        elif suffix in {".jsonl", ".ndjson"}:
            columns: set[str] = set()
            with path.open("r", encoding="utf-8-sig") as handle:
                for line in handle:
                    if line.strip():
                        record = json.loads(line)
                        if isinstance(record, dict):
                            columns.update(map(str, record))
                        break
            schema["columns"] = sorted(columns)
        elif suffix == ".json":
            records = json_table_records(read_json_safely(path))
            if records is not None:
                columns: set[str] = set()
                for record in records[:100]:
                    columns.update(map(str, record))
                schema["columns"] = sorted(columns)
                schema["row_count"] = len(records)
            else:
                schema["object_type"] = "manifest_or_metadata"
        elif suffix in {".npy", ".npz"}:
            if np is None:
                raise RuntimeError(f"numpy unavailable: {NUMPY_IMPORT_ERROR}")
            loaded = np.load(path, allow_pickle=False)
            if suffix == ".npz":
                try:
                    columns = list(loaded.files)
                    shapes = {name: list(loaded[name].shape) for name in columns}
                    schema["columns"] = columns
                    schema["array_shapes"] = shapes
                    first_dims = {
                        int(loaded[name].shape[0])
                        for name in columns
                        if loaded[name].ndim > 0
                    }
                    if len(first_dims) == 1:
                        schema["row_count"] = next(iter(first_dims))
                finally:
                    loaded.close()
            else:
                schema["shape"] = list(loaded.shape)
                schema["dtype"] = str(loaded.dtype)
                if loaded.dtype.names:
                    schema["columns"] = list(loaded.dtype.names)
                    schema["row_count"] = int(len(loaded))
        elif suffix == ".parquet":
            try:
                import pyarrow.parquet as parquet
            except ImportError:
                try:
                    import pandas as pd
                except ImportError as exc:
                    raise RuntimeError(
                        "parquet inspection requires installed pandas or pyarrow"
                    ) from exc
                frame = pd.read_parquet(path)
                schema["columns"] = list(map(str, frame.columns))
                schema["row_count"] = int(len(frame))
            else:
                parquet_file = parquet.ParquetFile(path)
                schema["columns"] = list(map(str, parquet_file.schema_arrow.names))
                schema["row_count"] = int(parquet_file.metadata.num_rows)
    except Exception as exc:
        schema["inspection_error"] = f"{type(exc).__name__}: {exc}"
    return schema


def merge_input_refs(refs: Sequence[InputRef]) -> list[InputRef]:
    merged: dict[Path, InputRef] = {}
    for ref in refs:
        resolved = ref.path.resolve()
        if resolved not in merged:
            merged[resolved] = InputRef(
                path=resolved,
                source=ref.source,
                explicit=ref.explicit,
                metadata=dict(ref.metadata),
            )
            continue
        current = merged[resolved]
        current.explicit = current.explicit or ref.explicit
        if ref.source not in current.source.split(" | "):
            current.source = f"{current.source} | {ref.source}"
        for key, value in ref.metadata.items():
            if key not in current.metadata or current.metadata[key] in (None, "", []):
                current.metadata[key] = value
    return sorted(merged.values(), key=lambda item: str(item.path))


def discover_artifacts(
    project_root: Path,
    output_root: Path,
    requested_input_dir: Path | None,
    requested_manifest: Path | None,
) -> tuple[list[InputRef], list[dict[str, Any]]]:
    refs: list[InputRef] = []
    manifest_audit: list[dict[str, Any]] = []
    manifest_paths = set(
        discover_manifest_paths(project_root, output_root, requested_manifest)
    )
    external_directories: list[Path] = []
    if requested_input_dir is not None:
        external_directories.append(requested_input_dir)
    environment_dir = os.environ.get("REMEDIATION_INPUT_DIR", "").strip()
    if environment_dir:
        external = Path(environment_dir).expanduser()
        if not external.is_absolute():
            external = SCRIPT_DIR / external
        external_directories.append(external)
    for directory in external_directories:
        if not directory.is_dir():
            continue
        for path in directory.rglob("*.json"):
            normalized = normalize_name(path.name)
            if any(
                token in normalized
                for token in ("manifest", "artifact_index", "remediation_inputs")
            ):
                manifest_paths.add(path.resolve())
    for manifest_path in sorted(manifest_paths):
        try:
            payload = read_json_safely(manifest_path)
            extracted = extract_manifest_refs(payload, manifest_path, project_root)
            refs.extend(extracted)
            manifest_audit.append(
                {
                    "path": str(manifest_path),
                    "sha256": sha256_file(manifest_path),
                    "resolved_reference_count": len(extracted),
                    "error": None,
                }
            )
        except Exception as exc:
            manifest_audit.append(
                {
                    "path": str(manifest_path),
                    "resolved_reference_count": 0,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
    refs.extend(scan_candidate_paths(project_root, output_root, requested_input_dir))
    merged = merge_input_refs(refs)
    for ref in merged:
        ref.schema = inspect_schema(ref.path)
    return merged, manifest_audit


def normalized_columns(ref: InputRef) -> dict[str, str]:
    output: dict[str, str] = {}
    for column in ref.schema.get("columns", []):
        normalized = normalize_name(column)
        if normalized and normalized not in output:
            output[normalized] = str(column)
    return output


def find_alias(columns: Mapping[str, str], canonical: str) -> str | None:
    exact = columns.get(normalize_name(canonical))
    if exact is not None:
        return exact
    matches: list[str] = []
    for alias in ALIASES.get(canonical, (canonical,)):
        value = columns.get(normalize_name(alias))
        if value is not None and value not in matches:
            matches.append(value)
    if len(matches) > 1:
        raise AuditError(
            f"Multiple columns match canonical field {canonical!r}.",
            "ambiguous_column_alias",
            {"canonical_field": canonical, "matching_columns": matches},
        )
    return matches[0] if matches else None


def metadata_value(metadata: Mapping[str, Any], canonical: str) -> Any:
    names = {normalize_name(canonical)}
    names.update(normalize_name(alias) for alias in ALIASES.get(canonical, ()))
    for key, value in metadata.items():
        if normalize_name(key) in names:
            return value
    return None


def metadata_column_overrides(metadata: Mapping[str, Any]) -> dict[str, str]:
    output: dict[str, str] = {}
    canonical_names = set(ALIASES)
    alias_to_canonical: dict[str, str] = {}
    for canonical, aliases in ALIASES.items():
        alias_to_canonical[normalize_name(canonical)] = canonical
        for alias in aliases:
            alias_to_canonical[normalize_name(alias)] = canonical
    for key in ("column_map", "column_mapping", "column_aliases", "columns", "schema"):
        value = metadata.get(key)
        if not isinstance(value, dict):
            continue
        for left, right in value.items():
            if not isinstance(left, str) or not isinstance(right, str):
                continue
            left_normalized = normalize_name(left)
            right_normalized = normalize_name(right)
            if left_normalized in canonical_names or left_normalized in alias_to_canonical:
                output[alias_to_canonical.get(left_normalized, left_normalized)] = right
            elif right_normalized in canonical_names or right_normalized in alias_to_canonical:
                output[alias_to_canonical.get(right_normalized, right_normalized)] = left
    return output


def declared_subgroup_names(ref: InputRef) -> set[str]:
    output: set[str] = set()
    for key, value in ref.metadata.items():
        normalized = normalize_name(key)
        if "subgroup" not in normalized and normalized not in {
            "group_columns",
            "group_cols",
            "group_col",
        }:
            continue
        values: list[Any]
        if isinstance(value, list):
            values = value
        elif isinstance(value, str):
            values = re.split(r"[,;|]", value)
        else:
            values = [value]
        for item in values:
            text = canonical_scalar(item)
            if text:
                output.add(normalize_name(text))
    return output


def score_layout(ref: InputRef) -> str | None:
    columns = normalized_columns(ref)
    try:
        row_id = find_alias(columns, "row_id")
        prob0 = find_alias(columns, "prob_0")
        prob1 = find_alias(columns, "prob_1")
        score0 = find_alias(columns, "score_0")
        score1 = find_alias(columns, "score_1")
        candidate = find_alias(columns, "candidate_label")
        probability_value = find_alias(columns, "probability_value")
        score_value = find_alias(columns, "score_value")
    except AuditError:
        return "ambiguous"
    if row_id is None:
        return None
    if candidate is not None and probability_value is not None:
        return "long_probability"
    if candidate is not None and score_value is not None:
        return "long_score"
    if prob1 is not None or (prob0 is not None and prob1 is not None):
        return "wide_probability"
    if score0 is not None and score1 is not None:
        return "wide_score"
    array_names = set(columns)
    if array_names.intersection(
        {
            "probabilities",
            "probs",
            "predict_proba",
            "candidate_probabilities",
            "y_proba",
        }
    ):
        return "array_probability"
    if array_names.intersection(
        {"scores", "candidate_scores", "nonconformity_scores", "nonconformities"}
    ):
        return "array_score"
    return None


def subgroup_columns_for_ref(ref: InputRef) -> list[str]:
    columns = normalized_columns(ref)
    declared = declared_subgroup_names(ref)
    canonical_columns = {
        normalize_name(name)
        for aliases in ALIASES.values()
        for name in aliases
    }
    canonical_columns.update(normalize_name(name) for name in ALIASES)
    output: list[str] = []
    for normalized, original in columns.items():
        prefixed = normalized.startswith(("subgroup_", "group_")) and normalized != "group_col"
        if (prefixed or normalized in declared) and normalized not in canonical_columns:
            output.append(original)
    return sorted(set(output))


def schema_features(ref: InputRef) -> dict[str, Any]:
    columns = normalized_columns(ref)
    layout = score_layout(ref)
    try:
        fields = {
            canonical: find_alias(columns, canonical)
            for canonical in ("dataset", "shift", "seed", "row_id", "role", "label", "setting")
        }
    except AuditError:
        fields = {}
    groups = subgroup_columns_for_ref(ref)
    return {
        "score_layout": layout,
        "has_scores": layout not in (None, "ambiguous"),
        "has_row_id": fields.get("row_id") is not None,
        "has_role": fields.get("role") is not None
        or metadata_value(ref.metadata, "role") is not None,
        "has_label": fields.get("label") is not None
        or metadata_value(ref.metadata, "label") is not None,
        "has_dataset": fields.get("dataset") is not None
        or metadata_value(ref.metadata, "dataset") is not None,
        "has_shift": fields.get("shift") is not None
        or metadata_value(ref.metadata, "shift") is not None,
        "has_seed": fields.get("seed") is not None
        or metadata_value(ref.metadata, "seed") is not None,
        "subgroup_columns": groups,
        "has_subgroups": bool(groups),
    }


def candidate_audit_rows(
    refs: Sequence[InputRef],
    project_root: Path,
    output_root: Path,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for ref in refs:
        features = schema_features(ref)
        output.append(
            {
                "path": relative_display(ref.path, project_root, output_root),
                "source": ref.source,
                "explicit": ref.explicit,
                "size_bytes": ref.schema.get("size_bytes"),
                "format": ref.schema.get("format"),
                "columns": ref.schema.get("columns", []),
                "row_count": ref.schema.get("row_count"),
                "inspection_error": ref.schema.get("inspection_error"),
                **features,
            }
        )
    return output


def select_row_level_refs(refs: Sequence[InputRef]) -> list[InputRef]:
    prediction_refs = [
        ref
        for ref in refs
        if schema_features(ref)["has_scores"] and schema_features(ref)["has_row_id"]
    ]
    if not prediction_refs:
        return []
    explicit_predictions = [ref for ref in prediction_refs if ref.explicit]
    if explicit_predictions:
        selected_predictions = explicit_predictions
    else:
        ranked = sorted(
            prediction_refs,
            key=lambda ref: (
                sum(
                    int(schema_features(ref)[name])
                    for name in (
                        "has_role",
                        "has_label",
                        "has_dataset",
                        "has_shift",
                        "has_seed",
                        "has_subgroups",
                    )
                ),
                ref.schema.get("size_bytes", 0),
                -len(str(ref.path)),
            ),
            reverse=True,
        )
        best_score = sum(
            int(schema_features(ranked[0])[name])
            for name in (
                "has_role",
                "has_label",
                "has_dataset",
                "has_shift",
                "has_seed",
                "has_subgroups",
            )
        )
        tied = [
            ref
            for ref in ranked
            if sum(
                int(schema_features(ref)[name])
                for name in (
                    "has_role",
                    "has_label",
                    "has_dataset",
                    "has_shift",
                    "has_seed",
                    "has_subgroups",
                )
            )
            == best_score
        ]
        selected_predictions = [tied[0]]
    selected: dict[Path, InputRef] = {
        ref.path.resolve(): ref for ref in selected_predictions
    }
    explicit_companions = [
        ref
        for ref in refs
        if ref.explicit
        and schema_features(ref)["has_row_id"]
        and (
            schema_features(ref)["has_role"]
            or schema_features(ref)["has_label"]
            or schema_features(ref)["has_subgroups"]
        )
    ]
    for ref in explicit_companions:
        selected[ref.path.resolve()] = ref
    required_features = ("has_role", "has_label", "has_subgroups")
    coverage = {
        name: any(schema_features(ref)[name] for ref in selected.values())
        for name in required_features
    }
    if not all(coverage.values()):
        prediction_parents = {ref.path.parent.resolve() for ref in selected_predictions}
        companions = [
            ref
            for ref in refs
            if schema_features(ref)["has_row_id"]
            and (
                ref.path.parent.resolve() in prediction_parents
                or ref.path.parent.parent.resolve()
                in {parent.parent for parent in prediction_parents}
            )
        ]
        companions.sort(
            key=lambda ref: (
                sum(int(schema_features(ref)[name]) for name in required_features),
                ref.explicit,
                ref.schema.get("size_bytes", 0),
            ),
            reverse=True,
        )
        for ref in companions:
            features = schema_features(ref)
            if any(not coverage[name] and features[name] for name in required_features):
                selected[ref.path.resolve()] = ref
                for name in required_features:
                    coverage[name] = coverage[name] or features[name]
            if all(coverage.values()):
                break
    for ref in selected.values():
        features = schema_features(ref)
        if features["has_scores"]:
            ref.selected_reason = "fixed_candidate_scores"
        else:
            components = [
                name.removeprefix("has_")
                for name in ("has_role", "has_label", "has_subgroups")
                if features[name]
            ]
            ref.selected_reason = "companion_" + "_".join(components)
    return sorted(selected.values(), key=lambda ref: str(ref.path))


def aggregate_metric_candidate(ref: InputRef) -> bool:
    columns = set(normalized_columns(ref))
    required = {"dataset", "seed", "workflow", "coverage"}
    shift_present = bool(columns.intersection({"shift", "shift_name", "shift_id"}))
    budget_present = bool(
        columns.intersection(
            {"target_cal_fraction", "budget_fraction", "calibration_fraction"}
        )
    )
    return required.issubset(columns) and shift_present and budget_present


def select_aggregate_ref(refs: Sequence[InputRef]) -> InputRef | None:
    candidates = [ref for ref in refs if aggregate_metric_candidate(ref)]
    if not candidates:
        return None
    candidates.sort(
        key=lambda ref: (
            "exp/tasks/v3_benchmark/results" in str(ref.path).replace("\\", "/"),
            "conformal_results" in normalize_name(ref.path.stem),
            "subgroup" not in normalize_name(ref.path.stem),
            ref.explicit,
            -len(str(ref.path)),
        ),
        reverse=True,
    )
    return candidates[0]


def iter_table_records(path: Path) -> Iterator[dict[str, Any]]:
    suffix = effective_suffix(path)
    if suffix in {".csv", ".csv.gz"}:
        with open_text_table(path) as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise AuditError(
                    f"CSV has no header: {path}",
                    "invalid_input_table",
                    {"path": str(path), "reason": "missing_header"},
                )
            for record in reader:
                yield dict(record)
        return
    if suffix in {".jsonl", ".ndjson"}:
        with path.open("r", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise AuditError(
                        f"JSONL row is not an object: {path}:{line_number}",
                        "invalid_input_table",
                        {"path": str(path), "line": line_number},
                    )
                yield dict(record)
        return
    if suffix == ".json":
        records = json_table_records(read_json_safely(path))
        if records is None:
            raise AuditError(
                f"JSON is metadata rather than a row table: {path}",
                "invalid_input_table",
                {"path": str(path), "reason": "no_record_array"},
            )
        yield from records
        return
    if suffix in {".npy", ".npz"}:
        if np is None:
            raise AuditError(
                "NumPy is required to read NPY/NPZ inputs.",
                "missing_runtime_dependency",
                {"dependency": "numpy", "import_error": NUMPY_IMPORT_ERROR},
            )
        loaded = np.load(path, allow_pickle=False)
        if suffix == ".npy":
            array = loaded
            if not array.dtype.names:
                raise AuditError(
                    f"NPY input must be a structured array: {path}",
                    "invalid_input_table",
                    {"path": str(path), "shape": list(array.shape), "dtype": str(array.dtype)},
                )
            for row in array:
                yield {name: row[name] for name in array.dtype.names}
            return
        try:
            names = list(loaded.files)
            arrays = {name: loaded[name] for name in names}
            first_dimensions = {
                int(value.shape[0]) for value in arrays.values() if value.ndim > 0
            }
            if len(first_dimensions) != 1:
                raise AuditError(
                    f"NPZ columns do not share a row dimension: {path}",
                    "invalid_input_table",
                    {
                        "path": str(path),
                        "shapes": {name: list(value.shape) for name, value in arrays.items()},
                    },
                )
            row_count = next(iter(first_dimensions))
            for index in range(row_count):
                record: dict[str, Any] = {}
                for name, value in arrays.items():
                    record[name] = value.item() if value.ndim == 0 else value[index]
                yield record
        finally:
            loaded.close()
        return
    if suffix == ".parquet":
        try:
            import pandas as pd
        except ImportError as exc:
            raise AuditError(
                "Parquet input requires installed pandas and a parquet engine.",
                "missing_runtime_dependency",
                {"dependency": "pandas/pyarrow", "path": str(path)},
            ) from exc
        try:
            signature = inspect.signature(pd.read_parquet)
            if "columns" in signature.parameters:
                frame = pd.read_parquet(path)
            else:
                frame = pd.read_parquet(path)
        except Exception as exc:
            raise AuditError(
                f"Unable to read parquet input: {path}",
                "invalid_input_table",
                {"path": str(path), "error": f"{type(exc).__name__}: {exc}"},
            ) from exc
        for record in frame.to_dict(orient="records"):
            yield record
        return
    raise AuditError(
        f"Unsupported table format: {path}",
        "unsupported_input_format",
        {"path": str(path), "suffix": suffix},
    )


def record_lookup(record: Mapping[str, Any]) -> dict[str, str]:
    output: dict[str, str] = {}
    for key in record:
        normalized = normalize_name(key)
        if normalized and normalized not in output:
            output[normalized] = str(key)
    return output


def resolve_record_columns(ref: InputRef) -> dict[str, str | None]:
    columns = normalized_columns(ref)
    overrides = metadata_column_overrides(ref.metadata)
    output: dict[str, str | None] = {}
    for canonical in ALIASES:
        override = overrides.get(canonical)
        if override is not None:
            normalized_override = normalize_name(override)
            if normalized_override not in columns:
                raise AuditError(
                    f"Documented column mapping is absent from {ref.path}.",
                    "invalid_column_mapping",
                    {
                        "path": str(ref.path),
                        "canonical_field": canonical,
                        "documented_column": override,
                        "available_columns": ref.schema.get("columns", []),
                    },
                )
            output[canonical] = columns[normalized_override]
        else:
            output[canonical] = find_alias(columns, canonical)
    return output


def get_record_value(
    record: Mapping[str, Any],
    column: str | None,
    metadata: Mapping[str, Any],
    canonical: str,
) -> Any:
    if column is not None:
        if column in record:
            return record[column]
        lookup = record_lookup(record)
        actual = lookup.get(normalize_name(column))
        if actual is not None:
            return record[actual]
    return metadata_value(metadata, canonical)


def parse_float(value: Any, field_name: str, path: Path, ordinal: int) -> float | None:
    if value is None:
        return None
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    text = str(value).strip()
    if not text or normalize_name(text) in {"nan", "none", "null", "na"}:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise AuditError(
            f"Non-numeric value in {field_name}: {value!r}",
            "invalid_numeric_value",
            {
                "path": str(path),
                "row_number": ordinal,
                "field": field_name,
                "value": repr(value),
            },
        ) from exc
    if not math.isfinite(result):
        raise AuditError(
            f"Non-finite input value in {field_name}.",
            "invalid_numeric_value",
            {
                "path": str(path),
                "row_number": ordinal,
                "field": field_name,
                "value": repr(value),
            },
        )
    return result


def normalize_binary_label(
    value: Any,
    field_name: str,
    path: Path,
    ordinal: int,
) -> int | None:
    text = canonical_scalar(value)
    if not text:
        return None
    normalized = normalize_name(text)
    class_zero = {"0", "false", "negative", "neg", "no", "control"}
    class_one = {"1", "true", "positive", "pos", "yes", "case"}
    if normalized in class_zero:
        return 0
    if normalized in class_one:
        return 1
    try:
        numeric = float(text)
    except ValueError:
        numeric = math.nan
    if numeric == 0:
        return 0
    if numeric == 1:
        return 1
    raise AuditError(
        f"{field_name} is not documented binary 0/1.",
        "invalid_binary_label",
        {
            "path": str(path),
            "row_number": ordinal,
            "field": field_name,
            "value": text,
            "accepted_values": sorted(class_zero | class_one),
        },
    )


def normalize_role(value: Any) -> str | None:
    text = canonical_scalar(value)
    if not text:
        return None
    normalized = normalize_name(text)
    for canonical, aliases in ROLE_ALIASES.items():
        if normalized == normalize_name(canonical) or normalized in {
            normalize_name(alias) for alias in aliases
        }:
            return canonical
    if normalized in IGNORED_ROLE_ALIASES:
        return "__ignored__"
    return f"__unknown__:{text}"


def score_declarations(ref: InputRef) -> list[str]:
    output: list[str] = []
    for key, value in ref.metadata.items():
        normalized = normalize_name(key)
        if not any(
            token in normalized
            for token in ("score", "nonconform", "conform", "orientation", "probab")
        ):
            continue
        values = value if isinstance(value, list) else [value]
        for item in values:
            if isinstance(item, (str, int, float, bool)):
                text = str(item).strip()
                if text:
                    output.append(text)
    return sorted(set(output))


def score_orientation(ref: InputRef, layout: str) -> tuple[str, str]:
    if "probability" in layout:
        return "probability", "candidate_probability_to_one_minus_probability"
    columns_text = " ".join(map(str, ref.schema.get("columns", []))).lower()
    declaration_text = " ".join(score_declarations(ref)).lower()
    combined = f"{columns_text} {declaration_text}"
    if "nonconform" in combined:
        if any(token in declaration_text for token in ("higher_is", "larger_is", "high_is")):
            raise AuditError(
                "A score declared as nonconformity cannot be higher-is-more-conforming.",
                "contradictory_score_definition",
                {"path": str(ref.path), "declarations": score_declarations(ref)},
            )
        return "nonconformity", "identity_lower_is_more_conforming"
    lower_markers = (
        "lower_is_more_conforming",
        "smaller_is_more_conforming",
        "lower is more conforming",
        "smaller is more conforming",
    )
    higher_markers = (
        "higher_is_more_conforming",
        "larger_is_more_conforming",
        "higher is more conforming",
        "larger is more conforming",
        "conformity score",
    )
    if any(marker in declaration_text for marker in lower_markers):
        return "nonconformity", "identity_lower_is_more_conforming"
    if any(marker in declaration_text for marker in higher_markers):
        return "conformity", "negated_to_lower_is_more_conforming"
    raise AuditError(
        f"Generic candidate score columns in {ref.path} lack a declared orientation.",
        "missing_score_definition",
        {
            "path": str(ref.path),
            "columns": ref.schema.get("columns", []),
            "requirement": (
                "Declare candidate-label nonconformity with lower/smaller scores more "
                "conforming, or declare a higher-is-more-conforming score."
            ),
            "declarations_found": score_declarations(ref),
        },
    )


def parse_pair_value(value: Any, path: Path, ordinal: int, field_name: str) -> tuple[Any, Any]:
    if np is not None and isinstance(value, np.ndarray):
        sequence = value.reshape(-1).tolist()
    elif isinstance(value, (list, tuple)):
        sequence = list(value)
    elif isinstance(value, str):
        text = value.strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = [item.strip() for item in re.split(r"[,;|]", text)]
        sequence = list(parsed) if isinstance(parsed, (list, tuple)) else []
    else:
        sequence = []
    if len(sequence) != 2:
        raise AuditError(
            f"{field_name} must contain exactly two candidate values.",
            "invalid_candidate_score_array",
            {
                "path": str(path),
                "row_number": ordinal,
                "field": field_name,
                "value": repr(value),
            },
        )
    return sequence[0], sequence[1]


def array_score_column(ref: InputRef, layout: str) -> str:
    columns = normalized_columns(ref)
    names = (
        (
            "probabilities",
            "probs",
            "predict_proba",
            "candidate_probabilities",
            "y_proba",
        )
        if layout == "array_probability"
        else ("scores", "candidate_scores", "nonconformity_scores", "nonconformities")
    )
    for name in names:
        if name in columns:
            return columns[name]
    raise AuditError(
        f"Unable to resolve array score column for {ref.path}.",
        "missing_score_columns",
        {"path": str(ref.path), "columns": ref.schema.get("columns", [])},
    )


def probability_check(value: float, path: Path, ordinal: int, field_name: str) -> None:
    if value < -1e-10 or value > 1.0 + 1e-10:
        raise AuditError(
            f"Probability outside [0,1] in {field_name}.",
            "invalid_probability",
            {
                "path": str(path),
                "row_number": ordinal,
                "field": field_name,
                "value": value,
            },
        )


def create_staging_database(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    connection.execute("PRAGMA temp_store=FILE")
    connection.execute(
        """
        CREATE TABLE raw_rows (
            dataset TEXT NOT NULL,
            shift TEXT NOT NULL,
            seed TEXT NOT NULL,
            row_id TEXT NOT NULL,
            role TEXT,
            label INTEGER,
            setting TEXT,
            score0 REAL,
            score1 REAL,
            point_score REAL,
            source_path TEXT NOT NULL,
            ordinal INTEGER NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE raw_groups (
            dataset TEXT NOT NULL,
            shift TEXT NOT NULL,
            seed TEXT NOT NULL,
            row_id TEXT NOT NULL,
            group_col TEXT NOT NULL,
            group_value TEXT NOT NULL,
            source_path TEXT NOT NULL
        )
        """
    )
    return connection


def stage_selected_refs(
    connection: sqlite3.Connection,
    refs: Sequence[InputRef],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    file_audits: list[dict[str, Any]] = []
    score_audits: list[dict[str, Any]] = []
    missing_keys: list[dict[str, Any]] = []
    unknown_roles: Counter[str] = Counter()
    for ref_index, ref in enumerate(refs, start=1):
        safe_print(f"[load] {ref_index}/{len(refs)} {ref.path}")
        features = schema_features(ref)
        layout = features["score_layout"]
        columns = resolve_record_columns(ref)
        group_columns = subgroup_columns_for_ref(ref)
        orientation: str | None = None
        transformation: str | None = None
        if layout not in (None, "ambiguous"):
            orientation, transformation = score_orientation(ref, layout)
            score_audits.append(
                {
                    "path": str(ref.path),
                    "layout": layout,
                    "declared_definitions": score_declarations(ref),
                    "resolved_orientation": orientation,
                    "canonical_transformation": transformation,
                }
            )
        row_batch: list[tuple[Any, ...]] = []
        group_batch: list[tuple[Any, ...]] = []
        row_count = 0
        component_rows = 0
        for ordinal, record in enumerate(iter_table_records(ref.path), start=2):
            row_count += 1
            dataset = canonical_scalar(
                get_record_value(record, columns["dataset"], ref.metadata, "dataset")
            )
            shift = canonical_scalar(
                get_record_value(record, columns["shift"], ref.metadata, "shift")
            )
            seed = canonical_scalar(
                get_record_value(record, columns["seed"], ref.metadata, "seed")
            )
            row_id = canonical_scalar(
                get_record_value(record, columns["row_id"], ref.metadata, "row_id")
            )
            if not all((dataset, shift, seed, row_id)):
                if len(missing_keys) < 20:
                    missing_keys.append(
                        {
                            "path": str(ref.path),
                            "row_number": ordinal,
                            "missing": [
                                name
                                for name, value in (
                                    ("dataset", dataset),
                                    ("shift", shift),
                                    ("seed", seed),
                                    ("row_id", row_id),
                                )
                                if not value
                            ],
                        }
                    )
                continue
            role_raw = get_record_value(record, columns["role"], ref.metadata, "role")
            role = normalize_role(role_raw)
            if role is not None and role.startswith("__unknown__:"):
                unknown_roles[role.split(":", 1)[1]] += 1
                role = None
            label = normalize_binary_label(
                get_record_value(record, columns["label"], ref.metadata, "label"),
                "label",
                ref.path,
                ordinal,
            )
            setting = canonical_scalar(
                get_record_value(record, columns["setting"], ref.metadata, "setting")
            ) or None
            score0: float | None = None
            score1: float | None = None
            point_score: float | None = None
            if layout == "wide_probability":
                p0 = parse_float(
                    get_record_value(record, columns["prob_0"], ref.metadata, "prob_0"),
                    "prob_0",
                    ref.path,
                    ordinal,
                )
                p1 = parse_float(
                    get_record_value(record, columns["prob_1"], ref.metadata, "prob_1"),
                    "prob_1",
                    ref.path,
                    ordinal,
                )
                if p1 is None and p0 is not None:
                    p1 = 1.0 - p0
                if p1 is not None:
                    probability_check(p1, ref.path, ordinal, "prob_1")
                    if p0 is None:
                        p0 = 1.0 - p1
                    probability_check(p0, ref.path, ordinal, "prob_0")
                    if abs((p0 + p1) - 1.0) > 1e-5:
                        raise AuditError(
                            "Binary candidate probabilities do not sum to one.",
                            "invalid_probability_simplex",
                            {
                                "path": str(ref.path),
                                "row_number": ordinal,
                                "prob_0": p0,
                                "prob_1": p1,
                            },
                        )
                    score0, score1, point_score = 1.0 - p0, 1.0 - p1, p1
            elif layout == "wide_score":
                raw0 = parse_float(
                    get_record_value(record, columns["score_0"], ref.metadata, "score_0"),
                    "score_0",
                    ref.path,
                    ordinal,
                )
                raw1 = parse_float(
                    get_record_value(record, columns["score_1"], ref.metadata, "score_1"),
                    "score_1",
                    ref.path,
                    ordinal,
                )
                if raw0 is not None and raw1 is not None:
                    multiplier = -1.0 if orientation == "conformity" else 1.0
                    score0, score1 = multiplier * raw0, multiplier * raw1
                    point_score = score0 - score1
            elif layout in {"long_probability", "long_score"}:
                candidate = normalize_binary_label(
                    get_record_value(
                        record,
                        columns["candidate_label"],
                        ref.metadata,
                        "candidate_label",
                    ),
                    "candidate_label",
                    ref.path,
                    ordinal,
                )
                value_column = (
                    columns["probability_value"]
                    if layout == "long_probability"
                    else columns["score_value"]
                )
                raw = parse_float(
                    record.get(value_column) if value_column is not None else None,
                    value_column or "candidate_value",
                    ref.path,
                    ordinal,
                )
                if candidate is not None and raw is not None:
                    if layout == "long_probability":
                        probability_check(raw, ref.path, ordinal, value_column or "probability")
                        canonical_score = 1.0 - raw
                        if candidate == 1:
                            point_score = raw
                    else:
                        multiplier = -1.0 if orientation == "conformity" else 1.0
                        canonical_score = multiplier * raw
                    if candidate == 0:
                        score0 = canonical_score
                    else:
                        score1 = canonical_score
            elif layout in {"array_probability", "array_score"}:
                array_column = array_score_column(ref, layout)
                raw0_value, raw1_value = parse_pair_value(
                    record.get(array_column),
                    ref.path,
                    ordinal,
                    array_column,
                )
                raw0 = parse_float(raw0_value, f"{array_column}[0]", ref.path, ordinal)
                raw1 = parse_float(raw1_value, f"{array_column}[1]", ref.path, ordinal)
                if raw0 is not None and raw1 is not None:
                    if layout == "array_probability":
                        probability_check(raw0, ref.path, ordinal, f"{array_column}[0]")
                        probability_check(raw1, ref.path, ordinal, f"{array_column}[1]")
                        if abs((raw0 + raw1) - 1.0) > 1e-5:
                            raise AuditError(
                                "Binary candidate probabilities do not sum to one.",
                                "invalid_probability_simplex",
                                {
                                    "path": str(ref.path),
                                    "row_number": ordinal,
                                    "prob_0": raw0,
                                    "prob_1": raw1,
                                },
                            )
                        score0, score1, point_score = 1.0 - raw0, 1.0 - raw1, raw1
                    else:
                        multiplier = -1.0 if orientation == "conformity" else 1.0
                        score0, score1 = multiplier * raw0, multiplier * raw1
                        point_score = score0 - score1
            if any(
                value is not None
                for value in (role, label, setting, score0, score1, point_score)
            ):
                row_batch.append(
                    (
                        dataset,
                        shift,
                        seed,
                        row_id,
                        role,
                        label,
                        setting,
                        score0,
                        score1,
                        point_score,
                        str(ref.path),
                        ordinal,
                    )
                )
                component_rows += 1
            lookup = record_lookup(record)
            for group_column in group_columns:
                actual = group_column if group_column in record else lookup.get(
                    normalize_name(group_column)
                )
                if actual is None:
                    continue
                value = canonical_scalar(record.get(actual))
                if not value:
                    value = "__MISSING__"
                group_batch.append(
                    (
                        dataset,
                        shift,
                        seed,
                        row_id,
                        normalize_name(group_column),
                        value,
                        str(ref.path),
                    )
                )
            if len(row_batch) >= 5000:
                connection.executemany(
                    "INSERT INTO raw_rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    row_batch,
                )
                row_batch.clear()
            if len(group_batch) >= 5000:
                connection.executemany(
                    "INSERT INTO raw_groups VALUES (?,?,?,?,?,?,?)",
                    group_batch,
                )
                group_batch.clear()
        if row_batch:
            connection.executemany(
                "INSERT INTO raw_rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                row_batch,
            )
        if group_batch:
            connection.executemany(
                "INSERT INTO raw_groups VALUES (?,?,?,?,?,?,?)",
                group_batch,
            )
        connection.commit()
        ref.schema["row_count"] = row_count
        file_audits.append(
            {
                "path": str(ref.path),
                "format": effective_suffix(ref.path),
                "size_bytes": ref.path.stat().st_size,
                "sha256": sha256_file(ref.path),
                "columns": ref.schema.get("columns", []),
                "input_rows": row_count,
                "staged_component_rows": component_rows,
                "selected_reason": ref.selected_reason,
                "source": ref.source,
                "explicit": ref.explicit,
                "subgroup_columns": [normalize_name(name) for name in group_columns],
            }
        )
    if missing_keys:
        raise AuditError(
            "Selected row-level files contain rows without the full stable join key.",
            "missing_required_keys",
            {
                "required_key": ["dataset", "shift", "seed", "row_id"],
                "examples": missing_keys,
            },
        )
    if unknown_roles:
        raise AuditError(
            "Partition role values are not documented aliases.",
            "unknown_partition_roles",
            {
                "unknown_values_and_counts": dict(unknown_roles),
                "accepted_aliases": {
                    role: sorted(values) for role, values in ROLE_ALIASES.items()
                },
            },
        )
    return file_audits, score_audits


def conflict_examples(
    connection: sqlite3.Connection,
    field: str,
    expression: str | None = None,
) -> list[dict[str, Any]]:
    value_expression = expression or field
    query = f"""
        SELECT dataset, shift, seed, row_id,
               COUNT(DISTINCT {value_expression}) AS n_values,
               GROUP_CONCAT(DISTINCT {field}) AS values_seen
        FROM raw_rows
        WHERE {field} IS NOT NULL
        GROUP BY dataset, shift, seed, row_id
        HAVING COUNT(DISTINCT {value_expression}) > 1
        LIMIT 20
    """
    return [
        {
            "dataset": row[0],
            "shift": row[1],
            "seed": row[2],
            "row_id": row[3],
            "n_values": row[4],
            "values_seen": row[5],
        }
        for row in connection.execute(query)
    ]


def resolve_staged_rows(connection: sqlite3.Connection) -> dict[str, Any]:
    conflicts: dict[str, list[dict[str, Any]]] = {}
    for field in ("role", "label", "setting"):
        examples = conflict_examples(connection, field)
        if examples:
            conflicts[field] = examples
    for field in ("score0", "score1", "point_score"):
        examples = conflict_examples(
            connection,
            field,
            f"printf('%.12g', {field})",
        )
        if examples:
            conflicts[field] = examples
    group_conflicts = [
        {
            "dataset": row[0],
            "shift": row[1],
            "seed": row[2],
            "row_id": row[3],
            "group_col": row[4],
            "values_seen": row[5],
        }
        for row in connection.execute(
            """
            SELECT dataset, shift, seed, row_id, group_col,
                   GROUP_CONCAT(DISTINCT group_value)
            FROM raw_groups
            GROUP BY dataset, shift, seed, row_id, group_col
            HAVING COUNT(DISTINCT group_value) > 1
            LIMIT 20
            """
        )
    ]
    if group_conflicts:
        conflicts["subgroups"] = group_conflicts
    if conflicts:
        raise AuditError(
            "Overlapping input artifacts disagree on resolved row values.",
            "conflicting_row_components",
            {"conflicts": conflicts},
        )
    connection.execute(
        """
        CREATE TABLE resolved AS
        SELECT dataset, shift, seed, row_id,
               MAX(role) AS role,
               MAX(label) AS label,
               MAX(setting) AS setting,
               MAX(score0) AS score0,
               MAX(score1) AS score1,
               MAX(point_score) AS point_score
        FROM raw_rows
        GROUP BY dataset, shift, seed, row_id
        """
    )
    connection.execute(
        """
        UPDATE resolved
        SET point_score = score0 - score1
        WHERE point_score IS NULL AND score0 IS NOT NULL AND score1 IS NOT NULL
        """
    )
    connection.execute("DELETE FROM resolved WHERE role = '__ignored__'")
    connection.execute(
        """
        CREATE TABLE resolved_groups AS
        SELECT g.dataset, g.shift, g.seed, g.row_id, g.group_col,
               MAX(g.group_value) AS group_value,
               MAX(r.role) AS role
        FROM raw_groups AS g
        JOIN resolved AS r
          ON r.dataset=g.dataset AND r.shift=g.shift
         AND r.seed=g.seed AND r.row_id=g.row_id
        GROUP BY g.dataset, g.shift, g.seed, g.row_id, g.group_col
        """
    )
    connection.execute(
        "CREATE INDEX resolved_pair_role ON resolved(dataset, shift, seed, role)"
    )
    connection.execute(
        "CREATE UNIQUE INDEX resolved_key ON resolved(dataset, shift, seed, row_id)"
    )
    connection.execute(
        """
        CREATE INDEX resolved_groups_pair_role_axis
        ON resolved_groups(dataset, shift, seed, role, group_col, row_id)
        """
    )
    connection.commit()
    missing_counts_row = connection.execute(
        """
        SELECT
            SUM(CASE WHEN role IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN label IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN score0 IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN score1 IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN point_score IS NULL THEN 1 ELSE 0 END),
            COUNT(*)
        FROM resolved
        """
    ).fetchone()
    names = ("role", "label", "score_0", "score_1", "point_score", "total")
    missing_counts = {
        name: int(value or 0) for name, value in zip(names, missing_counts_row)
    }
    required_missing = {
        name: count
        for name, count in missing_counts.items()
        if name != "total" and count > 0
    }
    if required_missing:
        examples = [
            {
                "dataset": row[0],
                "shift": row[1],
                "seed": row[2],
                "row_id": row[3],
                "missing": [
                    name
                    for name, value in zip(
                        ("role", "label", "score_0", "score_1", "point_score"),
                        row[4:],
                    )
                    if value is None
                ],
            }
            for row in connection.execute(
                """
                SELECT dataset, shift, seed, row_id, role, label, score0, score1, point_score
                FROM resolved
                WHERE role IS NULL OR label IS NULL OR score0 IS NULL
                   OR score1 IS NULL OR point_score IS NULL
                LIMIT 20
                """
            )
        ]
        raise AuditError(
            "Row-level artifacts could not be fully joined into scores, labels, and roles.",
            "missing_resolved_fields",
            {
                "missing_field_counts": required_missing,
                "examples": examples,
                "resolution_rule": (
                    "Join components only on explicit dataset, shift, seed, and stable row ID."
                ),
            },
        )
    invalid_label_count = connection.execute(
        "SELECT COUNT(*) FROM resolved WHERE label NOT IN (0,1)"
    ).fetchone()[0]
    if invalid_label_count:
        raise AuditError(
            "Resolved labels are not binary.",
            "invalid_binary_label",
            {"invalid_row_count": int(invalid_label_count)},
        )
    group_axes = [
        row[0]
        for row in connection.execute(
            "SELECT DISTINCT group_col FROM resolved_groups ORDER BY group_col"
        )
    ]
    if not group_axes:
        raise AuditError(
            "No row-level subgroup field was resolved.",
            "missing_subgroup_fields",
            {
                "requirement": (
                    "Provide manifest-declared subgroup columns or subgroup_/group_-prefixed "
                    "row columns."
                )
            },
        )
    return {
        "resolved_row_count": missing_counts["total"],
        "missing_field_counts": {
            key: value for key, value in missing_counts.items() if key != "total"
        },
        "subgroup_axes": group_axes,
    }


def is_pseudo_shift(shift: str, setting: str | None = None) -> bool:
    normalized_shift = normalize_name(shift)
    normalized_setting = normalize_name(setting or "")
    if normalized_shift in {
        "random",
        "pseudo_random",
        "random_exchangeable",
        "exchangeable",
        "exchangeable_control",
        "random_control",
    }:
        return True
    if normalized_shift.startswith(("pseudo_", "random_")):
        return True
    return "random_exchangeable" in normalized_setting or normalized_setting in {
        "exchangeable",
        "pseudo",
        "control",
    }


def sort_scalar(value: Any) -> tuple[int, Any]:
    text = canonical_scalar(value)
    try:
        number = int(text)
    except ValueError:
        try:
            numeric = float(text)
        except ValueError:
            return (2, text)
        return (1, numeric)
    return (0, number)


def validate_partitions(connection: sqlite3.Connection) -> dict[str, Any]:
    raw_pairs = [
        {
            "dataset": row[0],
            "shift": row[1],
            "seed": row[2],
            "setting": row[3] or "",
        }
        for row in connection.execute(
            """
            SELECT dataset, shift, seed, MAX(setting)
            FROM resolved
            GROUP BY dataset, shift, seed
            """
        )
    ]
    non_pseudo_pairs = [
        row
        for row in raw_pairs
        if not is_pseudo_shift(row["shift"], row["setting"])
    ]
    pseudo_pairs = [
        row
        for row in raw_pairs
        if is_pseudo_shift(row["shift"], row["setting"])
    ]
    shifts = sorted(
        {(row["dataset"], row["shift"]) for row in non_pseudo_pairs},
        key=lambda item: (str(item[0]), str(item[1])),
    )
    if len(shifts) != EXPECTED_SHIFTS:
        raise AuditError(
            f"Expected exactly {EXPECTED_SHIFTS} non-pseudo dataset-shift conditions.",
            "unexpected_shift_count",
            {
                "expected": EXPECTED_SHIFTS,
                "observed": len(shifts),
                "observed_dataset_shifts": [
                    {"dataset": dataset, "shift": shift} for dataset, shift in shifts
                ],
                "excluded_pseudo_pair_count": len(pseudo_pairs),
            },
        )
    if len(non_pseudo_pairs) != EXPECTED_SHIFT_SEED_PAIRS:
        raise AuditError(
            f"Expected exactly {EXPECTED_SHIFT_SEED_PAIRS} non-pseudo shift-seed pairs.",
            "unexpected_shift_seed_pair_count",
            {
                "expected": EXPECTED_SHIFT_SEED_PAIRS,
                "observed": len(non_pseudo_pairs),
            },
        )
    seeds_by_shift: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in non_pseudo_pairs:
        seeds_by_shift[(row["dataset"], row["shift"])].add(row["seed"])
    invalid_seed_counts = [
        {
            "dataset": dataset,
            "shift": shift,
            "seed_count": len(seeds),
            "seeds": sorted(seeds, key=sort_scalar),
        }
        for (dataset, shift), seeds in seeds_by_shift.items()
        if len(seeds) != EXPECTED_SEEDS_PER_SHIFT
    ]
    if invalid_seed_counts:
        raise AuditError(
            "Each non-pseudo shift must contain exactly five model seeds.",
            "unexpected_seed_count",
            {
                "expected_per_shift": EXPECTED_SEEDS_PER_SHIFT,
                "invalid_shifts": invalid_seed_counts,
            },
        )
    role_counts: list[dict[str, Any]] = []
    leakage_checks: list[dict[str, Any]] = []
    missing_roles: list[dict[str, Any]] = []
    insufficient_pools: list[dict[str, Any]] = []
    ordered_pairs = sorted(
        non_pseudo_pairs,
        key=lambda row: (
            str(row["dataset"]),
            str(row["shift"]),
            sort_scalar(row["seed"]),
        ),
    )
    for pair in ordered_pairs:
        dataset, shift, seed = pair["dataset"], pair["shift"], pair["seed"]
        counts = {
            role: int(
                connection.execute(
                    """
                    SELECT COUNT(*) FROM resolved
                    WHERE dataset=? AND shift=? AND seed=? AND role=?
                    """,
                    (dataset, shift, seed, role),
                ).fetchone()[0]
            )
            for role in ROLE_ALIASES
        }
        absent = [role for role, count in counts.items() if count <= 0]
        if absent:
            missing_roles.append(
                {
                    "dataset": dataset,
                    "shift": shift,
                    "seed": seed,
                    "missing_roles": absent,
                    "role_counts": counts,
                }
            )
        target_domain_n = (
            counts["target_calibration_pool"] + counts["target_test"]
        )
        maximum_requested = max(
            1, int(math.floor(max(BUDGETS) * target_domain_n + 0.5))
        )
        if maximum_requested > counts["target_calibration_pool"]:
            insufficient_pools.append(
                {
                    "dataset": dataset,
                    "shift": shift,
                    "seed": seed,
                    "target_calibration_pool_n": counts["target_calibration_pool"],
                    "target_test_n": counts["target_test"],
                    "target_domain_n": target_domain_n,
                    "requested_at_20_percent": maximum_requested,
                }
            )
        role_counts.append(
            {
                "dataset": dataset,
                "shift": shift,
                "seed": seed,
                **{f"n_{role}": count for role, count in counts.items()},
            }
        )
        leakage_checks.append(
            {
                "dataset": dataset,
                "shift": shift,
                "seed": seed,
                "source_calibration_target_calibration_pool_overlap": 0,
                "source_calibration_target_test_overlap": 0,
                "target_calibration_pool_target_test_overlap": 0,
                "row_id_unique_after_key_resolution": True,
            }
        )
    if missing_roles:
        raise AuditError(
            "One or more shift-seed pairs lack a required partition.",
            "missing_required_partitions",
            {"pairs": missing_roles},
        )
    if insufficient_pools:
        raise AuditError(
            "Target calibration pools cannot supply every requested budget.",
            "insufficient_target_calibration_pool",
            {"pairs": insufficient_pools},
        )
    return {
        "non_pseudo_shift_count": len(shifts),
        "shift_seed_pair_count": len(ordered_pairs),
        "dataset_shift_conditions": [
            {"dataset": dataset, "shift": shift} for dataset, shift in shifts
        ],
        "pairs": ordered_pairs,
        "role_counts": role_counts,
        "leakage_checks": leakage_checks,
        "total_target_pool_test_overlap": 0,
        "excluded_pseudo_shift_seed_pairs": pseudo_pairs,
    }


def load_role_arrays(
    connection: sqlite3.Connection,
    dataset: str,
    shift: str,
    seed: str,
    role: str,
) -> dict[str, Any]:
    rows = list(
        connection.execute(
            """
            SELECT row_id, label, score0, score1, point_score
            FROM resolved
            WHERE dataset=? AND shift=? AND seed=? AND role=?
            ORDER BY row_id
            """,
            (dataset, shift, seed, role),
        )
    )
    if not rows:
        raise AuditError(
            "Required partition unexpectedly became empty.",
            "empty_required_partition",
            {"dataset": dataset, "shift": shift, "seed": seed, "role": role},
        )
    return {
        "row_ids": [row[0] for row in rows],
        "y": np.asarray([row[1] for row in rows], dtype=np.int8),
        "score0": np.asarray([row[2] for row in rows], dtype=float),
        "score1": np.asarray([row[3] for row in rows], dtype=float),
        "point_score": np.asarray([row[4] for row in rows], dtype=float),
    }


def load_subgroup_masks(
    connection: sqlite3.Connection,
    dataset: str,
    shift: str,
    seed: str,
    test_row_ids: Sequence[str],
) -> tuple[list[dict[str, Any]], dict[str, list[int]]]:
    index_by_id = {row_id: index for index, row_id in enumerate(test_row_ids)}
    values_by_axis: dict[str, list[str | None]] = {}
    rows = connection.execute(
        """
        SELECT row_id, group_col, group_value
        FROM resolved_groups
        WHERE dataset=? AND shift=? AND seed=? AND role='target_test'
        ORDER BY group_col, row_id
        """,
        (dataset, shift, seed),
    )
    for row_id, group_col, group_value in rows:
        index = index_by_id.get(row_id)
        if index is None:
            continue
        if group_col not in values_by_axis:
            values_by_axis[group_col] = [None for _ in range(len(test_row_ids))]
        values = values_by_axis[group_col]
        values[index] = group_value
    specifications: list[dict[str, Any]] = []
    axes: dict[str, list[int]] = defaultdict(list)
    for axis in sorted(values_by_axis):
        values = values_by_axis[axis]
        counts = Counter(value if value is not None else "__MISSING__" for value in values)
        for group_value in sorted(counts):
            n = counts[group_value]
            if n < MIN_SUBGROUP_N:
                continue
            mask = np.asarray(
                [
                    (value if value is not None else "__MISSING__") == group_value
                    for value in values
                ],
                dtype=bool,
            )
            axes[axis].append(len(specifications))
            specifications.append(
                {
                    "axis": axis,
                    "value": group_value,
                    "n": int(n),
                    "mask": mask,
                }
            )
    return specifications, dict(axes)


def conformal_threshold(scores: Any) -> float:
    values = np.asarray(scores, dtype=float).reshape(-1)
    if values.size and not np.isfinite(values).all():
        raise AuditError(
            "Calibration scores contain non-finite values.",
            "invalid_calibration_scores",
            {"nonfinite_count": int((~np.isfinite(values)).sum())},
        )
    n = int(values.size)
    k = int(math.ceil((n + 1) * (1.0 - ALPHA)))
    if n == 0 or k > n:
        return math.inf
    return float(np.partition(values, k - 1)[k - 1])


def calibration_thresholds(
    score0: Any,
    score1: Any,
    labels: Any,
) -> tuple[float, float, float]:
    s0 = np.asarray(score0, dtype=float)
    s1 = np.asarray(score1, dtype=float)
    y = np.asarray(labels, dtype=np.int8)
    true_scores = np.where(y == 0, s0, s1)
    marginal = conformal_threshold(true_scores)
    mondrian0 = conformal_threshold(s0[y == 0])
    mondrian1 = conformal_threshold(s1[y == 1])
    return marginal, mondrian0, mondrian1


def auroc_score(labels: Any, scores: Any) -> float:
    y = np.asarray(labels, dtype=np.int8)
    values = np.asarray(scores, dtype=float)
    positive_n = int((y == 1).sum())
    negative_n = int((y == 0).sum())
    if positive_n == 0 or negative_n == 0:
        return math.nan
    order = np.argsort(values, kind="mergesort")
    sorted_values = values[order]
    ranks = np.empty(len(values), dtype=float)
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and sorted_values[end] == sorted_values[start]:
            end += 1
        average_rank = 0.5 * ((start + 1) + end)
        ranks[order[start:end]] = average_rank
        start = end
    rank_sum = float(ranks[y == 1].sum())
    return (
        rank_sum - positive_n * (positive_n + 1) / 2.0
    ) / (positive_n * negative_n)


def average_precision_score(labels: Any, scores: Any) -> float:
    y = np.asarray(labels, dtype=np.int8)
    values = np.asarray(scores, dtype=float)
    positive_n = int((y == 1).sum())
    if positive_n == 0:
        return math.nan
    order = np.argsort(-values, kind="mergesort")
    sorted_values = values[order]
    sorted_y = y[order]
    cumulative_true = np.cumsum(sorted_y == 1)
    total_seen = np.arange(1, len(y) + 1)
    group_ends = np.r_[
        np.flatnonzero(sorted_values[1:] != sorted_values[:-1]),
        len(values) - 1,
    ]
    previous_true = 0
    average_precision = 0.0
    for end in group_ends:
        true_at_end = int(cumulative_true[end])
        added_true = true_at_end - previous_true
        precision = true_at_end / int(total_seen[end])
        average_precision += (added_true / positive_n) * precision
        previous_true = true_at_end
    return float(average_precision)


def evaluate_nested_binary_threshold_batch(
    score0: Any,
    score1: Any,
    labels: Any,
    points: Any,
    thresholds0: Any,
    thresholds1: Any,
    subgroup_specs: Sequence[Mapping[str, Any]],
    subgroup_axes: Mapping[str, Sequence[int]],
    fixed_utility: tuple[float, float],
) -> list[dict[str, Any]]:
    s0 = np.asarray(score0, dtype=float)
    s1 = np.asarray(score1, dtype=float)
    y = np.asarray(labels, dtype=np.int8)
    q0 = np.asarray(thresholds0, dtype=float)
    q1 = np.asarray(thresholds1, dtype=float)
    n = len(y)
    sorted0 = np.sort(s0, kind="mergesort")
    sorted1 = np.sort(s1, kind="mergesort")
    include0_n = np.searchsorted(sorted0, q0, side="right")
    include1_n = np.searchsorted(sorted1, q1, side="right")
    include1_start = n - include1_n
    full_n = np.maximum(include0_n - include1_start, 0)
    empty_n = np.maximum(include1_start - include0_n, 0)
    singleton_n = n - full_n - empty_n

    class0 = y == 0
    class1 = y == 1
    n0 = int(class0.sum())
    n1 = int(class1.sum())
    covered0_n = np.searchsorted(
        np.sort(s0[class0], kind="mergesort"), q0, side="right"
    )
    covered1_n = np.searchsorted(
        np.sort(s1[class1], kind="mergesort"), q1, side="right"
    )
    covered_n = covered0_n + covered1_n

    subgroup_coverages: list[Any] = []
    for specification in subgroup_specs:
        mask = np.asarray(specification["mask"], dtype=bool)
        group0 = mask & class0
        group1 = mask & class1
        group_n = int(mask.sum())
        group_covered = np.searchsorted(
            np.sort(s0[group0], kind="mergesort"), q0, side="right"
        ) + np.searchsorted(
            np.sort(s1[group1], kind="mergesort"), q1, side="right"
        )
        subgroup_coverages.append(group_covered / group_n)

    auroc, auprc = fixed_utility
    prevalence = float(np.mean(class1))
    output: list[dict[str, Any]] = []
    for index in range(len(q0)):
        subgroup_values = [
            float(values[index]) for values in subgroup_coverages
        ]
        if subgroup_values:
            minimum_subgroup = min(subgroup_values)
            maximum_subgroup = max(subgroup_values)
            maximum_abs_deviation = max(
                abs(value - NOMINAL_COVERAGE) for value in subgroup_values
            )
            axis_gaps = [
                max(subgroup_values[item] for item in indices)
                - min(subgroup_values[item] for item in indices)
                for indices in subgroup_axes.values()
                if indices
            ]
            maximum_gap = max(axis_gaps) if axis_gaps else math.nan
        else:
            minimum_subgroup = math.nan
            maximum_subgroup = math.nan
            maximum_abs_deviation = math.nan
            maximum_gap = math.nan
        class0_coverage = (
            float(covered0_n[index] / n0) if n0 else math.nan
        )
        class1_coverage = (
            float(covered1_n[index] / n1) if n1 else math.nan
        )
        class_gap = (
            abs(class0_coverage - class1_coverage)
            if math.isfinite(class0_coverage) and math.isfinite(class1_coverage)
            else math.nan
        )
        coverage = float(covered_n[index] / n)
        output.append(
            {
                "coverage": coverage,
                "coverage_shortfall": max(
                    0.0, NOMINAL_COVERAGE - coverage
                ),
                "mean_set_size": float(
                    (include0_n[index] + include1_n[index]) / n
                ),
                "empty_set_rate": float(empty_n[index] / n),
                "singleton_rate": float(singleton_n[index] / n),
                "full_set_rate": float(full_n[index] / n),
                "class_0_coverage": class0_coverage,
                "class_1_coverage": class1_coverage,
                "class_coverage_gap": class_gap,
                "min_subgroup_coverage": minimum_subgroup,
                "max_subgroup_coverage": maximum_subgroup,
                "max_subgroup_abs_deviation": maximum_abs_deviation,
                "max_subgroup_coverage_gap": maximum_gap,
                "auroc": float(auroc),
                "auprc": float(auprc),
                "prevalence": prevalence,
                "n_target_test": int(n),
            }
        )
    return output


def evaluate_threshold_batch(
    test_score0: Any,
    test_score1: Any,
    test_labels: Any,
    test_point_score: Any,
    qhat0: Any,
    qhat1: Any,
    subgroup_specs: Sequence[Mapping[str, Any]],
    subgroup_axes: Mapping[str, Sequence[int]],
    fixed_utility: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    score0 = np.asarray(test_score0, dtype=float)
    score1 = np.asarray(test_score1, dtype=float)
    labels = np.asarray(test_labels, dtype=np.int8)
    points = np.asarray(test_point_score, dtype=float)
    thresholds0 = np.asarray(qhat0, dtype=float).reshape(-1)
    thresholds1 = np.asarray(qhat1, dtype=float).reshape(-1)
    if thresholds0.shape != thresholds1.shape:
        raise AuditError(
            "Threshold arrays have incompatible shapes.",
            "internal_shape_error",
            {"qhat0_shape": list(thresholds0.shape), "qhat1_shape": list(thresholds1.shape)},
        )
    n = len(labels)
    if not (len(score0) == len(score1) == len(points) == n):
        raise AuditError(
            "Target-test arrays have incompatible lengths.",
            "internal_shape_error",
            {
                "score0": len(score0),
                "score1": len(score1),
                "labels": n,
                "point_score": len(points),
            },
        )
    if fixed_utility is None:
        fixed_utility = (auroc_score(labels, points), average_precision_score(labels, points))
    score_order = np.argsort(score0, kind="mergesort")
    if np.all(score1[score_order][:-1] >= score1[score_order][1:]):
        return evaluate_nested_binary_threshold_batch(
            score0,
            score1,
            labels,
            points,
            thresholds0,
            thresholds1,
            subgroup_specs,
            subgroup_axes,
            fixed_utility,
        )
    auroc, auprc = fixed_utility
    prevalence = float(np.mean(labels == 1))
    class0_mask = labels == 0
    class1_mask = labels == 1
    maximum_boolean_cells = 20_000_000
    chunk_size = max(1, min(len(thresholds0), maximum_boolean_cells // max(2 * n, 1)))
    output: list[dict[str, Any]] = []
    for start in range(0, len(thresholds0), chunk_size):
        stop = min(start + chunk_size, len(thresholds0))
        current0 = thresholds0[start:stop]
        current1 = thresholds1[start:stop]
        include0 = score0[None, :] <= current0[:, None]
        include1 = score1[None, :] <= current1[:, None]
        covered = np.where(labels[None, :] == 0, include0, include1)
        set_sizes = include0.astype(np.uint8) + include1.astype(np.uint8)
        coverage_values = covered.mean(axis=1)
        mean_size_values = set_sizes.mean(axis=1)
        empty_values = (set_sizes == 0).mean(axis=1)
        singleton_values = (set_sizes == 1).mean(axis=1)
        full_values = (set_sizes == 2).mean(axis=1)
        if class0_mask.any():
            class0_values = covered[:, class0_mask].mean(axis=1)
        else:
            class0_values = np.full(stop - start, np.nan)
        if class1_mask.any():
            class1_values = covered[:, class1_mask].mean(axis=1)
        else:
            class1_values = np.full(stop - start, np.nan)
        subgroup_coverages: list[Any] = []
        for specification in subgroup_specs:
            mask = np.asarray(specification["mask"], dtype=bool)
            subgroup_coverages.append(covered[:, mask].mean(axis=1))
        for local_index in range(stop - start):
            subgroup_values = [
                float(values[local_index]) for values in subgroup_coverages
            ]
            if subgroup_values:
                minimum_subgroup = min(subgroup_values)
                maximum_subgroup = max(subgroup_values)
                maximum_abs_deviation = max(
                    abs(value - NOMINAL_COVERAGE) for value in subgroup_values
                )
                axis_gaps: list[float] = []
                for indices in subgroup_axes.values():
                    axis_values = [subgroup_values[index] for index in indices]
                    if axis_values:
                        axis_gaps.append(max(axis_values) - min(axis_values))
                maximum_gap = max(axis_gaps) if axis_gaps else math.nan
            else:
                minimum_subgroup = math.nan
                maximum_subgroup = math.nan
                maximum_abs_deviation = math.nan
                maximum_gap = math.nan
            class0_coverage = float(class0_values[local_index])
            class1_coverage = float(class1_values[local_index])
            class_gap = (
                abs(class0_coverage - class1_coverage)
                if math.isfinite(class0_coverage) and math.isfinite(class1_coverage)
                else math.nan
            )
            coverage = float(coverage_values[local_index])
            output.append(
                {
                    "coverage": coverage,
                    "coverage_shortfall": max(0.0, NOMINAL_COVERAGE - coverage),
                    "mean_set_size": float(mean_size_values[local_index]),
                    "empty_set_rate": float(empty_values[local_index]),
                    "singleton_rate": float(singleton_values[local_index]),
                    "full_set_rate": float(full_values[local_index]),
                    "class_0_coverage": class0_coverage,
                    "class_1_coverage": class1_coverage,
                    "class_coverage_gap": class_gap,
                    "min_subgroup_coverage": minimum_subgroup,
                    "max_subgroup_coverage": maximum_subgroup,
                    "max_subgroup_abs_deviation": maximum_abs_deviation,
                    "max_subgroup_coverage_gap": maximum_gap,
                    "auroc": float(auroc),
                    "auprc": float(auprc),
                    "prevalence": prevalence,
                    "n_target_test": int(n),
                }
            )
    return output


def deterministic_seed(
    dataset: str,
    shift: str,
    model_seed: str,
    budget: float,
    replicate: int,
) -> int:
    components = (
        SCRIPT_VERSION,
        dataset,
        shift,
        model_seed,
        format(budget, ".12g"),
        str(replicate),
    )
    digest = hashlib.sha256("\x1f".join(components).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


def add_reference_deltas(
    row: dict[str, Any],
    reference: Mapping[str, Any],
) -> dict[str, Any]:
    for metric in DELTA_METRICS:
        key = f"delta_vs_source_split_{metric}"
        value = row.get(metric)
        baseline = reference.get(metric)
        try:
            value_float = float(value)
            baseline_float = float(baseline)
        except (TypeError, ValueError):
            row[key] = math.nan
            continue
        if math.isnan(value_float) or math.isnan(baseline_float):
            row[key] = math.nan
        else:
            row[key] = value_float - baseline_float
    return row


def numeric_values(values: Iterable[Any]) -> list[float]:
    output: list[float] = []
    for value in values:
        if value in (None, ""):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isnan(number):
            continue
        output.append(number)
    return output


def numeric_mean(values: Iterable[Any]) -> float:
    numbers = numeric_values(values)
    if not numbers:
        return math.nan
    positive_infinity = any(number == math.inf for number in numbers)
    negative_infinity = any(number == -math.inf for number in numbers)
    if positive_infinity and negative_infinity:
        return math.nan
    if positive_infinity:
        return math.inf
    if negative_infinity:
        return -math.inf
    return float(math.fsum(numbers) / len(numbers))


def empirical_percentile(values: Iterable[Any], probability: float) -> float:
    numbers = sorted(numeric_values(values))
    if not numbers:
        return math.nan
    rank = max(1, min(len(numbers), int(math.ceil(probability * len(numbers)))))
    return float(numbers[rank - 1])


def process_exact_pairs(
    connection: sqlite3.Connection,
    validation: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    metric_rows: list[dict[str, Any]] = []
    count_rows: list[dict[str, Any]] = []
    diagnostic_rows: list[dict[str, Any]] = []
    pairs = list(validation["pairs"])
    for pair_index, pair in enumerate(pairs, start=1):
        dataset = str(pair["dataset"])
        shift = str(pair["shift"])
        seed = str(pair["seed"])
        safe_print(
            f"[compute] pair {pair_index}/{len(pairs)} "
            f"dataset={dataset} shift={shift} seed={seed}"
        )
        source = load_role_arrays(
            connection, dataset, shift, seed, "source_calibration"
        )
        pool = load_role_arrays(
            connection, dataset, shift, seed, "target_calibration_pool"
        )
        test = load_role_arrays(connection, dataset, shift, seed, "target_test")
        subgroup_specs, subgroup_axes = load_subgroup_masks(
            connection,
            dataset,
            shift,
            seed,
            test["row_ids"],
        )
        fixed_utility = (
            auroc_score(test["y"], test["point_score"]),
            average_precision_score(test["y"], test["point_score"]),
        )
        source_q, source_q0, source_q1 = calibration_thresholds(
            source["score0"],
            source["score1"],
            source["y"],
        )
        source_evaluations = evaluate_threshold_batch(
            test["score0"],
            test["score1"],
            test["y"],
            test["point_score"],
            np.asarray([source_q, source_q0]),
            np.asarray([source_q, source_q1]),
            subgroup_specs,
            subgroup_axes,
            fixed_utility,
        )
        source_counts = np.bincount(source["y"], minlength=2)
        source_minority = int(np.argmin(source_counts))
        source_methods = (
            (
                "source_split",
                source_q,
                source_q,
                source_evaluations[0],
            ),
            (
                "source_mondrian",
                source_q0,
                source_q1,
                source_evaluations[1],
            ),
        )
        source_reference: dict[str, Any] | None = None
        staged_source_rows: list[dict[str, Any]] = []
        for method, qhat0, qhat1, metrics in source_methods:
            row = {
                "method": method,
                "dataset": dataset,
                "shift": shift,
                "seed": canonical_scalar(seed),
                "budget_fraction": 0.0,
                "calibration_replicate": -1,
                "calibration_sampling_seed": "",
                "calibration_source": "source_calibration",
                "sampling_scheme": "fixed_source_calibration_partition",
                "n_calibration": int(len(source["y"])),
                "n_calibration_class_0": int(source_counts[0]),
                "n_calibration_class_1": int(source_counts[1]),
                "calibration_minority_class": source_minority,
                "n_calibration_minority": int(source_counts[source_minority]),
                "qhat_0": qhat0,
                "qhat_1": qhat1,
                "n_eligible_subgroups": len(subgroup_specs),
                "n_subgroup_axes": len(subgroup_axes),
                **metrics,
            }
            if method == "source_split":
                source_reference = row
            staged_source_rows.append(row)
        if source_reference is None:
            raise AuditError(
                "Internal source reference was not created.",
                "internal_state_error",
                {"dataset": dataset, "shift": shift, "seed": seed},
            )
        for row in staged_source_rows:
            metric_rows.append(add_reference_deltas(row, source_reference))
        pool_counts = np.bincount(pool["y"], minlength=2)
        pool_minority = int(np.argmin(pool_counts))
        target_domain_n = int(len(pool["y"]) + len(test["y"]))
        for budget in BUDGETS:
            requested = max(
                1, int(math.floor(float(budget) * target_domain_n + 0.5))
            )
            if requested > len(pool["y"]):
                raise AuditError(
                    "Target calibration pool cannot supply a requested budget.",
                    "insufficient_target_calibration_pool",
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": seed,
                        "budget_fraction": budget,
                        "requested_calibration_n": requested,
                        "target_calibration_pool_n": len(pool["y"]),
                        "target_domain_n": target_domain_n,
                    },
                )
            marginal_qhats = np.empty(N_REPLICATES, dtype=float)
            mondrian_qhat0 = np.empty(N_REPLICATES, dtype=float)
            mondrian_qhat1 = np.empty(N_REPLICATES, dtype=float)
            calibration_counts0 = np.empty(N_REPLICATES, dtype=int)
            calibration_counts1 = np.empty(N_REPLICATES, dtype=int)
            sampling_seeds: list[int] = []
            for replicate in range(N_REPLICATES):
                sampling_seed = deterministic_seed(
                    dataset, shift, seed, budget, replicate
                )
                sampling_seeds.append(sampling_seed)
                generator = np.random.default_rng(sampling_seed)
                selected_indices = generator.choice(
                    len(pool["y"]),
                    size=requested,
                    replace=False,
                )
                selected_y = pool["y"][selected_indices]
                selected_counts = np.bincount(selected_y, minlength=2)
                calibration_counts0[replicate] = int(selected_counts[0])
                calibration_counts1[replicate] = int(selected_counts[1])
                qhat, qhat0, qhat1 = calibration_thresholds(
                    pool["score0"][selected_indices],
                    pool["score1"][selected_indices],
                    selected_y,
                )
                marginal_qhats[replicate] = qhat
                mondrian_qhat0[replicate] = qhat0
                mondrian_qhat1[replicate] = qhat1
                selected_ids = sorted(pool["row_ids"][index] for index in selected_indices)
                selected_hash = hashlib.sha256(
                    "\x1f".join(selected_ids).encode("utf-8")
                ).hexdigest()
                count_rows.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": canonical_scalar(seed),
                        "budget_fraction": budget,
                        "calibration_replicate": replicate,
                        "calibration_sampling_seed": sampling_seed,
                        "sampling_scheme": (
                            "simple_random_without_replacement_unstratified"
                        ),
                        "budget_denominator": "target_pool_plus_target_test",
                        "target_domain_n": target_domain_n,
                        "target_calibration_pool_n": int(len(pool["y"])),
                        "n_target_test": int(len(test["y"])),
                        "requested_calibration_n": requested,
                        "n_calibration": requested,
                        "n_calibration_class_0": int(selected_counts[0]),
                        "n_calibration_class_1": int(selected_counts[1]),
                        "pool_class_0": int(pool_counts[0]),
                        "pool_class_1": int(pool_counts[1]),
                        "pool_minority_class": pool_minority,
                        "n_calibration_minority": int(
                            selected_counts[pool_minority]
                        ),
                        "selected_row_ids_sha256": selected_hash,
                        "selected_target_test_overlap": 0,
                    }
                )
            all_qhat0 = np.r_[marginal_qhats, mondrian_qhat0]
            all_qhat1 = np.r_[marginal_qhats, mondrian_qhat1]
            evaluations = evaluate_threshold_batch(
                test["score0"],
                test["score1"],
                test["y"],
                test["point_score"],
                all_qhat0,
                all_qhat1,
                subgroup_specs,
                subgroup_axes,
                fixed_utility,
            )
            for replicate in range(N_REPLICATES):
                for method, qhat0, qhat1, metrics in (
                    (
                        "target_recalibrated_split",
                        marginal_qhats[replicate],
                        marginal_qhats[replicate],
                        evaluations[replicate],
                    ),
                    (
                        "target_recalibrated_mondrian",
                        mondrian_qhat0[replicate],
                        mondrian_qhat1[replicate],
                        evaluations[N_REPLICATES + replicate],
                    ),
                ):
                    row = {
                        "method": method,
                        "dataset": dataset,
                        "shift": shift,
                        "seed": canonical_scalar(seed),
                        "budget_fraction": budget,
                        "calibration_replicate": replicate,
                        "calibration_sampling_seed": sampling_seeds[replicate],
                        "calibration_source": "target_calibration_pool",
                        "sampling_scheme": (
                            "simple_random_without_replacement_unstratified"
                        ),
                        "n_calibration": requested,
                        "n_calibration_class_0": int(
                            calibration_counts0[replicate]
                        ),
                        "n_calibration_class_1": int(
                            calibration_counts1[replicate]
                        ),
                        "calibration_minority_class": pool_minority,
                        "n_calibration_minority": int(
                            (
                                calibration_counts0
                                if pool_minority == 0
                                else calibration_counts1
                            )[replicate]
                        ),
                        "qhat_0": float(qhat0),
                        "qhat_1": float(qhat1),
                        "n_eligible_subgroups": len(subgroup_specs),
                        "n_subgroup_axes": len(subgroup_axes),
                        **metrics,
                    }
                    metric_rows.append(add_reference_deltas(row, source_reference))
            target_qhat_mean = numeric_mean(marginal_qhats)
            threshold_mismatch = (
                target_qhat_mean - source_q
                if not (
                    math.isinf(target_qhat_mean)
                    and math.isinf(source_q)
                    and target_qhat_mean == source_q
                )
                else math.nan
            )
            diagnostic_rows.append(
                {
                    "record_type": "shift_seed",
                    "dataset": dataset,
                    "shift": shift,
                    "seed": canonical_scalar(seed),
                    "budget_fraction": budget,
                    "n_calibration_draws": N_REPLICATES,
                    "source_qhat": source_q,
                    "target_qhat_mean": target_qhat_mean,
                    "target_qhat_p05": empirical_percentile(
                        marginal_qhats, 0.05
                    ),
                    "target_qhat_p95": empirical_percentile(
                        marginal_qhats, 0.95
                    ),
                    "threshold_mismatch_mean": threshold_mismatch,
                    "source_test_coverage": source_reference["coverage"],
                    "source_test_shortfall": source_reference[
                        "coverage_shortfall"
                    ],
                    "n_target_test": int(len(test["y"])),
                    "target_pool_target_test_overlap": 0,
                    "pearson_r": math.nan,
                    "spearman_r": math.nan,
                    "n_shifts": "",
                    "interpretation": (
                        "calibration_only_predictor_disjoint_test_response"
                    ),
                }
            )
    return metric_rows, count_rows, diagnostic_rows


def discover_metric_columns(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    available: set[str] = set()
    for row in rows:
        available.update(map(str, row))
    output = [metric for metric in BASE_METRICS if metric in available]
    for metric in DELTA_METRICS:
        name = f"delta_vs_source_split_{metric}"
        if name in available and name not in output:
            output.append(name)
    for name in sorted(available):
        if name in output:
            continue
        if name.startswith(DYNAMIC_METRIC_PREFIXES):
            if name not in {
                "coverage_shortfall",
                "coverage",
                "threshold_mismatch_mean",
            }:
                output.append(name)
    return output


def group_records(
    rows: Sequence[Mapping[str, Any]],
    keys: Sequence[str],
) -> dict[tuple[Any, ...], list[Mapping[str, Any]]]:
    output: dict[tuple[Any, ...], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        output[tuple(row.get(key) for key in keys)].append(row)
    return output


def summarize_per_shift(
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    metrics = discover_metric_columns(rows)
    grouped = group_records(
        rows, ("method", "dataset", "shift", "budget_fraction")
    )
    output: list[dict[str, Any]] = []
    for key, realizations in sorted(
        grouped.items(),
        key=lambda item: (
            str(item[0][1]),
            str(item[0][2]),
            str(item[0][0]),
            float(item[0][3]),
        ),
    ):
        method, dataset, shift, budget = key
        by_seed = group_records(realizations, ("seed",))
        summary: dict[str, Any] = {
            "method": method,
            "dataset": dataset,
            "shift": shift,
            "budget_fraction": budget,
            "n_seeds": len(by_seed),
            "n_algorithmic_realizations": len(realizations),
            "n_calibration_draws_per_seed": (
                max(
                    (
                        len(seed_rows)
                        for seed_rows in by_seed.values()
                    ),
                    default=0,
                )
                if str(method).startswith("target_")
                else 0
            ),
        }
        for metric in metrics:
            seed_means = [
                numeric_mean(row.get(metric) for row in seed_rows)
                for seed_rows in by_seed.values()
            ]
            summary[f"{metric}_estimate"] = numeric_mean(seed_means)
            summary[f"{metric}_p05"] = empirical_percentile(
                (row.get(metric) for row in realizations), 0.05
            )
            summary[f"{metric}_p95"] = empirical_percentile(
                (row.get(metric) for row in realizations), 0.95
            )
        coverages = numeric_values(row.get("coverage") for row in realizations)
        summary["prob_coverage_below_0_90"] = (
            sum(value < 0.90 for value in coverages) / len(coverages)
            if coverages
            else math.nan
        )
        summary["prob_coverage_below_0_85"] = (
            sum(value < 0.85 for value in coverages) / len(coverages)
            if coverages
            else math.nan
        )
        output.append(summary)
    return output


def estimate_columns(summary_rows: Sequence[Mapping[str, Any]]) -> list[str]:
    available = {
        str(column)
        for row in summary_rows
        for column in row
        if str(column).endswith("_estimate")
    }
    return sorted(available)


def summarize_dataset_and_lodo(
    shift_summary: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    estimates = estimate_columns(shift_summary)
    grouped_dataset = group_records(
        shift_summary, ("dataset", "method", "budget_fraction")
    )
    dataset_rows: list[dict[str, Any]] = []
    for (dataset, method, budget), rows in sorted(
        grouped_dataset.items(),
        key=lambda item: (str(item[0][1]), float(item[0][2]), str(item[0][0])),
    ):
        row: dict[str, Any] = {
            "summary_scope": "dataset",
            "dataset": dataset,
            "omitted_dataset": "",
            "method": method,
            "budget_fraction": budget,
            "n_datasets": 1,
            "n_shifts": len(rows),
        }
        for column in estimates:
            row[column] = numeric_mean(item.get(column) for item in rows)
        row["prob_coverage_below_0_90"] = numeric_mean(
            item.get("prob_coverage_below_0_90") for item in rows
        )
        row["prob_coverage_below_0_85"] = numeric_mean(
            item.get("prob_coverage_below_0_85") for item in rows
        )
        dataset_rows.append(row)
    output = list(dataset_rows)
    grouped_method = group_records(dataset_rows, ("method", "budget_fraction"))
    for (method, budget), rows in sorted(
        grouped_method.items(),
        key=lambda item: (str(item[0][0]), float(item[0][1])),
    ):
        datasets = sorted({str(row["dataset"]) for row in rows})
        equal_row: dict[str, Any] = {
            "summary_scope": "equal_dataset",
            "dataset": "ALL_EQUAL_WEIGHT",
            "omitted_dataset": "",
            "method": method,
            "budget_fraction": budget,
            "n_datasets": len(datasets),
            "n_shifts": int(sum(int(row["n_shifts"]) for row in rows)),
        }
        for column in estimates:
            equal_row[column] = numeric_mean(row.get(column) for row in rows)
        for probability_column in (
            "prob_coverage_below_0_90",
            "prob_coverage_below_0_85",
        ):
            equal_row[probability_column] = numeric_mean(
                row.get(probability_column) for row in rows
            )
        output.append(equal_row)
        if len(datasets) < 2:
            continue
        for omitted in datasets:
            retained = [row for row in rows if str(row["dataset"]) != omitted]
            lodo_row: dict[str, Any] = {
                "summary_scope": "leave_one_dataset_out",
                "dataset": "ALL_EQUAL_WEIGHT",
                "omitted_dataset": omitted,
                "method": method,
                "budget_fraction": budget,
                "n_datasets": len(retained),
                "n_shifts": int(sum(int(row["n_shifts"]) for row in retained)),
            }
            for column in estimates:
                lodo_row[column] = numeric_mean(
                    row.get(column) for row in retained
                )
            for probability_column in (
                "prob_coverage_below_0_90",
                "prob_coverage_below_0_85",
            ):
                lodo_row[probability_column] = numeric_mean(
                    row.get(probability_column) for row in retained
                )
            output.append(lodo_row)
    return output


def rank_values(values: Sequence[float]) -> Any:
    array = np.asarray(values, dtype=float)
    order = np.argsort(array, kind="mergesort")
    ranks = np.empty(len(array), dtype=float)
    start = 0
    while start < len(array):
        stop = start + 1
        while stop < len(array) and array[order[stop]] == array[order[start]]:
            stop += 1
        ranks[order[start:stop]] = 0.5 * (start + stop - 1)
        start = stop
    return ranks


def safe_correlation(left: Sequence[float], right: Sequence[float]) -> float:
    x = np.asarray(left, dtype=float)
    y = np.asarray(right, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    x = x[mask]
    y = y[mask]
    if len(x) < 2 or np.std(x) == 0.0 or np.std(y) == 0.0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


def add_threshold_correlations(
    diagnostic_rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    output = [dict(row) for row in diagnostic_rows]
    grouped = group_records(
        diagnostic_rows,
        ("dataset", "shift", "budget_fraction"),
    )
    shift_rows: list[dict[str, Any]] = []
    for (dataset, shift, budget), rows in sorted(
        grouped.items(),
        key=lambda item: (str(item[0][0]), str(item[0][1]), float(item[0][2])),
    ):
        shift_rows.append(
            {
                "dataset": dataset,
                "shift": shift,
                "budget_fraction": budget,
                "threshold_mismatch_mean": numeric_mean(
                    row.get("threshold_mismatch_mean") for row in rows
                ),
                "source_test_shortfall": numeric_mean(
                    row.get("source_test_shortfall") for row in rows
                ),
            }
        )
    for budget in BUDGETS:
        budget_rows = [
            row
            for row in shift_rows
            if math.isclose(float(row["budget_fraction"]), budget)
        ]
        scopes: list[tuple[str, list[dict[str, Any]]]] = [
            ("ALL_EQUAL_SHIFT", budget_rows)
        ]
        for dataset in sorted({str(row["dataset"]) for row in budget_rows}):
            scopes.append(
                (
                    dataset,
                    [row for row in budget_rows if str(row["dataset"]) == dataset],
                )
            )
        for dataset, rows in scopes:
            x = [float(row["threshold_mismatch_mean"]) for row in rows]
            y = [float(row["source_test_shortfall"]) for row in rows]
            output.append(
                {
                    "record_type": "correlation",
                    "dataset": dataset,
                    "shift": "ALL",
                    "seed": "",
                    "budget_fraction": budget,
                    "n_calibration_draws": "",
                    "source_qhat": "",
                    "target_qhat_mean": "",
                    "target_qhat_p05": "",
                    "target_qhat_p95": "",
                    "threshold_mismatch_mean": "",
                    "source_test_coverage": "",
                    "source_test_shortfall": "",
                    "n_target_test": "",
                    "target_pool_target_test_overlap": 0,
                    "pearson_r": safe_correlation(x, y),
                    "spearman_r": safe_correlation(rank_values(x), rank_values(y)),
                    "n_shifts": len(rows),
                    "interpretation": (
                        "descriptive_association_no_independence_or_p_value_claim"
                    ),
                }
            )
    return output


def task01_output_paths(output_dir: Path) -> dict[str, str]:
    names = (
        "analysis_protocol.json",
        "artifact_audit.json",
        "per_shift_replicate_metrics.csv",
        "calibration_count_audit.csv",
        "disjoint_threshold_diagnostic.csv",
        "per_shift_summary.csv",
        "dataset_and_lodo_summary.csv",
    )
    return {name: str((output_dir / name).resolve()) for name in names}


def run_task01(
    requested_input_dir: Path | None,
    requested_manifest: Path | None,
) -> dict[str, Any]:
    project_root = find_project_root(SCRIPT_PATH)
    output_dir = SCRIPT_DIR / "artifacts" / "remediation" / "task_01"
    output_dir.mkdir(parents=True, exist_ok=True)
    protocol = build_protocol(project_root)
    atomic_write_json(output_dir / "analysis_protocol.json", protocol)
    refs, manifest_audit = discover_artifacts(
        project_root,
        SCRIPT_DIR,
        requested_input_dir,
        requested_manifest,
    )
    candidates = candidate_audit_rows(refs, project_root, SCRIPT_DIR)
    selected = select_row_level_refs(refs)
    if not selected:
        raise AuditError(
            "Required row-level prediction and partition artifacts were not found.",
            "missing_required_artifacts",
            {
                "candidate_count": len(candidates),
                "requirements": [
                    "candidate-label probabilities or two candidate nonconformity scores",
                    "stable row ID",
                    "split role",
                    "binary label",
                    "one or more subgroup columns",
                ],
            },
        )

    with tempfile.TemporaryDirectory(prefix="task01_", dir=SCRIPT_DIR) as temporary:
        database_path = Path(temporary) / "staging.sqlite"
        connection = create_staging_database(database_path)
        try:
            file_audit, score_audit = stage_selected_refs(connection, selected)
            resolution = resolve_staged_rows(connection)
            validation = validate_partitions(connection)
            metric_rows, count_rows, diagnostic_rows = process_exact_pairs(
                connection,
                validation,
            )
        finally:
            connection.close()

    shift_summary = summarize_per_shift(metric_rows)
    dataset_summary = summarize_dataset_and_lodo(shift_summary)
    diagnostics = add_threshold_correlations(diagnostic_rows)
    atomic_write_csv(
        output_dir / "per_shift_replicate_metrics.csv",
        metric_rows,
        ordered_columns(
            metric_rows,
            (
                "method",
                "dataset",
                "shift",
                "seed",
                "budget_fraction",
                "calibration_replicate",
            ),
        ),
    )
    atomic_write_csv(
        output_dir / "calibration_count_audit.csv",
        count_rows,
        ordered_columns(
            count_rows,
            (
                "dataset",
                "shift",
                "seed",
                "budget_fraction",
                "calibration_replicate",
            ),
        ),
    )
    atomic_write_csv(
        output_dir / "disjoint_threshold_diagnostic.csv",
        diagnostics,
        ordered_columns(
            diagnostics,
            (
                "record_type",
                "dataset",
                "shift",
                "seed",
                "budget_fraction",
            ),
        ),
    )
    atomic_write_csv(
        output_dir / "per_shift_summary.csv",
        shift_summary,
        ordered_columns(
            shift_summary,
            ("method", "dataset", "shift", "budget_fraction"),
        ),
    )
    atomic_write_csv(
        output_dir / "dataset_and_lodo_summary.csv",
        dataset_summary,
        ordered_columns(
            dataset_summary,
            (
                "summary_scope",
                "dataset",
                "omitted_dataset",
                "method",
                "budget_fraction",
            ),
        ),
    )

    metadata_by_path = {ref.path.resolve(): ref.metadata for ref in refs}
    selected_inputs: list[dict[str, Any]] = []
    for row in file_audit:
        path = Path(str(row["path"])).resolve()
        selected_inputs.append(
            {
                **row,
                **metadata_by_path.get(path, {}),
                "selected": True,
                "validated": True,
            }
        )
    covariate_artifacts: list[dict[str, Any]] = []
    for ref in refs:
        if normalize_name(ref.metadata.get("artifact_role", "")) != "domain_covariates":
            continue
        covariate_artifacts.append(
            {
                "path": str(ref.path.resolve()),
                "selected": True,
                "validated": True,
                "selected_reason": "task_02_domain_covariates",
                "sha256": sha256_file(ref.path),
                "size_bytes": ref.path.stat().st_size,
                **ref.metadata,
            }
        )
    artifact_audit = {
        "schema_version": "remediation.task_01.artifact_audit.v2",
        "status": "success",
        "created_at_utc": utc_now(),
        "manifest_audit": manifest_audit,
        "candidate_artifacts": candidates,
        "selected_input_files": selected_inputs,
        "covariate_artifacts": covariate_artifacts,
        "score_audit": score_audit,
        "resolution": resolution,
        "partition_validation": validation,
        "covariate_columns": sorted(
            {
                normalize_name(name)
                for ref in refs
                for name in ref.metadata.get("covariate_columns", [])
            }
        ),
        "numeric_covariates": sorted(
            {
                normalize_name(name)
                for ref in refs
                for name in ref.metadata.get("numeric_covariates", [])
            }
        ),
        "categorical_covariates": sorted(
            {
                normalize_name(name)
                for ref in refs
                for name in ref.metadata.get("categorical_covariates", [])
            }
        ),
        "outputs": task01_output_paths(output_dir),
    }
    atomic_write_json(output_dir / "artifact_audit.json", artifact_audit)
    result = {
        "schema_version": "remediation.task_01.result.v2",
        "status": "success",
        "task": "dependence-aware utility and calibration-budget audit",
        "created_at_utc": utc_now(),
        "counts": {
            "non_pseudo_shifts": validation["non_pseudo_shift_count"],
            "shift_seed_pairs": validation["shift_seed_pair_count"],
            "per_shift_replicate_metric_rows": len(metric_rows),
            "calibration_count_rows": len(count_rows),
            "per_shift_summary_rows": len(shift_summary),
            "dataset_and_lodo_summary_rows": len(dataset_summary),
        },
        "success_criteria": {
            "exactly_12_non_pseudo_shifts": (
                validation["non_pseudo_shift_count"] == EXPECTED_SHIFTS
            ),
            "exactly_60_shift_seed_pairs": (
                validation["shift_seed_pair_count"] == EXPECTED_SHIFT_SEED_PAIRS
            ),
            "one_hundred_draws_per_pair_budget": (
                len(count_rows)
                == EXPECTED_SHIFT_SEED_PAIRS * len(BUDGETS) * N_REPLICATES
            ),
            "zero_target_pool_test_overlap": (
                validation["total_target_pool_test_overlap"] == 0
            ),
            "dataset_and_lodo_summaries": bool(dataset_summary),
        },
        "outputs": task01_output_paths(output_dir),
    }
    atomic_write_json(SCRIPT_DIR / "results.json", result)
    return result


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = run_task01(args.input_dir, args.manifest)
        safe_print(
            f"[done] status={result['status']} "
            f"pairs={result['counts']['shift_seed_pairs']} "
            f"metric_rows={result['counts']['per_shift_replicate_metric_rows']}"
        )
        return 0
    except AuditError as exc:
        result = {
            "schema_version": "remediation.task_01.result.v2",
            "status": "blocked",
            "task": "dependence-aware utility and calibration-budget audit",
            "error_type": exc.error_type,
            "message": str(exc),
            "details": exc.details,
            "created_at_utc": utc_now(),
        }
        atomic_write_json(SCRIPT_DIR / "results.json", result)
        safe_print(f"[blocked] {exc.error_type}: {exc}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
