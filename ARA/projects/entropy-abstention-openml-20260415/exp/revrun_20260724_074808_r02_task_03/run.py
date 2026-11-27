#!/usr/bin/env python3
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

import hashlib
import importlib.metadata as importlib_metadata
import json
import math
import os
import pwd
import re
import site
import sys
import tempfile
import traceback
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            pass
    except OSError as exc:
        if exc.errno != 32:
            raise
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            pass


def prepare_import_path() -> None:
    account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates = [
        site.getusersitepackages(),
        str(account_home / ".local" / "lib" / version / "site-packages"),
        str(account_home / ".ara_venv" / "lib" / version / "site-packages"),
    ]
    for candidate in candidates:
        package_dir = Path(candidate)
        if (
            (package_dir / "numpy").is_dir()
            and (package_dir / "pandas").is_dir()
            and candidate not in sys.path
        ):
            sys.path.insert(0, candidate)
            return


prepare_import_path()

try:
    import numpy as np
    import pandas as pd
except ImportError as exc:
    raise SystemExit(f"Required local package is unavailable: {exc}") from exc


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_DIR = next(
    (path for path in (SCRIPT_DIR, *SCRIPT_DIR.parents) if path.name == "exp"),
    SCRIPT_DIR.parent,
)
PROJECT_ROOT = EXP_DIR.parent
FINAL_DIR = SCRIPT_DIR / "remediation" / "final"
RESULTS_PATH = SCRIPT_DIR / "results.json"
RESEARCH_SEED_PATH = SCRIPT_DIR / "research_seed.json"

BOOTSTRAP_REPLICATES = 20_000
BOOTSTRAP_SEED = 20_260_724
EQUIVALENCE_MARGIN = 0.005
ALPHA = 0.05
ORACLE_TOLERANCE = 1e-10
SIGN_ENUMERATION_LIMIT = 20
MFEAT_CLUSTER_DEFAULT = "mfeat_source_cluster"
MFEAT_VIEW_DEFAULTS = {
    "12-mfeat-factors",
    "14-mfeat-fourier",
    "16-mfeat-karhunen",
}
EXPECTED_STRATA = ("verified", "untunable", "failed")

SOURCE_ALIASES = ("source_id", "source", "dataset_slug", "dataset", "dataset_id")
LEARNER_ALIASES = ("learner_id", "learner", "model_name", "model", "classifier")
LEARNER_FAMILY_ALIASES = ("learner_family", "model_family", "classifier_family")
OUTER_SPLIT_ALIASES = (
    "outer_split_id",
    "outer_split",
    "outer_split_seed",
    "split_seed",
    "outer_seed",
    "repeat_id",
    "repeat",
    "fold_id",
    "fold",
)
LEARNER_SEED_ALIASES = (
    "learner_seed",
    "model_seed",
    "fit_seed",
    "training_seed",
    "algorithm_seed",
)
GENERIC_RUN_ALIASES = ("run_id", "cell_id", "seed", "random_seed")
METHOD_ALIASES = ("calibration_method", "calibrator", "method", "condition")
SCORE_ALIASES = ("score_name", "score", "uncertainty_score")
TIE_ALIASES = ("tie_convention", "tie_policy", "tie_method")
ELIGIBLE_ALIASES = ("primary_eligible", "authoritative", "confirmatory_eligible")
FAMILY_ALIASES = ("family_id", "artifact_family", "benchmark_family")
REGIME_ALIASES = ("calibration_regime", "regime", "calibration_fraction")
ID_ALIASES = (
    "test_sample_ids",
    "test_indices",
    "sample_ids",
    "row_index",
    "row_indices",
    "example_id",
    "instance_id",
    "index",
    "indices",
    "id",
)
LABEL_ALIASES = (
    "test_labels",
    "test_y",
    "y_test",
    "test_targets",
    "y_true",
    "true_label_index",
    "label_index",
    "labels",
    "targets",
    "target",
    "label",
    "y",
)
PROBABILITY_ALIASES = (
    "test_probabilities",
    "probabilities",
    "class_probabilities",
    "y_proba",
    "y_prob",
    "pred_proba",
    "prediction_probabilities",
    "probs",
)

PRIMARY_COLUMNS = [
    "contrast_ordinal",
    "contrast_id",
    "calibration_method",
    "reference_method",
    "score_name",
    "outcome",
    "effect_definition",
    "analysis_status",
    "inferential_role",
    "source_count",
    "source_view_count",
    "learner_count",
    "source_learner_count",
    "paired_cell_count",
    "pairing_coverage",
    "estimate",
    "ci95_low",
    "ci95_high",
    "ci95_width",
    "ci90_low",
    "ci90_high",
    "ci90_width",
    "absolute_margin",
    "ci95_width_to_margin",
    "ci95_width_to_equivalence_band",
    "precision_assessment",
    "p_value_raw",
    "p_value_holm",
    "primary_test",
    "sign_assignment_count",
    "bootstrap_replicates",
    "bootstrap_seed",
    "practical_equivalence",
    "minimum_effect_decision",
    "confirmatory",
    "claim_disposition",
    "blocking_reason",
]

SOURCE_EFFECT_COLUMNS = [
    "contrast_ordinal",
    "contrast_id",
    "calibration_method",
    "source_cluster",
    "source_views",
    "source_view_count",
    "effect",
    "learner_count",
    "paired_repetition_count",
    "inferential_role",
]

LOSO_COLUMNS = [
    "contrast_ordinal",
    "contrast_id",
    "calibration_method",
    "omitted_source",
    "full_estimate",
    "leave_one_source_out_estimate",
    "signed_change",
    "influence_abs",
    "influence_rank_descending",
    "selection_label",
]

HETEROGENEITY_COLUMNS = [
    "contrast_ordinal",
    "contrast_id",
    "calibration_method",
    "learner_family",
    "source_count",
    "mean_effect",
    "effect_sd_across_sources",
    "interaction_rms",
    "interaction_rms_rank_descending",
]

CONVERGENCE_COLUMNS = [
    "convergence_stratum",
    "cell_count",
    "cell_rate",
    "performance_eligible_count",
    "paired_cell_count",
    "source_count",
    "estimate",
    "analysis_status",
]

TIE_COLUMNS = [
    "contrast_ordinal",
    "contrast_id",
    "calibration_method",
    "paired_cell_count",
    "cell_bounds_spanning_zero_count",
    "cell_bounds_spanning_zero_rate",
    "source_bounds_spanning_zero_count",
    "expected_tie_estimate",
    "aggregate_lower_bound",
    "aggregate_upper_bound",
    "aggregate_direction_robust",
    "used_in_primary_p_value",
]


class AnalysisError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_ready(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_ready(item) for item in value]
    if isinstance(value, np.generic):
        return json_ready(value.item())
    if isinstance(value, np.ndarray):
        return json_ready(value.tolist())
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is pd.NA:
        return None
    return value


