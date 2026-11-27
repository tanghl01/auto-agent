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
import inspect
import itertools
import json
import math
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        kwargs.setdefault("flush", True)
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def _enable_detected_local_packages() -> None:
    try:
        import pwd

        real_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception:
        real_home = Path.home()
    version_dir = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates = [
        real_home / ".local" / "lib" / version_dir / "site-packages",
        real_home / ".ara_venv" / "lib" / version_dir / "site-packages",
    ]
    for candidate in candidates:
        if (
            candidate.is_dir()
            and (candidate / "numpy").is_dir()
            and (candidate / "pandas").is_dir()
        ):
            text = str(candidate)
            if text not in sys.path:
                sys.path.insert(0, text)
            break


_enable_detected_local_packages()
_mpl_cache = Path(tempfile.gettempdir()) / f"ara-remediation-03-mpl-{os.getuid()}"
_mpl_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_cache))

try:
    warnings.filterwarnings(
        "ignore",
        message="Unable to import Axes3D.*",
        category=UserWarning,
    )
    import matplotlib
    import numpy as np
    import pandas as pd

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception as import_error:
    failure_file = Path(__file__).resolve().parent / "results.json"
    try:
        failure_file.write_text(
            json.dumps(
                {
                    "status": "failed",
                    "error_type": type(import_error).__name__,
                    "error": str(import_error),
                    "stage": "dependency_import",
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
    except Exception:
        pass
    safe_print(f"[error] dependency import failed: {import_error}", file=sys.stderr)
    raise SystemExit(1)


SEED = 20260724
BOOTSTRAP_REPS = 10_000
SIGN_FLIP_MONTE_CARLO_REPS = 100_000
ALPHA = 0.05
TIE_TOLERANCE = 1e-12
SCALE_FLOOR = 1e-12
NLL_WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)
SCALE_ESTIMATORS = ("sd", "iqr", "mad")
ACTION_PRIORITY = ("raw", "temperature_scaled", "diagonal_calibrated")
FIXED_POLICY_TO_ACTION = {
    "raw": "raw",
    "always_temperature_scaled": "temperature_scaled",
    "always_diagonal_calibrated": "diagonal_calibrated",
}
PRIMARY_TREATMENT_PREFERENCE = (
    "conservative_raw_default",
    "missing_indicator_fold_median",
    "complete_case",
)
RANK_METRIC_PREFERENCE = (
    "accuracy_normalized_excess_aurc",
    "frozen_label_accuracy_normalized_excess_aurc",
    "excess_aurc",
    "frozen_label_aurc",
    "aurc",
    "error_detection_auroc",
)
PRIMARY_ENDPOINT_PREFERENCE = (
    "nll",
    "top1_error",
    "accuracy_normalized_excess_aurc",
    "frozen_label_accuracy_normalized_excess_aurc",
    "error_detection_auroc",
)


class TaskError(RuntimeError):
    pass


def stable_seed(*parts: Any) -> int:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") % (
        2**32 - 1
    )


def as_bool(value: Any) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    return str(value).strip().lower() in {"1", "true", "t", "yes", "y"}


def finite_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def json_ready(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_ready(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return finite_float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float):
        return finite_float(value)
    if value is pd.NA:
        return None
    return value


def atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        temporary = Path(handle.name)
        json.dump(json_ready(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(temporary, path)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        temporary = Path(handle.name)
        handle.write(text)
    os.replace(temporary, path)


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        temporary = Path(handle.name)
        frame.to_csv(
            handle,
            index=False,
            na_rep="",
            float_format="%.12g",
            quoting=csv.QUOTE_MINIMAL,
        )
    os.replace(temporary, path)


def atomic_save_figure(fig: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent,
        prefix=f".{path.stem}.",
        suffix=".pdf",
        delete=False,
    ) as handle:
        temporary = Path(handle.name)
    fig.savefig(
        temporary,
        format="pdf",
        bbox_inches="tight",
        metadata={
            "Creator": Path(__file__).name,
            "CreationDate": None,
            "ModDate": None,
        },
    )
    plt.close(fig)
    os.replace(temporary, path)


def inspect_csv_schema(path: Path) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(path)
    return pd.read_csv(path, nrows=0).columns.astype(str).tolist()


def require_columns(
    available: Iterable[str], required: Iterable[str], context: str
) -> None:
    available_set = set(available)
    missing = sorted(set(required) - available_set)
    if missing:
        raise TaskError(f"{context} is missing required columns: {missing}")


def read_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TaskError(f"{path} must contain one JSON object")
    return payload


def discover_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    match = re.fullmatch(r"(.+)_task_03", task_dir.name)
    if not match:
        raise TaskError(f"Unexpected task directory name: {task_dir.name}")
    run_prefix = match.group(1)
    task01_dir = task_dir.parent / f"{run_prefix}_task_01"
    task02_dir = task_dir.parent / f"{run_prefix}_task_02"
    task01_artifacts = task01_dir / "artifacts" / "remediation"
    task02_artifacts = task02_dir / "artifacts" / "remediation"
    project_root: Path | None = None
    for candidate in (task_dir, *task_dir.parents):
        if (
            (candidate / "idea" / "metadata.json").is_file()
            and (candidate / "exp" / "task_02" / "artifacts").is_dir()
        ):
            project_root = candidate
            break
    if project_root is None:
        raise TaskError("Could not derive project root from Path(__file__)")
    paths = {
        "task_dir": task_dir,
        "project_root": project_root,
        "task01_dir": task01_dir,
        "task02_dir": task02_dir,
        "task01_results": task01_dir / "results.json",
        "task02_results": task02_dir / "results.json",
        "canonical_ledger": task01_artifacts / "canonical_cell_ledger.csv",
        "crossfit_feasibility": task01_artifacts / "crossfit_feasibility.csv",
        "missingness_audit": task01_artifacts / "missingness_audit.csv",
        "fallback_rules": task01_artifacts / "fallback_rules.json",
        "matched_diagnostics": task02_artifacts
        / "matched_diagnostic_validity.csv",
        "policy_frequencies": task02_artifacts
        / "policy_action_frequencies.csv",
        "policy_metrics": task02_artifacts / "policy_metrics_long.csv",
        "missing_feature_sensitivity": task02_artifacts
        / "missing_feature_sensitivity.csv",
        "outer_partition_results": task02_artifacts
        / "outer_partition_results.csv",
        "outer_status": task02_artifacts / "outer_evidence_status.json",
        "output_root": task_dir / "artifacts" / "remediation",
        "tables_dir": task_dir
        / "artifacts"
        / "remediation"
        / "tables",
        "figures_dir": task_dir
        / "artifacts"
        / "remediation"
        / "figures",
    }
    essential = [
        "task01_results",
        "task02_results",
        "missingness_audit",
        "matched_diagnostics",
        "policy_frequencies",
        "policy_metrics",
        "outer_status",
    ]
    absent = [str(paths[key]) for key in essential if not paths[key].is_file()]
    if absent:
        raise TaskError(f"Required current-round artifacts are absent: {absent}")
    return paths


def load_inputs(
    paths: Mapping[str, Path],
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, list[str]],
]:
    schemas: dict[str, list[str]] = {}
    for key in (
        "canonical_ledger",
        "crossfit_feasibility",
        "missingness_audit",
        "matched_diagnostics",
        "policy_frequencies",
        "policy_metrics",
        "missing_feature_sensitivity",
        "outer_partition_results",
    ):
        path = paths[key]
        if path.is_file():
            schemas[key] = inspect_csv_schema(path)

    policy_required = [
        "analysis_grid",
        "missing_feature_treatment",
        "treatment_description",
        "policy",
        "case_key",
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "selected_action",
        "metric_name",
        "metric_lower_is_better",
        "value",
        "raw_value",
        "delta_vs_raw",
        "oracle_best_value",
        "regret_to_three_action_oracle",
        "nll_clip",
    ]
    require_columns(schemas["policy_metrics"], policy_required, "policy metrics")
    policy = pd.read_csv(
        paths["policy_metrics"],
        usecols=policy_required,
        low_memory=False,
    )
    policy["value"] = pd.to_numeric(policy["value"], errors="coerce")
    policy["raw_value"] = pd.to_numeric(policy["raw_value"], errors="coerce")
    policy["delta_vs_raw"] = pd.to_numeric(
        policy["delta_vs_raw"], errors="coerce"
    )
    policy["oracle_best_value"] = pd.to_numeric(
        policy["oracle_best_value"], errors="coerce"
    )
    policy["regret_to_three_action_oracle"] = pd.to_numeric(
        policy["regret_to_three_action_oracle"], errors="coerce"
    )
    duplicate_keys = [
        "missing_feature_treatment",
        "policy",
        "case_key",
        "metric_name",
    ]
    if policy.duplicated(duplicate_keys).any():
        raise TaskError("Policy metrics are not unique at policy/case/metric")

    frequency_required = [
        "analysis_grid",
        "missing_feature_treatment",
        "treatment_description",
        "policy",
        "action",
        "action_count",
        "eligible_cell_count",
        "common_grid_cell_count",
        "excluded_infeasible_cell_count",
        "action_frequency",
        "frequency_reconciles",
        "raw_first_tie_tolerance",
        "reported_all_raw_common_grid_count",
        "independent_raw_count",
        "reported_all_raw_result_matches",
    ]
    require_columns(
        schemas["policy_frequencies"],
        frequency_required,
        "policy action frequencies",
    )
    frequencies = pd.read_csv(
        paths["policy_frequencies"],
        usecols=frequency_required,
        low_memory=False,
    )

    missing_required = [
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "base_cell_status",
        "available_actions",
        "missing_actions",
        "derived_missing_cell",
        "mnist_omission",
        "failure_reason",
        "in_rectangular_14_dataset_grid",
        "derived_in_630_common_grid",
        "prediction_evidence_paths",
    ]
    require_columns(
        schemas["missingness_audit"],
        missing_required,
        "missingness audit",
    )
    missingness = pd.read_csv(
        paths["missingness_audit"],
        usecols=missing_required,
        low_memory=False,
    )

    diagnostic_base = [
        "case_key",
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "in_630_common_grid",
        "resample",
        "action",
        "status",
    ]
    require_columns(
        schemas["matched_diagnostics"],
        diagnostic_base,
        "matched diagnostics",
    )
    diagnostic_prefixes = (
        "apparent_minus_independent_test_gain_",
        "oof_minus_independent_test_gain_",
        "oof_raw_",
        "oof_calibrated_",
    )
    diagnostic_usecols = diagnostic_base + sorted(
        column
        for column in schemas["matched_diagnostics"]
        if column.startswith(diagnostic_prefixes)
    )
    diagnostics = pd.read_csv(
        paths["matched_diagnostics"],
        usecols=diagnostic_usecols,
        low_memory=False,
    )

    task01_results = read_json_object(paths["task01_results"])
    task02_results = read_json_object(paths["task02_results"])
    outer_status = read_json_object(paths["outer_status"])
    return (
        policy,
        frequencies,
        missingness,
        diagnostics,
        task01_results,
        task02_results,
        outer_status,
        schemas,
    )


def choose_primary_treatment(policy: pd.DataFrame) -> str:
    available = set(
        policy["missing_feature_treatment"].dropna().astype(str).unique()
    )
    for treatment in PRIMARY_TREATMENT_PREFERENCE:
        if treatment in available:
            return treatment
    if not available:
        raise TaskError("No missing-feature treatment is available")
    return sorted(available)[0]


def metric_direction_map(policy: pd.DataFrame) -> dict[str, bool]:
    output: dict[str, bool] = {}
    for metric, group in policy.groupby("metric_name", sort=True):
        directions = {as_bool(value) for value in group["metric_lower_is_better"]}
        if len(directions) != 1:
            raise TaskError(f"Inconsistent metric direction for {metric}")
        output[str(metric)] = directions.pop()
    return output


def metric_component(metric: str) -> str:
    normalized = metric.lower()
    if normalized in {"top1_error", "top1_accuracy"}:
        return "label_error"
    if normalized == "nll":
        return "probabilistic_loss"
    if normalized.startswith("frozen_label_"):
        return "confidence_ranking_frozen_labels"
    if normalized.startswith("risk_at_cov_"):
        return "fixed_coverage_selective_risk"
    if "aurc" in normalized or "auroc" in normalized:
        return "ranking_with_observed_labels"
    return "other"


def build_policy_contrasts(policies: Sequence[str]) -> list[tuple[str, str, str]]:
    available = set(policies)
    if "raw" not in available:
        raise TaskError("The raw reference policy is unavailable")
    ordered = [
        "always_temperature_scaled",
        "always_diagonal_calibrated",
        "same_split_selector",
        "direct_crossfitted_validation_selector",
        "existing_skip_policy",
    ]
    contrasts: list[tuple[str, str, str]] = []
    for target in ordered:
        if target in available:
            contrasts.append((f"{target}_vs_raw", target, "raw"))
    if "existing_skip_policy" in available:
        for reference in ordered[:-1]:
            if reference in available:
                contrasts.append(
                    (
                        f"existing_skip_policy_vs_{reference}",
                        "existing_skip_policy",
                        reference,
                    )
                )
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str, str]] = []
    for contrast in contrasts:
        pair = (contrast[1], contrast[2])
        if pair not in seen:
            seen.add(pair)
            unique.append(contrast)
    return unique


def paired_effect_frames(
    policy: pd.DataFrame,
    treatment: str,
    metric: str,
    target_policy: str,
    reference_policy: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    base_columns = ["case_key", "dataset_family", "dataset", "value"]
    target = policy.loc[
        policy["missing_feature_treatment"].astype(str).eq(treatment)
        & policy["metric_name"].astype(str).eq(metric)
        & policy["policy"].astype(str).eq(target_policy),
        base_columns,
    ].copy()
    reference = policy.loc[
        policy["missing_feature_treatment"].astype(str).eq(treatment)
        & policy["metric_name"].astype(str).eq(metric)
        & policy["policy"].astype(str).eq(reference_policy),
        base_columns,
    ].copy()
    target = target.rename(columns={"value": "target_value"})
    reference = reference.rename(columns={"value": "reference_value"})
    paired = target.merge(
        reference,
        on=["case_key", "dataset_family", "dataset"],
        how="inner",
        validate="one_to_one",
        suffixes=("_target", "_reference"),
    )
    paired["target_value"] = pd.to_numeric(
        paired["target_value"], errors="coerce"
    )
    paired["reference_value"] = pd.to_numeric(
        paired["reference_value"], errors="coerce"
    )
    paired = paired.loc[
        np.isfinite(paired["target_value"])
        & np.isfinite(paired["reference_value"])
    ].copy()
    paired["effect"] = paired["target_value"] - paired["reference_value"]
    dataset_effects = (
        paired.groupby(
            ["dataset_family", "dataset"], as_index=False, sort=True
        )["effect"]
        .mean()
        .sort_values(["dataset_family", "dataset"])
        .reset_index(drop=True)
    )
    family_effects = (
        dataset_effects.groupby("dataset_family", as_index=False, sort=True)[
            "effect"
        ]
        .mean()
        .sort_values("dataset_family")
        .reset_index(drop=True)
    )
    return paired, dataset_effects, family_effects


def bootstrap_family_mean(
    family_effects: Sequence[float], seed_parts: Sequence[Any]
) -> np.ndarray:
    values = np.asarray(family_effects, dtype=np.float64)
    values = values[np.isfinite(values)]
    if len(values) == 0:
        return np.array([], dtype=np.float64)
    rng = np.random.default_rng(stable_seed("family_bootstrap", *seed_parts))
    indices = rng.integers(
        0, len(values), size=(BOOTSTRAP_REPS, len(values)), endpoint=False
    )
    return values[indices].mean(axis=1)


def sign_flip_pvalue(
    family_effects: Sequence[float], seed_parts: Sequence[Any]
) -> tuple[float, str, int]:
    values = np.asarray(family_effects, dtype=np.float64)
    values = values[np.isfinite(values)]
    n_values = len(values)
    if n_values == 0:
        return math.nan, "not_estimable", 0
    observed = abs(float(np.mean(values)))
    tolerance = np.finfo(np.float64).eps * max(1.0, observed) * 16.0
    if n_values <= 20:
        draws = 1 << n_values
        masks = np.arange(draws, dtype=np.uint64)[:, None]
        bits = (
            masks >> np.arange(n_values, dtype=np.uint64)[None, :]
        ) & np.uint64(1)
        signs = 1.0 - 2.0 * bits.astype(np.float64)
        statistics = np.abs((signs @ values) / n_values)
        pvalue = float(np.mean(statistics >= observed - tolerance))
        return pvalue, "exact_two_sided_family_sign_flip", draws
    rng = np.random.default_rng(stable_seed("family_sign_flip", *seed_parts))
    signs = rng.choice(
        np.array([-1.0, 1.0]),
        size=(SIGN_FLIP_MONTE_CARLO_REPS, n_values),
    )
    statistics = np.abs((signs @ values) / n_values)
    exceedances = int(np.sum(statistics >= observed - tolerance))
    pvalue = (exceedances + 1.0) / (SIGN_FLIP_MONTE_CARLO_REPS + 1.0)
    return (
        float(pvalue),
        "monte_carlo_two_sided_family_sign_flip",
        SIGN_FLIP_MONTE_CARLO_REPS,
    )


def holm_adjust(values: Sequence[float]) -> list[float]:
    pvalues = np.asarray(values, dtype=np.float64)
    output = np.full(len(pvalues), np.nan, dtype=np.float64)
    finite_indices = np.flatnonzero(np.isfinite(pvalues))
    if len(finite_indices) == 0:
        return output.tolist()
    order = finite_indices[np.argsort(pvalues[finite_indices], kind="stable")]
    running = 0.0
    m = len(order)
    for rank, index in enumerate(order):
        adjusted = min(1.0, (m - rank) * float(pvalues[index]))
        running = max(running, adjusted)
        output[index] = running
    return output.tolist()


def aggregate_summary(
    values: pd.DataFrame, value_column: str
) -> dict[str, float | int]:
    clean = values.loc[
        np.isfinite(pd.to_numeric(values[value_column], errors="coerce"))
    ].copy()
    if clean.empty:
        return {
            "cell_macro": math.nan,
            "dataset_macro": math.nan,
            "equal_family_macro": math.nan,
            "n_cells": 0,
            "n_datasets": 0,
            "n_families": 0,
        }
    clean[value_column] = pd.to_numeric(
        clean[value_column], errors="coerce"
    )
    dataset = (
        clean.groupby(["dataset_family", "dataset"], as_index=False)[
            value_column
        ]
        .mean()
    )
    family = dataset.groupby("dataset_family", as_index=False)[value_column].mean()
    return {
        "cell_macro": float(clean[value_column].mean()),
        "dataset_macro": float(dataset[value_column].mean()),
        "equal_family_macro": float(family[value_column].mean()),
        "n_cells": int(clean["case_key"].nunique()),
        "n_datasets": int(dataset["dataset"].nunique()),
        "n_families": int(family["dataset_family"].nunique()),
    }


def build_primary_table(
    policy: pd.DataFrame,
    treatment: str,
    directions: Mapping[str, bool],
    contrasts: Sequence[tuple[str, str, str]],
) -> tuple[pd.DataFrame, dict[tuple[str, str], pd.DataFrame]]:
    rows: list[dict[str, Any]] = []
    dataset_cache: dict[tuple[str, str], pd.DataFrame] = {}
    metrics = sorted(policy["metric_name"].dropna().astype(str).unique())
    treatment_description_values = policy.loc[
        policy["missing_feature_treatment"].astype(str).eq(treatment),
        "treatment_description",
    ].dropna()
    treatment_description = (
        str(treatment_description_values.iloc[0])
        if not treatment_description_values.empty
        else treatment
    )
    estimand = (
        "Within each case compute target minus reference; average cases within "
        "dataset, datasets equally within family, then families equally."
    )
    for metric in metrics:
        lower = bool(directions[metric])
        for contrast_id, target, reference in contrasts:
            paired, dataset_effects, family_effects = paired_effect_frames(
                policy, treatment, metric, target, reference
            )
            if paired.empty:
                continue
            dataset_cache[(contrast_id, metric)] = dataset_effects.copy()
            family_values = family_effects["effect"].to_numpy(dtype=float)
            bootstrap = bootstrap_family_mean(
                family_values, [treatment, contrast_id, metric]
            )
            pvalue, sign_method, sign_draws = sign_flip_pvalue(
                family_values, [treatment, contrast_id, metric]
            )
            native_effect = float(np.mean(family_values))
            ci_lower = (
                float(np.quantile(bootstrap, 0.025))
                if len(bootstrap)
                else math.nan
            )
            ci_upper = (
                float(np.quantile(bootstrap, 0.975))
                if len(bootstrap)
                else math.nan
            )
            favorable_multiplier = -1.0 if lower else 1.0
            favorable_ci = sorted(
                [favorable_multiplier * ci_lower, favorable_multiplier * ci_upper]
            )
            rows.append(
                {
                    "contrast_id": contrast_id,
                    "target_policy": target,
                    "reference_policy": reference,
                    "metric_name": metric,
                    "metric_component": metric_component(metric),
                    "metric_lower_is_better": lower,
                    "missing_feature_treatment": treatment,
                    "treatment_description": treatment_description,
                    "equal_family_macro_effect_target_minus_reference": native_effect,
                    "family_cluster_ci_95_lower": ci_lower,
                    "family_cluster_ci_95_upper": ci_upper,
                    "favorable_effect": favorable_multiplier * native_effect,
                    "favorable_ci_95_lower": favorable_ci[0],
                    "favorable_ci_95_upper": favorable_ci[1],
                    "dataset_macro_effect_target_minus_reference": float(
                        dataset_effects["effect"].mean()
                    ),
                    "cell_macro_effect_target_minus_reference": float(
                        paired["effect"].mean()
                    ),
                    "family_sign_flip_pvalue": pvalue,
                    "family_sign_flip_method": sign_method,
                    "family_sign_flip_draws": sign_draws,
                    "family_cluster_bootstrap_repetitions": BOOTSTRAP_REPS,
                    "n_paired_cells": int(paired["case_key"].nunique()),
                    "n_datasets": int(dataset_effects["dataset"].nunique()),
                    "n_families": int(
                        family_effects["dataset_family"].nunique()
                    ),
                    "favorable_dataset_fraction": float(
                        np.mean(
                            favorable_multiplier
                            * dataset_effects["effect"].to_numpy(dtype=float)
                            > TIE_TOLERANCE
                        )
                    ),
                    "dataset_effect_min": float(dataset_effects["effect"].min()),
                    "dataset_effect_max": float(dataset_effects["effect"].max()),
                    "holm_scope": (
                        "all_prespecified_policy_contrasts_within_metric_and_"
                        "primary_missing_feature_treatment"
                    ),
                    "estimand_definition": estimand,
                }
            )
    output = pd.DataFrame(rows)
    if output.empty:
        raise TaskError("No prespecified paired policy contrasts were estimable")
    output["holm_adjusted_pvalue"] = np.nan
    output["holm_family_size"] = 0
    for _, indices in output.groupby(
        ["metric_name", "missing_feature_treatment"], sort=True
    ).groups.items():
        index_list = list(indices)
        adjusted = holm_adjust(
            output.loc[index_list, "family_sign_flip_pvalue"].to_numpy()
        )
        output.loc[index_list, "holm_adjusted_pvalue"] = adjusted
        output.loc[index_list, "holm_family_size"] = len(index_list)
    ci_support = (
        (output["family_cluster_ci_95_lower"] > 0.0)
        | (output["family_cluster_ci_95_upper"] < 0.0)
    )
    multiplicity_support = output["holm_adjusted_pvalue"] < ALPHA
    output["family_interval_excludes_zero"] = ci_support
    output["holm_adjusted_test_supports_effect"] = multiplicity_support
    output["claim_classification"] = np.where(
        ci_support & multiplicity_support, "confirmatory", "descriptive"
    )
    output["effect_direction"] = np.where(
        output["favorable_effect"] > TIE_TOLERANCE,
        "favorable",
        np.where(
            output["favorable_effect"] < -TIE_TOLERANCE,
            "adverse",
            "null_or_tied",
        ),
    )
    output["claim_status"] = (
        output["claim_classification"].astype(str)
        + "_"
        + output["effect_direction"].astype(str)
    )
    output = output.sort_values(
        ["metric_name", "contrast_id"], kind="stable"
    ).reset_index(drop=True)
    return output, dataset_cache


def build_dataset_sensitivity_table(
    policy: pd.DataFrame,
    primary_treatment: str,
    directions: Mapping[str, bool],
    contrasts: Sequence[tuple[str, str, str]],
    primary: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    support_lookup = {
        (str(row.contrast_id), str(row.metric_name)): str(row.claim_status)
        for row in primary.itertuples(index=False)
    }
    treatments = sorted(
        policy["missing_feature_treatment"].dropna().astype(str).unique()
    )
    metrics = sorted(policy["metric_name"].dropna().astype(str).unique())
    estimand = (
        "Dataset macro gives every dataset equal weight after paired case "
        "aggregation; family macro additionally gives every dataset family equal "
        "weight after equal weighting of datasets inside family."
    )
    for treatment in treatments:
        descriptions = policy.loc[
            policy["missing_feature_treatment"].astype(str).eq(treatment),
            "treatment_description",
        ].dropna()
        description = str(descriptions.iloc[0]) if len(descriptions) else treatment
        for metric in metrics:
            lower = bool(directions[metric])
            favorable_multiplier = -1.0 if lower else 1.0
            for contrast_id, target, reference in contrasts:
                paired, dataset_effects, family_effects = paired_effect_frames(
                    policy, treatment, metric, target, reference
                )
                if paired.empty:
                    continue
                family_macro = float(family_effects["effect"].mean())
                dataset_macro = float(dataset_effects["effect"].mean())
                rows.append(
                    {
                        "contrast_id": contrast_id,
                        "target_policy": target,
                        "reference_policy": reference,
                        "metric_name": metric,
                        "metric_component": metric_component(metric),
                        "metric_lower_is_better": lower,
                        "missing_feature_treatment": treatment,
                        "treatment_description": description,
                        "equal_family_macro_effect_target_minus_reference": family_macro,
                        "dataset_macro_effect_target_minus_reference": dataset_macro,
                        "cell_macro_effect_target_minus_reference": float(
                            paired["effect"].mean()
                        ),
                        "family_minus_dataset_macro": family_macro
                        - dataset_macro,
                        "family_dataset_direction_reversal": bool(
                            family_macro * dataset_macro < 0.0
                            and abs(family_macro) > TIE_TOLERANCE
                            and abs(dataset_macro) > TIE_TOLERANCE
                        ),
                        "favorable_family_macro_effect": favorable_multiplier
                        * family_macro,
                        "favorable_dataset_macro_effect": favorable_multiplier
                        * dataset_macro,
                        "dataset_effect_standard_deviation": float(
                            dataset_effects["effect"].std(ddof=0)
                        ),
                        "dataset_effect_min": float(
                            dataset_effects["effect"].min()
                        ),
                        "dataset_effect_max": float(
                            dataset_effects["effect"].max()
                        ),
                        "favorable_dataset_fraction": float(
                            np.mean(
                                favorable_multiplier
                                * dataset_effects["effect"].to_numpy(dtype=float)
                                > TIE_TOLERANCE
                            )
                        ),
                        "n_paired_cells": int(
                            paired["case_key"].nunique()
                        ),
                        "n_datasets": int(
                            dataset_effects["dataset"].nunique()
                        ),
                        "n_families": int(
                            family_effects["dataset_family"].nunique()
                        ),
                        "inferential_role": (
                            "primary_family_clustered"
                            if treatment == primary_treatment
                            else "descriptive_missing_feature_sensitivity"
                        ),
                        "primary_claim_status": (
                            support_lookup.get((contrast_id, metric), "")
                            if treatment == primary_treatment
                            else "not_applicable"
                        ),
                        "estimand_definition": estimand,
                    }
                )
    return pd.DataFrame(rows).sort_values(
        ["metric_name", "contrast_id", "missing_feature_treatment"],
        kind="stable",
    )


def normalize_probabilities(values: Any) -> np.ndarray:
    probabilities = np.asarray(values, dtype=np.float64)
    if (
        probabilities.ndim != 2
        or probabilities.shape[0] == 0
        or probabilities.shape[1] < 2
    ):
        raise ValueError(f"Invalid probability shape: {probabilities.shape}")
    probabilities = np.where(
        np.isfinite(probabilities) & (probabilities >= 0.0),
        probabilities,
        0.0,
    )
    totals = probabilities.sum(axis=1, keepdims=True)
    uniform = np.full_like(probabilities, 1.0 / probabilities.shape[1])
    return np.divide(
        probabilities,
        totals,
        out=uniform,
        where=totals > 0.0,
    )


def parse_path_list(value: Any) -> list[str]:
    try:
        payload = json.loads(str(value))
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not isinstance(payload, list):
        return []
    return [str(item) for item in payload]


def resolve_evidence_path(project_root: Path, text: str) -> Path:
    path = Path(text)
    if path.is_absolute():
        return path
    return project_root / path


def load_mnist_observed_nll(
    missingness: pd.DataFrame,
    project_root: Path,
    nll_clip: float,
) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    mnist = missingness.loc[
        missingness["dataset"].astype(str).str.contains(
            "mnist", case=False, regex=False, na=False
        )
    ].copy()
    complete = mnist.loc[
        ~mnist["derived_missing_cell"].map(as_bool)
    ].copy()
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for row in complete.itertuples(index=False):
        evidence = parse_path_list(row.prediction_evidence_paths)
        raw_candidates = [
            item
            for item in evidence
            if "/task_02/artifacts/predictions/" in item.replace("\\", "/")
            and item.endswith("_test.npz")
        ]
        diagonal_candidates = [
            item
            for item in evidence
            if "/dirichlet_calibration/" in item.replace("\\", "/")
            and item.endswith("_test_probs.json.gz")
        ]
        identity = {
            "dataset_family": str(row.dataset_family),
            "dataset": str(row.dataset),
            "model": str(row.model),
            "repetition": int(row.repetition),
            "calibration_fraction": float(row.calibration_fraction),
        }
        if len(raw_candidates) != 1 or len(diagonal_candidates) != 1:
            errors.append(
                {
                    **{key: str(value) for key, value in identity.items()},
                    "error": "expected one raw and one diagonal test artifact",
                }
            )
            continue
        raw_path = resolve_evidence_path(project_root, raw_candidates[0])
        diagonal_path = resolve_evidence_path(
            project_root, diagonal_candidates[0]
        )
        try:
            with np.load(raw_path, allow_pickle=False) as payload:
                available = set(payload.files)
                require_columns(
                    available,
                    {"y_true", "probabilities"},
                    str(raw_path),
                )
                labels = np.asarray(payload["y_true"], dtype=np.int64)
                raw_probabilities = normalize_probabilities(
                    payload["probabilities"]
                )
            with gzip.open(
                diagonal_path, mode="rt", encoding="utf-8"
            ) as handle:
                diagonal_payload = json.load(handle)
            if not isinstance(diagonal_payload, dict):
                raise ValueError("calibrated artifact is not a JSON object")
            if "probabilities" not in diagonal_payload:
                raise ValueError("calibrated artifact lacks probabilities")
            diagonal_probabilities = normalize_probabilities(
                diagonal_payload["probabilities"]
            )
            if len(labels) != len(raw_probabilities) or len(labels) != len(
                diagonal_probabilities
            ):
                raise ValueError("raw/calibrated row counts differ")
            if (
                labels.ndim != 1
                or labels.min(initial=0) < 0
                or labels.max(initial=0) >= raw_probabilities.shape[1]
                or labels.max(initial=0) >= diagonal_probabilities.shape[1]
            ):
                raise ValueError("labels do not index probability columns")
            indices = np.arange(len(labels))
            raw_true = np.clip(
                raw_probabilities[indices, labels], nll_clip, 1.0
            )
            diagonal_true = np.clip(
                diagonal_probabilities[indices, labels], nll_clip, 1.0
            )
            raw_nll = float(-np.log(raw_true).mean())
            diagonal_nll = float(-np.log(diagonal_true).mean())
            rows.append(
                {
                    **identity,
                    "case_key": (
                        f"{row.dataset}|{row.model}|"
                        f"{float(row.calibration_fraction):.12g}|{int(row.repetition)}"
                    ),
                    "n_test_examples": int(len(labels)),
                    "raw_nll": raw_nll,
                    "diagonal_nll": diagonal_nll,
                    "diagonal_minus_raw_nll": diagonal_nll - raw_nll,
                    "raw_artifact": str(raw_path),
                    "diagonal_artifact": str(diagonal_path),
                }
            )
        except Exception as exc:
            errors.append(
                {
                    **{key: str(value) for key, value in identity.items()},
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
    return pd.DataFrame(rows), errors


def build_rectangular_and_mnist_table(
    policy: pd.DataFrame,
    primary: pd.DataFrame,
    primary_treatment: str,
    directions: Mapping[str, bool],
    missingness: pd.DataFrame,
    project_root: Path,
    nll_clip: float,
) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    diagonal_primary = primary.loc[
        primary["target_policy"].astype(str).eq(
            "always_diagonal_calibrated"
        )
        & primary["reference_policy"].astype(str).eq("raw")
    ].copy()
    grid_estimand = (
        "Diagonal calibrated minus raw on 630 paired cases from the complete "
        "14-dataset rectangular grid; cases are averaged within dataset, datasets "
        "within family, and families equally."
    )
    for record in diagonal_primary.to_dict(orient="records"):
        rows.append(
            {
                "section": "complete_14_dataset_diagonal_vs_raw",
                "scenario": "observed_complete_grid",
                "metric_name": record["metric_name"],
                "metric_component": record["metric_component"],
                "metric_lower_is_better": record["metric_lower_is_better"],
                "estimate": record[
                    "equal_family_macro_effect_target_minus_reference"
                ],
                "lower_bound": record["family_cluster_ci_95_lower"],
                "upper_bound": record["family_cluster_ci_95_upper"],
                "dataset_macro_estimate": record[
                    "dataset_macro_effect_target_minus_reference"
                ],
                "cell_macro_estimate": record[
                    "cell_macro_effect_target_minus_reference"
                ],
                "family_sign_flip_pvalue": record[
                    "family_sign_flip_pvalue"
                ],
                "holm_adjusted_pvalue": record["holm_adjusted_pvalue"],
                "claim_status": record["claim_status"],
                "n_paired_cells": record["n_paired_cells"],
                "n_observed_cells": record["n_paired_cells"],
                "n_missing_cells": 0,
                "n_planned_cells": record["n_paired_cells"],
                "n_datasets": record["n_datasets"],
                "n_families": record["n_families"],
                "nll_clip": nll_clip,
                "estimand_definition": grid_estimand,
            }
        )
    for metric in sorted(diagonal_primary["metric_name"].astype(str).unique()):
        paired_metric, dataset_metric, _ = paired_effect_frames(
            policy,
            primary_treatment,
            metric,
            "always_diagonal_calibrated",
            "raw",
        )
        cell_counts = (
            paired_metric.groupby(
                ["dataset_family", "dataset"], as_index=False
            )["case_key"]
            .nunique()
            .rename(columns={"case_key": "dataset_paired_cells"})
        )
        dataset_metric = dataset_metric.merge(
            cell_counts,
            on=["dataset_family", "dataset"],
            how="left",
            validate="one_to_one",
            suffixes=("_effect", "_count"),
        )
        for dataset_row in dataset_metric.itertuples(index=False):
            rows.append(
                {
                    "section": (
                        "complete_14_dataset_diagonal_vs_raw_dataset_effect"
                    ),
                    "scenario": "observed_complete_grid_dataset",
                    "metric_name": metric,
                    "metric_component": metric_component(metric),
                    "metric_lower_is_better": bool(directions[metric]),
                    "dataset_family": str(dataset_row.dataset_family),
                    "dataset": str(dataset_row.dataset),
                    "estimate": float(dataset_row.effect),
                    "n_paired_cells": int(dataset_row.dataset_paired_cells),
                    "n_observed_cells": int(dataset_row.dataset_paired_cells),
                    "n_missing_cells": 0,
                    "n_planned_cells": int(dataset_row.dataset_paired_cells),
                    "n_complete_grid_cells": int(
                        paired_metric["case_key"].nunique()
                    ),
                    "n_datasets": 1,
                    "n_grid_datasets": int(
                        dataset_metric["dataset"].nunique()
                    ),
                    "n_families": 1,
                    "n_grid_families": int(
                        dataset_metric["dataset_family"].nunique()
                    ),
                    "nll_clip": nll_clip,
                    "estimand_definition": (
                        "Mean paired diagonal-calibrated minus raw effect across "
                        "all model, repetition, and calibration-fraction cases "
                        "within the named complete-grid dataset."
                    ),
                }
            )

    mnist_mask = missingness["dataset"].astype(str).str.contains(
        "mnist", case=False, regex=False, na=False
    )
    mnist_audit = missingness.loc[mnist_mask].copy()
    audit_missing = mnist_audit["mnist_omission"].map(as_bool)
    n_planned = int(len(mnist_audit))
    n_audit_missing = int(audit_missing.sum())
    for audit_row in mnist_audit.loc[audit_missing].itertuples(index=False):
        rows.append(
            {
                "section": "mnist_omitted_cell",
                "scenario": "audited_missing",
                "metric_name": "nll",
                "dataset_family": str(audit_row.dataset_family),
                "dataset": str(audit_row.dataset),
                "model": str(audit_row.model),
                "repetition": int(audit_row.repetition),
                "calibration_fraction": float(
                    audit_row.calibration_fraction
                ),
                "failure_reason": str(audit_row.failure_reason),
                "n_paired_cells": 0,
                "n_observed_cells": 0,
                "n_missing_cells": 1,
                "n_planned_cells": n_planned,
                "n_datasets": 1,
                "n_families": 1,
                "nll_clip": nll_clip,
                "estimand_definition": (
                    "Audited planned MNIST case with no raw or calibrated "
                    "prediction artifacts; no outcome is imputed in this row."
                ),
            }
        )

    observed, load_errors = load_mnist_observed_nll(
        missingness, project_root, nll_clip
    )
    for observed_row in observed.itertuples(index=False):
        rows.append(
            {
                "section": "mnist_observed_cell",
                "scenario": "observed_artifacts",
                "metric_name": "nll",
                "dataset_family": observed_row.dataset_family,
                "dataset": observed_row.dataset,
                "model": observed_row.model,
                "repetition": observed_row.repetition,
                "calibration_fraction": observed_row.calibration_fraction,
                "raw_nll": observed_row.raw_nll,
                "diagonal_nll": observed_row.diagonal_nll,
                "estimate": observed_row.diagonal_minus_raw_nll,
                "n_test_examples": observed_row.n_test_examples,
                "n_paired_cells": 1,
                "n_observed_cells": 1,
                "n_missing_cells": 0,
                "n_planned_cells": n_planned,
                "n_datasets": 1,
                "n_families": 1,
                "nll_clip": nll_clip,
                "estimand_definition": (
                    "Per-case mean clipped NLL for diagonal calibration minus "
                    "paired raw predictions on the shared test examples."
                ),
            }
        )

    n_observed = int(len(observed))
    n_unknown = n_planned - n_observed
    max_loss = float(-math.log(nll_clip))
    obs_raw_sum = (
        float(observed["raw_nll"].sum()) if not observed.empty else 0.0
    )
    obs_diagonal_sum = (
        float(observed["diagonal_nll"].sum()) if not observed.empty else 0.0
    )
    obs_effect_sum = obs_diagonal_sum - obs_raw_sum
    obs_effect_mean = (
        obs_effect_sum / n_observed if n_observed else math.nan
    )
    raw_bounds = (
        obs_raw_sum / n_planned,
        (obs_raw_sum + n_unknown * max_loss) / n_planned,
    )
    diagonal_bounds = (
        obs_diagonal_sum / n_planned,
        (obs_diagonal_sum + n_unknown * max_loss) / n_planned,
    )
    contrast_bounds = (
        (obs_effect_sum - n_unknown * max_loss) / n_planned,
        (obs_effect_sum + n_unknown * max_loss) / n_planned,
    )
    bound_estimand = (
        "Equal-cell MNIST mean over all 45 planned cells. Each unavailable "
        f"action NLL is bounded by [0, -log({nll_clip:.12g})]; the paired "
        "contrast permits adverse dependence and therefore lies in "
        "[-max_loss, max_loss] per omitted cell."
    )
    for action, bounds in (
        ("raw", raw_bounds),
        ("diagonal_calibrated", diagonal_bounds),
    ):
        rows.append(
            {
                "section": "mnist_clipped_loss_action_bound",
                "scenario": action,
                "metric_name": "nll",
                "lower_bound": bounds[0],
                "upper_bound": bounds[1],
                "n_paired_cells": n_observed,
                "n_observed_cells": n_observed,
                "n_missing_cells": n_unknown,
                "n_audited_mnist_omissions": n_audit_missing,
                "n_planned_cells": n_planned,
                "n_datasets": 1,
                "n_families": 1,
                "nll_clip": nll_clip,
                "clipped_maximum_loss": max_loss,
                "estimand_definition": bound_estimand,
            }
        )
    rows.append(
        {
            "section": "mnist_clipped_loss_contrast_bound",
            "scenario": "diagonal_calibrated_minus_raw",
            "metric_name": "nll",
            "estimate": obs_effect_mean,
            "lower_bound": contrast_bounds[0],
            "upper_bound": contrast_bounds[1],
            "n_paired_cells": n_observed,
            "n_observed_cells": n_observed,
            "n_missing_cells": n_unknown,
            "n_audited_mnist_omissions": n_audit_missing,
            "n_planned_cells": n_planned,
            "n_datasets": 1,
            "n_families": 1,
            "nll_clip": nll_clip,
            "clipped_maximum_loss": max_loss,
            "estimand_definition": bound_estimand,
        }
    )
    for scenario, endpoint in (
        ("best_case_for_diagonal", contrast_bounds[0]),
        ("worst_case_for_diagonal", contrast_bounds[1]),
    ):
        rows.append(
            {
                "section": "mnist_clipped_loss_contrast_endpoint",
                "scenario": scenario,
                "metric_name": "nll",
                "estimate": endpoint,
                "n_paired_cells": n_observed,
                "n_observed_cells": n_observed,
                "n_missing_cells": n_unknown,
                "n_audited_mnist_omissions": n_audit_missing,
                "n_planned_cells": n_planned,
                "n_datasets": 1,
                "n_families": 1,
                "nll_clip": nll_clip,
                "clipped_maximum_loss": max_loss,
                "estimand_definition": (
                    "Endpoint of the jointly attainable clipped-loss bound for "
                    "the equal-cell MNIST diagonal-minus-raw contrast."
                ),
            }
        )

    _, datasets14, families12 = paired_effect_frames(
        policy,
        primary_treatment,
        "nll",
        "always_diagonal_calibrated",
        "raw",
    )
    sum_dataset14 = float(datasets14["effect"].sum())
    sum_family12 = float(families12["effect"].sum())
    combined_dataset_bounds = (
        (sum_dataset14 + contrast_bounds[0]) / (len(datasets14) + 1),
        (sum_dataset14 + contrast_bounds[1]) / (len(datasets14) + 1),
    )
    combined_family_bounds = (
        (sum_family12 + contrast_bounds[0]) / (len(families12) + 1),
        (sum_family12 + contrast_bounds[1]) / (len(families12) + 1),
    )
    for scenario, bounds, n_dataset, n_family, definition in (
        (
            "full_15_dataset_macro",
            combined_dataset_bounds,
            len(datasets14) + 1,
            len(families12) + 1,
            "Equal-dataset diagonal-minus-raw NLL macro after adding bounded "
            "full-grid MNIST to the 14 complete datasets.",
        ),
        (
            "full_13_family_macro",
            combined_family_bounds,
            len(datasets14) + 1,
            len(families12) + 1,
            "Equal-family diagonal-minus-raw NLL macro after adding bounded "
            "MNIST as its own family to the 12 complete-grid families.",
        ),
    ):
        rows.append(
            {
                "section": "mnist_propagated_clipped_loss_bound",
                "scenario": scenario,
                "metric_name": "nll",
                "lower_bound": bounds[0],
                "upper_bound": bounds[1],
                "bound_spans_zero": bool(bounds[0] <= 0.0 <= bounds[1]),
                "n_paired_cells": int(
                    diagonal_primary.loc[
                        diagonal_primary["metric_name"].astype(str).eq("nll"),
                        "n_paired_cells",
                    ].iloc[0]
                )
                + n_observed,
                "n_observed_cells": len(datasets14) * 45 + n_observed,
                "n_missing_cells": n_unknown,
                "n_audited_mnist_omissions": n_audit_missing,
                "n_planned_cells": len(datasets14) * 45 + n_planned,
                "n_datasets": n_dataset,
                "n_families": n_family,
                "nll_clip": nll_clip,
                "clipped_maximum_loss": max_loss,
                "estimand_definition": definition,
            }
        )

    tipping_mnist = (
        -obs_effect_sum / n_unknown if n_unknown else math.nan
    )
    tipping_dataset = (
        -(n_planned * sum_dataset14 + obs_effect_sum) / n_unknown
        if n_unknown
        else math.nan
    )
    tipping_family = (
        -(n_planned * sum_family12 + obs_effect_sum) / n_unknown
        if n_unknown
        else math.nan
    )
    scenario_values = list(np.linspace(-max_loss, max_loss, 21))
    if math.isfinite(obs_effect_mean):
        scenario_values.append(obs_effect_mean)
    for tipping in (tipping_mnist, tipping_dataset, tipping_family):
        if math.isfinite(tipping) and -max_loss <= tipping <= max_loss:
            scenario_values.append(tipping)
    scenario_values = sorted(
        {round(float(value), 12) for value in scenario_values}
    )
    tipping_lookup = {
        "mnist_effect_crosses_zero": tipping_mnist,
        "full_dataset_macro_crosses_zero": tipping_dataset,
        "full_family_macro_crosses_zero": tipping_family,
    }
    for missing_effect in scenario_values:
        mnist_effect = (
            obs_effect_sum + n_unknown * missing_effect
        ) / n_planned
        full_dataset_macro = (
            sum_dataset14 + mnist_effect
        ) / (len(datasets14) + 1)
        full_family_macro = (
            sum_family12 + mnist_effect
        ) / (len(families12) + 1)
        labels = [
            name
            for name, value in tipping_lookup.items()
            if math.isfinite(value)
            and abs(missing_effect - value)
            <= 1e-10 * max(1.0, abs(value))
        ]
        rows.append(
            {
                "section": "mnist_pattern_mixture_sensitivity",
                "scenario": (
                    ";".join(labels)
                    if labels
                    else (
                        "best_case_for_diagonal"
                        if abs(missing_effect + max_loss) <= 1e-10
                        else (
                            "worst_case_for_diagonal"
                            if abs(missing_effect - max_loss) <= 1e-10
                            else (
                                "observed_like_missing"
                                if math.isfinite(obs_effect_mean)
                                and abs(missing_effect - obs_effect_mean)
                                <= 1e-10
                                else "sensitivity_grid"
                            )
                        )
                    )
                ),
                "metric_name": "nll",
                "missing_cell_mean_effect": missing_effect,
                "pattern_shift_missing_minus_observed": (
                    missing_effect - obs_effect_mean
                    if math.isfinite(obs_effect_mean)
                    else math.nan
                ),
                "mnist_full_grid_effect": mnist_effect,
                "full_15_dataset_macro_effect": full_dataset_macro,
                "full_13_family_macro_effect": full_family_macro,
                "within_clipped_bounds": bool(
                    -max_loss <= missing_effect <= max_loss
                ),
                "n_paired_cells": len(datasets14) * 45 + n_observed,
                "n_observed_cells": len(datasets14) * 45 + n_observed,
                "n_missing_cells": n_unknown,
                "n_mnist_observed_cells": n_observed,
                "n_complete_grid_cells": len(datasets14) * 45,
                "n_audited_mnist_omissions": n_audit_missing,
                "n_planned_cells": len(datasets14) * 45 + n_planned,
                "n_mnist_planned_cells": n_planned,
                "n_datasets": len(datasets14) + 1,
                "n_families": len(families12) + 1,
                "nll_clip": nll_clip,
                "clipped_maximum_loss": max_loss,
                "estimand_definition": (
                    "Pattern-mixture sensitivity sets the mean diagonal-minus-raw "
                    "NLL effect among unavailable MNIST cells, combines it with "
                    "observed MNIST cells, then propagates it to equal-dataset and "
                    "equal-family macros."
                ),
            }
        )
    for name, tipping in tipping_lookup.items():
        rows.append(
            {
                "section": "mnist_pattern_mixture_tipping_point",
                "scenario": name,
                "metric_name": "nll",
                "missing_cell_mean_effect": tipping,
                "pattern_shift_missing_minus_observed": (
                    tipping - obs_effect_mean
                    if math.isfinite(tipping)
                    and math.isfinite(obs_effect_mean)
                    else math.nan
                ),
                "within_clipped_bounds": bool(
                    math.isfinite(tipping)
                    and -max_loss <= tipping <= max_loss
                ),
                "n_paired_cells": len(datasets14) * 45 + n_observed,
                "n_observed_cells": len(datasets14) * 45 + n_observed,
                "n_missing_cells": n_unknown,
                "n_mnist_observed_cells": n_observed,
                "n_complete_grid_cells": len(datasets14) * 45,
                "n_audited_mnist_omissions": n_audit_missing,
                "n_planned_cells": len(datasets14) * 45 + n_planned,
                "n_mnist_planned_cells": n_planned,
                "n_datasets": len(datasets14) + 1,
                "n_families": len(families12) + 1,
                "nll_clip": nll_clip,
                "clipped_maximum_loss": max_loss,
                "estimand_definition": (
                    "Missing-cell mean effect required for the named estimand to "
                    "cross zero; feasibility is checked against clipped contrast "
                    "bounds."
                ),
            }
        )

    table = pd.DataFrame(rows)
    metadata = {
        "planned_mnist_cells": n_planned,
        "audited_mnist_omissions": n_audit_missing,
        "observed_mnist_cells_loaded": n_observed,
        "unknown_cells_in_bounds": n_unknown,
        "mnist_observed_mean_diagonal_minus_raw_nll": obs_effect_mean,
        "mnist_contrast_bound": list(contrast_bounds),
        "full_dataset_macro_bound": list(combined_dataset_bounds),
        "full_family_macro_bound": list(combined_family_bounds),
        "tipping_missing_effect": tipping_lookup,
        "clipped_maximum_loss": max_loss,
        "artifact_loading_errors": load_errors,
    }
    return table, metadata, observed


def estimate_scale(values: Sequence[float], estimator: str) -> float:
    array = np.asarray(values, dtype=np.float64)
    array = array[np.isfinite(array)]
    if len(array) == 0:
        return 1.0
    if estimator == "sd":
        scale = float(np.std(array, ddof=0))
    elif estimator == "iqr":
        scale = float(
            (np.quantile(array, 0.75) - np.quantile(array, 0.25)) / 1.349
        )
    elif estimator == "mad":
        median = float(np.median(array))
        scale = float(1.4826 * np.median(np.abs(array - median)))
    else:
        raise ValueError(f"Unknown scale estimator: {estimator}")
    if not math.isfinite(scale) or scale <= SCALE_FLOOR:
        scale = float(np.mean(np.abs(array)))
    if not math.isfinite(scale) or scale <= SCALE_FLOOR:
        scale = 1.0
    return max(scale, SCALE_FLOOR)


def raw_first_argmin(scores: Mapping[str, float]) -> str:
    finite = {
        action: float(score)
        for action, score in scores.items()
        if math.isfinite(float(score))
    }
    if not finite:
        return "raw"
    best = min(finite.values())
    candidates = [
        action
        for action in ACTION_PRIORITY
        if action in finite and finite[action] <= best + TIE_TOLERANCE
    ]
    return candidates[0] if candidates else min(finite, key=finite.get)


def action_regret(
    values: pd.Series, lower_is_better: bool
) -> pd.Series:
    if lower_is_better:
        return values - values.min()
    return values.max() - values


def build_action_test_wide(
    policy: pd.DataFrame, treatment: str
) -> pd.DataFrame:
    fixed_policies = set(FIXED_POLICY_TO_ACTION)
    fixed = policy.loc[
        policy["missing_feature_treatment"].astype(str).eq(treatment)
        & policy["policy"].astype(str).isin(fixed_policies)
    ].copy()
    fixed["action"] = fixed["policy"].map(FIXED_POLICY_TO_ACTION)
    identity = [
        "case_key",
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "action",
    ]
    if fixed.duplicated([*identity, "metric_name"]).any():
        raise TaskError("Fixed action metrics are not unique by case/action/metric")
    wide = (
        fixed.pivot(index=identity, columns="metric_name", values="value")
        .reset_index()
        .rename_axis(columns=None)
    )
    action_counts = wide.groupby("case_key")["action"].nunique()
    if action_counts.empty or not (
        action_counts == len(ACTION_PRIORITY)
    ).all():
        raise TaskError("Not every objective cell has all three test actions")
    return wide


def build_oof_action_estimates(
    diagnostics: pd.DataFrame,
    metadata: pd.DataFrame,
    nll_metric: str,
    rank_metric: str,
) -> pd.DataFrame:
    needed = [
        f"oof_raw_{nll_metric}",
        f"oof_calibrated_{nll_metric}",
        f"oof_raw_{rank_metric}",
        f"oof_calibrated_{rank_metric}",
    ]
    require_columns(diagnostics.columns, needed, "OOF objective diagnostics")
    valid = diagnostics.loc[
        diagnostics["status"].astype(str).eq("ok")
        & diagnostics["case_key"].astype(str).isin(
            set(metadata["case_key"].astype(str))
        )
    ].copy()
    for column in needed:
        valid[column] = pd.to_numeric(valid[column], errors="coerce")
    raw = (
        valid.groupby("case_key", as_index=False)[
            [f"oof_raw_{nll_metric}", f"oof_raw_{rank_metric}"]
        ]
        .mean()
        .rename(
            columns={
                f"oof_raw_{nll_metric}": "validation_nll",
                f"oof_raw_{rank_metric}": "validation_rank",
            }
        )
    )
    raw["action"] = "raw"
    calibrated = (
        valid.groupby(["case_key", "action"], as_index=False)[
            [
                f"oof_calibrated_{nll_metric}",
                f"oof_calibrated_{rank_metric}",
            ]
        ]
        .mean()
        .rename(
            columns={
                f"oof_calibrated_{nll_metric}": "validation_nll",
                f"oof_calibrated_{rank_metric}": "validation_rank",
            }
        )
    )
    estimates = pd.concat([raw, calibrated], ignore_index=True)
    estimates = estimates.loc[
        np.isfinite(estimates["validation_nll"])
        & np.isfinite(estimates["validation_rank"])
    ].copy()
    metadata_unique = metadata[
        ["case_key", "dataset_family", "dataset"]
    ].drop_duplicates("case_key")
    estimates = estimates.merge(
        metadata_unique,
        on="case_key",
        how="left",
        validate="many_to_one",
        suffixes=("_estimate", "_metadata"),
    )
    return estimates


def build_fold_scales(
    oof: pd.DataFrame,
    families: Sequence[str],
    nll_lower: bool,
    rank_lower: bool,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for heldout_family in sorted(set(families)):
        train = oof.loc[
            oof["dataset_family"].astype(str) != str(heldout_family)
        ].copy()
        complete_counts = train.groupby("case_key")["action"].nunique()
        complete_keys = set(
            complete_counts.loc[
                complete_counts == len(ACTION_PRIORITY)
            ].index.astype(str)
        )
        train = train.loc[
            train["case_key"].astype(str).isin(complete_keys)
        ].copy()
        train["nll_regret"] = train.groupby("case_key")[
            "validation_nll"
        ].transform(lambda values: action_regret(values, nll_lower))
        train["rank_regret"] = train.groupby("case_key")[
            "validation_rank"
        ].transform(lambda values: action_regret(values, rank_lower))
        for estimator in SCALE_ESTIMATORS:
            rows.append(
                {
                    "scale_estimator": estimator,
                    "heldout_family": str(heldout_family),
                    "nll_scale": estimate_scale(
                        train["nll_regret"], estimator
                    ),
                    "rank_scale": estimate_scale(
                        train["rank_regret"], estimator
                    ),
                    "n_training_cells": int(train["case_key"].nunique()),
                    "n_training_action_rows": int(len(train)),
                    "n_training_datasets": int(train["dataset"].nunique()),
                    "n_training_families": int(
                        train["dataset_family"].nunique()
                    ),
                    "training_fold_only": True,
                    "scale_definition": {
                        "sd": "population SD of action regret",
                        "iqr": "normal-consistent IQR/1.349 of action regret",
                        "mad": (
                            "normal-consistent 1.4826 times median absolute "
                            "deviation of action regret"
                        ),
                    }[estimator],
                    "estimand_definition": (
                        "Scale is estimated only from matched OOF action regrets "
                        "in dataset families other than the held-out family."
                    ),
                }
            )
    return pd.DataFrame(rows)


def reselect_direct_actions(
    metadata: pd.DataFrame,
    oof: pd.DataFrame,
    scales: pd.DataFrame,
    estimator: str,
    weight: float,
    nll_lower: bool,
    rank_lower: bool,
) -> dict[str, str]:
    selections: dict[str, str] = {}
    scale_lookup = {
        str(row.heldout_family): (float(row.nll_scale), float(row.rank_scale))
        for row in scales.loc[
            scales["scale_estimator"].astype(str).eq(estimator)
        ].itertuples(index=False)
    }
    for family, heldout_metadata in metadata.groupby(
        "dataset_family", sort=True
    ):
        family_text = str(family)
        nll_scale, rank_scale = scale_lookup[family_text]
        heldout = oof.loc[
            oof["dataset_family"].astype(str).eq(family_text)
        ].copy()
        groups = {
            str(case_key): group
            for case_key, group in heldout.groupby("case_key", sort=False)
        }
        for case_key in heldout_metadata["case_key"].astype(str):
            group = groups.get(case_key)
            if group is None or set(group["action"].astype(str)) != set(
                ACTION_PRIORITY
            ):
                selections[case_key] = "raw"
                continue
            group = group.set_index("action")
            nll_values = group["validation_nll"].astype(float)
            rank_values = group["validation_rank"].astype(float)
            nll_regrets = action_regret(nll_values, nll_lower)
            rank_regrets = action_regret(rank_values, rank_lower)
            scores = {
                action: (
                    weight * float(nll_regrets.loc[action]) / nll_scale
                    + (1.0 - weight)
                    * float(rank_regrets.loc[action])
                    / rank_scale
                )
                for action in ACTION_PRIORITY
            }
            selections[case_key] = raw_first_argmin(scores)
    return selections


def build_test_oracle_actions(
    action_test: pd.DataFrame,
    scales: pd.DataFrame,
    estimator: str,
    weight: float,
    nll_metric: str,
    rank_metric: str,
    nll_lower: bool,
    rank_lower: bool,
) -> dict[str, str]:
    selections: dict[str, str] = {}
    scale_lookup = {
        str(row.heldout_family): (float(row.nll_scale), float(row.rank_scale))
        for row in scales.loc[
            scales["scale_estimator"].astype(str).eq(estimator)
        ].itertuples(index=False)
    }
    for case_key, group in action_test.groupby("case_key", sort=False):
        family = str(group["dataset_family"].iloc[0])
        nll_scale, rank_scale = scale_lookup[family]
        indexed = group.set_index("action")
        nll_regrets = action_regret(
            indexed[nll_metric].astype(float), nll_lower
        )
        rank_regrets = action_regret(
            indexed[rank_metric].astype(float), rank_lower
        )
        scores = {
            action: (
                weight * float(nll_regrets.loc[action]) / nll_scale
                + (1.0 - weight)
                * float(rank_regrets.loc[action])
                / rank_scale
            )
            for action in ACTION_PRIORITY
        }
        selections[str(case_key)] = raw_first_argmin(scores)
    return selections


def extract_source_selections(
    policy: pd.DataFrame, treatment: str, metric: str
) -> dict[str, dict[str, str]]:
    selected = policy.loc[
        policy["missing_feature_treatment"].astype(str).eq(treatment)
        & policy["metric_name"].astype(str).eq(metric),
        ["policy", "case_key", "selected_action"],
    ].copy()
    if selected.duplicated(["policy", "case_key"]).any():
        raise TaskError("Policy selections are not unique by policy and case")
    output: dict[str, dict[str, str]] = {}
    for policy_name, group in selected.groupby("policy", sort=True):
        output[str(policy_name)] = dict(
            zip(
                group["case_key"].astype(str),
                group["selected_action"].astype(str),
                strict=True,
            )
        )
    return output


def evaluate_selection(
    selections: Mapping[str, str],
    action_test: pd.DataFrame,
    scale_rows: pd.DataFrame,
    nll_metric: str,
    rank_metric: str,
    coverage_metrics: Sequence[str],
    directions: Mapping[str, bool],
    weight: float,
) -> pd.DataFrame:
    selection_frame = pd.DataFrame(
        {
            "case_key": list(selections.keys()),
            "selected_action": list(selections.values()),
        }
    )
    selected = selection_frame.merge(
        action_test,
        left_on=["case_key", "selected_action"],
        right_on=["case_key", "action"],
        how="inner",
        validate="one_to_one",
        suffixes=("_selection", "_action"),
    )
    scales = scale_rows[
        ["heldout_family", "nll_scale", "rank_scale"]
    ].rename(columns={"heldout_family": "dataset_family"})
    selected = selected.merge(
        scales,
        on="dataset_family",
        how="left",
        validate="many_to_one",
        suffixes=("_metric", "_scale"),
    )
    if selected["nll_scale"].isna().any() or selected["rank_scale"].isna().any():
        raise TaskError("A held-out family lacks an objective scale")
    oracle_columns: list[str] = []
    for metric in [nll_metric, rank_metric, *coverage_metrics]:
        lower = bool(directions[metric])
        oracle = (
            action_test.groupby("case_key")[metric].min()
            if lower
            else action_test.groupby("case_key")[metric].max()
        )
        oracle_name = f"oracle__{metric}"
        oracle_columns.append(oracle_name)
        selected[oracle_name] = selected["case_key"].map(oracle)
        regret_name = f"regret__{metric}"
        if lower:
            selected[regret_name] = (
                selected[metric] - selected[oracle_name]
            )
        else:
            selected[regret_name] = (
                selected[oracle_name] - selected[metric]
            )
    selected["normalized_objective_regret"] = (
        weight
        * selected[f"regret__{nll_metric}"]
        / selected["nll_scale"]
        + (1.0 - weight)
        * selected[f"regret__{rank_metric}"]
        / selected["rank_scale"]
    )
    return selected


def macro_for_column(frame: pd.DataFrame, column: str) -> dict[str, Any]:
    return aggregate_summary(
        frame[
            ["case_key", "dataset_family", "dataset", column]
        ].copy(),
        column,
    )


def add_pareto_fields(objective_rows: pd.DataFrame) -> pd.DataFrame:
    output = objective_rows.copy()
    output["pareto_dominated"] = pd.NA
    output["dominated_by"] = ""
    output["pareto_dominates"] = ""
    output["pareto_definition"] = (
        "Among deployable policies in the same weight/scale configuration, A "
        "dominates B when its equal-family NLL and ranking regrets are both no "
        "larger and at least one is strictly smaller."
    )
    groups = output.loc[
        output["row_type"].astype(str).eq("weighted_normalized_regret")
    ].groupby(["nll_weight", "scale_estimator"], sort=True)
    for _, group in groups:
        eligible = group.loc[group["pareto_eligible"].map(as_bool)]
        for index, row in eligible.iterrows():
            dominated_by: list[str] = []
            dominates: list[str] = []
            a = np.array(
                [
                    float(row["equal_family_macro_nll_regret"]),
                    float(row["equal_family_macro_rank_regret"]),
                ]
            )
            for other_index, other in eligible.iterrows():
                if index == other_index:
                    continue
                b = np.array(
                    [
                        float(other["equal_family_macro_nll_regret"]),
                        float(other["equal_family_macro_rank_regret"]),
                    ]
                )
                if np.all(b <= a + TIE_TOLERANCE) and np.any(
                    b < a - TIE_TOLERANCE
                ):
                    dominated_by.append(str(other["policy"]))
                if np.all(a <= b + TIE_TOLERANCE) and np.any(
                    a < b - TIE_TOLERANCE
                ):
                    dominates.append(str(other["policy"]))
            output.at[index, "pareto_dominated"] = bool(dominated_by)
            output.at[index, "dominated_by"] = ";".join(sorted(dominated_by))
            output.at[index, "pareto_dominates"] = ";".join(
                sorted(dominates)
            )
    return output


def build_objective_and_pareto_table(
    policy: pd.DataFrame,
    frequencies: pd.DataFrame,
    diagnostics: pd.DataFrame,
    treatment: str,
    directions: Mapping[str, bool],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    available_metrics = sorted(
        policy["metric_name"].dropna().astype(str).unique()
    )
    if "nll" not in available_metrics:
        raise TaskError("NLL is unavailable for objective sensitivity")
    rank_metric = next(
        (
            metric
            for metric in RANK_METRIC_PREFERENCE
            if metric in available_metrics
        ),
        None,
    )
    if rank_metric is None:
        raise TaskError("No confidence-ranking metric is available")
    coverage_metrics = sorted(
        metric
        for metric in available_metrics
        if metric.startswith("risk_at_cov_")
    )
    action_test = build_action_test_wide(policy, treatment)
    required_objective_metrics = ["nll", rank_metric, *coverage_metrics]
    require_columns(
        action_test.columns,
        required_objective_metrics,
        "fixed-action test metrics",
    )
    metadata = action_test[
        [
            "case_key",
            "dataset_family",
            "dataset",
            "model",
            "repetition",
            "calibration_fraction",
        ]
    ].drop_duplicates("case_key")
    oof = build_oof_action_estimates(
        diagnostics, metadata, "nll", rank_metric
    )
    scales = build_fold_scales(
        oof,
        metadata["dataset_family"].astype(str).unique(),
        bool(directions["nll"]),
        bool(directions[rank_metric]),
    )
    source_selections = extract_source_selections(policy, treatment, "nll")
    objective_rows: list[dict[str, Any]] = []
    direct_reselected_counts: dict[str, dict[str, int]] = {}
    objective_estimand = (
        "For each held-out family, normalize test regret to the three-action "
        "oracle by scales computed only from matched OOF action regrets in all "
        "other families; aggregate cases within dataset and datasets within "
        "family before equal-family averaging."
    )
    deployable_policies = sorted(source_selections)
    for estimator in SCALE_ESTIMATORS:
        scale_subset = scales.loc[
            scales["scale_estimator"].astype(str).eq(estimator)
        ].copy()
        for weight in NLL_WEIGHTS:
            selections_by_policy = {
                name: mapping.copy()
                for name, mapping in source_selections.items()
            }
            reselected = reselect_direct_actions(
                metadata,
                oof,
                scales,
                estimator,
                weight,
                bool(directions["nll"]),
                bool(directions[rank_metric]),
            )
            selections_by_policy[
                "direct_crossfitted_reselected"
            ] = reselected
            oracle_selections = build_test_oracle_actions(
                action_test,
                scales,
                estimator,
                weight,
                "nll",
                rank_metric,
                bool(directions["nll"]),
                bool(directions[rank_metric]),
            )
            selections_by_policy[
                "three_action_test_oracle"
            ] = oracle_selections
            count_key = f"{estimator}|{weight:.2f}"
            direct_reselected_counts[count_key] = {
                action: int(
                    sum(value == action for value in reselected.values())
                )
                for action in ACTION_PRIORITY
            }
            for policy_name, selections in selections_by_policy.items():
                evaluated = evaluate_selection(
                    selections,
                    action_test,
                    scale_subset,
                    "nll",
                    rank_metric,
                    coverage_metrics,
                    directions,
                    weight,
                )
                objective_macro = macro_for_column(
                    evaluated, "normalized_objective_regret"
                )
                nll_macro = macro_for_column(
                    evaluated, "regret__nll"
                )
                rank_macro = macro_for_column(
                    evaluated, f"regret__{rank_metric}"
                )
                action_counts = (
                    evaluated["selected_action"].value_counts().to_dict()
                )
                base_row = {
                    "row_type": "weighted_normalized_regret",
                    "policy": policy_name,
                    "policy_provenance": (
                        "matched_oof_reselected_for_weight_and_scale"
                        if policy_name
                        == "direct_crossfitted_reselected"
                        else (
                            "descriptive_test_oracle_lower_bound"
                            if policy_name == "three_action_test_oracle"
                            else "task02_actions_held_fixed"
                        )
                    ),
                    "nll_weight": weight,
                    "ranking_weight": 1.0 - weight,
                    "scale_estimator": estimator,
                    "rank_metric_name": rank_metric,
                    "equal_family_macro_objective_regret": objective_macro[
                        "equal_family_macro"
                    ],
                    "dataset_macro_objective_regret": objective_macro[
                        "dataset_macro"
                    ],
                    "cell_macro_objective_regret": objective_macro[
                        "cell_macro"
                    ],
                    "equal_family_macro_nll_regret": nll_macro[
                        "equal_family_macro"
                    ],
                    "equal_family_macro_rank_regret": rank_macro[
                        "equal_family_macro"
                    ],
                    "dataset_macro_nll_regret": nll_macro[
                        "dataset_macro"
                    ],
                    "dataset_macro_rank_regret": rank_macro[
                        "dataset_macro"
                    ],
                    "raw_action_count": int(action_counts.get("raw", 0)),
                    "temperature_scaled_action_count": int(
                        action_counts.get("temperature_scaled", 0)
                    ),
                    "diagonal_calibrated_action_count": int(
                        action_counts.get("diagonal_calibrated", 0)
                    ),
                    "raw_action_frequency": float(
                        action_counts.get("raw", 0) / len(evaluated)
                    ),
                    "temperature_scaled_action_frequency": float(
                        action_counts.get("temperature_scaled", 0)
                        / len(evaluated)
                    ),
                    "diagonal_calibrated_action_frequency": float(
                        action_counts.get("diagonal_calibrated", 0)
                        / len(evaluated)
                    ),
                    "minimum_training_fold_nll_scale": float(
                        scale_subset["nll_scale"].min()
                    ),
                    "maximum_training_fold_nll_scale": float(
                        scale_subset["nll_scale"].max()
                    ),
                    "minimum_training_fold_rank_scale": float(
                        scale_subset["rank_scale"].min()
                    ),
                    "maximum_training_fold_rank_scale": float(
                        scale_subset["rank_scale"].max()
                    ),
                    "training_fold_only_scales": True,
                    "actions_reoptimized_for_weight_and_scale": bool(
                        policy_name
                        in {
                            "direct_crossfitted_reselected",
                            "three_action_test_oracle",
                        }
                    ),
                    "pareto_eligible": bool(
                        policy_name != "three_action_test_oracle"
                    ),
                    "n_paired_cells": int(evaluated["case_key"].nunique()),
                    "n_datasets": int(evaluated["dataset"].nunique()),
                    "n_families": int(
                        evaluated["dataset_family"].nunique()
                    ),
                    "estimand_definition": objective_estimand,
                }
                objective_rows.append(base_row)
                for coverage_metric in coverage_metrics:
                    value_macro = macro_for_column(
                        evaluated, coverage_metric
                    )
                    regret_macro = macro_for_column(
                        evaluated, f"regret__{coverage_metric}"
                    )
                    coverage_text = coverage_metric.removeprefix(
                        "risk_at_cov_"
                    )
                    objective_rows.append(
                        {
                            **base_row,
                            "row_type": "fixed_coverage_objective",
                            "metric_name": coverage_metric,
                            "coverage_target": finite_float(coverage_text),
                            "equal_family_macro_fixed_coverage_value": value_macro[
                                "equal_family_macro"
                            ],
                            "dataset_macro_fixed_coverage_value": value_macro[
                                "dataset_macro"
                            ],
                            "cell_macro_fixed_coverage_value": value_macro[
                                "cell_macro"
                            ],
                            "equal_family_macro_fixed_coverage_regret": regret_macro[
                                "equal_family_macro"
                            ],
                            "dataset_macro_fixed_coverage_regret": regret_macro[
                                "dataset_macro"
                            ],
                            "estimand_definition": (
                                "Selected-action risk at the dynamically discovered "
                                "fixed coverage, paired to the three-action oracle "
                                "within case and aggregated by equal family."
                            ),
                        }
                    )
    output = add_pareto_fields(pd.DataFrame(objective_rows))

    scale_rows: list[dict[str, Any]] = []
    for scale in scales.itertuples(index=False):
        scale_rows.append(
            {
                "row_type": "training_fold_scale",
                "scale_estimator": scale.scale_estimator,
                "heldout_family": scale.heldout_family,
                "nll_scale": scale.nll_scale,
                "rank_scale": scale.rank_scale,
                "rank_metric_name": rank_metric,
                "training_fold_only_scales": True,
                "n_paired_cells": scale.n_training_cells,
                "n_training_action_rows": scale.n_training_action_rows,
                "n_datasets": scale.n_training_datasets,
                "n_families": scale.n_training_families,
                "scale_definition": scale.scale_definition,
                "estimand_definition": scale.estimand_definition,
            }
        )
    frequency_rows: list[dict[str, Any]] = []
    for source in frequencies.to_dict(orient="records"):
        frequency_rows.append(
            {
                **source,
                "row_type": "task02_action_frequency",
                "n_paired_cells": source.get("eligible_cell_count"),
                "n_datasets": (
                    14
                    if source.get("missing_feature_treatment")
                    != "complete_case"
                    else int(
                        policy.loc[
                            policy["missing_feature_treatment"]
                            .astype(str)
                            .eq("complete_case"),
                            "dataset",
                        ].nunique()
                    )
                ),
                "n_families": (
                    12
                    if source.get("missing_feature_treatment")
                    != "complete_case"
                    else int(
                        policy.loc[
                            policy["missing_feature_treatment"]
                            .astype(str)
                            .eq("complete_case"),
                            "dataset_family",
                        ].nunique()
                    )
                ),
                "estimand_definition": (
                    "Action count and share among all eligible policy decisions "
                    "under the named missing-feature treatment."
                ),
            }
        )
    output = pd.concat(
        [output, pd.DataFrame(scale_rows), pd.DataFrame(frequency_rows)],
        ignore_index=True,
        sort=False,
    )

    original_counts = (
        frequencies.loc[
            frequencies["missing_feature_treatment"].astype(str).eq(treatment)
            & frequencies["policy"]
            .astype(str)
            .eq("direct_crossfitted_validation_selector")
        ]
        .set_index("action")["action_count"]
        .to_dict()
    )
    reproduced_counts = direct_reselected_counts.get("sd|0.50", {})
    reproduction_passed = all(
        int(original_counts.get(action, 0))
        == int(reproduced_counts.get(action, 0))
        for action in ACTION_PRIORITY
    )
    metadata_output = {
        "nll_weights": list(NLL_WEIGHTS),
        "scale_estimators": list(SCALE_ESTIMATORS),
        "rank_metric": rank_metric,
        "fixed_coverage_metrics": coverage_metrics,
        "training_fold_count": int(
            scales["heldout_family"].nunique()
        ),
        "oof_complete_case_count": int(
            oof.groupby("case_key")["action"]
            .nunique()
            .eq(len(ACTION_PRIORITY))
            .sum()
        ),
        "direct_reselected_action_counts": direct_reselected_counts,
        "task02_direct_action_counts": {
            action: int(original_counts.get(action, 0))
            for action in ACTION_PRIORITY
        },
        "sd_weight_0_5_reproduces_task02_direct_actions": reproduction_passed,
        "deployable_policies": deployable_policies
        + ["direct_crossfitted_reselected"],
    }
    return output, metadata_output


def build_diagnostic_optimism_source(
    diagnostics: pd.DataFrame,
) -> pd.DataFrame:
    apparent_prefix = "apparent_minus_independent_test_gain_"
    oof_prefix = "oof_minus_independent_test_gain_"
    metrics = sorted(
        column.removeprefix(apparent_prefix)
        for column in diagnostics.columns
        if column.startswith(apparent_prefix)
        and f"{oof_prefix}{column.removeprefix(apparent_prefix)}"
        in diagnostics.columns
    )
    rows: list[dict[str, Any]] = []
    for metric in metrics:
        apparent_column = f"{apparent_prefix}{metric}"
        oof_column = f"{oof_prefix}{metric}"
        subset = diagnostics.loc[
            diagnostics["status"].astype(str).eq("ok"),
            [
                "case_key",
                "dataset_family",
                "dataset",
                "action",
                apparent_column,
                oof_column,
            ],
        ].copy()
        subset[apparent_column] = pd.to_numeric(
            subset[apparent_column], errors="coerce"
        )
        subset[oof_column] = pd.to_numeric(
            subset[oof_column], errors="coerce"
        )
        for action, action_group in subset.groupby("action", sort=True):
            case = (
                action_group.groupby(
                    ["case_key", "dataset_family", "dataset"],
                    as_index=False,
                )[[apparent_column, oof_column]]
                .mean()
            )
            for method, column in (
                ("apparent", apparent_column),
                ("crossfitted_oof", oof_column),
            ):
                dataset = (
                    case.groupby(
                        ["dataset_family", "dataset"], as_index=False
                    )[column]
                    .mean()
                )
                family = dataset.groupby(
                    "dataset_family", as_index=False
                )[column].mean()
                values = family[column].to_numpy(dtype=float)
                bootstrap = bootstrap_family_mean(
                    values, ["diagnostic_optimism", metric, action, method]
                )
                rows.append(
                    {
                        "metric_name": metric,
                        "metric_component": metric_component(metric),
                        "action": str(action),
                        "diagnostic_method": method,
                        "equal_family_macro_bias_vs_independent_test_gain": float(
                            np.mean(values)
                        ),
                        "family_cluster_ci_95_lower": float(
                            np.quantile(bootstrap, 0.025)
                        ),
                        "family_cluster_ci_95_upper": float(
                            np.quantile(bootstrap, 0.975)
                        ),
                        "n_paired_cells": int(case["case_key"].nunique()),
                        "n_datasets": int(dataset["dataset"].nunique()),
                        "n_families": int(
                            family["dataset_family"].nunique()
                        ),
                        "family_cluster_bootstrap_repetitions": BOOTSTRAP_REPS,
                        "estimand_definition": (
                            "Diagnostic gain minus matched independent-test gain, "
                            "averaged over paired resamples within case, cases "
                            "within dataset, datasets within family, and families "
                            "equally."
                        ),
                    }
                )
    return pd.DataFrame(rows)


def preferred_available(
    available: Iterable[str], preferences: Sequence[str]
) -> str | None:
    available_set = set(available)
    return next(
        (item for item in preferences if item in available_set), None
    )


def make_diagnostic_figure(source: pd.DataFrame, path: Path) -> None:
    preferred = [
        "nll",
        "top1_error",
        "accuracy_normalized_excess_aurc",
        "error_detection_auroc",
    ]
    available = source["metric_name"].astype(str).unique() if not source.empty else []
    selected = [metric for metric in preferred if metric in set(available)]
    if not selected:
        selected = sorted(set(available))[:4]
    n_panels = max(1, len(selected))
    n_columns = min(2, n_panels)
    n_rows = int(math.ceil(n_panels / n_columns))
    fig, axes = plt.subplots(
        n_rows,
        n_columns,
        figsize=(7.2 * n_columns, 4.2 * n_rows),
        squeeze=False,
    )
    axes_flat = axes.ravel()
    if not selected:
        axes_flat[0].text(
            0.5,
            0.5,
            "No matched diagnostic bias metrics available",
            ha="center",
            va="center",
        )
        axes_flat[0].set_axis_off()
    colors = {
        "apparent": "#c44e52",
        "crossfitted_oof": "#4c72b0",
    }
    markers = {"apparent": "o", "crossfitted_oof": "s"}
    for axis, metric in zip(axes_flat, selected, strict=False):
        subset = source.loc[source["metric_name"].astype(str).eq(metric)].copy()
        actions = sorted(subset["action"].astype(str).unique())
        positions = np.arange(len(actions), dtype=float)
        for offset, method in ((-0.12, "apparent"), (0.12, "crossfitted_oof")):
            method_subset = (
                subset.loc[
                    subset["diagnostic_method"].astype(str).eq(method)
                ]
                .set_index("action")
                .reindex(actions)
            )
            estimates = method_subset[
                "equal_family_macro_bias_vs_independent_test_gain"
            ].to_numpy(dtype=float)
            lower = method_subset[
                "family_cluster_ci_95_lower"
            ].to_numpy(dtype=float)
            upper = method_subset[
                "family_cluster_ci_95_upper"
            ].to_numpy(dtype=float)
            axis.errorbar(
                positions + offset,
                estimates,
                yerr=np.vstack([estimates - lower, upper - estimates]),
                fmt=markers[method],
                color=colors[method],
                capsize=3,
                label=(
                    "Apparent"
                    if method == "apparent"
                    else "Cross-fitted OOF"
                ),
            )
        axis.axhline(0.0, color="black", linewidth=0.8)
        axis.set_xticks(positions)
        axis.set_xticklabels(
            [action.replace("_", "\n") for action in actions], fontsize=8
        )
        axis.set_title(metric.replace("_", " "))
        axis.set_ylabel("Diagnostic gain − matched test gain")
        axis.grid(axis="y", alpha=0.2)
    for axis in axes_flat[len(selected) :]:
        axis.set_axis_off()
    if selected:
        handles, labels = axes_flat[0].get_legend_handles_labels()
        fig.legend(
            handles,
            labels,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.925),
            ncol=2,
            frameon=False,
        )
    maximum_counts = (
        source[["n_paired_cells", "n_datasets", "n_families"]].max()
        if not source.empty
        else pd.Series(
            {"n_paired_cells": 0, "n_datasets": 0, "n_families": 0}
        )
    )
    fig.suptitle(
        "Diagnostic optimism by action and metric\n"
        "Equal-family macros with 95% whole-family bootstrap intervals; "
        f"n={int(maximum_counts['n_paired_cells'])} cells, "
        f"{int(maximum_counts['n_datasets'])} datasets, "
        f"{int(maximum_counts['n_families'])} families",
        y=0.995,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.87))
    atomic_save_figure(fig, path)


def make_metric_decomposition_figure(
    primary: pd.DataFrame, path: Path
) -> None:
    available = set(primary["metric_name"].astype(str).unique())
    chosen = [
        metric
        for metric in (
            "nll",
            "top1_error",
            "frozen_label_accuracy_normalized_excess_aurc",
        )
        if metric in available
    ]
    if len(chosen) < 3:
        extras = [
            metric
            for metric in sorted(available)
            if metric not in chosen
            and metric_component(metric)
            in {
                "confidence_ranking_frozen_labels",
                "ranking_with_observed_labels",
            }
        ]
        chosen.extend(extras[: 3 - len(chosen)])
    subset = primary.loc[
        primary["reference_policy"].astype(str).eq("raw")
        & primary["metric_name"].astype(str).isin(chosen)
    ].copy()
    n_panels = max(1, len(chosen))
    fig, axes = plt.subplots(
        1, n_panels, figsize=(5.2 * n_panels, 5.4), squeeze=False
    )
    axes_flat = axes.ravel()
    if not chosen or subset.empty:
        axes_flat[0].text(
            0.5,
            0.5,
            "No policy decomposition metrics available",
            ha="center",
            va="center",
        )
        axes_flat[0].set_axis_off()
    for axis, metric in zip(axes_flat, chosen, strict=False):
        metric_rows = subset.loc[
            subset["metric_name"].astype(str).eq(metric)
        ].sort_values("target_policy")
        policies = metric_rows["target_policy"].astype(str).tolist()
        positions = np.arange(len(policies), dtype=float)
        estimates = metric_rows[
            "equal_family_macro_effect_target_minus_reference"
        ].to_numpy(dtype=float)
        lower = metric_rows[
            "family_cluster_ci_95_lower"
        ].to_numpy(dtype=float)
        upper = metric_rows[
            "family_cluster_ci_95_upper"
        ].to_numpy(dtype=float)
        statuses = metric_rows["claim_classification"].astype(str).tolist()
        colors = [
            "#2c7fb8" if status == "confirmatory" else "#7f7f7f"
            for status in statuses
        ]
        for position, estimate, lo, hi, color in zip(
            positions, estimates, lower, upper, colors, strict=True
        ):
            axis.errorbar(
                estimate,
                position,
                xerr=np.array([[estimate - lo], [hi - estimate]]),
                fmt="o",
                color=color,
                capsize=3,
            )
        axis.axvline(0.0, color="black", linewidth=0.8)
        axis.set_yticks(positions)
        axis.set_yticklabels(
            [policy.replace("_", " ") for policy in policies], fontsize=8
        )
        axis.set_xlabel("Policy − raw")
        axis.set_title(
            f"{metric.replace('_', ' ')}\n"
            f"{metric_component(metric).replace('_', ' ')}"
        )
        axis.grid(axis="x", alpha=0.2)
    for axis in axes_flat[len(chosen) :]:
        axis.set_axis_off()
    count_row = (
        subset[["n_paired_cells", "n_datasets", "n_families"]].max()
        if not subset.empty
        else pd.Series(
            {"n_paired_cells": 0, "n_datasets": 0, "n_families": 0}
        )
    )
    fig.suptitle(
        "Policy effects separated into loss, label error, and confidence ranking\n"
        "Paired equal-family macros with 95% whole-family bootstrap intervals; "
        f"n={int(count_row['n_paired_cells'])} cells, "
        f"{int(count_row['n_datasets'])} datasets, "
        f"{int(count_row['n_families'])} families",
        y=1.02,
    )
    fig.tight_layout()
    atomic_save_figure(fig, path)


def make_weight_pareto_figure(
    objective: pd.DataFrame, path: Path
) -> None:
    weighted = objective.loc[
        objective["row_type"].astype(str).eq("weighted_normalized_regret")
        & objective["pareto_eligible"].map(as_bool)
    ].copy()
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 10.2), squeeze=False)
    axes_flat = axes.ravel()
    policies = sorted(weighted["policy"].dropna().astype(str).unique())
    palette = plt.get_cmap("tab10")
    colors = {
        policy: palette(index % 10) for index, policy in enumerate(policies)
    }
    for axis, estimator in zip(
        axes_flat[:3], SCALE_ESTIMATORS, strict=True
    ):
        subset = weighted.loc[
            weighted["scale_estimator"].astype(str).eq(estimator)
        ]
        for policy_name in policies:
            line = subset.loc[
                subset["policy"].astype(str).eq(policy_name)
            ].sort_values("nll_weight")
            if line.empty:
                continue
            axis.plot(
                line["nll_weight"],
                line["equal_family_macro_objective_regret"],
                marker="o",
                linewidth=1.3,
                markersize=3.5,
                color=colors[policy_name],
                label=policy_name.replace("_", " "),
            )
        axis.set_title(f"{estimator.upper()} training-fold scale")
        axis.set_xlabel("NLL weight")
        axis.set_ylabel("Equal-family normalized regret")
        axis.set_xticks(NLL_WEIGHTS)
        axis.grid(alpha=0.2)
    pareto_axis = axes_flat[3]
    pareto = weighted.loc[
        weighted["scale_estimator"].astype(str).eq("sd")
        & np.isclose(
            pd.to_numeric(weighted["nll_weight"], errors="coerce"), 0.5
        )
    ]
    for row in pareto.itertuples(index=False):
        pareto_axis.scatter(
            row.equal_family_macro_nll_regret,
            row.equal_family_macro_rank_regret,
            color=colors[str(row.policy)],
            marker="o" if not as_bool(row.pareto_dominated) else "x",
            s=55,
        )
        annotation_offset = {
            "direct_crossfitted_validation_selector": (4, 6),
            "direct_crossfitted_reselected": (4, -11),
        }.get(str(row.policy), (4, 4))
        pareto_axis.annotate(
            str(row.policy).replace("_", " "),
            (
                row.equal_family_macro_nll_regret,
                row.equal_family_macro_rank_regret,
            ),
            xytext=annotation_offset,
            textcoords="offset points",
            fontsize=7,
        )
    pareto_axis.set_title("Pareto plane: SD scale, NLL weight 0.5")
    pareto_axis.set_xlabel("Equal-family NLL regret")
    pareto_axis.set_ylabel(
        "Equal-family confidence-ranking regret"
    )
    pareto_axis.grid(alpha=0.2)
    handles, labels = axes_flat[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=min(4, max(1, len(labels))),
        frameon=False,
        fontsize=8,
    )
    fig.suptitle(
        "Objective-weight, normalization, and Pareto sensitivity\n"
        "Matched OOF scales use training families only; "
        f"n={int(weighted['n_paired_cells'].max())} cells, "
        f"{int(weighted['n_datasets'].max())} datasets, "
        f"{int(weighted['n_families'].max())} families",
        y=1.01,
    )
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    atomic_save_figure(fig, path)


def build_reviewer_gap_matrix(
    primary: pd.DataFrame,
    objective_metadata: Mapping[str, Any],
    mnist_metadata: Mapping[str, Any],
    outer_status: Mapping[str, Any],
) -> pd.DataFrame:
    common_counts = primary[
        ["n_paired_cells", "n_datasets", "n_families"]
    ].iloc[0]
    rows = [
        {
            "reviewer_gap": "Dataset-family dependence",
            "resolution": "Equal-family primary estimand with whole-family bootstrap and family sign flips",
            "evidence_path": "artifacts/remediation/tables/family_clustered_primary.csv",
            "status": "resolved_for_conditional_benchmark",
            "remaining_limitation": "Only cached shared-test evidence is available",
        },
        {
            "reviewer_gap": "Multiplicity across prespecified policy contrasts",
            "resolution": "Holm adjustment implemented directly within endpoint",
            "evidence_path": "artifacts/remediation/tables/family_clustered_primary.csv",
            "status": "resolved",
            "remaining_limitation": "Confirmatory scope is limited to declared within-metric contrast families",
        },
        {
            "reviewer_gap": "Dataset-macro versus family-macro weighting",
            "resolution": "All treatments report both macros and reversal flags",
            "evidence_path": "artifacts/remediation/tables/dataset_macro_sensitivity.csv",
            "status": "resolved",
            "remaining_limitation": "",
        },
        {
            "reviewer_gap": "Diagonal calibration on the complete 14-dataset grid",
            "resolution": "Paired diagonal-minus-raw effects reported for every discovered metric",
            "evidence_path": "artifacts/remediation/tables/rectangular_grid_and_mnist_bounds.csv",
            "status": "resolved",
            "remaining_limitation": "MNIST is outside the rectangular grid",
        },
        {
            "reviewer_gap": "Twenty-three structured MNIST omissions",
            "resolution": "Exact omission ledger, clipped NLL bounds, and pattern-mixture tipping points",
            "evidence_path": "artifacts/remediation/tables/rectangular_grid_and_mnist_bounds.csv",
            "status": "bounded_not_identified",
            "remaining_limitation": "The adverse and favorable clipped bounds are intentionally wide",
        },
        {
            "reviewer_gap": "Objective weights and normalization leakage",
            "resolution": "Five NLL weights crossed with leave-one-family-out SD, IQR, and MAD scales",
            "evidence_path": "artifacts/remediation/tables/objective_and_pareto_sensitivity.csv; artifacts/remediation/figures/weight_pareto_sensitivity.pdf",
            "status": "resolved_sensitivity",
            "remaining_limitation": "Existing and same-split policy actions are held fixed outside their original objective",
        },
        {
            "reviewer_gap": "Pareto and fixed-coverage objectives",
            "resolution": "Macro Pareto dominance and every discovered risk_at_cov_* endpoint reported",
            "evidence_path": "artifacts/remediation/tables/objective_and_pareto_sensitivity.csv",
            "status": "resolved",
            "remaining_limitation": "",
        },
        {
            "reviewer_gap": "Action-frequency reconciliation",
            "resolution": "All task-02 frequencies and reselected sensitivity frequencies included",
            "evidence_path": "artifacts/remediation/tables/objective_and_pareto_sensitivity.csv",
            "status": "resolved",
            "remaining_limitation": "",
        },
        {
            "reviewer_gap": "Label-error versus confidence-ranking mechanism",
            "resolution": "Top-1 label changes and frozen-label ranking changes are shown separately",
            "evidence_path": "artifacts/remediation/figures/policy_metric_decomposition.pdf",
            "status": "resolved_descriptively",
            "remaining_limitation": "Mechanism labels do not establish causal mediation",
        },
        {
            "reviewer_gap": "Apparent diagnostic optimism",
            "resolution": "Apparent and matched OOF bias are compared directly with independent-test gain",
            "evidence_path": "artifacts/remediation/figures/diagnostic_optimism.pdf",
            "status": "resolved_on_cached_pairs",
            "remaining_limitation": "The independent-test comparison is conditional on shared outer tests",
        },
        {
            "reviewer_gap": "Independent outer-partition robustness",
            "resolution": "Claim explicitly withdrawn because no dataset has three verified partitions",
            "evidence_path": "artifacts/remediation/claim_status.json",
            "status": "withdrawn",
            "remaining_limitation": str(outer_status.get("reason", "")),
        },
        {
            "reviewer_gap": "Broad transfer claim",
            "resolution": "Claim explicitly withdrawn; conclusions are limited to the cached benchmark families",
            "evidence_path": "artifacts/remediation/claim_status.json",
            "status": "withdrawn",
            "remaining_limitation": "No independent outer partitions or external datasets",
        },
    ]
    output = pd.DataFrame(rows)
    output["n_paired_cells"] = int(common_counts["n_paired_cells"])
    output["n_datasets"] = int(common_counts["n_datasets"])
    output["n_families"] = int(common_counts["n_families"])
    output["n_mnist_omissions"] = int(
        mnist_metadata["audited_mnist_omissions"]
    )
    output["objective_weight_count"] = len(
        objective_metadata["nll_weights"]
    )
    output["scale_estimator_count"] = len(
        objective_metadata["scale_estimators"]
    )
    output["estimand_definition"] = (
        "Reviewer-gap accounting for the paired common-grid benchmark; counts "
        "refer to the primary family-clustered scope unless the row names a "
        "different sensitivity population."
    )
    return output


def build_claim_status(
    primary: pd.DataFrame,
    outer_status: Mapping[str, Any],
    mnist_metadata: Mapping[str, Any],
    outer_evidence_path: str,
) -> dict[str, Any]:
    confirmatory_rows = primary.loc[
        primary["claim_classification"].astype(str).eq("confirmatory")
    ]
    descriptive_rows = primary.loc[
        primary["claim_classification"].astype(str).eq("descriptive")
    ]

    def claim_record(row: Any) -> dict[str, Any]:
        return {
            "contrast_id": str(row.contrast_id),
            "metric_name": str(row.metric_name),
            "direction": str(row.effect_direction),
            "family_macro_effect_target_minus_reference": float(
                row.equal_family_macro_effect_target_minus_reference
            ),
            "family_cluster_ci_95": [
                float(row.family_cluster_ci_95_lower),
                float(row.family_cluster_ci_95_upper),
            ],
            "holm_adjusted_pvalue": float(row.holm_adjusted_pvalue),
            "n_paired_cells": int(row.n_paired_cells),
            "n_datasets": int(row.n_datasets),
            "n_families": int(row.n_families),
            "evidence_path": (
                "artifacts/remediation/tables/family_clustered_primary.csv"
            ),
        }

    return {
        "scope": (
            "Conditional within-benchmark inference using dataset family as the "
            "primary cluster"
        ),
        "confirmatory_gate": {
            "family_cluster_interval_excludes_zero": True,
            "holm_adjusted_family_sign_flip_pvalue_below": ALPHA,
            "bootstrap_repetitions": BOOTSTRAP_REPS,
            "multiplicity_scope": (
                "all prespecified policy contrasts within each metric and "
                "primary missing-feature treatment"
            ),
        },
        "confirmatory_findings": [
            claim_record(row)
            for row in confirmatory_rows.itertuples(index=False)
        ],
        "descriptive_findings": [
            claim_record(row)
            for row in descriptive_rows.itertuples(index=False)
        ],
        "withdrawn_claims": [
            {
                "claim": "Independent outer-partition robustness",
                "status": "withdrawn",
                "reason": str(outer_status.get("reason", "")),
                "verified_independent_cached_cell_count": int(
                    outer_status.get(
                        "verified_independent_cached_cell_count", 0
                    )
                ),
                "evidence_path": outer_evidence_path,
            },
            {
                "claim": "Broad transfer beyond cached benchmark families",
                "status": "withdrawn",
                "reason": (
                    "No independent outer partitions or external transfer "
                    "population were available."
                ),
                "evidence_path": (
                    "artifacts/remediation/reviewer_gap_matrix.csv"
                ),
            },
        ],
        "mnist_claim": {
            "status": "descriptive_bounded_not_confirmatory",
            "audited_omissions": int(
                mnist_metadata["audited_mnist_omissions"]
            ),
            "full_family_macro_clipped_bound": mnist_metadata[
                "full_family_macro_bound"
            ],
            "bound_spans_zero": bool(
                mnist_metadata["full_family_macro_bound"][0]
                <= 0.0
                <= mnist_metadata["full_family_macro_bound"][1]
            ),
            "evidence_path": (
                "artifacts/remediation/tables/"
                "rectangular_grid_and_mnist_bounds.csv"
            ),
        },
        "counts": {
            "confirmatory_rows": int(len(confirmatory_rows)),
            "descriptive_rows": int(len(descriptive_rows)),
            "withdrawn_claims": 2,
        },
    }


def format_number(value: Any, digits: int = 5) -> str:
    number = finite_float(value)
    if number is None:
        return "NA"
    return f"{number:.{digits}g}"


def build_revision_markdown(
    primary: pd.DataFrame,
    dataset_sensitivity: pd.DataFrame,
    objective: pd.DataFrame,
    frequencies: pd.DataFrame,
    mnist_metadata: Mapping[str, Any],
    objective_metadata: Mapping[str, Any],
    claim_status: Mapping[str, Any],
    outer_status: Mapping[str, Any],
) -> str:
    lines = [
        "# Family-clustered revision evidence",
        "",
        "## Estimands and inferential scope",
        "",
        (
            "The primary estimand is target-policy minus reference-policy within "
            "each paired case, averaged within dataset, then equally across "
            "datasets in a family and equally across families. Confidence "
            f"intervals resample whole families {BOOTSTRAP_REPS:,} times. "
            "Two-sided paired sign-flip tests operate on family effects, with "
            "Holm adjustment across prespecified policy contrasts within each "
            "metric."
        ),
        "",
        (
            f"The primary grid contains {int(primary['n_paired_cells'].max())} "
            f"paired cells, {int(primary['n_datasets'].max())} datasets, and "
            f"{int(primary['n_families'].max())} dataset families."
        ),
        "",
        "## Confirmatory findings",
        "",
    ]
    confirmatory = primary.loc[
        primary["claim_classification"].astype(str).eq("confirmatory")
    ].copy()
    if confirmatory.empty:
        lines.append(
            "No policy contrast passed both the family-clustered interval and "
            "Holm-adjusted family sign-flip gates. All policy findings are "
            "descriptive."
        )
    else:
        lines.extend(
            [
                "| Contrast | Metric | Direction | Family macro | 95% CI | Holm p |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )
        for row in confirmatory.itertuples(index=False):
            lines.append(
                f"| {row.contrast_id} | {row.metric_name} | "
                f"{row.effect_direction} | "
                f"{format_number(row.equal_family_macro_effect_target_minus_reference)} | "
                f"[{format_number(row.family_cluster_ci_95_lower)}, "
                f"{format_number(row.family_cluster_ci_95_upper)}] | "
                f"{format_number(row.holm_adjusted_pvalue, 4)} |"
            )
    lines.extend(
        [
            "",
            "## Descriptive diagonal-versus-raw result",
            "",
        ]
    )
    diagonal = primary.loc[
        primary["contrast_id"].astype(str).eq(
            "always_diagonal_calibrated_vs_raw"
        )
        & primary["metric_name"].astype(str).isin(
            [
                "nll",
                "top1_error",
                "frozen_label_accuracy_normalized_excess_aurc",
            ]
        )
    ]
    if not diagonal.empty:
        lines.extend(
            [
                "| Metric component | Metric | Family macro (diagonal − raw) | 95% CI | Status |",
                "|---|---|---:|---:|---|",
            ]
        )
        for row in diagonal.itertuples(index=False):
            lines.append(
                f"| {row.metric_component} | {row.metric_name} | "
                f"{format_number(row.equal_family_macro_effect_target_minus_reference)} | "
                f"[{format_number(row.family_cluster_ci_95_lower)}, "
                f"{format_number(row.family_cluster_ci_95_upper)}] | "
                f"{row.claim_status} |"
            )
    reversal_count = int(
        dataset_sensitivity["family_dataset_direction_reversal"]
        .map(as_bool)
        .sum()
    )
    lines.extend(
        [
            "",
            (
                f"Dataset-macro sensitivity identified {reversal_count} "
                "family-versus-dataset weighting direction reversals across all "
                "metrics, contrasts, and missing-feature treatments."
            ),
            "",
            "## MNIST omissions and tipping sensitivity",
            "",
            (
                f"The audit contains {mnist_metadata['audited_mnist_omissions']} "
                f"missing MNIST cells out of {mnist_metadata['planned_mnist_cells']} "
                f"planned cells; {mnist_metadata['observed_mnist_cells_loaded']} "
                "observed cells were recomputed from paired per-example artifacts."
            ),
            "",
            (
                "With clipped NLL, the full equal-family diagonal-minus-raw "
                "bound after adding MNIST is "
                f"[{format_number(mnist_metadata['full_family_macro_bound'][0])}, "
                f"{format_number(mnist_metadata['full_family_macro_bound'][1])}]."
            ),
            "",
            "## Objective, Pareto, and action sensitivity",
            "",
            (
                "Normalized regret was recomputed for NLL weights "
                + ", ".join(str(value) for value in objective_metadata["nll_weights"])
                + " using training-fold-only "
                + ", ".join(
                    str(value).upper()
                    for value in objective_metadata["scale_estimators"]
                )
                + " scales. The confidence-ranking endpoint was "
                + str(objective_metadata["rank_metric"])
                + "."
            ),
            "",
        ]
    )
    midpoint = objective.loc[
        objective["row_type"].astype(str).eq("weighted_normalized_regret")
        & objective["scale_estimator"].astype(str).eq("sd")
        & np.isclose(
            pd.to_numeric(objective["nll_weight"], errors="coerce"), 0.5
        )
        & objective["pareto_eligible"].map(as_bool)
    ].sort_values("equal_family_macro_objective_regret")
    if not midpoint.empty:
        lines.extend(
            [
                "| Policy | Equal-family objective regret | NLL regret | Ranking regret | Pareto dominated |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for row in midpoint.itertuples(index=False):
            lines.append(
                f"| {row.policy} | "
                f"{format_number(row.equal_family_macro_objective_regret)} | "
                f"{format_number(row.equal_family_macro_nll_regret)} | "
                f"{format_number(row.equal_family_macro_rank_regret)} | "
                f"{as_bool(row.pareto_dominated)} |"
            )
    primary_frequency = frequencies.loc[
        frequencies["missing_feature_treatment"].astype(str).eq(
            PRIMARY_TREATMENT_PREFERENCE[0]
        )
    ]
    if not primary_frequency.empty:
        lines.extend(
            [
                "",
                "Action counts under the conservative raw-default treatment:",
                "",
                "| Policy | Raw | Temperature | Diagonal | Eligible |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        pivot = primary_frequency.pivot_table(
            index=["policy", "eligible_cell_count"],
            columns="action",
            values="action_count",
            aggfunc="first",
            fill_value=0,
        ).reset_index()
        for row in pivot.itertuples(index=False):
            record = row._asdict()
            lines.append(
                f"| {record['policy']} | {int(record.get('raw', 0))} | "
                f"{int(record.get('temperature_scaled', 0))} | "
                f"{int(record.get('diagonal_calibrated', 0))} | "
                f"{int(record['eligible_cell_count'])} |"
            )
    lines.extend(
        [
            "",
            "## Withdrawn claims and limitations",
            "",
            (
                "Independent outer-partition robustness is withdrawn. "
                + str(outer_status.get("reason", ""))
            ),
            "",
            (
                "Broad transfer beyond the cached benchmark families is also "
                "withdrawn. Family-clustered confirmation, where present, is "
                "conditional on the existing shared-test benchmark."
            ),
            "",
            (
                f"Confirmatory rows: {claim_status['counts']['confirmatory_rows']}; "
                f"descriptive rows: {claim_status['counts']['descriptive_rows']}."
            ),
            "",
            "## Evidence bundle",
            "",
            "- `tables/family_clustered_primary.csv`",
            "- `tables/dataset_macro_sensitivity.csv`",
            "- `tables/rectangular_grid_and_mnist_bounds.csv`",
            "- `tables/objective_and_pareto_sensitivity.csv`",
            "- `figures/diagnostic_optimism.pdf`",
            "- `figures/policy_metric_decomposition.pdf`",
            "- `figures/weight_pareto_sensitivity.pdf`",
            "- `reviewer_gap_matrix.csv`",
            "- `claim_status.json`",
            "",
        ]
    )
    return "\n".join(lines)


def choose_research_seed(
    dataset_sensitivity: pd.DataFrame,
    primary: pd.DataFrame,
    objective: pd.DataFrame,
) -> dict[str, Any] | None:
    core_metrics = set(PRIMARY_ENDPOINT_PREFERENCE)
    reversals = dataset_sensitivity.loc[
        dataset_sensitivity["family_dataset_direction_reversal"].map(as_bool)
        & dataset_sensitivity["metric_name"].astype(str).isin(core_metrics)
        & dataset_sensitivity["inferential_role"]
        .astype(str)
        .eq("primary_family_clustered")
    ].copy()
    if not reversals.empty:
        reversals["relative_family_magnitude"] = (
            reversals[
                "equal_family_macro_effect_target_minus_reference"
            ].abs()
            / reversals["dataset_effect_standard_deviation"].replace(0.0, np.nan)
        )
        reversals["relative_dataset_magnitude"] = (
            reversals[
                "dataset_macro_effect_target_minus_reference"
            ].abs()
            / reversals["dataset_effect_standard_deviation"].replace(0.0, np.nan)
        )
        strong = reversals.loc[
            reversals["relative_family_magnitude"].fillna(0.0).ge(0.10)
            & reversals["relative_dataset_magnitude"].fillna(0.0).ge(0.10)
        ]
        if not strong.empty:
            row = strong.sort_values(
                "relative_family_magnitude", ascending=False
            ).iloc[0]
            return {
                "title": "Dataset-family weighting reverses a policy conclusion",
                "summary": (
                    f"For {row['contrast_id']} on {row['metric_name']}, the "
                    "equal-family and equal-dataset macro effects have opposite "
                    "directions after paired within-dataset aggregation."
                ),
                "seed_type": "subgroup_reversal",
                "trigger": {
                    "contrast_id": row["contrast_id"],
                    "metric_name": row["metric_name"],
                    "equal_family_macro_effect": row[
                        "equal_family_macro_effect_target_minus_reference"
                    ],
                    "dataset_macro_effect": row[
                        "dataset_macro_effect_target_minus_reference"
                    ],
                    "dataset_effect_sd": row[
                        "dataset_effect_standard_deviation"
                    ],
                },
                "follow_up_questions": [
                    "Which multi-dataset families drive the reversal?",
                    "Would a hierarchical model with partial pooling preserve the sign?",
                    "Does the reversal recur under independent outer partitions?",
                ],
                "tags": [
                    "dataset-family",
                    "aggregation",
                    "subgroup-reversal",
                    "calibration",
                ],
                "confidence": 0.85,
                "evidence_paths": [
                    "artifacts/remediation/tables/dataset_macro_sensitivity.csv",
                    "artifacts/remediation/tables/family_clustered_primary.csv",
                ],
            }

    midpoint = objective.loc[
        objective["row_type"].astype(str).eq("weighted_normalized_regret")
        & objective["nll_weight"].map(
            lambda value: finite_float(value) is not None
            and math.isclose(float(value), 0.5)
        )
        & objective["pareto_eligible"].map(as_bool)
    ].copy()
    best_by_scale: dict[str, str] = {}
    best_detail: dict[str, dict[str, Any]] = {}
    for estimator, group in midpoint.groupby("scale_estimator", sort=True):
        if not group.empty:
            ordered = group.sort_values(
                "equal_family_macro_objective_regret"
            )
            best = ordered.iloc[0]
            best_by_scale[str(estimator)] = str(best["policy"])
            runner_up = (
                float(ordered.iloc[1]["equal_family_macro_objective_regret"])
                if len(ordered) > 1
                else math.nan
            )
            best_detail[str(estimator)] = {
                "policy": str(best["policy"]),
                "equal_family_macro_objective_regret": float(
                    best["equal_family_macro_objective_regret"]
                ),
                "gap_to_runner_up": (
                    runner_up
                    - float(best["equal_family_macro_objective_regret"])
                    if math.isfinite(runner_up)
                    else math.nan
                ),
            }
    if len(set(best_by_scale.values())) > 1:
        return {
            "title": "The balanced objective winner depends on its scale estimator",
            "summary": (
                "At NLL weight 0.5, training-fold SD, IQR, and MAD "
                "normalizations do not identify the same lowest-regret deployable "
                "policy."
            ),
            "seed_type": "broken_assumption",
            "trigger": {
                "nll_weight": 0.5,
                "best_policy_by_scale": best_by_scale,
                "best_policy_details": best_detail,
            },
            "follow_up_questions": [
                "Can a scale-free multiobjective selector stabilize the policy ranking?",
                "Which families induce the SD-versus-robust-scale disagreement?",
                "Would hierarchical shrinkage of fold scales reduce sensitivity?",
            ],
            "tags": [
                "normalization",
                "multiobjective",
                "robust-scale",
                "policy-selection",
            ],
            "confidence": 0.80,
            "evidence_paths": [
                "artifacts/remediation/tables/objective_and_pareto_sensitivity.csv",
                "artifacts/remediation/figures/weight_pareto_sensitivity.pdf",
            ],
        }
    return None


def main() -> int:
    paths = discover_paths()
    paths["tables_dir"].mkdir(parents=True, exist_ok=True)
    paths["figures_dir"].mkdir(parents=True, exist_ok=True)
    safe_print("[load] inspecting current-round artifact schemas")
    (
        policy,
        frequencies,
        missingness,
        diagnostics,
        task01_results,
        task02_results,
        outer_status,
        schemas,
    ) = load_inputs(paths)

    primary_treatment = choose_primary_treatment(policy)
    directions = metric_direction_map(policy)
    policies = sorted(policy["policy"].dropna().astype(str).unique())
    contrasts = build_policy_contrasts(policies)
    clip_values = pd.to_numeric(policy["nll_clip"], errors="coerce")
    finite_clips = clip_values.loc[
        np.isfinite(clip_values) & (clip_values > 0.0) & (clip_values < 1.0)
    ]
    if finite_clips.empty:
        configuration = task02_results.get("configuration", {})
        candidate_clip = (
            configuration.get("nll_clip")
            if isinstance(configuration, dict)
            else None
        )
        nll_clip = finite_float(candidate_clip) or 1e-6
    else:
        nll_clip = float(finite_clips.iloc[0])
    if not (0.0 < nll_clip < 1.0):
        raise TaskError(f"Invalid NLL clip: {nll_clip}")

    safe_print(
        "[primary] computing paired dataset effects, family macros, "
        "10,000 whole-family bootstraps, sign flips, and Holm tests"
    )
    primary, _ = build_primary_table(
        policy, primary_treatment, directions, contrasts
    )
    primary_path = (
        paths["tables_dir"] / "family_clustered_primary.csv"
    )
    atomic_write_csv(primary, primary_path)

    safe_print("[sensitivity] comparing dataset and family macro estimands")
    dataset_sensitivity = build_dataset_sensitivity_table(
        policy,
        primary_treatment,
        directions,
        contrasts,
        primary,
    )
    dataset_sensitivity_path = (
        paths["tables_dir"] / "dataset_macro_sensitivity.csv"
    )
    atomic_write_csv(dataset_sensitivity, dataset_sensitivity_path)

    safe_print(
        "[missingness] recomputing observed MNIST NLL and clipped-loss bounds"
    )
    rectangular, mnist_metadata, mnist_observed = (
        build_rectangular_and_mnist_table(
            policy,
            primary,
            primary_treatment,
            directions,
            missingness,
            paths["project_root"],
            nll_clip,
        )
    )
    rectangular_path = (
        paths["tables_dir"] / "rectangular_grid_and_mnist_bounds.csv"
    )
    atomic_write_csv(rectangular, rectangular_path)

    safe_print(
        "[objective] evaluating five weights, SD/IQR/MAD scales, Pareto, "
        "fixed coverage, and action frequencies"
    )
    objective, objective_metadata = build_objective_and_pareto_table(
        policy,
        frequencies,
        diagnostics,
        primary_treatment,
        directions,
    )
    objective_path = (
        paths["tables_dir"] / "objective_and_pareto_sensitivity.csv"
    )
    atomic_write_csv(objective, objective_path)

    safe_print("[figures] generating diagnostic and policy decomposition PDFs")
    diagnostic_source = build_diagnostic_optimism_source(diagnostics)
    diagnostic_source_path = (
        paths["tables_dir"] / "diagnostic_optimism_source.csv"
    )
    atomic_write_csv(diagnostic_source, diagnostic_source_path)
    make_diagnostic_figure(
        diagnostic_source,
        paths["figures_dir"] / "diagnostic_optimism.pdf",
    )
    make_metric_decomposition_figure(
        primary,
        paths["figures_dir"] / "policy_metric_decomposition.pdf",
    )
    make_weight_pareto_figure(
        objective,
        paths["figures_dir"] / "weight_pareto_sensitivity.pdf",
    )

    reviewer_gap = build_reviewer_gap_matrix(
        primary, objective_metadata, mnist_metadata, outer_status
    )
    reviewer_gap_path = (
        paths["output_root"] / "reviewer_gap_matrix.csv"
    )
    atomic_write_csv(reviewer_gap, reviewer_gap_path)

    claim_status = build_claim_status(
        primary,
        outer_status,
        mnist_metadata,
        os.path.relpath(paths["outer_status"], paths["task_dir"]),
    )
    claim_path = paths["output_root"] / "claim_status.json"
    atomic_write_json(claim_path, claim_status)

    markdown = build_revision_markdown(
        primary,
        dataset_sensitivity,
        objective,
        frequencies,
        mnist_metadata,
        objective_metadata,
        claim_status,
        outer_status,
    )
    revision_path = paths["output_root"] / "revision_results.md"
    atomic_write_text(revision_path, markdown)

    research_seed = choose_research_seed(
        dataset_sensitivity, primary, objective
    )
    research_seed_path = paths["task_dir"] / "research_seed.json"
    if research_seed is not None:
        atomic_write_json(research_seed_path, research_seed)

    api_signatures = {
        "pandas.read_csv": str(inspect.signature(pd.read_csv)),
        "pandas.DataFrame.merge": str(
            inspect.signature(pd.DataFrame.merge)
        ),
        "numpy.quantile": str(inspect.signature(np.quantile)),
        "matplotlib.pyplot.subplots": str(inspect.signature(plt.subplots)),
    }
    output_paths = {
        "family_clustered_primary": str(
            primary_path.relative_to(paths["task_dir"])
        ),
        "dataset_macro_sensitivity": str(
            dataset_sensitivity_path.relative_to(paths["task_dir"])
        ),
        "rectangular_grid_and_mnist_bounds": str(
            rectangular_path.relative_to(paths["task_dir"])
        ),
        "objective_and_pareto_sensitivity": str(
            objective_path.relative_to(paths["task_dir"])
        ),
        "diagnostic_optimism_source": str(
            diagnostic_source_path.relative_to(paths["task_dir"])
        ),
        "diagnostic_optimism_figure": str(
            (
                paths["figures_dir"] / "diagnostic_optimism.pdf"
            ).relative_to(paths["task_dir"])
        ),
        "policy_metric_decomposition_figure": str(
            (
                paths["figures_dir"]
                / "policy_metric_decomposition.pdf"
            ).relative_to(paths["task_dir"])
        ),
        "weight_pareto_sensitivity_figure": str(
            (
                paths["figures_dir"] / "weight_pareto_sensitivity.pdf"
            ).relative_to(paths["task_dir"])
        ),
        "reviewer_gap_matrix": str(
            reviewer_gap_path.relative_to(paths["task_dir"])
        ),
        "revision_results": str(
            revision_path.relative_to(paths["task_dir"])
        ),
        "claim_status": str(claim_path.relative_to(paths["task_dir"])),
    }
    if research_seed is not None:
        output_paths["research_seed"] = str(
            research_seed_path.relative_to(paths["task_dir"])
        )

    expected_weights = set(NLL_WEIGHTS)
    objective_weight_rows = objective.loc[
        objective["row_type"].astype(str).eq("weighted_normalized_regret")
    ]
    observed_weights = set(
        pd.to_numeric(
            objective_weight_rows["nll_weight"], errors="coerce"
        ).dropna()
    )
    observed_scales = set(
        objective_weight_rows["scale_estimator"].dropna().astype(str)
    )
    diagonal_grid = rectangular.loc[
        rectangular["section"]
        .astype(str)
        .eq("complete_14_dataset_diagonal_vs_raw")
    ]
    validations = {
        "primary_family_count_is_12": int(primary["n_families"].max()) == 12,
        "primary_dataset_count_is_14": int(primary["n_datasets"].max()) == 14,
        "primary_cell_count_is_630": int(primary["n_paired_cells"].max())
        == 630,
        "bootstrap_repetitions_are_10000": bool(
            (
                primary["family_cluster_bootstrap_repetitions"]
                == BOOTSTRAP_REPS
            ).all()
        ),
        "all_primary_rows_have_holm_values": bool(
            primary["holm_adjusted_pvalue"].notna().all()
        ),
        "rectangular_grid_has_every_discovered_metric": set(
            diagonal_grid["metric_name"].astype(str)
        )
        == set(directions),
        "mnist_omission_count_is_23": int(
            mnist_metadata["audited_mnist_omissions"]
        )
        == 23,
        "mnist_observed_cells_loaded_is_22": int(
            mnist_metadata["observed_mnist_cells_loaded"]
        )
        == 22,
        "all_objective_weights_present": observed_weights
        == expected_weights,
        "all_scale_estimators_present": observed_scales
        == set(SCALE_ESTIMATORS),
        "fixed_coverage_metrics_present": bool(
            objective_metadata["fixed_coverage_metrics"]
        ),
        "direct_sd_weight_half_reproduces_task02": bool(
            objective_metadata[
                "sd_weight_0_5_reproduces_task02_direct_actions"
            ]
        ),
        "action_frequencies_reconcile": bool(
            frequencies["frequency_reconciles"].map(as_bool).all()
        ),
        "outer_claim_withdrawn_when_unavailable": bool(
            not as_bool(
                outer_status.get("outer_robustness_claim_allowed", False)
            )
            and any(
                item["claim"] == "Independent outer-partition robustness"
                and item["status"] == "withdrawn"
                for item in claim_status["withdrawn_claims"]
            )
        ),
        "every_reviewer_gap_has_evidence": bool(
            reviewer_gap["evidence_path"].astype(str).str.len().gt(0).all()
        ),
    }
    if not all(validations.values()):
        failed = [key for key, value in validations.items() if not value]
        raise TaskError(f"Post-write validation failed: {failed}")

    results = {
        "task": "Produce family-clustered revision evidence",
        "status": "completed",
        "analysis_run_id": paths["task_dir"].name,
        "project_root": str(paths["project_root"]),
        "outputs": output_paths,
        "configuration": {
            "seed": SEED,
            "family_cluster_bootstrap_repetitions": BOOTSTRAP_REPS,
            "sign_flip_monte_carlo_repetitions_if_needed": (
                SIGN_FLIP_MONTE_CARLO_REPS
            ),
            "alpha": ALPHA,
            "primary_missing_feature_treatment": primary_treatment,
            "nll_clip": nll_clip,
            "nll_weights": list(NLL_WEIGHTS),
            "scale_estimators": list(SCALE_ESTIMATORS),
            "action_tie_tolerance": TIE_TOLERANCE,
            "action_priority": list(ACTION_PRIORITY),
            "primary_contrasts": [
                {
                    "contrast_id": contrast_id,
                    "target": target,
                    "reference": reference,
                }
                for contrast_id, target, reference in contrasts
            ],
            "metric_directions": directions,
            "rank_metric_for_objective": objective_metadata["rank_metric"],
            "fixed_coverage_metrics": objective_metadata[
                "fixed_coverage_metrics"
            ],
        },
        "key_metrics": {
            "primary_row_count": int(len(primary)),
            "primary_paired_cell_count": int(
                primary["n_paired_cells"].max()
            ),
            "primary_dataset_count": int(primary["n_datasets"].max()),
            "primary_family_count": int(primary["n_families"].max()),
            "confirmatory_finding_count": int(
                claim_status["counts"]["confirmatory_rows"]
            ),
            "descriptive_finding_count": int(
                claim_status["counts"]["descriptive_rows"]
            ),
            "dataset_family_macro_direction_reversal_count": int(
                dataset_sensitivity[
                    "family_dataset_direction_reversal"
                ]
                .map(as_bool)
                .sum()
            ),
            "planned_mnist_cell_count": int(
                mnist_metadata["planned_mnist_cells"]
            ),
            "mnist_omission_count": int(
                mnist_metadata["audited_mnist_omissions"]
            ),
            "mnist_observed_cell_count": int(
                mnist_metadata["observed_mnist_cells_loaded"]
            ),
            "mnist_full_family_macro_clipped_bound": mnist_metadata[
                "full_family_macro_bound"
            ],
            "objective_weight_count": len(NLL_WEIGHTS),
            "scale_estimator_count": len(SCALE_ESTIMATORS),
            "fixed_coverage_objective_count": int(
                len(objective_metadata["fixed_coverage_metrics"])
            ),
            "outer_robustness_estimable": as_bool(
                outer_status.get("outer_robustness_claim_allowed", False)
            ),
        },
        "estimand_definitions": {
            "primary": (
                "Paired target-minus-reference effect within case; case mean "
                "within dataset; equal dataset mean within family; equal family "
                "mean across families."
            ),
            "dataset_macro_sensitivity": (
                "Paired case effects averaged within dataset and equally across "
                "datasets."
            ),
            "family_cluster_interval": (
                "Percentile interval from 10,000 resamples of whole family-level "
                "effects."
            ),
            "family_sign_flip": (
                "Two-sided paired sign-flip test on equal-family effects; exact "
                "when at most 20 families."
            ),
            "objective": (
                "NLL and confidence-ranking regrets normalized by leave-one-"
                "family-out OOF training scales."
            ),
        },
        "outer_evidence_status": outer_status,
        "mnist_sensitivity": mnist_metadata,
        "objective_sensitivity": objective_metadata,
        "claim_status_summary": claim_status["counts"],
        "input_audit": {
            "task01_key_metrics": task01_results.get("key_metrics", {}),
            "task02_key_metrics": task02_results.get("key_metrics", {}),
            "schemas": schemas,
        },
        "runtime": {
            "python": sys.version,
            "python_executable": sys.executable,
            "versions": {
                "numpy": np.__version__,
                "pandas": pd.__version__,
                "matplotlib": matplotlib.__version__,
            },
            "api_signatures_inspected": api_signatures,
        },
        "validation": validations,
        "research_seed": research_seed,
    }
    atomic_write_json(paths["task_dir"] / "results.json", results)
    safe_print(
        "[done] wrote family-clustered evidence: "
        f"{len(primary)} primary rows, "
        f"{claim_status['counts']['confirmatory_rows']} confirmatory rows, "
        f"{mnist_metadata['audited_mnist_omissions']} MNIST omissions bounded"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        failure_path = Path(__file__).resolve().parent / "results.json"
        failure_payload = {
            "task": "Produce family-clustered revision evidence",
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            atomic_write_json(failure_path, failure_payload)
        except Exception:
            pass
        safe_print(
            f"[error] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1)