def write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(json_ready(payload), handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
    os.replace(temporary, path)


def write_csv(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temporary, index=False, float_format="%.17g", lineterminator="\n")
    os.replace(temporary, path)


def display_path(path: Path) -> str:
    resolved = path.resolve()
    for base in (SCRIPT_DIR, PROJECT_ROOT):
        try:
            return resolved.relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
    return resolved.as_posix()


def first_column(frame: pd.DataFrame, aliases: Iterable[str]) -> str | None:
    lower = {str(column).lower(): str(column) for column in frame.columns}
    for alias in aliases:
        if alias.lower() in lower:
            return lower[alias.lower()]
    return None


def require_column(frame: pd.DataFrame, aliases: Iterable[str], label: str) -> str:
    column = first_column(frame, aliases)
    if column is None:
        raise AnalysisError(
            f"Cannot identify {label}; available columns are {list(map(str, frame.columns))}"
        )
    return column


def boolean_series(values: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(values):
        return values.fillna(False).astype(bool)
    numeric = pd.to_numeric(values, errors="coerce")
    text = values.astype(str).str.strip().str.lower()
    return numeric.eq(1) | text.isin({"true", "t", "yes", "y", "eligible", "verified"})


def discover_families(columns: Iterable[str]) -> dict[str, list[str]]:
    names = list(map(str, columns))
    return {
        prefix: sorted(column for column in names if column.lower().startswith(prefix))
        for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    }


def package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for package in ("numpy", "pandas", "matplotlib"):
        try:
            versions[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            versions[package] = "unavailable"
    return versions


def dependency_candidates(task_suffix: str, relative: Path) -> list[Path]:
    candidates = [SCRIPT_DIR / relative, PROJECT_ROOT / relative]
    match = re.match(r"^(.*)_task_03$", SCRIPT_DIR.name)
    if match:
        candidates.append(
            SCRIPT_DIR.parent / f"{match.group(1)}_task_{task_suffix}" / relative
        )
    return candidates


def resolve_input(
    environment_name: str,
    task_suffix: str,
    relative: str,
    *,
    required: bool,
) -> Path | None:
    candidates: list[Path] = []
    configured = os.environ.get(environment_name)
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.extend(dependency_candidates(task_suffix, Path(relative)))
    seen: set[str] = set()
    checked: list[str] = []
    for candidate in candidates:
        resolved = candidate.resolve()
        key = resolved.as_posix()
        if key in seen:
            continue
        seen.add(key)
        checked.append(key)
        if resolved.is_file():
            return resolved
    if required:
        raise AnalysisError(f"Required input {relative} was not found; checked {checked}")
    return None


def resolve_reference(value: Any, bases: Sequence[Path]) -> Path | None:
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    raw = Path(str(value)).expanduser()
    candidates = [raw] if raw.is_absolute() else []
    candidates.extend(base / raw for base in bases)
    candidates.extend((PROJECT_ROOT / raw, EXP_DIR / raw, SCRIPT_DIR / raw))
    seen: set[str] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.as_posix() in seen:
            continue
        seen.add(resolved.as_posix())
        if resolved.is_file():
            return resolved
    return None


def load_json_object(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise AnalysisError(f"{path.name} must contain a JSON object")
    return payload


def inspect_npz(path: Path | None) -> list[str]:
    if path is None:
        return []
    with np.load(path, allow_pickle=False) as archive:
        return sorted(map(str, archive.files))


def extract_contrasts(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw = document.get("contrasts")
    if raw is None:
        raw = document.get("primary_comparisons")
    if not isinstance(raw, list):
        raise AnalysisError(
            "Frozen contrast JSON lacks a list under 'contrasts' or 'primary_comparisons'"
        )
    contrasts: list[dict[str, Any]] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, Mapping):
            raise AnalysisError(f"Frozen contrast {index} is not an object")
        definition = item.get("definition", item)
        if not isinstance(definition, Mapping):
            raise AnalysisError(f"Frozen contrast {index} lacks a definition object")
        required = ("calibration_method", "score_name", "outcome")
        missing = [key for key in required if key not in definition]
        if missing:
            raise AnalysisError(f"Frozen contrast {index} lacks keys {missing}")
        method = str(definition["calibration_method"])
        reference = str(definition.get("reference", "raw/full"))
        reference_method = reference.split("/", 1)[0] or "raw"
        contrasts.append(
            {
                "ordinal": int(item.get("ordinal", index)),
                "definition": dict(definition),
                "effect_direction": dict(item.get("effect_direction", {})),
                "method": method,
                "reference_method": reference_method,
                "score_name": str(definition["score_name"]),
                "outcome": str(definition["outcome"]),
                "contrast_id": f"{method}_vs_{reference_method}",
            }
        )
    if len(contrasts) != 4:
        raise AnalysisError(
            f"Expected exactly four frozen contrasts, observed {len(contrasts)}"
        )
    ordinals = [item["ordinal"] for item in contrasts]
    if len(set(ordinals)) != 4:
        raise AnalysisError("Frozen contrast ordinals are not unique")
    return sorted(contrasts, key=lambda item: item["ordinal"])


def normalize_source(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def source_cluster_mapping(
    document: Mapping[str, Any], source_values: Iterable[Any]
) -> tuple[dict[str, str], dict[str, Any]]:
    sources = sorted({str(value) for value in source_values if not pd.isna(value)})
    mapping = {source: source for source in sources}
    metadata: dict[str, Any] = {
        "source": "identity",
        "mfeat_views": [],
        "mfeat_cluster_id": None,
    }
    source_spec: dict[str, Any] | None = None
    source_path = document.get("source_path")
    if source_path:
        resolved = resolve_reference(source_path, (PROJECT_ROOT, EXP_DIR, SCRIPT_DIR))
        if resolved:
            try:
                source_spec = load_json_object(resolved)
                metadata["specification_path"] = display_path(resolved)
            except (OSError, ValueError, AnalysisError):
                source_spec = None
    estimand = source_spec.get("primary_estimand", {}) if source_spec else {}
    views = estimand.get("mfeat_views", []) if isinstance(estimand, Mapping) else []
    cluster_id = (
        estimand.get("mfeat_cluster_id", MFEAT_CLUSTER_DEFAULT)
        if isinstance(estimand, Mapping)
        else MFEAT_CLUSTER_DEFAULT
    )
    normalized_views = {normalize_source(view) for view in views}
    if not normalized_views:
        normalized_views = {normalize_source(view) for view in MFEAT_VIEW_DEFAULTS}
    matched = [source for source in sources if normalize_source(source) in normalized_views]
    if len(matched) >= 2:
        for source in matched:
            mapping[source] = str(cluster_id)
        metadata.update(
            {
                "source": "frozen_primary_estimand"
                if source_spec
                else "prespecified_mfeat_fallback",
                "mfeat_views": matched,
                "mfeat_cluster_id": str(cluster_id),
            }
        )
    return mapping, metadata


def validate_probabilities(probabilities: np.ndarray, context: str) -> np.ndarray:
    array = np.asarray(probabilities, dtype=np.float64)
    if array.ndim != 2 or array.shape[0] == 0 or array.shape[1] < 2:
        raise AnalysisError(f"{context} has invalid probability shape {array.shape}")
    if not np.all(np.isfinite(array)):
        raise AnalysisError(f"{context} contains nonfinite probabilities")
    if float(array.min()) < -1e-10 or float(array.max()) > 1.0 + 1e-10:
        raise AnalysisError(f"{context} contains values outside probability bounds")
    array = np.clip(array, 0.0, 1.0)
    row_sums = array.sum(axis=1)
    if np.any(row_sums <= 0.0) or not np.all(np.isfinite(row_sums)):
        raise AnalysisError(f"{context} contains invalid probability row sums")
    return array / row_sums[:, None]


def load_npz_array(path: Path, aliases: Sequence[str]) -> tuple[np.ndarray, str]:
    with np.load(path, allow_pickle=False) as archive:
        lower = {str(key).lower(): str(key) for key in archive.files}
        for alias in aliases:
            if alias.lower() in lower:
                key = lower[alias.lower()]
                try:
                    return np.asarray(archive[key]), key
                except ValueError as exc:
                    raise AnalysisError(
                        f"{path.name}:{key} cannot be safely loaded without pickle"
                    ) from exc
    raise AnalysisError(f"{path.name} lacks any of the arrays {list(aliases)}")


def canonical_ids(values: np.ndarray) -> np.ndarray:
    flat = np.asarray(values).reshape(-1)
    result: list[str] = []
    for value in flat:
        if isinstance(value, (np.integer, int)):
            result.append(str(int(value)))
        elif isinstance(value, (np.floating, float)) and float(value).is_integer():
            result.append(str(int(value)))
        else:
            result.append(str(value))
    return np.asarray(result, dtype=np.str_)


def entropy_score(probabilities: np.ndarray) -> np.ndarray:
    values = np.asarray(probabilities, dtype=np.float64)
    terms = np.zeros_like(values)
    positive = values > 0.0
    terms[positive] = values[positive] * np.log(values[positive])
    return -terms.sum(axis=1)


def oracle_risk_curve(errors: np.ndarray) -> np.ndarray:
    error_vector = np.asarray(errors, dtype=np.int64).reshape(-1)
    n = len(error_vector)
    correct_count = n - int(error_vector.sum())
    accepted = np.arange(1, n + 1, dtype=np.float64)
    return np.maximum(0.0, accepted - float(correct_count)) / accepted


def expected_tie_curve(scores: np.ndarray, errors: np.ndarray) -> dict[str, Any]:
    score_vector = np.asarray(scores, dtype=np.float64).reshape(-1)
    error_vector = np.asarray(errors, dtype=np.int64).reshape(-1)
    if (
        score_vector.size == 0
        or score_vector.size != error_vector.size
        or not np.all(np.isfinite(score_vector))
        or not np.all((error_vector == 0) | (error_vector == 1))
    ):
        raise AnalysisError("Expected-tie inputs must be finite, binary, aligned, and nonempty")
    order = np.argsort(score_vector, kind="quicksort")
    ordered_scores = score_vector[order]
    ordered_errors = error_vector[order]
    boundaries = np.flatnonzero(ordered_scores[1:] != ordered_scores[:-1]) + 1
    starts = np.r_[0, boundaries]
    stops = np.r_[boundaries, len(ordered_scores)]
    expected_risk = np.empty(len(score_vector), dtype=np.float64)
    lower_risk = np.empty(len(score_vector), dtype=np.float64)
    upper_risk = np.empty(len(score_vector), dtype=np.float64)
    previous_count = 0
    previous_errors = 0
    mixed_ties = 0
    tied_examples = 0
    max_tie = 1
    for start, stop in zip(starts, stops):
        size = int(stop - start)
        block_errors = int(ordered_errors[start:stop].sum())
        offset = np.arange(1, size + 1, dtype=np.float64)
        denominator = previous_count + offset
        expected_errors = previous_errors + offset * block_errors / size
        correct_count = size - block_errors
        lower_errors = previous_errors + np.maximum(0.0, offset - correct_count)
        upper_errors = previous_errors + np.minimum(offset, block_errors)
        expected_risk[start:stop] = expected_errors / denominator
        lower_risk[start:stop] = lower_errors / denominator
        upper_risk[start:stop] = upper_errors / denominator
        if size > 1:
            tied_examples += size
            max_tie = max(max_tie, size)
            if 0 < block_errors < size:
                mixed_ties += 1
        previous_count += size
        previous_errors += block_errors
    oracle_curve = oracle_risk_curve(error_vector)
    aurc = float(expected_risk.mean())
    oracle_aurc = float(oracle_curve.mean())
    eaurc = aurc - oracle_aurc
    if eaurc < -ORACLE_TOLERANCE:
        raise AnalysisError(
            f"Expected-tie AURC {aurc} falls below oracle AURC {oracle_aurc}"
        )
    if eaurc < 0.0:
        eaurc = 0.0
    return {
        "coverage": np.arange(1, len(score_vector) + 1, dtype=np.float64)
        / len(score_vector),
        "risk": expected_risk,
        "oracle_risk": oracle_curve,
        "aurc": aurc,
        "oracle_aurc": oracle_aurc,
        "eaurc": eaurc,
        "correct_first_aurc_bound": float(lower_risk.mean()),
        "error_first_aurc_bound": float(upper_risk.mean()),
        "mixed_tie_group_count": mixed_ties,
        "tied_example_count": tied_examples,
        "max_tie_size": max_tie,
    }


def derive_odir_metrics(
    index: pd.DataFrame,
    odir_root: Path,
    schema_log: dict[str, Any],
) -> tuple[pd.DataFrame, list[str]]:
    if index.empty:
        return pd.DataFrame(), []
    source_col = require_column(index, SOURCE_ALIASES, "ODIR source")
    learner_col = require_column(index, LEARNER_ALIASES, "ODIR learner")
    prediction_col = require_column(
        index, ("prediction_path", "test_prediction_path"), "ODIR prediction path"
    )
    raw_path_col = require_column(
        index, ("raw_test_path", "reference_test_path"), "ODIR raw test path"
    )
    eligible_col = first_column(index, ("performance_eligible", *ELIGIBLE_ALIASES))
    stratum_col = first_column(index, ("convergence_stratum", "stratum", "result_status"))
    selected = index.copy()
    if eligible_col:
        selected = selected[boolean_series(selected[eligible_col])]
    if stratum_col:
        selected = selected[
            selected[stratum_col].astype(str).str.lower().eq("verified")
        ]
    if selected.empty:
        return pd.DataFrame(), []
    outer_col = first_column(selected, OUTER_SPLIT_ALIASES)
    seed_col = first_column(selected, LEARNER_SEED_ALIASES)
    family_col = first_column(selected, FAMILY_ALIASES)
    learner_family_col = first_column(selected, LEARNER_FAMILY_ALIASES)
    failures: list[str] = []
    rows: list[dict[str, Any]] = []
    bases = (odir_root, odir_root.parent, odir_root.parent.parent, SCRIPT_DIR)
    for row_number, (_, row) in enumerate(selected.iterrows(), start=1):
        context = (
            f"{row[source_col]}/{row[learner_col]}/"
            f"{row[outer_col] if outer_col else row_number}"
        )
        try:
            prediction_path = resolve_reference(row[prediction_col], bases)
            raw_path = resolve_reference(row[raw_path_col], bases)
            if prediction_path is None or raw_path is None:
                raise AnalysisError("prediction or raw reference path is missing")
            probabilities_raw, probability_key = load_npz_array(
                prediction_path, PROBABILITY_ALIASES
            )
            probabilities = validate_probabilities(
                probabilities_raw, f"ODIR predictions {context}"
            )
            odir_ids_raw, odir_id_key = load_npz_array(prediction_path, ID_ALIASES)
            odir_ids = canonical_ids(odir_ids_raw)
            raw_ids_raw, raw_id_key = load_npz_array(raw_path, ID_ALIASES)
            raw_ids = canonical_ids(raw_ids_raw)
            labels_raw, label_key = load_npz_array(raw_path, LABEL_ALIASES)
            labels = np.asarray(labels_raw).reshape(-1)
            if not np.issubdtype(labels.dtype, np.integer):
                numeric = pd.to_numeric(pd.Series(labels), errors="coerce").to_numpy()
                if not np.all(np.isfinite(numeric)) or not np.all(numeric == np.floor(numeric)):
                    raise AnalysisError("raw test labels are not integer class indices")
                labels = numeric.astype(np.int64)
            else:
                labels = labels.astype(np.int64, copy=False)
            if (
                len(odir_ids) != len(probabilities)
                or len(raw_ids) != len(labels)
                or len(set(odir_ids.tolist())) != len(odir_ids)
                or len(set(raw_ids.tolist())) != len(raw_ids)
            ):
                raise AnalysisError("sample identifiers are duplicated or misaligned")
            raw_lookup = {sample_id: idx for idx, sample_id in enumerate(raw_ids.tolist())}
            if set(odir_ids.tolist()) != set(raw_ids.tolist()):
                raise AnalysisError("ODIR and raw test sample identifiers differ")
            aligned_labels = labels[
                np.asarray([raw_lookup[item] for item in odir_ids.tolist()], dtype=np.int64)
            ]
            if (
                aligned_labels.min(initial=0) < 0
                or aligned_labels.max(initial=0) >= probabilities.shape[1]
            ):
                raise AnalysisError("test labels are incompatible with probability columns")
            errors = (np.argmax(probabilities, axis=1) != aligned_labels).astype(np.int64)
            curve = expected_tie_curve(entropy_score(probabilities), errors)
            rows.append(
                {
                    "family_id": str(row[family_col]) if family_col else "authoritative",
                    "provenance_role": "verified_odir",
                    "primary_eligible": True,
                    "source_id": str(row[source_col]),
                    "outer_split_id": str(row[outer_col]) if outer_col else f"cell_{row_number}",
                    "learner_id": str(row[learner_col]),
                    "learner_family": (
                        str(row[learner_family_col])
                        if learner_family_col
                        else str(row[learner_col])
                    ),
                    "learner_seed": str(row[seed_col]) if seed_col else f"cell_{row_number}",
                    "calibration_method": "dirichlet_odir",
                    "probability_variant": "calibrated",
                    "score_name": "entropy",
                    "tie_convention": "analytic_expected_within_exact_float64_ties",
                    "correctness_definition": "condition_argmax",
                    "n_examples": len(errors),
                    "n_errors": int(errors.sum()),
                    "accuracy": float(1.0 - errors.mean()),
                    "aurc": curve["aurc"],
                    "oracle_aurc": curve["oracle_aurc"],
                    "eaurc": curve["eaurc"],
                    "correct_first_aurc_bound": curve["correct_first_aurc_bound"],
                    "error_first_aurc_bound": curve["error_first_aurc_bound"],
                    "mixed_tie_group_count": curve["mixed_tie_group_count"],
                    "tied_example_count": curve["tied_example_count"],
                    "max_tie_size": curve["max_tie_size"],
                    "test_prediction_path": display_path(prediction_path),
                    "raw_test_path": display_path(raw_path),
                    "convergence_stratum": "verified",
                    "_prediction_path_absolute": prediction_path.as_posix(),
                    "_raw_test_path_absolute": raw_path.as_posix(),
                    "_npz_probability_key": probability_key,
                    "_npz_id_key": odir_id_key,
                    "_raw_npz_id_key": raw_id_key,
                    "_raw_npz_label_key": label_key,
                }
            )
        except Exception as exc:
            failures.append(f"{context}: {type(exc).__name__}: {exc}")
    schema_log["odir_metric_derivation_failures"] = failures
    return pd.DataFrame(rows), failures


def select_authoritative_expected_rows(frame: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    tie_col = first_column(frame, TIE_ALIASES)
    if tie_col is None:
        return frame.iloc[0:0].copy(), "tie_convention_column_missing"
    expected_mask = frame[tie_col].astype(str).str.lower().str.contains(
        r"analytic.*expected|expected.*tie", regex=True, na=False
    )
    eligible_col = first_column(frame, ELIGIBLE_ALIASES)
    if eligible_col:
        eligible_mask = boolean_series(frame[eligible_col])
        reason = "primary_eligible_flag"
    else:
        role_col = first_column(frame, ("provenance_role", "analysis_role", "role"))
        if role_col:
            eligible_mask = frame[role_col].astype(str).str.lower().str.contains(
                r"authoritative|confirmatory|verified", regex=True, na=False
            )
            reason = "authoritative_role"
        else:
            eligible_mask = pd.Series(False, index=frame.index)
            reason = "authoritative_eligibility_not_certifiable"
    return frame[expected_mask & eligible_mask].copy(), reason


def validate_oracle_invariant(frame: pd.DataFrame) -> dict[str, Any]:
    result = {
        "checked_row_count": 0,
        "violation_count": 0,
        "minimum_eaurc": None,
        "maximum_identity_error": None,
        "passed": False,
    }
    required = {"aurc", "oracle_aurc", "eaurc"}
    if not required.issubset(frame.columns) or frame.empty:
        return result
    values = frame[list(required)].apply(pd.to_numeric, errors="coerce")
    finite = np.isfinite(values.to_numpy()).all(axis=1)
    checked = values.loc[finite]
    result["checked_row_count"] = int(len(checked))
    if checked.empty:
        return result
    identity_error = np.abs(
        checked["eaurc"].to_numpy()
        - (checked["aurc"].to_numpy() - checked["oracle_aurc"].to_numpy())
    )
    violations = (
        checked["aurc"].to_numpy() < checked["oracle_aurc"].to_numpy() - ORACLE_TOLERANCE
    ) | (checked["eaurc"].to_numpy() < -ORACLE_TOLERANCE) | (
        identity_error > ORACLE_TOLERANCE
    )
    result.update(
        {
            "violation_count": int(violations.sum()),
            "minimum_eaurc": float(checked["eaurc"].min()),
            "maximum_identity_error": float(identity_error.max(initial=0.0)),
            "passed": bool(not violations.any()),
        }
    )
    return result


def contrast_filter(
    frame: pd.DataFrame,
    contrast: Mapping[str, Any],
    method_value: str,
) -> pd.DataFrame:
    method_col = require_column(frame, METHOD_ALIASES, "calibration method")
    score_col = require_column(frame, SCORE_ALIASES, "score name")
    selected = frame[
        frame[method_col].astype(str).str.lower().eq(method_value.lower())
        & frame[score_col].astype(str).str.lower().eq(
            str(contrast["score_name"]).lower()
        )
    ].copy()
    regime_col = first_column(frame, REGIME_ALIASES)
    regime = contrast["definition"].get("calibration_regime")
    if regime_col and regime is not None and method_value.lower() != "raw":
        selected = selected[
            selected[regime_col].astype(str).str.lower().eq(str(regime).lower())
        ]
    return selected


def metric_column(frame: pd.DataFrame, desired: str) -> str | None:
    lower = {str(column).lower(): str(column) for column in frame.columns}
    candidates = [
        desired,
        desired.replace("-", "_"),
        desired.replace("_", ""),
        f"expected_{desired}",
        "e_aurc" if desired.lower() == "eaurc" else "",
    ]
    for candidate in candidates:
        if candidate and candidate.lower() in lower:
            return lower[candidate.lower()]
    numeric_candidates = [
        str(column)
        for column in frame.columns
        if pd.api.types.is_numeric_dtype(frame[column])
        and str(column).lower() in {"eaurc", "aurc", "expected_eaurc"}
    ]
    return numeric_candidates[0] if len(numeric_candidates) == 1 else None


def pairing_keys(frame: pd.DataFrame) -> tuple[list[str], dict[str, str]]:
    source_col = require_column(frame, SOURCE_ALIASES, "source")
    learner_col = require_column(frame, LEARNER_ALIASES, "learner")
    keys = [source_col, learner_col]
    semantic = {"source": source_col, "learner": learner_col}
    for name, aliases in (
        ("outer_split", OUTER_SPLIT_ALIASES),
        ("learner_seed", LEARNER_SEED_ALIASES),
    ):
        column = first_column(frame, aliases)
        if column and column not in keys:
            keys.append(column)
            semantic[name] = column
    if len(keys) == 2:
        run_col = first_column(frame, GENERIC_RUN_ALIASES)
        if run_col and run_col not in keys:
            keys.append(run_col)
            semantic["run"] = run_col
    family_col = first_column(frame, FAMILY_ALIASES)
    if family_col and family_col not in keys:
        keys.insert(0, family_col)
        semantic["family"] = family_col
    return keys, semantic


def tie_eaurc_bounds(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series] | None:
    lower_col = first_column(
        frame,
        (
            "correct_first_eaurc_bound",
            "eaurc_correct_first_bound",
            "lower_eaurc_bound",
        ),
    )
    upper_col = first_column(
        frame,
        (
            "error_first_eaurc_bound",
            "eaurc_error_first_bound",
            "upper_eaurc_bound",
        ),
    )
    if lower_col and upper_col:
        return (
            pd.to_numeric(frame[lower_col], errors="coerce"),
            pd.to_numeric(frame[upper_col], errors="coerce"),
        )
    lower_aurc = first_column(
        frame, ("correct_first_aurc_bound", "lower_aurc_bound")
    )
    upper_aurc = first_column(
        frame, ("error_first_aurc_bound", "upper_aurc_bound")
    )
    oracle = first_column(frame, ("oracle_aurc", "expected_oracle_aurc"))
    if lower_aurc and upper_aurc and oracle:
        oracle_values = pd.to_numeric(frame[oracle], errors="coerce")
        return (
            pd.to_numeric(frame[lower_aurc], errors="coerce") - oracle_values,
            pd.to_numeric(frame[upper_aurc], errors="coerce") - oracle_values,
        )
    return None


def aggregate_nested(
    paired: pd.DataFrame,
    semantic: Mapping[str, str],
    source_map: Mapping[str, str],
    value_columns: Sequence[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    source_col = semantic["source"]
    learner_col = semantic["learner"]
    work = paired.copy()
    work["_source_view"] = work[source_col].astype(str)
    work["_source_cluster"] = work["_source_view"].map(
        lambda value: source_map.get(value, value)
    )
    learner_family_col = first_column(work, LEARNER_FAMILY_ALIASES)
    if learner_family_col is None:
        work["_learner_family"] = work[learner_col].astype(str)
        learner_family_col = "_learner_family"
    view_learner_group = [
        "_source_cluster",
        "_source_view",
        learner_col,
        learner_family_col,
    ]
    view_learner = (
        work.groupby(view_learner_group, dropna=False, sort=True)[list(value_columns)]
        .mean()
        .reset_index()
    )
    repetition_counts = (
        work.groupby(view_learner_group, dropna=False, sort=True)
        .size()
        .rename("_paired_repetitions")
        .reset_index()
    )
    view_learner = view_learner.merge(
        repetition_counts,
        on=view_learner_group,
        how="left",
        validate="one_to_one",
        suffixes=("", "_count"),
    )
    cluster_learner_group = ["_source_cluster", learner_col, learner_family_col]
    source_learner = (
        view_learner.groupby(cluster_learner_group, dropna=False, sort=True)[
            list(value_columns)
        ]
        .mean()
        .reset_index()
    )
    details = (
        view_learner.groupby(cluster_learner_group, dropna=False, sort=True)
        .agg(
            _source_views=("_source_view", lambda values: "|".join(sorted(set(values)))),
            _source_view_count=("_source_view", "nunique"),
            _paired_repetitions=("_paired_repetitions", "sum"),
        )
        .reset_index()
    )
    source_learner = source_learner.merge(
        details,
        on=cluster_learner_group,
        how="left",
        validate="one_to_one",
        suffixes=("", "_detail"),
    )
    source_values = (
        source_learner.groupby("_source_cluster", sort=True)[list(value_columns)]
        .mean()
        .reset_index()
    )
    source_details = (
        source_learner.groupby("_source_cluster", sort=True)
        .agg(
            _source_views=(
                "_source_views",
                lambda values: "|".join(
                    sorted(
                        {
                            item
                            for value in values
                            for item in str(value).split("|")
                            if item
                        }
                    )
                ),
            ),
            _source_view_count=("_source_view_count", "max"),
            _learner_count=(learner_col, "nunique"),
            _paired_repetitions=("_paired_repetitions", "sum"),
        )
        .reset_index()
    )
    source_values = source_values.merge(
        source_details,
        on="_source_cluster",
        how="left",
        validate="one_to_one",
        suffixes=("", "_detail"),
    )
    source_learner.attrs["learner_col"] = learner_col
    source_learner.attrs["learner_family_col"] = learner_family_col
    return source_learner, source_values


def build_paired_contrast(
    authoritative: pd.DataFrame,
    contrast: Mapping[str, Any],
    source_map: Mapping[str, str],
) -> dict[str, Any]:
    outcome_col = metric_column(authoritative, str(contrast["outcome"]))
    if outcome_col is None:
        return {
            "status": "blocked",
            "reason": f"outcome_column_missing:{contrast['outcome']}",
        }
    calibrated = contrast_filter(authoritative, contrast, str(contrast["method"]))
    reference = contrast_filter(
        authoritative, contrast, str(contrast["reference_method"])
    )
    if calibrated.empty:
        return {
            "status": "blocked",
            "reason": f"no_authoritative_expected_tie_rows:{contrast['method']}",
            "calibrated_count": 0,
            "reference_count": int(len(reference)),
        }
    if reference.empty:
        return {
            "status": "blocked",
            "reason": f"no_authoritative_reference_rows:{contrast['reference_method']}",
            "calibrated_count": int(len(calibrated)),
            "reference_count": 0,
        }
    keys, semantic = pairing_keys(authoritative)
    missing_key_columns = [
        column
        for column in keys
        if column not in calibrated.columns or column not in reference.columns
    ]
    if missing_key_columns:
        return {
            "status": "blocked",
            "reason": f"pairing_key_columns_missing:{missing_key_columns}",
        }
    family_col = semantic.get("family")
    if family_col:
        families = sorted(
            set(calibrated[family_col].astype(str))
            | set(reference[family_col].astype(str))
        )
        if len(families) != 1:
            return {
                "status": "blocked",
                "reason": f"artifact_families_would_be_pooled:{families}",
            }
    duplicate_cal = calibrated.duplicated(keys, keep=False)
    duplicate_ref = reference.duplicated(keys, keep=False)
    if duplicate_cal.any() or duplicate_ref.any():
        return {
            "status": "blocked",
            "reason": (
                "nonunique_pairing_keys:"
                f"calibrated={int(duplicate_cal.sum())},reference={int(duplicate_ref.sum())}"
            ),
        }
    calibrated = calibrated.copy()
    reference = reference.copy()
    calibrated["_metric_effect"] = pd.to_numeric(
        calibrated[outcome_col], errors="coerce"
    )
    reference["_metric_reference"] = pd.to_numeric(
        reference[outcome_col], errors="coerce"
    )
    calibrated["_calibrated_row_index"] = calibrated.index.astype(int)
    reference["_reference_row_index"] = reference.index.astype(int)
    cal_bounds = tie_eaurc_bounds(calibrated)
    ref_bounds = tie_eaurc_bounds(reference)
    if cal_bounds is not None and ref_bounds is not None:
        calibrated["_effect_lower_eaurc"] = cal_bounds[0]
        calibrated["_effect_upper_eaurc"] = cal_bounds[1]
        reference["_reference_lower_eaurc"] = ref_bounds[0]
        reference["_reference_upper_eaurc"] = ref_bounds[1]
    calibrated_keep = list(
        dict.fromkeys(
            [
                *keys,
                semantic["source"],
                semantic["learner"],
                *(
                    [first_column(calibrated, LEARNER_FAMILY_ALIASES)]
                    if first_column(calibrated, LEARNER_FAMILY_ALIASES)
                    else []
                ),
                "_metric_effect",
                "_calibrated_row_index",
                *(
                    ["_effect_lower_eaurc", "_effect_upper_eaurc"]
                    if "_effect_lower_eaurc" in calibrated
                    else []
                ),
            ]
        )
    )
    reference_keep = [
        *keys,
        "_metric_reference",
        "_reference_row_index",
        *(
            ["_reference_lower_eaurc", "_reference_upper_eaurc"]
            if "_reference_lower_eaurc" in reference
            else []
        ),
    ]
    paired = calibrated[calibrated_keep].merge(
        reference[reference_keep],
        how="inner",
        on=keys,
        validate="one_to_one",
        suffixes=("_effect", "_reference"),
    )
    paired = paired[
        np.isfinite(paired["_metric_effect"])
        & np.isfinite(paired["_metric_reference"])
    ].copy()
    if paired.empty:
        return {
            "status": "blocked",
            "reason": "no_finite_authoritative_paired_cells",
            "calibrated_count": int(len(calibrated)),
            "reference_count": int(len(reference)),
        }
    paired["difference"] = (
        paired["_metric_effect"] - paired["_metric_reference"]
    )
    values = ["difference"]
    if {
        "_effect_lower_eaurc",
        "_effect_upper_eaurc",
        "_reference_lower_eaurc",
        "_reference_upper_eaurc",
    }.issubset(paired.columns):
        paired["tie_difference_lower"] = (
            paired["_effect_lower_eaurc"] - paired["_reference_upper_eaurc"]
        )
        paired["tie_difference_upper"] = (
            paired["_effect_upper_eaurc"] - paired["_reference_lower_eaurc"]
        )
        finite_bounds = np.isfinite(
            paired[["tie_difference_lower", "tie_difference_upper"]].to_numpy()
        ).all(axis=1)
        if finite_bounds.all():
            values.extend(["tie_difference_lower", "tie_difference_upper"])
    source_learner, source_effects = aggregate_nested(
        paired, semantic, source_map, values
    )
    pairing_coverage = len(paired) / max(len(calibrated), 1)
    reference_population_coverage = len(paired) / max(len(reference), 1)
    return {
        "status": "complete" if pairing_coverage == 1.0 else "partial",
        "reason": "" if pairing_coverage == 1.0 else "incomplete_within_cell_pairing",
        "calibrated_count": int(len(calibrated)),
        "reference_count": int(len(reference)),
        "paired_count": int(len(paired)),
        "pairing_coverage": float(pairing_coverage),
        "reference_population_coverage": float(reference_population_coverage),
        "keys": keys,
        "semantic": semantic,
        "paired": paired,
        "source_learner": source_learner,
        "source_effects": source_effects,
    }


def exact_two_sided_sign_flip(values: np.ndarray) -> tuple[float, int]:
    effects = np.asarray(values, dtype=np.float64).reshape(-1)
    if effects.size == 0 or not np.all(np.isfinite(effects)):
        raise AnalysisError("Sign-flip inputs must be finite and nonempty")
    n = len(effects)
    if n > SIGN_ENUMERATION_LIMIT:
        raise AnalysisError(
            f"exact_sign_enumeration_source_limit_exceeded:{n}>{SIGN_ENUMERATION_LIMIT}"
        )
    assignment_count = 1 << n
    observed = abs(float(effects.mean()))
    extreme = 0
    bit_positions = np.arange(n, dtype=np.uint64)
    chunk_size = 65_536
    tolerance = np.finfo(np.float64).eps * max(1.0, observed) * 32.0
    for start in range(0, assignment_count, chunk_size):
        stop = min(start + chunk_size, assignment_count)
        assignments = np.arange(start, stop, dtype=np.uint64)[:, None]
        bits = ((assignments >> bit_positions[None, :]) & 1).astype(np.float64)
        signs = 1.0 - 2.0 * bits
        statistics = np.abs((signs @ effects) / n)
        extreme += int(np.count_nonzero(statistics >= observed - tolerance))
    return float(extreme / assignment_count), assignment_count


def bootstrap_intervals(values: np.ndarray) -> dict[str, float]:
    effects = np.asarray(values, dtype=np.float64).reshape(-1)
    if effects.size == 0 or not np.all(np.isfinite(effects)):
        raise AnalysisError("Bootstrap inputs must be finite and nonempty")
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = rng.integers(
        0, len(effects), size=(BOOTSTRAP_REPLICATES, len(effects)), endpoint=False
    )
    replicates = effects[indices].mean(axis=1)
    q025, q05, q95, q975 = np.quantile(
        replicates, [0.025, 0.05, 0.95, 0.975], method="linear"
    )
    return {
        "ci95_low": float(q025),
        "ci95_high": float(q975),
        "ci90_low": float(q05),
        "ci90_high": float(q95),
    }


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    p = np.asarray(p_values, dtype=np.float64)
    if p.ndim != 1 or not np.all(np.isfinite(p)) or np.any((p < 0) | (p > 1)):
        raise AnalysisError("Holm adjustment requires finite p-values in [0, 1]")
    order = np.argsort(p, kind="stable")
    adjusted_sorted = np.empty(len(p), dtype=np.float64)
    running = 0.0
    for rank, index in enumerate(order):
        candidate = min(1.0, (len(p) - rank) * float(p[index]))
        running = max(running, candidate)
        adjusted_sorted[rank] = running
    adjusted = np.empty(len(p), dtype=np.float64)
    adjusted[order] = adjusted_sorted
    return adjusted.tolist()


def precision_label(width: float) -> str:
    if not math.isfinite(width):
        return "not_assessable"
    if width <= EQUIVALENCE_MARGIN:
        return "narrower_than_one_margin"
    if width <= 2.0 * EQUIVALENCE_MARGIN:
        return "between_one_margin_and_equivalence_band"
    return "wider_than_equivalence_band"


def minimum_effect_label(low: float, high: float) -> str:
    if not math.isfinite(low) or not math.isfinite(high):
        return "not_assessable"
    if high < -EQUIVALENCE_MARGIN:
        return "minimum_effect_improvement"
    if low > EQUIVALENCE_MARGIN:
        return "minimum_effect_harm"
    return "minimum_effect_not_established"


def make_primary_row(
    contrast: Mapping[str, Any],
    result: Mapping[str, Any],
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    base = {
        "contrast_ordinal": contrast["ordinal"],
        "contrast_id": contrast["contrast_id"],
        "calibration_method": contrast["method"],
        "reference_method": contrast["reference_method"],
        "score_name": contrast["score_name"],
        "outcome": contrast["outcome"],
        "effect_definition": (
            f"{contrast['method']} expected-tie E-AURC minus "
            f"{contrast['reference_method']} expected-tie E-AURC"
        ),
        "analysis_status": result.get("status", "blocked"),
        "inferential_role": (
            "primary_confirmatory_candidate"
            if result.get("status") in {"complete", "partial"}
            else "blocked"
        ),
        "source_count": 0,
        "source_view_count": 0,
        "learner_count": 0,
        "source_learner_count": 0,
        "paired_cell_count": int(result.get("paired_count", 0)),
        "pairing_coverage": result.get("pairing_coverage"),
        "estimate": None,
        "ci95_low": None,
        "ci95_high": None,
        "ci95_width": None,
        "ci90_low": None,
        "ci90_high": None,
        "ci90_width": None,
        "absolute_margin": EQUIVALENCE_MARGIN,
        "ci95_width_to_margin": None,
        "ci95_width_to_equivalence_band": None,
        "precision_assessment": "not_assessable",
        "p_value_raw": None,
        "p_value_holm": None,
        "primary_test": "exact_two_sided_source_level_sign_flip",
        "sign_assignment_count": None,
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "practical_equivalence": None,
        "minimum_effect_decision": "not_assessable",
        "confirmatory": False,
        "claim_disposition": "blocked",
        "blocking_reason": result.get("reason", ""),
    }
    if result.get("status") not in {"complete", "partial"}:
        return base, pd.DataFrame(columns=SOURCE_EFFECT_COLUMNS), pd.DataFrame()
    source_values = result["source_effects"].copy()
    effects = source_values["difference"].to_numpy(dtype=np.float64)
    if len(effects) < 2:
        base["analysis_status"] = "blocked"
        base["inferential_role"] = "blocked"
        base["blocking_reason"] = "fewer_than_two_independent_sources"
        return base, pd.DataFrame(columns=SOURCE_EFFECT_COLUMNS), source_values
    intervals = bootstrap_intervals(effects)
    p_value, assignments = exact_two_sided_sign_flip(effects)
    ci95_width = intervals["ci95_high"] - intervals["ci95_low"]
    ci90_width = intervals["ci90_high"] - intervals["ci90_low"]
    equivalent = (
        intervals["ci90_low"] >= -EQUIVALENCE_MARGIN
        and intervals["ci90_high"] <= EQUIVALENCE_MARGIN
    )
    source_learner = result["source_learner"]
    learner_col = source_learner.attrs.get("learner_col")
    base.update(
        {
            "source_count": int(len(source_values)),
            "source_view_count": int(source_values["_source_view_count"].sum()),
            "learner_count": (
                int(source_learner[learner_col].nunique()) if learner_col else 0
            ),
            "source_learner_count": int(len(source_learner)),
            "estimate": float(effects.mean()),
            **intervals,
            "ci95_width": float(ci95_width),
            "ci90_width": float(ci90_width),
            "ci95_width_to_margin": float(ci95_width / EQUIVALENCE_MARGIN),
            "ci95_width_to_equivalence_band": float(
                ci95_width / (2.0 * EQUIVALENCE_MARGIN)
            ),
            "precision_assessment": precision_label(ci95_width),
            "p_value_raw": p_value,
            "sign_assignment_count": assignments,
            "practical_equivalence": bool(equivalent),
            "minimum_effect_decision": minimum_effect_label(
                intervals["ci95_low"], intervals["ci95_high"]
            ),
            "claim_disposition": "pending_holm",
        }
    )
    source_rows = pd.DataFrame(
        {
            "contrast_ordinal": contrast["ordinal"],
            "contrast_id": contrast["contrast_id"],
            "calibration_method": contrast["method"],
            "source_cluster": source_values["_source_cluster"],
            "source_views": source_values["_source_views"],
            "source_view_count": source_values["_source_view_count"],
            "effect": source_values["difference"],
            "learner_count": source_values["_learner_count"],
            "paired_repetition_count": source_values["_paired_repetitions"],
            "inferential_role": (
                "independent_source_unit"
                if result.get("status") == "complete"
                else "partial_independent_source_unit"
            ),
        }
    )
    return base, source_rows[SOURCE_EFFECT_COLUMNS], source_values


def leave_one_source_out(
    primary: pd.DataFrame, source_effects: pd.DataFrame
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _, effect_row in primary.iterrows():
        contrast_id = effect_row["contrast_id"]
        selected = source_effects[source_effects["contrast_id"] == contrast_id].copy()
        if len(selected) < 2:
            continue
        values = selected["effect"].to_numpy(dtype=np.float64)
        full = float(values.mean())
        local: list[dict[str, Any]] = []
        for index, source_row in selected.reset_index(drop=True).iterrows():
            estimate = float(np.delete(values, index).mean())
            local.append(
                {
                    "contrast_ordinal": int(effect_row["contrast_ordinal"]),
                    "contrast_id": contrast_id,
                    "calibration_method": effect_row["calibration_method"],
                    "omitted_source": source_row["source_cluster"],
                    "full_estimate": full,
                    "leave_one_source_out_estimate": estimate,
                    "signed_change": estimate - full,
                    "influence_abs": abs(estimate - full),
                    "influence_rank_descending": None,
                    "selection_label": "",
                }
            )
        influence = np.asarray([item["influence_abs"] for item in local])
        order = np.argsort(-influence, kind="stable")
        for rank, index in enumerate(order, start=1):
            local[int(index)]["influence_rank_descending"] = rank
        local[int(order[0])]["selection_label"] = "maximum_influence"
        ascending = np.argsort(influence, kind="stable")
        median_index = int(ascending[(len(ascending) - 1) // 2])
        if local[median_index]["selection_label"]:
            local[median_index]["selection_label"] += "|median_influence"
        else:
            local[median_index]["selection_label"] = "median_influence"
        rows.extend(local)
    return pd.DataFrame(rows, columns=LOSO_COLUMNS)


def heterogeneity_table(
    analyses: Mapping[str, Mapping[str, Any]],
    contrasts: Sequence[Mapping[str, Any]],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for contrast in contrasts:
        result = analyses[contrast["contrast_id"]]
        if result.get("status") not in {"complete", "partial"}:
            continue
        data = result["source_learner"].copy()
        family_col = data.attrs.get("learner_family_col")
        if family_col is None or data.empty:
            continue
        grouped = (
            data.groupby(["_source_cluster", family_col], dropna=False, sort=True)[
                "difference"
            ]
            .mean()
            .reset_index()
        )
        pivot = grouped.pivot(
            index="_source_cluster", columns=family_col, values="difference"
        )
        matrix = pivot.to_numpy(dtype=np.float64)
        grand = float(np.nanmean(matrix))
        row_means = np.nanmean(matrix, axis=1, keepdims=True)
        column_means = np.nanmean(matrix, axis=0, keepdims=True)
        residual = matrix - row_means - column_means + grand
        local: list[dict[str, Any]] = []
        for column_index, family in enumerate(pivot.columns):
            observed = matrix[:, column_index]
            valid = np.isfinite(observed)
            residual_valid = residual[:, column_index][valid]
            local.append(
                {
                    "contrast_ordinal": contrast["ordinal"],
                    "contrast_id": contrast["contrast_id"],
                    "calibration_method": contrast["method"],
                    "learner_family": str(family),
                    "source_count": int(valid.sum()),
                    "mean_effect": float(np.nanmean(observed)),
                    "effect_sd_across_sources": (
                        float(np.nanstd(observed, ddof=1)) if valid.sum() > 1 else 0.0
                    ),
                    "interaction_rms": (
                        float(np.sqrt(np.mean(residual_valid**2)))
                        if residual_valid.size
                        else None
                    ),
                    "interaction_rms_rank_descending": None,
                }
            )
        finite_rms = np.asarray(
            [
                item["interaction_rms"]
                if item["interaction_rms"] is not None
                else -np.inf
                for item in local
            ]
        )
        for rank, index in enumerate(
            np.argsort(-finite_rms, kind="stable"), start=1
        ):
            local[int(index)]["interaction_rms_rank_descending"] = rank
        rows.extend(local)
    return pd.DataFrame(rows, columns=HETEROGENEITY_COLUMNS)


def tie_sensitivity_table(
    analyses: Mapping[str, Mapping[str, Any]],
    contrasts: Sequence[Mapping[str, Any]],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for contrast in contrasts:
        result = analyses[contrast["contrast_id"]]
        if result.get("status") not in {"complete", "partial"}:
            rows.append(
                {
                    "contrast_ordinal": contrast["ordinal"],
                    "contrast_id": contrast["contrast_id"],
                    "calibration_method": contrast["method"],
                    "paired_cell_count": 0,
                    "cell_bounds_spanning_zero_count": None,
                    "cell_bounds_spanning_zero_rate": None,
                    "source_bounds_spanning_zero_count": None,
                    "expected_tie_estimate": None,
                    "aggregate_lower_bound": None,
                    "aggregate_upper_bound": None,
                    "aggregate_direction_robust": None,
                    "used_in_primary_p_value": False,
                }
            )
            continue
        paired = result["paired"]
        sources = result["source_effects"]
        available = {
            "tie_difference_lower",
            "tie_difference_upper",
        }.issubset(paired.columns) and {
            "tie_difference_lower",
            "tie_difference_upper",
        }.issubset(sources.columns)
        if not available:
            lower = upper = None
            cell_count = source_count = None
            cell_rate = None
            robust = None
        else:
            cell_spans = (paired["tie_difference_lower"] <= 0) & (
                paired["tie_difference_upper"] >= 0
            )
            source_spans = (sources["tie_difference_lower"] <= 0) & (
                sources["tie_difference_upper"] >= 0
            )
            lower = float(sources["tie_difference_lower"].mean())
            upper = float(sources["tie_difference_upper"].mean())
            cell_count = int(cell_spans.sum())
            source_count = int(source_spans.sum())
            cell_rate = float(cell_spans.mean())
            robust = bool(upper < 0 or lower > 0)
        rows.append(
            {
                "contrast_ordinal": contrast["ordinal"],
                "contrast_id": contrast["contrast_id"],
                "calibration_method": contrast["method"],
                "paired_cell_count": int(len(paired)),
                "cell_bounds_spanning_zero_count": cell_count,
                "cell_bounds_spanning_zero_rate": cell_rate,
                "source_bounds_spanning_zero_count": source_count,
                "expected_tie_estimate": float(sources["difference"].mean()),
                "aggregate_lower_bound": lower,
                "aggregate_upper_bound": upper,
                "aggregate_direction_robust": robust,
                "used_in_primary_p_value": False,
            }
        )
    return pd.DataFrame(rows, columns=TIE_COLUMNS)


def convergence_table(
    convergence: pd.DataFrame,
    odir_analysis: Mapping[str, Any] | None,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    stratum_col = first_column(
        convergence, ("convergence_stratum", "stratum", "result_status")
    )
    eligible_col = first_column(
        convergence, ("performance_eligible", *ELIGIBLE_ALIASES)
    )
    discovered = (
        sorted(convergence[stratum_col].dropna().astype(str).str.lower().unique())
        if stratum_col
        else []
    )
    strata = list(dict.fromkeys([*EXPECTED_STRATA, *discovered]))
    total = len(convergence)
    for stratum in strata:
        selected = (
            convergence[
                convergence[stratum_col].astype(str).str.lower().eq(stratum)
            ]
            if stratum_col
            else convergence.iloc[0:0]
        )
        eligible_count = (
            int(boolean_series(selected[eligible_col]).sum())
            if eligible_col and not selected.empty
            else 0
        )
        estimate = None
        paired_count = 0
        source_count = 0
        status = "no_performance_estimate"
        if (
            stratum == "verified"
            and odir_analysis
            and odir_analysis.get("status") in {"complete", "partial"}
        ):
            source_values = odir_analysis["source_effects"]
            estimate = float(source_values["difference"].mean())
            paired_count = int(odir_analysis.get("paired_count", 0))
            source_count = int(len(source_values))
            status = str(odir_analysis["status"])
        rows.append(
            {
                "convergence_stratum": stratum,
                "cell_count": int(len(selected)),
                "cell_rate": float(len(selected) / total) if total else 0.0,
                "performance_eligible_count": eligible_count,
                "paired_cell_count": paired_count,
                "source_count": source_count,
                "estimate": estimate,
                "analysis_status": status,
            }
        )
    return pd.DataFrame(rows, columns=CONVERGENCE_COLUMNS)


def latex_escape(value: Any) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "--"
    text = str(value)
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
    }
    return "".join(replacements.get(character, character) for character in text)


def format_number(value: Any, digits: int = 4) -> str:
    if value is None or pd.isna(value):
        return "--"
    return f"{float(value):.{digits}f}"


def write_primary_latex(path: Path, primary: pd.DataFrame) -> None:
    lines = [
        r"\begin{tabular}{lrrrrlll}",
        r"\toprule",
        r"Method & Estimate & 95\% CI low & 95\% CI high & Holm $p$ & Equivalent & Precision & Disposition \\",
        r"\midrule",
    ]
    for _, row in primary.iterrows():
        values = [
            latex_escape(row["calibration_method"]),
            format_number(row["estimate"]),
            format_number(row["ci95_low"]),
            format_number(row["ci95_high"]),
            format_number(row["p_value_holm"]),
            latex_escape(row["practical_equivalence"]),
            latex_escape(row["precision_assessment"]),
            latex_escape(row["claim_disposition"]),
        ]
        lines.append(" & ".join(values) + r" \\")
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            "",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def claim_records(primary: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for _, row in primary.iterrows():
        records.append(
            {
                "contrast_id": row["contrast_id"],
                "calibration_method": row["calibration_method"],
                "effect_definition": row["effect_definition"],
                "estimate": row["estimate"],
                "ci95": [row["ci95_low"], row["ci95_high"]],
                "ci90": [row["ci90_low"], row["ci90_high"]],
                "raw_p_value": row["p_value_raw"],
                "holm_adjusted_p_value": row["p_value_holm"],
                "absolute_equivalence_margin": EQUIVALENCE_MARGIN,
                "confirmatory": bool(row["confirmatory"]),
                "practical_equivalence": (
                    None
                    if pd.isna(row["practical_equivalence"])
                    else bool(row["practical_equivalence"])
                ),
                "disposition": row["claim_disposition"],
                "analysis_status": row["analysis_status"],
                "conditionality": (
                    "Any guidance is conditional on a repaired, prediction-level "
                    "auditable OpenML benchmark."
                ),
                "blocking_reason": row["blocking_reason"],
            }
        )
    return records


def write_claim_latex(path: Path, claims: Sequence[Mapping[str, Any]]) -> None:
    lines = [
        r"\begin{tabular}{llll}",
        r"\toprule",
        r"Method & Status & Disposition & Conditional interpretation \\",
        r"\midrule",
    ]
    for claim in claims:
        interpretation = (
            "Conditional on repaired OpenML benchmark"
            if claim["analysis_status"] != "blocked"
            else f"Blocked: {claim['blocking_reason']}"
        )
        lines.append(
            " & ".join(
                [
                    latex_escape(claim["calibration_method"]),
                    latex_escape(claim["analysis_status"]),
                    latex_escape(claim["disposition"]),
                    latex_escape(interpretation),
                ]
            )
            + r" \\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}", ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def initialize_matplotlib() -> Any:
    config_dir = (
        Path(tempfile.gettempdir())
        / f"nested_inference_matplotlib_{getattr(os, 'getuid', lambda: 0)()}"
    )
    config_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(config_dir))
    warnings.filterwarnings(
        "ignore",
        message="Unable to import Axes3D.*",
        category=UserWarning,
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def plot_source_forest(
    primary: pd.DataFrame,
    source_effects: pd.DataFrame,
    pdf_path: Path,
    png_path: Path,
) -> None:
    plt = initialize_matplotlib()
    figure, axes = plt.subplots(2, 2, figsize=(13.2, 10.0), constrained_layout=True)
    for axis, (_, summary) in zip(axes.flat, primary.sort_values("contrast_ordinal").iterrows()):
        selected = source_effects[
            source_effects["contrast_id"] == summary["contrast_id"]
        ].sort_values("effect")
        axis.axvline(0.0, color="black", linewidth=1.0)
        axis.axvline(
            -EQUIVALENCE_MARGIN, color="#777777", linestyle="--", linewidth=0.9
        )
        axis.axvline(
            EQUIVALENCE_MARGIN, color="#777777", linestyle="--", linewidth=0.9
        )
        axis.axvspan(
            -EQUIVALENCE_MARGIN,
            EQUIVALENCE_MARGIN,
            color="#cccccc",
            alpha=0.18,
            zorder=0,
        )
        if selected.empty:
            axis.text(
                0.5,
                0.5,
                f"Inference blocked\n{summary['blocking_reason']}",
                ha="center",
                va="center",
                transform=axis.transAxes,
                wrap=True,
                fontsize=9,
            )
            axis.set_yticks([])
            axis.set_xlim(-0.01, 0.01)
        else:
            y = np.arange(len(selected), dtype=float)
            axis.scatter(
                selected["effect"],
                y,
                s=30,
                color="#276FBF",
                edgecolor="white",
                linewidth=0.5,
                zorder=3,
            )
            axis.set_yticks(y)
            axis.set_yticklabels(selected["source_cluster"], fontsize=7)
            if pd.notna(summary["estimate"]):
                aggregate_y = len(selected) + 0.7
                axis.errorbar(
                    float(summary["estimate"]),
                    aggregate_y,
                    xerr=np.asarray(
                        [
                            [
                                float(summary["estimate"])
                                - float(summary["ci95_low"])
                            ],
                            [
                                float(summary["ci95_high"])
                                - float(summary["estimate"])
                            ],
                        ]
                    ),
                    fmt="D",
                    color="#B23A48",
                    capsize=3,
                    markersize=6,
                    linewidth=1.5,
                    zorder=4,
                )
                axis.set_yticks([*y, aggregate_y])
                axis.set_yticklabels(
                    [*selected["source_cluster"].tolist(), "Equal-source mean"],
                    fontsize=7,
                )
            all_values = np.r_[
                selected["effect"].to_numpy(dtype=float),
                -EQUIVALENCE_MARGIN,
                EQUIVALENCE_MARGIN,
            ]
            span = max(float(np.nanmax(all_values) - np.nanmin(all_values)), 0.01)
            axis.set_xlim(
                float(np.nanmin(all_values) - 0.08 * span),
                float(np.nanmax(all_values) + 0.08 * span),
            )
        axis.set_title(str(summary["calibration_method"]).replace("_", " "))
        axis.set_xlabel("Paired expected-tie E-AURC difference")
        axis.grid(axis="x", alpha=0.2)
    figure.suptitle(
        "Source-level effects (negative favors calibration; shaded band is ±0.005)",
        fontsize=13,
    )
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(pdf_path, bbox_inches="tight")
    figure.savefig(png_path, dpi=220, bbox_inches="tight")
    plt.close(figure)


def condition_curve_from_metric_row(
    row: pd.Series,
    metric_root: Path,
    cache: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    prediction_path: Path | None = None
    absolute_value = row.get("_prediction_path_absolute")
    if absolute_value and not pd.isna(absolute_value):
        candidate = Path(str(absolute_value))
        prediction_path = candidate if candidate.is_file() else None
    if prediction_path is None:
        path_col = next(
            (
                column
                for column in (
                    "test_prediction_path",
                    "prediction_path",
                    "test_probabilities_path",
                )
                if column in row.index
            ),
            None,
        )
        if path_col:
            prediction_path = resolve_reference(
                row[path_col], (metric_root, metric_root.parent, PROJECT_ROOT, EXP_DIR)
            )
    if prediction_path is None:
        raise AnalysisError("test prediction path cannot be resolved")
    raw_label_path = prediction_path
    raw_absolute = row.get("_raw_test_path_absolute")
    if raw_absolute and not pd.isna(raw_absolute) and Path(str(raw_absolute)).is_file():
        raw_label_path = Path(str(raw_absolute))
    elif "raw_test_path" in row.index:
        resolved_raw = resolve_reference(
            row["raw_test_path"], (metric_root, metric_root.parent, PROJECT_ROOT, EXP_DIR)
        )
        if resolved_raw:
            raw_label_path = resolved_raw
    cache_key = (prediction_path.as_posix(), raw_label_path.as_posix())
    if cache_key in cache:
        return cache[cache_key]
    probability_raw, _ = load_npz_array(prediction_path, PROBABILITY_ALIASES)
    probabilities = validate_probabilities(
        probability_raw, f"risk curve {prediction_path.name}"
    )
    labels_raw, _ = load_npz_array(raw_label_path, LABEL_ALIASES)
    labels = np.asarray(labels_raw).reshape(-1)
    if not np.issubdtype(labels.dtype, np.integer):
        labels = pd.to_numeric(pd.Series(labels), errors="raise").to_numpy(dtype=np.int64)
    else:
        labels = labels.astype(np.int64, copy=False)
    if raw_label_path != prediction_path:
        condition_ids_raw, _ = load_npz_array(prediction_path, ID_ALIASES)
        label_ids_raw, _ = load_npz_array(raw_label_path, ID_ALIASES)
        condition_ids = canonical_ids(condition_ids_raw)
        label_ids = canonical_ids(label_ids_raw)
        lookup = {identifier: idx for idx, identifier in enumerate(label_ids.tolist())}
        if set(condition_ids.tolist()) != set(label_ids.tolist()):
            raise AnalysisError("curve prediction and label sample IDs differ")
        labels = labels[
            np.asarray([lookup[item] for item in condition_ids.tolist()], dtype=np.int64)
        ]
    if len(labels) != len(probabilities):
        raise AnalysisError("curve labels and probabilities have different row counts")
    errors = (np.argmax(probabilities, axis=1) != labels).astype(np.int64)
    curve = expected_tie_curve(entropy_score(probabilities), errors)
    cache[cache_key] = curve
    return curve


def nested_curve_aggregate(
    records: pd.DataFrame,
    semantic: Mapping[str, str],
    source_map: Mapping[str, str],
    grid: np.ndarray,
) -> tuple[pd.DataFrame, np.ndarray]:
    source_col = semantic["source"]
    learner_col = semantic["learner"]
    work = records.copy()
    work["_source_view"] = work[source_col].astype(str)
    work["_source_cluster"] = work["_source_view"].map(
        lambda value: source_map.get(value, value)
    )
    curve_columns = [f"_grid_{index}" for index in range(len(grid))]
    curve_matrix = np.vstack(work["_interpolated_curve"].to_numpy())
    curves = pd.DataFrame(curve_matrix, columns=curve_columns, index=work.index)
    work = pd.concat([work, curves], axis=1)
    view_learner = (
        work.groupby(["_source_cluster", "_source_view", learner_col], sort=True)[
            curve_columns
        ]
        .mean()
        .reset_index()
    )
    cluster_learner = (
        view_learner.groupby(["_source_cluster", learner_col], sort=True)[curve_columns]
        .mean()
        .reset_index()
    )
    source_curves = (
        cluster_learner.groupby("_source_cluster", sort=True)[curve_columns]
        .mean()
        .reset_index()
    )
    return source_curves, source_curves[curve_columns].to_numpy(dtype=np.float64)


def bootstrap_curve_band(source_matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    n_sources, n_grid = source_matrix.shape
    indices = rng.integers(
        0,
        n_sources,
        size=(BOOTSTRAP_REPLICATES, n_sources),
        endpoint=False,
    )
    boot = np.empty((BOOTSTRAP_REPLICATES, n_grid), dtype=np.float32)
    for start in range(0, BOOTSTRAP_REPLICATES, 1000):
        stop = min(start + 1000, BOOTSTRAP_REPLICATES)
        boot[start:stop] = source_matrix[indices[start:stop]].mean(axis=1)
    lower, upper = np.quantile(boot, [0.025, 0.975], axis=0, method="linear")
    return lower.astype(np.float64), upper.astype(np.float64)


def plot_risk_coverage(
    primary: pd.DataFrame,
    analyses: Mapping[str, Mapping[str, Any]],
    contrasts: Sequence[Mapping[str, Any]],
    metrics: pd.DataFrame,
    source_map: Mapping[str, str],
    metric_root: Path,
    loso: pd.DataFrame,
    pdf_path: Path,
    png_path: Path,
    summary_path: Path,
) -> dict[str, Any]:
    plt = initialize_matplotlib()
    figure, axes = plt.subplots(2, 2, figsize=(13.2, 9.2), constrained_layout=True)
    grid = np.linspace(0.01, 1.0, 100)
    cache: dict[tuple[str, str], dict[str, Any]] = {}
    summary_rows: list[dict[str, Any]] = []
    failures: list[str] = []
    plotted_panels = 0
    colors = {"reference": "#4D4D4D", "calibrated": "#2A6FBB"}
    for axis, contrast in zip(axes.flat, contrasts):
        result = analyses[contrast["contrast_id"]]
        if result.get("status") not in {"complete", "partial"}:
            axis.text(
                0.5,
                0.5,
                f"Curve unavailable\n{result.get('reason', 'blocked')}",
                ha="center",
                va="center",
                transform=axis.transAxes,
                wrap=True,
            )
            axis.set_title(str(contrast["method"]).replace("_", " "))
            axis.set_xlabel("Coverage")
            axis.set_ylabel("Selective risk")
            continue
        paired = result["paired"]
        semantic = result["semantic"]
        panel_complete = True
        selected_sources = loso[
            (loso["contrast_id"] == contrast["contrast_id"])
            & loso["selection_label"].astype(str).str.len().gt(0)
        ][["omitted_source", "selection_label"]]
        for role, index_column, label in (
            ("reference", "_reference_row_index", contrast["reference_method"]),
            ("calibrated", "_calibrated_row_index", contrast["method"]),
        ):
            condition_rows: list[dict[str, Any]] = []
            for _, paired_row in paired.iterrows():
                try:
                    row_index = int(paired_row[index_column])
                    metric_row = metrics.loc[row_index]
                    curve = condition_curve_from_metric_row(metric_row, metric_root, cache)
                    if curve["eaurc"] < -ORACLE_TOLERANCE:
                        raise AnalysisError("curve violates oracle E-AURC invariant")
                    record = {
                        semantic["source"]: paired_row[semantic["source"]],
                        semantic["learner"]: paired_row[semantic["learner"]],
                        "_interpolated_curve": np.interp(
                            grid,
                            curve["coverage"],
                            curve["risk"],
                            left=float(curve["risk"][0]),
                            right=float(curve["risk"][-1]),
                        ),
                    }
                    for key in result["keys"]:
                        if key in paired_row.index:
                            record[key] = paired_row[key]
                    condition_rows.append(record)
                except Exception as exc:
                    failures.append(
                        f"{contrast['contrast_id']}:{role}:"
                        f"{type(exc).__name__}:{exc}"
                    )
            if not condition_rows:
                panel_complete = False
                continue
            if len(condition_rows) != len(paired):
                panel_complete = False
            condition_frame = pd.DataFrame(condition_rows)
            source_curves, source_matrix = nested_curve_aggregate(
                condition_frame, semantic, source_map, grid
            )
            if len(source_matrix) != len(result["source_effects"]):
                panel_complete = False
            mean_curve = source_matrix.mean(axis=0)
            lower, upper = bootstrap_curve_band(source_matrix)
            axis.plot(
                grid,
                mean_curve,
                color=colors[role],
                linewidth=1.8,
                label=f"{str(label).replace('_', ' ')} mean",
            )
            axis.fill_between(
                grid, lower, upper, color=colors[role], alpha=0.14, linewidth=0
            )
            for _, selection in selected_sources.iterrows():
                match = source_curves[
                    source_curves["_source_cluster"].astype(str)
                    == str(selection["omitted_source"])
                ]
                if not match.empty and role == "calibrated":
                    curve_values = match.drop(columns="_source_cluster").iloc[0].to_numpy(
                        dtype=float
                    )
                    axis.plot(
                        grid,
                        curve_values,
                        color=colors[role],
                        linestyle=(
                            ":" if "maximum" in selection["selection_label"] else "--"
                        ),
                        alpha=0.65,
                        linewidth=1.0,
                        label=(
                            "max-influence source"
                            if "maximum" in selection["selection_label"]
                            else "median-influence source"
                        ),
                    )
            for coverage, mean, low, high in zip(grid, mean_curve, lower, upper):
                summary_rows.append(
                    {
                        "contrast_id": contrast["contrast_id"],
                        "calibration_method": contrast["method"],
                        "condition_role": role,
                        "condition": label,
                        "coverage": coverage,
                        "mean_risk": mean,
                        "ci95_low": low,
                        "ci95_high": high,
                        "source_count": len(source_matrix),
                    }
                )
        if panel_complete:
            plotted_panels += 1
        else:
            axis.text(
                0.5,
                0.1,
                "One or more condition curves could not be reconstructed",
                ha="center",
                transform=axis.transAxes,
                fontsize=8,
            )
        axis.set_title(str(contrast["method"]).replace("_", " "))
        axis.set_xlabel("Coverage")
        axis.set_ylabel("Selective risk")
        axis.set_xlim(0.0, 1.0)
        axis.grid(alpha=0.2)
        handles, labels = axis.get_legend_handles_labels()
        unique = dict(zip(labels, handles))
        if unique:
            axis.legend(unique.values(), unique.keys(), fontsize=7, frameon=False)
    figure.suptitle(
        "Expected-tie risk–coverage curves with 95% source-cluster bootstrap bands",
        fontsize=13,
    )
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(pdf_path, bbox_inches="tight")
    figure.savefig(png_path, dpi=220, bbox_inches="tight")
    plt.close(figure)
    write_csv(
        summary_path,
        pd.DataFrame(
            summary_rows,
            columns=[
                "contrast_id",
                "calibration_method",
                "condition_role",
                "condition",
                "coverage",
                "mean_risk",
                "ci95_low",
                "ci95_high",
                "source_count",
            ],
        ),
    )
    return {
        "plotted_panel_count": plotted_panels,
        "curve_failure_count": len(failures),
        "curve_failures": failures[:100],
        "fixed_coverage_grid": grid.tolist(),
        "source_cluster_bootstrap_replicates": BOOTSTRAP_REPLICATES,
    }


def reviewer_blockers(
    contrasts: Sequence[Mapping[str, Any]],
    canonical: pd.DataFrame,
    authoritative: pd.DataFrame,
    primary: pd.DataFrame,
    oracle_check: Mapping[str, Any],
    convergence: pd.DataFrame,
    curve_result: Mapping[str, Any],
    input_paths: Mapping[str, Path | None],
) -> pd.DataFrame:
    stratum_col = first_column(
        convergence, ("convergence_stratum", "stratum", "result_status")
    )
    verified_rate = 0.0
    if stratum_col and len(convergence):
        verified_rate = float(
            convergence[stratum_col].astype(str).str.lower().eq("verified").mean()
        )
    canonical_tie_bounds = {
        "correct_first_aurc_bound",
        "error_first_aurc_bound",
        "oracle_aurc",
    }.issubset(canonical.columns)
    rows = [
        (
            "exactly_four_frozen_contrasts",
            "4",
            str(len(contrasts)),
            len(contrasts) == 4,
            "Primary multiplicity family must remain frozen.",
        ),
        (
            "authoritative_expected_tie_cells_available",
            ">0",
            str(len(authoritative)),
            len(authoritative) > 0,
            "Legacy sensitivity cells cannot substitute for authoritative cells.",
        ),
        (
            "all_four_effects_recomputed",
            "4",
            str(int(primary["estimate"].notna().sum())),
            int(primary["estimate"].notna().sum()) == 4,
            "Missing effects block the joint confirmatory family.",
        ),
        (
            "all_four_exact_sign_flip_tests",
            "4",
            str(int(primary["p_value_raw"].notna().sum())),
            int(primary["p_value_raw"].notna().sum()) == 4,
            "No asymptotic or learner-level test may replace the source test.",
        ),
        (
            "joint_holm_adjustment",
            "4 adjusted p-values",
            str(int(primary["p_value_holm"].notna().sum())),
            int(primary["p_value_holm"].notna().sum()) == 4,
            "Partial Holm families are not reported as confirmatory.",
        ),
        (
            "odir_verified_cell_rate",
            ">=0.95",
            f"{verified_rate:.6f}",
            verified_rate >= 0.95,
            "ODIR claims require the prespecified convergence standard.",
        ),
        (
            "oracle_invariant",
            "0 violations",
            str(oracle_check.get("violation_count")),
            bool(oracle_check.get("passed")),
            "Invalid E-AURCs cannot enter tables or figures.",
        ),
        (
            "risk_coverage_panels",
            "4",
            str(curve_result.get("plotted_panel_count", 0)),
            int(curve_result.get("plotted_panel_count", 0)) == 4,
            "Unavailable curves remain explicitly blocked.",
        ),
        (
            "risk_curve_input_present",
            "present or reconstructable",
            "present" if input_paths.get("risk_coverage_curves") else "absent",
            bool(input_paths.get("risk_coverage_curves"))
            or int(curve_result.get("plotted_panel_count", 0)) == 4,
            "Prediction-level reconstruction is an allowed deterministic fallback.",
        ),
        (
            "tie_sensitivity_input_present",
            "present or canonical bounds available",
            (
                "present"
                if input_paths.get("tie_sensitivity")
                else "canonical_bounds"
                if canonical_tie_bounds
                else "absent"
            ),
            bool(input_paths.get("tie_sensitivity"))
            or canonical_tie_bounds,
            "Tie bounds are sensitivity-only and never replace primary p-values.",
        ),
    ]
    return pd.DataFrame(
        rows, columns=["criterion", "required", "observed", "passed", "implication"]
    )


def research_seed_for_result(
    authoritative: pd.DataFrame,
    primary: pd.DataFrame,
    input_paths: Mapping[str, Path | None],
    heterogeneity: pd.DataFrame,
) -> dict[str, Any] | None:
    if authoritative.empty:
        evidence = [
            display_path(path)
            for key, path in input_paths.items()
            if path is not None and key in {"canonical_metrics", "primary_contrasts", "convergence_strata"}
        ]
        return {
            "title": "The audited repeated benchmark cannot support source-level confirmatory inference",
            "summary": (
                "The canonical audit contains no expected-tie cells certified as "
                "primary-eligible, and the ODIR convergence artifact contains no "
                "verified performance cells. Therefore none of the four frozen "
                "contrasts can be tested without substituting the confounded legacy "
                "family for the prespecified repeated design."
            ),
            "seed_type": "broken_assumption",
            "trigger": (
                "Zero authoritative expected-tie cells remained after schema-driven "
                "eligibility filtering, leaving all four primary effects blocked."
            ),
            "follow_up_questions": [
                "Can per-example repeated-split predictions be re-exported with separate outer-split and learner-seed identifiers?",
                "Can the ODIR refit be rerun after the authoritative cell manifest is repaired?",
                "Do the source and learner interactions change once repetitions are independently auditable?",
            ],
            "tags": [
                "artifact-provenance",
                "selective-classification",
                "nested-inference",
                "OpenML",
                "reproducibility",
            ],
            "confidence": 0.99,
            "evidence_paths": evidence,
        }
    harmful = primary[
        primary["confirmatory"].fillna(False)
        & primary["estimate"].gt(EQUIVALENCE_MARGIN)
    ]
    if not harmful.empty:
        methods = harmful["calibration_method"].astype(str).tolist()
        return {
            "title": "Calibrators show confirmatory, practically meaningful selective-risk harm",
            "summary": (
                f"The source-level protocol found Holm-confirmatory E-AURC harm "
                f"exceeding 0.005 for: {', '.join(methods)}."
            ),
            "seed_type": "surprising_negative_result",
            "trigger": "A 95% interval lay above +0.005 with Holm-adjusted p<0.05.",
            "follow_up_questions": [
                "Which probability distortions drive the ranking degradation?",
                "Is the harm concentrated in particular learner families or sources?",
                "Does fixed-correctness analysis separate argmax switching from ranking harm?",
            ],
            "tags": ["calibration", "selective-risk", "negative-result"],
            "confidence": 0.95,
            "evidence_paths": [
                "remediation/final/primary_effects.csv",
                "remediation/final/source_effects.csv",
                "remediation/final/learner_source_heterogeneity.csv",
            ],
        }
    if not heterogeneity.empty:
        large = heterogeneity[
            heterogeneity["interaction_rms"].gt(EQUIVALENCE_MARGIN)
        ]
        if not large.empty:
            return {
                "title": "Learner-by-source interactions exceed the prespecified practical margin",
                "summary": (
                    "At least one learner family has an interaction RMS above 0.005, "
                    "indicating that the equal-source average masks practically large "
                    "learner-specific source departures."
                ),
                "seed_type": "subgroup_reversal",
                "trigger": "Learner-family interaction RMS exceeded the E-AURC margin.",
                "follow_up_questions": [
                    "Which source properties predict calibration-induced ranking reversals?",
                    "Are interactions stable across independent outer splits?",
                    "Can a prespecified calibration-selection rule reduce heterogeneity?",
                ],
                "tags": ["heterogeneity", "calibration", "selective-risk"],
                "confidence": 0.8,
                "evidence_paths": [
                    "remediation/final/learner_source_heterogeneity.csv",
                    "remediation/final/source_effects.csv",
                ],
            }
    return None


def main() -> int:
    started_at = utc_now()
    safe_print("Starting nested source-level inference")
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    input_paths: dict[str, Path | None] = {
        "primary_contrasts": resolve_input(
            "PRIMARY_CONTRASTS_PATH",
            "01",
            "remediation/audit/primary_contrasts.json",
            required=True,
        ),
        "canonical_metrics": resolve_input(
            "CANONICAL_METRICS_PATH",
            "01",
            "remediation/audit/canonical_metrics.csv.gz",
            required=True,
        ),
        "risk_coverage_curves": resolve_input(
            "RISK_COVERAGE_CURVES_PATH",
            "01",
            "remediation/audit/risk_coverage_curves.npz",
            required=False,
        ),
        "tie_sensitivity": resolve_input(
            "TIE_SENSITIVITY_PATH",
            "01",
            "remediation/audit/tie_sensitivity.csv.gz",
            required=False,
        ),
        "odir_predictions_index": resolve_input(
            "ODIR_PREDICTIONS_INDEX_PATH",
            "02",
            "remediation/odir/odir_predictions_index.csv.gz",
            required=False,
        ),
        "convergence_strata": resolve_input(
            "CONVERGENCE_STRATA_PATH",
            "02",
            "remediation/odir/convergence_strata.csv.gz",
            required=False,
        ),
    }
    contrast_document = load_json_object(input_paths["primary_contrasts"])
    contrasts = extract_contrasts(contrast_document)
    canonical = pd.read_csv(input_paths["canonical_metrics"])
    canonical.columns = canonical.columns.map(str)
    if canonical.empty and len(canonical.columns) == 0:
        raise AnalysisError("canonical_metrics.csv.gz has neither rows nor columns")
    tie_frame = (
        pd.read_csv(input_paths["tie_sensitivity"])
        if input_paths["tie_sensitivity"]
        else pd.DataFrame()
    )
    odir_index = (
        pd.read_csv(input_paths["odir_predictions_index"])
        if input_paths["odir_predictions_index"]
        else pd.DataFrame()
    )
    convergence = (
        pd.read_csv(input_paths["convergence_strata"])
        if input_paths["convergence_strata"]
        else pd.DataFrame()
    )
    schema_log: dict[str, Any] = {
        "primary_contrast_top_level_keys": sorted(contrast_document.keys()),
        "canonical_metric_columns": list(canonical.columns),
        "canonical_metric_row_count": int(len(canonical)),
        "canonical_discovered_column_families": discover_families(canonical.columns),
        "risk_coverage_npz_keys": inspect_npz(input_paths["risk_coverage_curves"]),
        "tie_sensitivity_columns": list(map(str, tie_frame.columns)),
        "tie_sensitivity_discovered_column_families": discover_families(
            tie_frame.columns
        ),
        "odir_prediction_index_columns": list(map(str, odir_index.columns)),
        "convergence_strata_columns": list(map(str, convergence.columns)),
    }
    safe_print(
        f"Inspected schemas: canonical_rows={len(canonical)}, "
        f"odir_index_rows={len(odir_index)}, convergence_rows={len(convergence)}"
    )
    odir_rows = pd.DataFrame()
    odir_failures: list[str] = []
    if not odir_index.empty and input_paths["odir_predictions_index"]:
        odir_root = input_paths["odir_predictions_index"].parent.parent.parent
        odir_rows, odir_failures = derive_odir_metrics(
            odir_index, odir_root, schema_log
        )
    metrics = canonical.copy()
    metrics["_metric_origin"] = "canonical_audit"
    if not odir_rows.empty:
        odir_rows["_metric_origin"] = "verified_odir_recomputation"
        metrics = pd.concat([metrics, odir_rows], ignore_index=True, sort=False)
    authoritative, eligibility_basis = select_authoritative_expected_rows(metrics)
    schema_log["authoritative_selection_basis"] = eligibility_basis
    schema_log["authoritative_expected_tie_row_count"] = int(len(authoritative))
    source_col_all = first_column(metrics, SOURCE_ALIASES)
    source_values = metrics[source_col_all].tolist() if source_col_all else []
    source_map, source_mapping_metadata = source_cluster_mapping(
        contrast_document, source_values
    )
    schema_log["source_cluster_mapping"] = source_mapping_metadata
    oracle_check = validate_oracle_invariant(authoritative)
    if authoritative.shape[0] and not oracle_check["passed"]:
        raise AnalysisError(
            f"Authoritative E-AURC oracle invariant has "
            f"{oracle_check['violation_count']} violations"
        )
    convergence_stratum_col = first_column(
        convergence, ("convergence_stratum", "stratum", "result_status")
    )
    odir_verification_rate = (
        float(
            convergence[convergence_stratum_col]
            .astype(str)
            .str.lower()
            .eq("verified")
            .mean()
        )
        if convergence_stratum_col and len(convergence)
        else 0.0
    )
    schema_log["odir_verification_rate"] = odir_verification_rate
    analyses: dict[str, dict[str, Any]] = {}
    primary_rows: list[dict[str, Any]] = []
    source_frames: list[pd.DataFrame] = []
    raw_source_values: dict[str, pd.DataFrame] = {}
    for contrast in contrasts:
        result = build_paired_contrast(authoritative, contrast, source_map)
        if (
            contrast["method"] == "dirichlet_odir"
            and result.get("status") in {"complete", "partial"}
            and odir_verification_rate < 0.95
        ):
            result["status"] = "partial"
            convergence_reason = (
                f"odir_verified_cell_rate_below_0.95:{odir_verification_rate:.6f}"
            )
            result["reason"] = "|".join(
                part
                for part in (str(result.get("reason", "")), convergence_reason)
                if part
            )
        analyses[contrast["contrast_id"]] = result
        primary_row, source_frame, source_values_frame = make_primary_row(
            contrast, result
        )
        primary_rows.append(primary_row)
        source_frames.append(source_frame)
        raw_source_values[contrast["contrast_id"]] = source_values_frame
        safe_print(
            f"Contrast {contrast['contrast_id']}: "
            f"status={primary_row['analysis_status']}, "
            f"sources={primary_row['source_count']}"
        )
    primary = pd.DataFrame(primary_rows, columns=PRIMARY_COLUMNS)
    source_effects = (
        pd.concat(source_frames, ignore_index=True)
        if source_frames
        else pd.DataFrame(columns=SOURCE_EFFECT_COLUMNS)
    )
    finite_p = primary["p_value_raw"].notna()
    if int(finite_p.sum()) == 4:
        primary.loc[finite_p, "p_value_holm"] = holm_adjust(
            primary.loc[finite_p, "p_value_raw"].astype(float).tolist()
        )
        for index, row in primary.iterrows():
            complete = row["analysis_status"] == "complete"
            excludes_zero = (
                pd.notna(row["ci95_low"])
                and pd.notna(row["ci95_high"])
                and (float(row["ci95_high"]) < 0.0 or float(row["ci95_low"]) > 0.0)
            )
            confirmatory = bool(
                complete
                and float(row["p_value_holm"]) < ALPHA
                and excludes_zero
            )
            equivalent = bool(row["practical_equivalence"])
            primary.at[index, "confirmatory"] = confirmatory
            if confirmatory:
                primary.at[index, "claim_disposition"] = "confirmatory"
            elif complete and equivalent:
                primary.at[index, "claim_disposition"] = "practically_equivalent"
            elif complete:
                primary.at[index, "claim_disposition"] = "inconclusive"
            else:
                primary.at[index, "claim_disposition"] = "descriptive_partial"
    else:
        for index, row in primary.iterrows():
            if pd.notna(row["estimate"]):
                primary.at[index, "claim_disposition"] = (
                    "descriptive_joint_holm_family_incomplete"
                )
                primary.at[index, "inferential_role"] = "descriptive_only"
            elif row["analysis_status"] == "blocked":
                primary.at[index, "claim_disposition"] = "blocked"
    loso = leave_one_source_out(primary, source_effects)
    heterogeneity = heterogeneity_table(analyses, contrasts)
    tie_summary = tie_sensitivity_table(analyses, contrasts)
    odir_analysis = analyses.get("dirichlet_odir_vs_raw")
    convergence_summary = convergence_table(convergence, odir_analysis)
    write_csv(FINAL_DIR / "primary_effects.csv", primary[PRIMARY_COLUMNS])
    write_primary_latex(FINAL_DIR / "primary_effects.tex", primary)
    write_csv(
        FINAL_DIR / "source_effects.csv",
        source_effects.reindex(columns=SOURCE_EFFECT_COLUMNS),
    )
    write_csv(
        FINAL_DIR / "leave_one_source_out.csv",
        loso.reindex(columns=LOSO_COLUMNS),
    )
    write_csv(
        FINAL_DIR / "learner_source_heterogeneity.csv",
        heterogeneity.reindex(columns=HETEROGENEITY_COLUMNS),
    )
    write_csv(
        FINAL_DIR / "convergence_stratified_results.csv",
        convergence_summary.reindex(columns=CONVERGENCE_COLUMNS),
    )
    write_csv(
        FINAL_DIR / "tie_bound_sensitivity.csv",
        tie_summary.reindex(columns=TIE_COLUMNS),
    )
    plot_source_forest(
        primary,
        source_effects,
        FINAL_DIR / "source_forest.pdf",
        FINAL_DIR / "source_forest.png",
    )
    canonical_root = input_paths["canonical_metrics"].parent
    curve_result = plot_risk_coverage(
        primary,
        analyses,
        contrasts,
        metrics,
        source_map,
        canonical_root,
        loso,
        FINAL_DIR / "risk_coverage_repeated_splits.pdf",
        FINAL_DIR / "risk_coverage_repeated_splits.png",
        FINAL_DIR / "risk_coverage_summary.csv",
    )
    claims = claim_records(primary)
    write_json(
        FINAL_DIR / "claim_disposition.json",
        {
            "protocol": {
                "primary_test": "exact two-sided source-level sign-flip",
                "multiplicity": "Holm across exactly four frozen contrasts",
                "equivalence_margin": EQUIVALENCE_MARGIN,
                "equivalence_rule": (
                    "90% deterministic source-cluster bootstrap interval wholly "
                    "inside [-0.005, 0.005]"
                ),
                "claim_rule": (
                    "Confirmatory only when Holm-adjusted p<0.05 and the 95% "
                    "source-cluster interval excludes zero."
                ),
            },
            "claims": claims,
        },
    )
    write_claim_latex(FINAL_DIR / "claim_disposition.tex", claims)
    blockers = reviewer_blockers(
        contrasts,
        canonical,
        authoritative,
        primary,
        oracle_check,
        convergence,
        curve_result,
        input_paths,
    )
    write_csv(FINAL_DIR / "reviewer_blocker_matrix.csv", blockers)
    output_paths = sorted(
        path
        for path in FINAL_DIR.iterdir()
        if path.is_file() and path.name != "final_analysis_manifest.json"
    )
    manifest = {
        "manifest_version": "1.0",
        "generated_at": utc_now(),
        "task": "Nested inference and paper figures",
        "project_root_derived_from_script": PROJECT_ROOT.as_posix(),
        "configuration": {
            "independent_unit": "source_cluster",
            "repetition_aggregation": (
                "repetitions within source-view-by-learner, source views within "
                "source-cluster-by-learner, then learners equally within source cluster"
            ),
            "source_weighting": "equal",
            "primary_test": "exact_two_sided_source_level_sign_flip",
            "maximum_enumerated_source_count": SIGN_ENUMERATION_LIMIT,
            "holm_family_size": 4,
            "bootstrap_replicates": BOOTSTRAP_REPLICATES,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "equivalence_margin": EQUIVALENCE_MARGIN,
            "primary_tie_convention": "analytic expected within exact float64 ties",
        },
        "input_artifacts": {
            key: (
                {
                    "path": display_path(path),
                    "sha256": sha256_file(path),
                }
                if path
                else {"path": None, "sha256": None}
            )
            for key, path in input_paths.items()
        },
        "schema_inspection": schema_log,
        "oracle_invariant": oracle_check,
        "curve_generation": curve_result,
        "output_artifacts": {
            path.name: {
                "path": display_path(path),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
            for path in output_paths
        },
    }
    write_json(FINAL_DIR / "final_analysis_manifest.json", manifest)
    success_criteria = {
        "exactly_four_frozen_contrasts": len(contrasts) == 4,
        "all_four_effects_recomputed_from_authoritative_expected_tie_cells": int(
            primary["estimate"].notna().sum()
        )
        == 4,
        "all_four_exact_source_level_tests_completed": int(
            primary["p_value_raw"].notna().sum()
        )
        == 4,
        "holm_adjusted_jointly_across_four": int(
            primary["p_value_holm"].notna().sum()
        )
        == 4,
        "source_cluster_bootstrap_20000": bool(
            (primary.loc[primary["estimate"].notna(), "bootstrap_replicates"]
             == BOOTSTRAP_REPLICATES).all()
        )
        and int(primary["estimate"].notna().sum()) == 4,
        "equivalence_margin_prespecified": bool(
            (primary["absolute_margin"] == EQUIVALENCE_MARGIN).all()
        ),
        "oracle_invariant_passed": bool(oracle_check["passed"]),
        "four_risk_coverage_panels_generated": curve_result["plotted_panel_count"] == 4,
        "no_descriptive_result_promoted_to_confirmatory": bool(
            (
                ~primary["confirmatory"].fillna(False)
                | (
                    primary["p_value_holm"].lt(ALPHA)
                    & (
                        primary["ci95_high"].lt(0.0)
                        | primary["ci95_low"].gt(0.0)
                    )
                    & primary["analysis_status"].eq("complete")
                )
            ).all()
        ),
    }
    all_success = all(success_criteria.values())
    status = "complete" if all_success else (
        "blocked_upstream_no_authoritative_cells"
        if authoritative.empty
        else "complete_with_inferential_blockers"
    )
    research_seed = research_seed_for_result(
        authoritative, primary, input_paths, heterogeneity
    )
    if research_seed:
        write_json(RESEARCH_SEED_PATH, research_seed)
    results = {
        "status": status,
        "task": "Nested inference and paper figures",
        "started_at": started_at,
        "completed_at": utc_now(),
        "all_success_criteria_met": all_success,
        "runtime": {
            "python": sys.version.split()[0],
            "packages": package_versions(),
        },
        "configuration": manifest["configuration"],
        "key_metrics": {
            "canonical_metric_row_count": int(len(canonical)),
            "verified_odir_metric_row_count": int(len(odir_rows)),
            "authoritative_expected_tie_row_count": int(len(authoritative)),
            "frozen_contrast_count": len(contrasts),
            "estimated_primary_effect_count": int(primary["estimate"].notna().sum()),
            "exact_primary_p_value_count": int(primary["p_value_raw"].notna().sum()),
            "holm_adjusted_p_value_count": int(primary["p_value_holm"].notna().sum()),
            "source_effect_row_count": int(len(source_effects)),
            "leave_one_source_out_row_count": int(len(loso)),
            "heterogeneity_row_count": int(len(heterogeneity)),
            "odir_metric_derivation_failure_count": len(odir_failures),
            "oracle_violation_count": int(oracle_check["violation_count"]),
            "risk_coverage_panel_count": int(curve_result["plotted_panel_count"]),
            "reviewer_blocker_count": int((~blockers["passed"]).sum()),
        },
        "primary_effects": primary.to_dict(orient="records"),
        "success_criteria": success_criteria,
        "schema_inspection": schema_log,
        "oracle_invariant": oracle_check,
        "curve_generation": curve_result,
        "outputs": {
            path.name: display_path(path)
            for path in sorted(FINAL_DIR.iterdir())
            if path.is_file()
        },
        "research_seed": research_seed,
    }
    write_json(RESULTS_PATH, results)
    safe_print(
        f"Analysis finished: status={status}, "
        f"estimated_effects={int(primary['estimate'].notna().sum())}/4"
    )
    safe_print(f"Results written to {display_path(RESULTS_PATH)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        safe_print("Analysis interrupted", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        failure = {
            "status": "failed",
            "task": "Nested inference and paper figures",
            "completed_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(RESULTS_PATH, failure)
        except Exception:
            pass
        safe_print(f"Analysis failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)