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
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
import pwd
import re
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


_BASE_PRINT = print
_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _BASE_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def _enable_local_packages() -> None:
    version_dir = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates: list[Path] = []
    try:
        candidates.append(
            Path(pwd.getpwuid(os.getuid()).pw_dir)
            / ".local"
            / "lib"
            / version_dir
            / "site-packages"
        )
    except Exception:
        pass
    for candidate in candidates:
        if candidate.is_dir() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))


_enable_local_packages()
os.environ.setdefault(
    "MPLCONFIGDIR", f"/tmp/ara_task03_mplconfig_{os.getuid()}"
)

try:
    import numpy as np
    import pandas as pd
except Exception as exc:
    raise SystemExit(
        "Required packages numpy and pandas are unavailable for this interpreter: "
        f"{type(exc).__name__}: {exc}"
    )

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception as exc:
    raise SystemExit(
        "Required plotting package matplotlib is unavailable for this interpreter: "
        f"{type(exc).__name__}: {exc}"
    )


SEED = 20260724
DEFAULT_BOOTSTRAP_REPEATS = 10_000
DEFAULT_SIGN_FLIP_REPEATS = 50_000
EXACT_SIGN_FLIP_MAX_CLUSTERS = 20
PRIMARY_OBJECTIVE_WEIGHT = 0.5
NUMERIC_TOLERANCE = 1e-12
PRIMARY_ABLATION = "remove_resample_and_postfit"
RAW_ACTION = "raw"
MNIST_PATTERN = re.compile(r"mnist", re.IGNORECASE)
SIGN_MATRIX_CACHE: dict[int, np.ndarray] = {}


@dataclass
class LoadedArtifact:
    path: Path
    columns: list[str]
    frame: pd.DataFrame
    sha256: str


@dataclass(frozen=True)
class PolicyConfig:
    selector: str
    ablation: str

    @property
    def label(self) -> str:
        if self.ablation == "not_applicable":
            return self.selector
        return f"{self.selector}[{self.ablation}]"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task01-dir", type=Path, default=None)
    parser.add_argument("--task02-dir", type=Path, default=None)
    parser.add_argument(
        "--bootstrap-repeats", type=int, default=DEFAULT_BOOTSTRAP_REPEATS
    )
    parser.add_argument(
        "--sign-flip-repeats", type=int, default=DEFAULT_SIGN_FLIP_REPEATS
    )
    args = parser.parse_args()
    if args.bootstrap_repeats < 1:
        parser.error("--bootstrap-repeats must be positive")
    if args.sign_flip_repeats < 1:
        parser.error("--sign-flip-repeats must be positive")
    return args


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def derive_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for ancestor in resolved.parents:
        if ancestor.name == "exp":
            return ancestor.parent
    return resolved.parent


def resolve_upstream_dirs(
    script_path: Path,
    task01_override: Path | None,
    task02_override: Path | None,
) -> tuple[Path, Path]:
    task_dir = script_path.resolve().parent
    name = task_dir.name
    if name.endswith("_task_03"):
        prefix = name[: -len("_task_03")]
        default_task01 = (
            task_dir.parent
            / f"{prefix}_task_01"
            / "remediation"
            / "task_01"
        )
        default_task02 = (
            task_dir.parent
            / f"{prefix}_task_02"
            / "remediation"
            / "task_02"
        )
    else:
        default_task01 = task_dir.parent / "task_01" / "remediation" / "task_01"
        default_task02 = task_dir.parent / "task_02" / "remediation" / "task_02"
    task01 = (
        task01_override.expanduser().resolve()
        if task01_override is not None
        else default_task01.resolve()
    )
    task02 = (
        task02_override.expanduser().resolve()
        if task02_override is not None
        else default_task02.resolve()
    )
    if not task01.is_dir():
        raise FileNotFoundError(f"Task 01 artifact directory not found: {task01}")
    if not task02.is_dir():
        raise FileNotFoundError(f"Task 02 artifact directory not found: {task02}")
    return task01, task02


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def inspect_and_load_csv(
    path: Path,
    required_columns: Iterable[str] = (),
) -> LoadedArtifact:
    if not path.is_file():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    header = pd.read_csv(path, nrows=0)
    columns = [str(column) for column in header.columns]
    missing = sorted(set(required_columns).difference(columns))
    if missing:
        raise ValueError(
            f"{path.name} is missing required columns after schema inspection: "
            + ", ".join(missing)
        )
    frame = pd.read_csv(path, low_memory=False)
    if list(frame.columns) != columns:
        raise ValueError(f"Schema changed while reading {path}")
    return LoadedArtifact(
        path=path,
        columns=columns,
        frame=frame,
        sha256=sha256_file(path),
    )


def package_version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def finite_number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def json_ready(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_ready(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if value is pd.NA:
        return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(
            json_ready(payload),
            handle,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        handle.write("\n")
    temporary.replace(path)


def write_csv(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False, float_format="%.12g")
    temporary.replace(path)


def natural_metric_key(value: str) -> tuple[Any, ...]:
    pieces = re.split(r"(\d+(?:\.\d+)?)", str(value))
    output: list[Any] = []
    for piece in pieces:
        if re.fullmatch(r"\d+(?:\.\d+)?", piece):
            output.append(float(piece))
        else:
            output.append(piece)
    return tuple(output)


def discover_prefixed(columns: Iterable[str], prefix: str) -> list[str]:
    return sorted(
        [str(column) for column in columns if str(column).startswith(prefix)],
        key=natural_metric_key,
    )


def stable_seed(*parts: Any) -> int:
    text = json.dumps([SEED, *parts], sort_keys=True, default=str)
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "little") % (2**32 - 1)


def _bootstrap_dataset_means(
    values: np.ndarray,
    repeats: int,
    seed_parts: Sequence[Any],
) -> np.ndarray:
    if values.size == 0:
        return np.asarray([], dtype=np.float64)
    rng = np.random.default_rng(stable_seed("dataset_bootstrap", *seed_parts))
    indices = rng.integers(0, values.size, size=(repeats, values.size))
    return values[indices].mean(axis=1)


def _bootstrap_family_cluster_means(
    dataset_effects: pd.DataFrame,
    repeats: int,
    seed_parts: Sequence[Any],
) -> np.ndarray:
    grouped = (
        dataset_effects.groupby("dataset_family", sort=True, observed=True)[
            "effect"
        ]
        .agg(["sum", "count"])
        .reset_index()
    )
    if grouped.empty:
        return np.asarray([], dtype=np.float64)
    sums = grouped["sum"].to_numpy(dtype=np.float64)
    counts = grouped["count"].to_numpy(dtype=np.float64)
    rng = np.random.default_rng(stable_seed("family_bootstrap", *seed_parts))
    indices = rng.integers(0, len(grouped), size=(repeats, len(grouped)))
    return sums[indices].sum(axis=1) / counts[indices].sum(axis=1)


def _exact_sign_matrix(n_clusters: int) -> np.ndarray:
    cached = SIGN_MATRIX_CACHE.get(n_clusters)
    if cached is not None:
        return cached
    rows = np.arange(2**n_clusters, dtype=np.uint64)[:, None]
    bits = (rows >> np.arange(n_clusters, dtype=np.uint64)) & 1
    signs = (bits.astype(np.int8) * 2 - 1).astype(np.int8)
    SIGN_MATRIX_CACHE[n_clusters] = signs
    return signs


def sign_flip_pvalue(
    cluster_totals: np.ndarray,
    monte_carlo_repeats: int,
    seed_parts: Sequence[Any],
) -> tuple[float, str, int]:
    values = np.asarray(cluster_totals, dtype=np.float64)
    values = values[np.isfinite(values)]
    values = values[np.abs(values) > NUMERIC_TOLERANCE]
    n_clusters = int(values.size)
    if n_clusters == 0:
        return 1.0, "degenerate_all_zero", 1
    observed = abs(float(values.sum()))
    threshold = observed - 1e-15
    if n_clusters <= EXACT_SIGN_FLIP_MAX_CLUSTERS:
        signs = _exact_sign_matrix(n_clusters)
        permuted = np.abs(signs @ values)
        pvalue = float(np.mean(permuted >= threshold))
        return pvalue, "exact", int(permuted.size)
    rng = np.random.default_rng(stable_seed("sign_flip", *seed_parts))
    extreme = 0
    remaining = monte_carlo_repeats
    while remaining:
        batch = min(10_000, remaining)
        signs = rng.integers(0, 2, size=(batch, n_clusters), dtype=np.int8)
        signs = signs * 2 - 1
        permuted = np.abs(signs @ values)
        extreme += int(np.count_nonzero(permuted >= threshold))
        remaining -= batch
    pvalue = (extreme + 1.0) / (monte_carlo_repeats + 1.0)
    return float(pvalue), "monte_carlo", monte_carlo_repeats


def quantile_or_nan(values: np.ndarray, probability: float) -> float:
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size == 0:
        return float("nan")
    return float(np.quantile(clean, probability))


def harm_summary(case_effects: np.ndarray, lower_is_better: bool) -> dict[str, Any]:
    values = np.asarray(case_effects, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return {
            "n_paired_cases": 0,
            "harm_fraction": float("nan"),
            "harm_magnitude_q50": float("nan"),
            "harm_magnitude_q75": float("nan"),
            "harm_magnitude_q90": float("nan"),
            "harm_magnitude_q95": float("nan"),
            "harm_magnitude_max": float("nan"),
        }
    harm = values if lower_is_better else -values
    positive = harm[harm > NUMERIC_TOLERANCE]
    return {
        "n_paired_cases": int(values.size),
        "harm_fraction": float(np.mean(harm > NUMERIC_TOLERANCE)),
        "harm_magnitude_q50": quantile_or_nan(positive, 0.50),
        "harm_magnitude_q75": quantile_or_nan(positive, 0.75),
        "harm_magnitude_q90": quantile_or_nan(positive, 0.90),
        "harm_magnitude_q95": quantile_or_nan(positive, 0.95),
        "harm_magnitude_max": (
            float(np.max(positive)) if positive.size else 0.0
        ),
    }


def inference_from_dataset_effects(
    dataset_effects: pd.DataFrame,
    lower_is_better: bool,
    bootstrap_repeats: int,
    sign_flip_repeats: int,
    seed_parts: Sequence[Any],
) -> dict[str, Any]:
    needed = {"dataset", "dataset_family", "effect"}
    if not needed.issubset(dataset_effects.columns):
        raise ValueError(
            "Dataset-effect frame lacks: "
            + ", ".join(sorted(needed.difference(dataset_effects.columns)))
        )
    clean = dataset_effects.loc[
        np.isfinite(pd.to_numeric(dataset_effects["effect"], errors="coerce"))
    ].copy()
    clean["effect"] = pd.to_numeric(clean["effect"], errors="coerce")
    clean = clean.drop_duplicates("dataset", keep=False)
    if clean.empty:
        return {
            "effect": float("nan"),
            "dataset_ci_lower": float("nan"),
            "dataset_ci_upper": float("nan"),
            "family_ci_lower": float("nan"),
            "family_ci_upper": float("nan"),
            "dataset_sign_flip_pvalue": float("nan"),
            "family_sign_flip_pvalue": float("nan"),
            "dataset_sign_flip_method": "not_estimable",
            "family_sign_flip_method": "not_estimable",
            "dataset_sign_flip_draws": 0,
            "family_sign_flip_draws": 0,
            "n_datasets": 0,
            "n_families": 0,
            "family_holdout_favorable_fraction": float("nan"),
            "lodo_exclusion_favorable_fraction": float("nan"),
            "family_holdout_min_effect": float("nan"),
            "family_holdout_max_effect": float("nan"),
            "lodo_exclusion_min_effect": float("nan"),
            "lodo_exclusion_max_effect": float("nan"),
        }
    values = clean["effect"].to_numpy(dtype=np.float64)
    dataset_boot = _bootstrap_dataset_means(
        values, bootstrap_repeats, seed_parts
    )
    family_boot = _bootstrap_family_cluster_means(
        clean, bootstrap_repeats, seed_parts
    )
    dataset_p, dataset_method, dataset_draws = sign_flip_pvalue(
        values, sign_flip_repeats, [*seed_parts, "dataset"]
    )
    family_totals = (
        clean.groupby("dataset_family", sort=True, observed=True)["effect"]
        .sum()
        .to_numpy(dtype=np.float64)
    )
    family_p, family_method, family_draws = sign_flip_pvalue(
        family_totals, sign_flip_repeats, [*seed_parts, "family"]
    )
    family_effects = (
        clean.groupby("dataset_family", sort=True, observed=True)["effect"]
        .mean()
        .to_numpy(dtype=np.float64)
    )
    lodo_values: list[float] = []
    for family in sorted(clean["dataset_family"].astype(str).unique()):
        retained = clean.loc[clean["dataset_family"].astype(str) != family, "effect"]
        if len(retained):
            lodo_values.append(float(retained.mean()))
    lodo = np.asarray(lodo_values, dtype=np.float64)
    favorable_family = (
        family_effects < -NUMERIC_TOLERANCE
        if lower_is_better
        else family_effects > NUMERIC_TOLERANCE
    )
    favorable_lodo = (
        lodo < -NUMERIC_TOLERANCE
        if lower_is_better
        else lodo > NUMERIC_TOLERANCE
    )
    return {
        "effect": float(values.mean()),
        "dataset_ci_lower": quantile_or_nan(dataset_boot, 0.025),
        "dataset_ci_upper": quantile_or_nan(dataset_boot, 0.975),
        "family_ci_lower": quantile_or_nan(family_boot, 0.025),
        "family_ci_upper": quantile_or_nan(family_boot, 0.975),
        "dataset_sign_flip_pvalue": dataset_p,
        "family_sign_flip_pvalue": family_p,
        "dataset_sign_flip_method": dataset_method,
        "family_sign_flip_method": family_method,
        "dataset_sign_flip_draws": dataset_draws,
        "family_sign_flip_draws": family_draws,
        "n_datasets": int(clean["dataset"].nunique()),
        "n_families": int(clean["dataset_family"].nunique()),
        "family_holdout_favorable_fraction": float(
            np.mean(favorable_family)
        ),
        "lodo_exclusion_favorable_fraction": (
            float(np.mean(favorable_lodo)) if lodo.size else float("nan")
        ),
        "family_holdout_min_effect": float(np.min(family_effects)),
        "family_holdout_max_effect": float(np.max(family_effects)),
        "lodo_exclusion_min_effect": (
            float(np.min(lodo)) if lodo.size else float("nan")
        ),
        "lodo_exclusion_max_effect": (
            float(np.max(lodo)) if lodo.size else float("nan")
        ),
    }


def holm_adjust(pvalues: Mapping[str, float]) -> dict[str, float]:
    valid = [
        (key, float(value))
        for key, value in pvalues.items()
        if finite_number(value) is not None
    ]
    valid.sort(key=lambda item: (item[1], item[0]))
    adjusted: dict[str, float] = {}
    running = 0.0
    total = len(valid)
    for rank, (key, pvalue) in enumerate(valid):
        candidate = min(1.0, (total - rank) * pvalue)
        running = max(running, candidate)
        adjusted[key] = running
    return adjusted


def spearman_correlation(
    x: Sequence[float], y: Sequence[float]
) -> tuple[float, int]:
    x_array = np.asarray(x, dtype=np.float64)
    y_array = np.asarray(y, dtype=np.float64)
    mask = np.isfinite(x_array) & np.isfinite(y_array)
    x_array = x_array[mask]
    y_array = y_array[mask]
    n = int(x_array.size)
    if n < 3:
        return float("nan"), n
    x_rank = pd.Series(x_array).rank(method="average").to_numpy(dtype=float)
    y_rank = pd.Series(y_array).rank(method="average").to_numpy(dtype=float)
    if np.ptp(x_rank) <= NUMERIC_TOLERANCE or np.ptp(y_rank) <= NUMERIC_TOLERANCE:
        return float("nan"), n
    return float(np.corrcoef(x_rank, y_rank)[0, 1]), n


def lower_is_better_metric(metric: str) -> bool:
    normalized = str(metric).lower()
    return normalized not in {"accuracy", "auc", "auroc"}


def preferred_tie_variant(
    metrics: pd.DataFrame, metric_name: str
) -> str | None:
    variants = sorted(
        metrics.loc[
            metrics["metric_name"].astype(str) == metric_name, "tie_variant"
        ]
        .dropna()
        .astype(str)
        .unique()
    )
    for candidate in ("invariant", "stable_exact", "legacy_stable"):
        if candidate in variants:
            return candidate
    return variants[0] if variants else None


def prepare_policy_outcomes(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    policy = frame.copy()
    numeric_candidates = [
        "nll_objective_weight",
        "scalar_regret",
        "nll",
        "top1_error",
        "aurc",
        "excess_aurc",
        "nll_regret",
        "excess_aurc_regret",
        "nll_regret_scale_outer_train",
        "excess_aurc_regret_scale_outer_train",
    ]
    numeric_candidates.extend(discover_prefixed(policy.columns, "risk_at_cov_"))
    for column in sorted(set(numeric_candidates)):
        if column in policy.columns:
            policy[column] = pd.to_numeric(policy[column], errors="coerce")
    outcome_columns: list[str] = []
    if "scalar_regret" in policy.columns:
        policy["balanced_regret"] = policy["scalar_regret"]
        policy["regret_to_three_action_oracle"] = policy["scalar_regret"]
        outcome_columns.extend(
            ["balanced_regret", "regret_to_three_action_oracle"]
        )
    direct = ["nll", "top1_error", "aurc", "excess_aurc"]
    direct.extend(discover_prefixed(policy.columns, "risk_at_cov_"))
    for column in direct:
        if column in policy.columns and column not in outcome_columns:
            outcome_columns.append(column)
    if "nll_regret" in policy.columns:
        policy["nll_oracle_regret"] = policy["nll_regret"]
        outcome_columns.append("nll_oracle_regret")
    if "excess_aurc_regret" in policy.columns:
        policy["excess_aurc_oracle_regret"] = policy[
            "excess_aurc_regret"
        ]
        outcome_columns.append("excess_aurc_oracle_regret")
    return policy, outcome_columns


def available_policy_configs(
    policy: pd.DataFrame, weight: float
) -> set[PolicyConfig]:
    subset = policy.loc[
        np.isclose(
            pd.to_numeric(policy["nll_objective_weight"], errors="coerce"),
            weight,
            atol=1e-12,
        )
    ]
    return {
        PolicyConfig(str(row.selector), str(row.feature_ablation))
        for row in subset[["selector", "feature_ablation"]]
        .drop_duplicates()
        .itertuples(index=False)
    }


def select_policy_config(
    policy: pd.DataFrame,
    config: PolicyConfig,
    weight: float,
    value_columns: Sequence[str],
) -> pd.DataFrame:
    mask = (
        policy["selector"].astype(str).eq(config.selector)
        & policy["feature_ablation"].astype(str).eq(config.ablation)
        & np.isclose(
            pd.to_numeric(policy["nll_objective_weight"], errors="coerce"),
            weight,
            atol=1e-12,
        )
    )
    metadata = [
        column
        for column in [
            "case_key",
            "dataset",
            "dataset_family",
            "base_model",
            "calibration_fraction",
            "calibration_resample",
            "genuine_outer_split",
            "outer_fold",
            "heldout_family",
            "selected_action",
            "nll_regret_scale_outer_train",
            "excess_aurc_regret_scale_outer_train",
        ]
        if column in policy.columns
    ]
    selected = policy.loc[mask, [*metadata, *value_columns]].copy()
    if selected.empty:
        raise ValueError(f"Policy configuration has no rows: {config.label}")
    duplicates = selected.duplicated("case_key", keep=False)
    if duplicates.any():
        raise ValueError(
            f"Policy configuration has duplicate case keys: {config.label}"
        )
    return selected


def declare_primary_comparisons(
    available: set[PolicyConfig],
) -> list[dict[str, Any]]:
    raw = PolicyConfig("always_raw", "not_applicable")
    temperature = PolicyConfig(
        "always_temperature_scaled", "not_applicable"
    )
    diagonal = PolicyConfig(
        "always_diagonal_calibrated", "not_applicable"
    )
    crossfit = PolicyConfig(
        "crossfitted_validation_selector", "not_applicable"
    )
    same_split = PolicyConfig(
        "same_calibration_split_selector", "not_applicable"
    )
    references = [
        (raw, "raw_baseline"),
        (temperature, "unconditional_temperature"),
        (diagonal, "unconditional_diagonal"),
    ]
    declarations: list[dict[str, Any]] = []
    if crossfit in available:
        for reference, role in references:
            if reference in available:
                declarations.append(
                    {
                        "target": crossfit,
                        "reference": reference,
                        "comparison_role": f"deployment_matched_vs_{role}",
                    }
                )
    for selector in (
        "logistic_policy",
        "tree_policy",
        "ridge_regret_regression",
    ):
        corrected = PolicyConfig(selector, PRIMARY_ABLATION)
        if corrected not in available:
            fallback = PolicyConfig(selector, "remove_postfit_diagnostics")
            corrected = fallback if fallback in available else PolicyConfig(
                selector, "full"
            )
        if corrected not in available:
            continue
        for reference, role in references:
            if reference in available:
                declarations.append(
                    {
                        "target": corrected,
                        "reference": reference,
                        "comparison_role": f"corrected_policy_vs_{role}",
                    }
                )
        if crossfit in available:
            declarations.append(
                {
                    "target": corrected,
                    "reference": crossfit,
                    "comparison_role": "corrected_policy_vs_deployment_matched",
                }
            )
    if same_split in available and crossfit in available:
        declarations.append(
            {
                "target": same_split,
                "reference": crossfit,
                "comparison_role": "in_sample_selector_vs_crossfitted_selector",
            }
        )
    unique: list[dict[str, Any]] = []
    seen: set[tuple[PolicyConfig, PolicyConfig]] = set()
    for declaration in declarations:
        key = (declaration["target"], declaration["reference"])
        if key not in seen:
            seen.add(key)
            unique.append(declaration)
    for index, declaration in enumerate(unique, start=1):
        declaration["comparison_id"] = f"P{index:02d}"
    return unique


def pair_policy_frames(
    target: pd.DataFrame,
    reference: pd.DataFrame,
    outcome: str,
) -> pd.DataFrame:
    identity = [
        column
        for column in ["case_key", "dataset", "dataset_family"]
        if column in target.columns and column in reference.columns
    ]
    if "case_key" not in identity:
        raise ValueError("Policy pairing requires case_key")
    target_columns = [*identity, outcome]
    reference_columns = ["case_key", outcome]
    target_renamed = target[target_columns].rename(
        columns={outcome: "target_value"}
    )
    reference_renamed = reference[reference_columns].rename(
        columns={outcome: "reference_value"}
    )
    paired = target_renamed.merge(
        reference_renamed,
        on="case_key",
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
    return paired


def collapse_paired_cases_by_dataset(paired: pd.DataFrame) -> pd.DataFrame:
    return (
        paired.groupby(
            ["dataset", "dataset_family"], sort=True, observed=True
        )
        .agg(
            target_value=("target_value", "mean"),
            reference_value=("reference_value", "mean"),
            effect=("effect", "mean"),
            n_cases=("effect", "size"),
        )
        .reset_index()
    )


def fold_distribution_rows(
    dataset_effects: pd.DataFrame,
    metadata: Mapping[str, Any],
    lower_is_better: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    family_groups = dataset_effects.groupby(
        "dataset_family", sort=True, observed=True
    )
    for family, group in family_groups:
        effect = float(group["effect"].mean())
        rows.append(
            {
                **metadata,
                "distribution_type": "heldout_family_effect",
                "family": str(family),
                "effect": effect,
                "n_datasets": int(group["dataset"].nunique()),
                "n_cases": int(group["n_cases"].sum())
                if "n_cases" in group.columns
                else int(len(group)),
                "favorable": bool(
                    effect < -NUMERIC_TOLERANCE
                    if lower_is_better
                    else effect > NUMERIC_TOLERANCE
                ),
            }
        )
    for omitted_family in sorted(
        dataset_effects["dataset_family"].astype(str).unique()
    ):
        retained = dataset_effects.loc[
            dataset_effects["dataset_family"].astype(str) != omitted_family
        ]
        if retained.empty:
            continue
        effect = float(retained["effect"].mean())
        rows.append(
            {
                **metadata,
                "distribution_type": "leave_one_family_out_macro",
                "family": omitted_family,
                "effect": effect,
                "n_datasets": int(retained["dataset"].nunique()),
                "n_cases": int(retained["n_cases"].sum())
                if "n_cases" in retained.columns
                else int(len(retained)),
                "favorable": bool(
                    effect < -NUMERIC_TOLERANCE
                    if lower_is_better
                    else effect > NUMERIC_TOLERANCE
                ),
            }
        )
    return rows


def analyze_primary_policies(
    policy: pd.DataFrame,
    outcome_columns: Sequence[str],
    declarations: Sequence[Mapping[str, Any]],
    bootstrap_repeats: int,
    sign_flip_repeats: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    macro_rows: list[dict[str, Any]] = []
    dataset_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    cache: dict[PolicyConfig, pd.DataFrame] = {}
    all_values = list(dict.fromkeys(outcome_columns))
    for declaration in declarations:
        target_config = declaration["target"]
        reference_config = declaration["reference"]
        if target_config not in cache:
            cache[target_config] = select_policy_config(
                policy,
                target_config,
                PRIMARY_OBJECTIVE_WEIGHT,
                all_values,
            )
        if reference_config not in cache:
            cache[reference_config] = select_policy_config(
                policy,
                reference_config,
                PRIMARY_OBJECTIVE_WEIGHT,
                all_values,
            )
        for outcome in all_values:
            target = cache[target_config]
            reference = cache[reference_config]
            paired = pair_policy_frames(target, reference, outcome)
            dataset_effects = collapse_paired_cases_by_dataset(paired)
            lower = lower_is_better_metric(outcome)
            seed_parts = [
                "policy",
                declaration["comparison_id"],
                outcome,
            ]
            stats = inference_from_dataset_effects(
                dataset_effects,
                lower,
                bootstrap_repeats,
                sign_flip_repeats,
                seed_parts,
            )
            target_macro = float(dataset_effects["target_value"].mean())
            reference_macro = float(
                dataset_effects["reference_value"].mean()
            )
            metadata = {
                "analysis_domain": "policy",
                "analysis_grid": "common_grid_without_mnist",
                "tie_variant": (
                    "stable_exact"
                    if outcome
                    not in {
                        "nll",
                        "top1_error",
                        "balanced_regret",
                        "regret_to_three_action_oracle",
                        "nll_oracle_regret",
                    }
                    else "invariant_or_primary"
                ),
                "comparison_id": declaration["comparison_id"],
                "comparison_role": declaration["comparison_role"],
                "target_selector": target_config.selector,
                "target_ablation": target_config.ablation,
                "reference_selector": reference_config.selector,
                "reference_ablation": reference_config.ablation,
                "objective_nll_weight": PRIMARY_OBJECTIVE_WEIGHT,
                "outcome": outcome,
                "lower_is_better": lower,
                "effect_definition": "target_minus_reference",
            }
            macro_rows.append(
                {
                    **metadata,
                    "target_dataset_macro": target_macro,
                    "reference_dataset_macro": reference_macro,
                    **stats,
                    **harm_summary(
                        paired["effect"].to_numpy(dtype=float), lower
                    ),
                    "primary_holm_family": outcome == "balanced_regret",
                    "holm_adjusted_pvalue": float("nan"),
                    "claim_status": "pending",
                }
            )
            for row in dataset_effects.itertuples(index=False):
                case_subset = paired.loc[
                    paired["dataset"].astype(str) == str(row.dataset)
                ]
                dataset_rows.append(
                    {
                        **metadata,
                        "dataset": str(row.dataset),
                        "dataset_family": str(row.dataset_family),
                        "target_value": float(row.target_value),
                        "reference_value": float(row.reference_value),
                        "effect": float(row.effect),
                        "n_cases": int(row.n_cases),
                        **harm_summary(
                            case_subset["effect"].to_numpy(dtype=float), lower
                        ),
                    }
                )
            fold_rows.extend(
                fold_distribution_rows(dataset_effects, metadata, lower)
            )
    macro = pd.DataFrame(macro_rows)
    dataset = pd.DataFrame(dataset_rows)
    folds = pd.DataFrame(fold_rows)
    if not macro.empty:
        family = macro.loc[
            macro["primary_holm_family"].astype(bool),
            ["comparison_id", "dataset_sign_flip_pvalue"],
        ]
        adjusted = holm_adjust(
            {
                str(row.comparison_id): float(row.dataset_sign_flip_pvalue)
                for row in family.itertuples(index=False)
            }
        )
        mask = macro["primary_holm_family"].astype(bool)
        macro.loc[mask, "holm_adjusted_pvalue"] = macro.loc[
            mask, "comparison_id"
        ].map(adjusted)
    return macro, dataset, folds


def paired_action_metric_cases(
    metrics: pd.DataFrame,
    action: str,
    reference_action: str,
    metric_name: str,
    tie_variant: str,
    allowed_case_keys: set[str] | None,
) -> pd.DataFrame:
    mask = (
        metrics["metric_name"].astype(str).eq(metric_name)
        & metrics["tie_variant"].astype(str).eq(tie_variant)
    )
    subset = metrics.loc[
        mask,
        ["case_key", "dataset", "dataset_family", "action", "value"],
    ].copy()
    if allowed_case_keys is not None:
        subset = subset.loc[
            subset["case_key"].astype(str).isin(allowed_case_keys)
        ]
    target = subset.loc[
        subset["action"].astype(str).eq(action),
        ["case_key", "dataset", "dataset_family", "value"],
    ].rename(columns={"value": "target_value"})
    reference = subset.loc[
        subset["action"].astype(str).eq(reference_action),
        ["case_key", "value"],
    ].rename(columns={"value": "reference_value"})
    paired = target.merge(
        reference,
        on="case_key",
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
    return paired


def analyze_action_metrics(
    metrics: pd.DataFrame,
    common_case_keys: set[str],
    bootstrap_repeats: int,
    sign_flip_repeats: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    available_metrics = sorted(
        metrics["metric_name"].dropna().astype(str).unique(),
        key=natural_metric_key,
    )
    selected_metrics = [
        metric
        for metric in [
            "nll",
            "top1_error",
            "aurc",
            "excess_aurc",
            *[
                item
                for item in available_metrics
                if item.startswith("risk_at_cov_")
            ],
        ]
        if metric in available_metrics
    ]
    actions = sorted(
        set(metrics["action"].dropna().astype(str).unique()).difference(
            {RAW_ACTION}
        )
    )
    grids: list[tuple[str, set[str] | None]] = [
        ("full_recoverable_grid", None),
        ("common_grid_without_mnist", common_case_keys),
    ]
    macro_rows: list[dict[str, Any]] = []
    dataset_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    for metric_name in selected_metrics:
        variants = sorted(
            metrics.loc[
                metrics["metric_name"].astype(str).eq(metric_name),
                "tie_variant",
            ]
            .dropna()
            .astype(str)
            .unique()
        )
        for tie_variant in variants:
            for action in actions:
                for grid_name, allowed_keys in grids:
                    paired = paired_action_metric_cases(
                        metrics,
                        action,
                        RAW_ACTION,
                        metric_name,
                        tie_variant,
                        allowed_keys,
                    )
                    if paired.empty:
                        continue
                    dataset_effects = collapse_paired_cases_by_dataset(paired)
                    lower = lower_is_better_metric(metric_name)
                    stats = inference_from_dataset_effects(
                        dataset_effects,
                        lower,
                        bootstrap_repeats,
                        sign_flip_repeats,
                        [
                            "action_metric",
                            grid_name,
                            action,
                            metric_name,
                            tie_variant,
                        ],
                    )
                    comparison_id = (
                        f"A::{action}::{metric_name}::{tie_variant}::{grid_name}"
                    )
                    metadata = {
                        "analysis_domain": "audited_action",
                        "analysis_grid": grid_name,
                        "tie_variant": tie_variant,
                        "comparison_id": comparison_id,
                        "comparison_role": "calibrated_action_vs_raw",
                        "target_selector": action,
                        "target_ablation": "not_applicable",
                        "reference_selector": RAW_ACTION,
                        "reference_ablation": "not_applicable",
                        "objective_nll_weight": float("nan"),
                        "outcome": metric_name,
                        "lower_is_better": lower,
                        "effect_definition": "action_minus_raw",
                    }
                    macro_rows.append(
                        {
                            **metadata,
                            "target_dataset_macro": float(
                                dataset_effects["target_value"].mean()
                            ),
                            "reference_dataset_macro": float(
                                dataset_effects["reference_value"].mean()
                            ),
                            **stats,
                            **harm_summary(
                                paired["effect"].to_numpy(dtype=float), lower
                            ),
                            "primary_holm_family": False,
                            "holm_adjusted_pvalue": float("nan"),
                            "claim_status": "descriptive",
                        }
                    )
                    for row in dataset_effects.itertuples(index=False):
                        case_subset = paired.loc[
                            paired["dataset"].astype(str)
                            == str(row.dataset)
                        ]
                        dataset_rows.append(
                            {
                                **metadata,
                                "dataset": str(row.dataset),
                                "dataset_family": str(row.dataset_family),
                                "target_value": float(row.target_value),
                                "reference_value": float(row.reference_value),
                                "effect": float(row.effect),
                                "n_cases": int(row.n_cases),
                                **harm_summary(
                                    case_subset["effect"].to_numpy(dtype=float),
                                    lower,
                                ),
                            }
                        )
                    fold_rows.extend(
                        fold_distribution_rows(
                            dataset_effects, metadata, lower
                        )
                    )
    return (
        pd.DataFrame(macro_rows),
        pd.DataFrame(dataset_rows),
        pd.DataFrame(fold_rows),
    )


def derive_missing_bound_rows(
    bounds: pd.DataFrame,
    metrics: pd.DataFrame,
    action_macro: pd.DataFrame,
    mnist_expected_cases: int,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    common = action_macro.loc[
        action_macro["analysis_grid"].astype(str).eq(
            "common_grid_without_mnist"
        )
    ].copy()
    full = action_macro.loc[
        action_macro["analysis_grid"].astype(str).eq("full_recoverable_grid")
    ].copy()
    normalized_bounds = bounds.copy()
    numeric_bound_columns = [
        "empirical_support_mean_lower_bound",
        "empirical_support_mean_upper_bound",
        "empirical_support_adverse_outcome_bound",
        "mathematical_mean_lower_bound",
        "mathematical_mean_upper_bound",
        "mathematical_adverse_outcome_bound",
        "observed_mean_delta",
        "observed_or_recovered_cases",
        "total_expected_cases",
        "unrecoverable_cases",
    ]
    for column in numeric_bound_columns:
        if column in normalized_bounds.columns:
            normalized_bounds[column] = pd.to_numeric(
                normalized_bounds[column], errors="coerce"
            )
    bound_key_columns = {
        (
            str(row.action),
            str(row.metric_name),
            str(row.tie_variant),
        )
        for row in normalized_bounds[
            ["action", "metric_name", "tie_variant"]
        ].itertuples(index=False)
    }
    observed_mnist = metrics.loc[
        metrics["dataset"].astype(str).str.contains(
            MNIST_PATTERN, regex=True, na=False
        )
    ]
    action_combinations = (
        full[["target_selector", "outcome", "tie_variant"]]
        .drop_duplicates()
        .itertuples(index=False)
    )
    derived: list[dict[str, Any]] = []
    for combination in action_combinations:
        key = (
            str(combination.target_selector),
            str(combination.outcome),
            str(combination.tie_variant),
        )
        if key in bound_key_columns:
            continue
        paired = paired_action_metric_cases(
            observed_mnist,
            key[0],
            RAW_ACTION,
            key[1],
            key[2],
            None,
        )
        if paired.empty:
            continue
        effects = paired["effect"].to_numpy(dtype=float)
        observed_n = int(effects.size)
        total_n = max(int(mnist_expected_cases), observed_n)
        missing_n = total_n - observed_n
        empirical_min = float(np.min(effects))
        empirical_max = float(np.max(effects))
        observed_sum = float(np.sum(effects))
        empirical_lower = (
            observed_sum + missing_n * empirical_min
        ) / total_n
        empirical_upper = (
            observed_sum + missing_n * empirical_max
        ) / total_n
        mathematical_lower = (observed_sum - missing_n) / total_n
        mathematical_upper = (observed_sum + missing_n) / total_n
        lower = lower_is_better_metric(key[1])
        derived.append(
            {
                "action": key[0],
                "dataset": (
                    str(paired["dataset"].iloc[0])
                    if "dataset" in paired.columns
                    else "mnist"
                ),
                "effect_definition": "action_minus_raw",
                "empirical_support_adverse_outcome_bound": (
                    empirical_upper if lower else empirical_lower
                ),
                "empirical_support_mean_lower_bound": empirical_lower,
                "empirical_support_mean_upper_bound": empirical_upper,
                "higher_metric_is_better": int(not lower),
                "mathematical_adverse_outcome_bound": (
                    mathematical_upper if lower else mathematical_lower
                ),
                "mathematical_delta_support_max": 1.0,
                "mathematical_delta_support_min": -1.0,
                "mathematical_mean_lower_bound": mathematical_lower,
                "mathematical_mean_upper_bound": mathematical_upper,
                "metric_name": key[1],
                "observed_max_delta": empirical_max,
                "observed_mean_delta": float(np.mean(effects)),
                "observed_min_delta": empirical_min,
                "observed_or_recovered_cases": observed_n,
                "reference_action": RAW_ACTION,
                "tie_variant": key[2],
                "total_expected_cases": total_n,
                "unrecoverable_cases": missing_n,
                "bound_source": "derived_from_audited_observed_support",
            }
        )
    if derived:
        normalized_bounds = pd.concat(
            [normalized_bounds, pd.DataFrame(derived)],
            ignore_index=True,
            sort=False,
        )
    if "bound_source" not in normalized_bounds.columns:
        normalized_bounds["bound_source"] = "task_01"
    normalized_bounds["bound_source"] = normalized_bounds[
        "bound_source"
    ].fillna("task_01")
    for bound in normalized_bounds.itertuples(index=False):
        action = str(getattr(bound, "action"))
        metric = str(getattr(bound, "metric_name"))
        tie = str(getattr(bound, "tie_variant"))
        match_mask = (
            common["target_selector"].astype(str).eq(action)
            & common["outcome"].astype(str).eq(metric)
            & common["tie_variant"].astype(str).eq(tie)
        )
        common_match = common.loc[match_mask]
        full_match = full.loc[
            full["target_selector"].astype(str).eq(action)
            & full["outcome"].astype(str).eq(metric)
            & full["tie_variant"].astype(str).eq(tie)
        ]
        if common_match.empty:
            continue
        common_effect = float(common_match["effect"].iloc[0])
        n_non_mnist = int(common_match["n_datasets"].iloc[0])
        non_mnist_sum = common_effect * n_non_mnist
        lower = lower_is_better_metric(metric)
        for bound_type, lower_column, upper_column, adverse_column in [
            (
                "empirical_support",
                "empirical_support_mean_lower_bound",
                "empirical_support_mean_upper_bound",
                "empirical_support_adverse_outcome_bound",
            ),
            (
                "mathematical",
                "mathematical_mean_lower_bound",
                "mathematical_mean_upper_bound",
                "mathematical_adverse_outcome_bound",
            ),
        ]:
            mnist_lower = finite_number(getattr(bound, lower_column, None))
            mnist_upper = finite_number(getattr(bound, upper_column, None))
            mnist_adverse = finite_number(
                getattr(bound, adverse_column, None)
            )
            if (
                mnist_lower is None
                or mnist_upper is None
                or mnist_adverse is None
            ):
                continue
            denominator = n_non_mnist + 1
            macro_lower = (non_mnist_sum + mnist_lower) / denominator
            macro_upper = (non_mnist_sum + mnist_upper) / denominator
            adverse_macro = (non_mnist_sum + mnist_adverse) / denominator
            common_favorable = (
                common_effect < -NUMERIC_TOLERANCE
                if lower
                else common_effect > NUMERIC_TOLERANCE
            )
            adverse_favorable = (
                adverse_macro < -NUMERIC_TOLERANCE
                if lower
                else adverse_macro > NUMERIC_TOLERANCE
            )
            rows.append(
                {
                    "analysis_type": "adverse_missingness_bound",
                    "analysis_domain": "audited_action",
                    "analysis_grid": "expected_full_grid_with_bounded_mnist",
                    "target_selector": action,
                    "reference_selector": RAW_ACTION,
                    "outcome": metric,
                    "tie_variant": tie,
                    "bound_type": bound_type,
                    "bound_source": str(
                        getattr(bound, "bound_source", "task_01")
                    ),
                    "common_grid_effect": common_effect,
                    "observed_full_recoverable_effect": (
                        float(full_match["effect"].iloc[0])
                        if not full_match.empty
                        else float("nan")
                    ),
                    "bounded_macro_lower": macro_lower,
                    "bounded_macro_upper": macro_upper,
                    "adverse_macro_effect": adverse_macro,
                    "common_grid_favorable": common_favorable,
                    "adverse_bound_favorable": adverse_favorable,
                    "direction_reversal_under_adverse_bound": bool(
                        common_favorable != adverse_favorable
                    ),
                    "n_non_mnist_datasets": n_non_mnist,
                    "n_total_datasets_under_bound": denominator,
                    "mnist_observed_cases": int(
                        finite_number(
                            getattr(
                                bound, "observed_or_recovered_cases", 0
                            )
                        )
                        or 0
                    ),
                    "mnist_unrecoverable_cases": int(
                        finite_number(
                            getattr(bound, "unrecoverable_cases", 0)
                        )
                        or 0
                    ),
                }
            )
    return pd.DataFrame(rows)


def tie_specific_balanced_values(
    policy: pd.DataFrame,
    metrics: pd.DataFrame,
    config: PolicyConfig,
    tie_variant: str,
    common_case_keys: set[str],
) -> pd.DataFrame:
    selected = select_policy_config(
        policy,
        config,
        PRIMARY_OBJECTIVE_WEIGHT,
        [],
    )
    required_selected = [
        "case_key",
        "dataset",
        "dataset_family",
        "selected_action",
        "nll_regret_scale_outer_train",
        "excess_aurc_regret_scale_outer_train",
    ]
    missing_selected = set(required_selected).difference(selected.columns)
    if missing_selected:
        raise ValueError(
            "Tie-specific policy analysis lacks: "
            + ", ".join(sorted(missing_selected))
        )
    nll_tie = preferred_tie_variant(metrics, "nll")
    if nll_tie is None:
        return pd.DataFrame()
    nll = metrics.loc[
        metrics["metric_name"].astype(str).eq("nll")
        & metrics["tie_variant"].astype(str).eq(nll_tie)
        & metrics["case_key"].astype(str).isin(common_case_keys),
        ["case_key", "action", "value"],
    ].rename(columns={"value": "nll_value"})
    excess = metrics.loc[
        metrics["metric_name"].astype(str).eq("excess_aurc")
        & metrics["tie_variant"].astype(str).eq(tie_variant)
        & metrics["case_key"].astype(str).isin(common_case_keys),
        ["case_key", "action", "value"],
    ].rename(columns={"value": "excess_value"})
    action_values = nll.merge(
        excess,
        on=["case_key", "action"],
        how="inner",
        validate="one_to_one",
        suffixes=("_nll", "_excess"),
    )
    if action_values.empty:
        return pd.DataFrame()
    action_values["nll_value"] = pd.to_numeric(
        action_values["nll_value"], errors="coerce"
    )
    action_values["excess_value"] = pd.to_numeric(
        action_values["excess_value"], errors="coerce"
    )
    action_values["oracle_nll"] = action_values.groupby(
        "case_key", observed=True
    )["nll_value"].transform("min")
    action_values["oracle_excess"] = action_values.groupby(
        "case_key", observed=True
    )["excess_value"].transform("min")
    joined = selected[required_selected].merge(
        action_values,
        left_on=["case_key", "selected_action"],
        right_on=["case_key", "action"],
        how="inner",
        validate="one_to_one",
        suffixes=("_decision", "_metric"),
    )
    nll_scale = pd.to_numeric(
        joined["nll_regret_scale_outer_train"], errors="coerce"
    ).clip(lower=1e-12)
    excess_scale = pd.to_numeric(
        joined["excess_aurc_regret_scale_outer_train"], errors="coerce"
    ).clip(lower=1e-12)
    nll_regret = joined["nll_value"] - joined["oracle_nll"]
    excess_regret = joined["excess_value"] - joined["oracle_excess"]
    joined["balanced_regret"] = (
        PRIMARY_OBJECTIVE_WEIGHT * nll_regret / nll_scale
        + (1.0 - PRIMARY_OBJECTIVE_WEIGHT)
        * excess_regret
        / excess_scale
    )
    return joined[
        ["case_key", "dataset", "dataset_family", "balanced_regret"]
    ].copy()


def analyze_policy_tie_sensitivity(
    policy: pd.DataFrame,
    metrics: pd.DataFrame,
    declarations: Sequence[Mapping[str, Any]],
    common_case_keys: set[str],
    bootstrap_repeats: int,
    sign_flip_repeats: int,
) -> pd.DataFrame:
    variants = sorted(
        metrics.loc[
            metrics["metric_name"].astype(str).eq("excess_aurc"),
            "tie_variant",
        ]
        .dropna()
        .astype(str)
        .unique()
    )
    rows: list[dict[str, Any]] = []
    cache: dict[tuple[PolicyConfig, str], pd.DataFrame] = {}
    for tie_variant in variants:
        for declaration in declarations:
            target_config = declaration["target"]
            reference_config = declaration["reference"]
            for config in (target_config, reference_config):
                key = (config, tie_variant)
                if key not in cache:
                    cache[key] = tie_specific_balanced_values(
                        policy,
                        metrics,
                        config,
                        tie_variant,
                        common_case_keys,
                    )
            target = cache[(target_config, tie_variant)].rename(
                columns={"balanced_regret": "target_value"}
            )
            reference = cache[(reference_config, tie_variant)][
                ["case_key", "balanced_regret"]
            ].rename(columns={"balanced_regret": "reference_value"})
            paired = target.merge(
                reference,
                on="case_key",
                how="inner",
                validate="one_to_one",
                suffixes=("_target", "_reference"),
            )
            if paired.empty:
                continue
            paired["effect"] = (
                paired["target_value"] - paired["reference_value"]
            )
            dataset_effects = collapse_paired_cases_by_dataset(paired)
            stats = inference_from_dataset_effects(
                dataset_effects,
                True,
                bootstrap_repeats,
                sign_flip_repeats,
                [
                    "policy_tie",
                    declaration["comparison_id"],
                    tie_variant,
                ],
            )
            rows.append(
                {
                    "analysis_type": "policy_tie_sensitivity",
                    "analysis_domain": "policy",
                    "analysis_grid": "common_grid_without_mnist",
                    "comparison_id": declaration["comparison_id"],
                    "target_selector": target_config.selector,
                    "target_ablation": target_config.ablation,
                    "reference_selector": reference_config.selector,
                    "reference_ablation": reference_config.ablation,
                    "outcome": "balanced_regret",
                    "tie_variant": tie_variant,
                    "effect": stats["effect"],
                    "dataset_ci_lower": stats["dataset_ci_lower"],
                    "dataset_ci_upper": stats["dataset_ci_upper"],
                    "family_ci_lower": stats["family_ci_lower"],
                    "family_ci_upper": stats["family_ci_upper"],
                    "dataset_sign_flip_pvalue": stats[
                        "dataset_sign_flip_pvalue"
                    ],
                    "family_holdout_favorable_fraction": stats[
                        "family_holdout_favorable_fraction"
                    ],
                    "n_datasets": stats["n_datasets"],
                    "n_families": stats["n_families"],
                    "selected_actions_fixed": True,
                    "objective_scales_fixed_to_primary_stable_exact": True,
                    "mnist_policy_scope": "not_estimable_upstream",
                }
            )
    return pd.DataFrame(rows)


def add_tie_stability_to_policy_macro(
    policy_macro: pd.DataFrame,
    policy_ties: pd.DataFrame,
) -> pd.DataFrame:
    output = policy_macro.copy()
    output["tie_sensitivity_available"] = False
    output["tie_no_direction_reversal"] = False
    output["full_recoverable_policy_available"] = False
    output["mnist_adverse_policy_bound_available"] = False
    for comparison_id in output["comparison_id"].dropna().astype(str).unique():
        tie_rows = policy_ties.loc[
            policy_ties["comparison_id"].astype(str).eq(comparison_id)
        ]
        balanced_mask = (
            output["comparison_id"].astype(str).eq(comparison_id)
            & output["outcome"].astype(str).eq("balanced_regret")
        )
        if tie_rows.empty or not balanced_mask.any():
            continue
        primary_effect = float(
            output.loc[balanced_mask, "effect"].iloc[0]
        )
        tie_effects = pd.to_numeric(tie_rows["effect"], errors="coerce")
        tie_effects = tie_effects[np.isfinite(tie_effects)]
        if tie_effects.empty:
            continue
        if primary_effect < -NUMERIC_TOLERANCE:
            no_reversal = bool(
                np.all(tie_effects.to_numpy() <= NUMERIC_TOLERANCE)
            )
        elif primary_effect > NUMERIC_TOLERANCE:
            no_reversal = bool(
                np.all(tie_effects.to_numpy() >= -NUMERIC_TOLERANCE)
            )
        else:
            no_reversal = bool(
                np.all(np.abs(tie_effects.to_numpy()) <= NUMERIC_TOLERANCE)
            )
        output.loc[balanced_mask, "tie_sensitivity_available"] = True
        output.loc[balanced_mask, "tie_no_direction_reversal"] = no_reversal
    return output


def diagnostic_metric_pairs(
    diagnostics: pd.DataFrame,
    available_metric_names: set[str],
) -> list[tuple[str, str, str]]:
    pairs: list[tuple[str, str, str]] = []
    prefix = "oof_delta_"
    suffix = "_calibration"
    for oof_column in sorted(diagnostics.columns):
        if not oof_column.startswith(prefix) or not oof_column.endswith(suffix):
            continue
        metric = oof_column[len(prefix) : -len(suffix)]
        in_sample_column = f"refit_in_sample_delta_{metric}_calibration"
        if metric in available_metric_names and in_sample_column in diagnostics:
            pairs.append((metric, in_sample_column, oof_column))
    return pairs


def analyze_diagnostics(
    diagnostics: pd.DataFrame,
    metrics: pd.DataFrame,
    bootstrap_repeats: int,
    sign_flip_repeats: int,
) -> pd.DataFrame:
    available_metric_names = set(
        metrics["metric_name"].dropna().astype(str).unique()
    )
    pairs = diagnostic_metric_pairs(diagnostics, available_metric_names)
    rows: list[dict[str, Any]] = []
    actions = sorted(
        set(diagnostics["action"].dropna().astype(str).unique()).difference(
            {RAW_ACTION}
        )
    )
    identity = ["case_key", "dataset", "dataset_family", "action"]
    for metric_name, in_sample_column, oof_column in pairs:
        tie_variant = preferred_tie_variant(metrics, metric_name)
        if tie_variant is None:
            continue
        for action in actions:
            action_diagnostics = diagnostics.loc[
                diagnostics["action"].astype(str).eq(action),
                [*identity, in_sample_column, oof_column],
            ].copy()
            for column in (in_sample_column, oof_column):
                action_diagnostics[column] = pd.to_numeric(
                    action_diagnostics[column], errors="coerce"
                )
            collapsed = (
                action_diagnostics.groupby(
                    identity, sort=True, observed=True
                )[[in_sample_column, oof_column]]
                .mean()
                .reset_index()
            )
            collapsed["optimism"] = (
                collapsed[oof_column] - collapsed[in_sample_column]
            )
            optimism_dataset = (
                collapsed.groupby(
                    ["dataset", "dataset_family"],
                    sort=True,
                    observed=True,
                )["optimism"]
                .agg(effect="mean", n_cases="count")
                .reset_index()
            )
            optimism_dataset = optimism_dataset.loc[
                np.isfinite(optimism_dataset["effect"])
            ]
            optimism_stats = inference_from_dataset_effects(
                optimism_dataset,
                False,
                bootstrap_repeats,
                sign_flip_repeats,
                ["diagnostic_optimism", action, metric_name],
            )
            optimism_meta = {
                "analysis_type": "diagnostic_optimism",
                "level": "dataset_macro",
                "selector": action,
                "feature_ablation": "not_applicable",
                "diagnostic": f"delta_{metric_name}_calibration",
                "diagnostic_source": "oof_minus_in_sample",
                "downstream_outcome": metric_name,
                "tie_variant": tie_variant,
                "effect_definition": "oof_minus_in_sample",
                "positive_means_in_sample_optimistic": True,
            }
            rows.append(
                {
                    **optimism_meta,
                    "dataset": "",
                    "dataset_family": "",
                    "estimate": optimism_stats["effect"],
                    "dataset_ci_lower": optimism_stats[
                        "dataset_ci_lower"
                    ],
                    "dataset_ci_upper": optimism_stats[
                        "dataset_ci_upper"
                    ],
                    "family_ci_lower": optimism_stats["family_ci_lower"],
                    "family_ci_upper": optimism_stats["family_ci_upper"],
                    "sign_flip_pvalue": optimism_stats[
                        "dataset_sign_flip_pvalue"
                    ],
                    "n_datasets": optimism_stats["n_datasets"],
                    "n_families": optimism_stats["n_families"],
                    "n_cases": int(collapsed["optimism"].notna().sum()),
                }
            )
            for dataset_row in optimism_dataset.itertuples(index=False):
                rows.append(
                    {
                        **optimism_meta,
                        "level": "dataset",
                        "dataset": str(dataset_row.dataset),
                        "dataset_family": str(dataset_row.dataset_family),
                        "estimate": float(dataset_row.effect),
                        "n_cases": int(dataset_row.n_cases),
                    }
                )
            downstream = paired_action_metric_cases(
                metrics,
                action,
                RAW_ACTION,
                metric_name,
                tie_variant,
                None,
            )[["case_key", "effect"]].rename(
                columns={"effect": "downstream_harm"}
            )
            association_data = collapsed.merge(
                downstream,
                on="case_key",
                how="inner",
                validate="one_to_one",
                suffixes=("_diagnostic", "_outcome"),
            )
            for source_name, diagnostic_column in [
                ("in_sample", in_sample_column),
                ("crossfitted_oof", oof_column),
            ]:
                correlation_rows: list[dict[str, Any]] = []
                for (dataset, family), group in association_data.groupby(
                    ["dataset", "dataset_family"],
                    sort=True,
                    observed=True,
                ):
                    rho, n_pairs = spearman_correlation(
                        group[diagnostic_column],
                        group["downstream_harm"],
                    )
                    if math.isfinite(rho):
                        correlation_rows.append(
                            {
                                "dataset": str(dataset),
                                "dataset_family": str(family),
                                "effect": rho,
                                "n_cases": n_pairs,
                            }
                        )
                correlations = pd.DataFrame(correlation_rows)
                if correlations.empty:
                    continue
                correlation_stats = inference_from_dataset_effects(
                    correlations,
                    False,
                    bootstrap_repeats,
                    sign_flip_repeats,
                    [
                        "diagnostic_association",
                        action,
                        metric_name,
                        source_name,
                    ],
                )
                association_meta = {
                    "analysis_type": "diagnostic_harm_spearman",
                    "level": "dataset_macro",
                    "selector": action,
                    "feature_ablation": "not_applicable",
                    "diagnostic": f"delta_{metric_name}_calibration",
                    "diagnostic_source": source_name,
                    "downstream_outcome": metric_name,
                    "tie_variant": tie_variant,
                    "effect_definition": (
                        "within_dataset_spearman_diagnostic_vs_test_harm"
                    ),
                    "positive_means_in_sample_optimistic": float("nan"),
                }
                rows.append(
                    {
                        **association_meta,
                        "dataset": "",
                        "dataset_family": "",
                        "estimate": correlation_stats["effect"],
                        "dataset_ci_lower": correlation_stats[
                            "dataset_ci_lower"
                        ],
                        "dataset_ci_upper": correlation_stats[
                            "dataset_ci_upper"
                        ],
                        "family_ci_lower": correlation_stats[
                            "family_ci_lower"
                        ],
                        "family_ci_upper": correlation_stats[
                            "family_ci_upper"
                        ],
                        "sign_flip_pvalue": correlation_stats[
                            "dataset_sign_flip_pvalue"
                        ],
                        "n_datasets": correlation_stats["n_datasets"],
                        "n_families": correlation_stats["n_families"],
                        "n_cases": int(correlations["n_cases"].sum()),
                    }
                )
                for correlation in correlations.itertuples(index=False):
                    rows.append(
                        {
                            **association_meta,
                            "level": "dataset",
                            "dataset": str(correlation.dataset),
                            "dataset_family": str(
                                correlation.dataset_family
                            ),
                            "estimate": float(correlation.effect),
                            "n_cases": int(correlation.n_cases),
                        }
                    )
    return pd.DataFrame(rows)


def analyze_policy_ablations(
    policy: pd.DataFrame,
    outcome_columns: Sequence[str],
    bootstrap_repeats: int,
    sign_flip_repeats: int,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    available = available_policy_configs(policy, PRIMARY_OBJECTIVE_WEIGHT)
    contrasts = [
        (
            "remove_resample_identifiers",
            "full",
            "remove_resample_identifiers_minus_full",
        ),
        (
            "remove_postfit_diagnostics",
            "full",
            "remove_postfit_diagnostics_minus_full",
        ),
        (
            "remove_resample_and_postfit",
            "full",
            "remove_both_minus_full",
        ),
        (
            "remove_resample_and_postfit",
            "remove_postfit_diagnostics",
            "incremental_remove_resample_after_postfit",
        ),
    ]
    for selector in (
        "logistic_policy",
        "tree_policy",
        "ridge_regret_regression",
    ):
        for target_ablation, reference_ablation, contrast_name in contrasts:
            target_config = PolicyConfig(selector, target_ablation)
            reference_config = PolicyConfig(selector, reference_ablation)
            if target_config not in available or reference_config not in available:
                continue
            target = select_policy_config(
                policy,
                target_config,
                PRIMARY_OBJECTIVE_WEIGHT,
                outcome_columns,
            )
            reference = select_policy_config(
                policy,
                reference_config,
                PRIMARY_OBJECTIVE_WEIGHT,
                outcome_columns,
            )
            for outcome in outcome_columns:
                paired = pair_policy_frames(target, reference, outcome)
                dataset_effects = collapse_paired_cases_by_dataset(paired)
                lower = lower_is_better_metric(outcome)
                stats = inference_from_dataset_effects(
                    dataset_effects,
                    lower,
                    bootstrap_repeats,
                    sign_flip_repeats,
                    ["ablation", selector, contrast_name, outcome],
                )
                base = {
                    "analysis_type": "feature_group_ablation",
                    "selector": selector,
                    "feature_ablation": target_ablation,
                    "reference_ablation": reference_ablation,
                    "ablation_contrast": contrast_name,
                    "diagnostic": "",
                    "diagnostic_source": "",
                    "downstream_outcome": outcome,
                    "tie_variant": "primary",
                    "effect_definition": "target_ablation_minus_reference",
                    "positive_means_in_sample_optimistic": float("nan"),
                }
                rows.append(
                    {
                        **base,
                        "level": "dataset_macro",
                        "dataset": "",
                        "dataset_family": "",
                        "estimate": stats["effect"],
                        "dataset_ci_lower": stats["dataset_ci_lower"],
                        "dataset_ci_upper": stats["dataset_ci_upper"],
                        "family_ci_lower": stats["family_ci_lower"],
                        "family_ci_upper": stats["family_ci_upper"],
                        "sign_flip_pvalue": stats[
                            "dataset_sign_flip_pvalue"
                        ],
                        "n_datasets": stats["n_datasets"],
                        "n_families": stats["n_families"],
                        "n_cases": int(len(paired)),
                        **harm_summary(
                            paired["effect"].to_numpy(dtype=float), lower
                        ),
                    }
                )
                for dataset_row in dataset_effects.itertuples(index=False):
                    rows.append(
                        {
                            **base,
                            "level": "dataset",
                            "dataset": str(dataset_row.dataset),
                            "dataset_family": str(
                                dataset_row.dataset_family
                            ),
                            "estimate": float(dataset_row.effect),
                            "n_cases": int(dataset_row.n_cases),
                        }
                    )
    return pd.DataFrame(rows)


def assign_claim_statuses(
    policy_macro: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    output = policy_macro.copy()
    claims: list[dict[str, Any]] = []
    balanced = output.loc[
        output["outcome"].astype(str).eq("balanced_regret")
    ]
    status_by_comparison: dict[str, str] = {}
    for row in balanced.itertuples(index=False):
        favorable_effect = finite_number(getattr(row, "effect", None))
        ci_upper = finite_number(getattr(row, "dataset_ci_upper", None))
        adjusted_p = finite_number(
            getattr(row, "holm_adjusted_pvalue", None)
        )
        fold_stability = finite_number(
            getattr(row, "family_holdout_favorable_fraction", None)
        )
        tie_available = bool(
            getattr(row, "tie_sensitivity_available", False)
        )
        tie_stable = bool(
            getattr(row, "tie_no_direction_reversal", False)
        )
        full_available = bool(
            getattr(row, "full_recoverable_policy_available", False)
        )
        adverse_available = bool(
            getattr(row, "mnist_adverse_policy_bound_available", False)
        )
        interval_excludes_zero = bool(
            ci_upper is not None and ci_upper < -NUMERIC_TOLERANCE
        )
        adjusted_significant = bool(
            adjusted_p is not None and adjusted_p < 0.05
        )
        stable_folds = bool(
            fold_stability is not None and fold_stability >= 0.80
        )
        favorable = bool(
            favorable_effect is not None
            and favorable_effect < -NUMERIC_TOLERANCE
        )
        sensitivity_complete = bool(
            tie_available and full_available and adverse_available
        )
        confirmatory = bool(
            favorable
            and interval_excludes_zero
            and adjusted_significant
            and stable_folds
            and tie_stable
            and sensitivity_complete
        )
        mixed = bool(
            favorable
            and (
                not tie_stable
                or (
                    fold_stability is not None
                    and fold_stability < 0.50
                )
            )
        )
        status = (
            "confirmatory"
            if confirmatory
            else ("mixed" if mixed else "descriptive")
        )
        comparison_id = str(getattr(row, "comparison_id"))
        status_by_comparison[comparison_id] = status
        reasons: list[str] = []
        if not favorable:
            reasons.append("macro_effect_does_not_favor_target")
        if not interval_excludes_zero:
            reasons.append("dataset_cluster_interval_includes_zero")
        if not adjusted_significant:
            reasons.append("holm_adjusted_pvalue_not_below_0.05")
        if not stable_folds:
            reasons.append("favorable_in_fewer_than_80_percent_of_families")
        if not tie_stable:
            reasons.append("tie_stability_not_demonstrated")
        if not full_available:
            reasons.append("policy_not_evaluated_on_full_recoverable_grid")
        if not adverse_available:
            reasons.append("policy_mnist_adverse_bound_not_identifiable")
        claims.append(
            {
                "claim_id": comparison_id,
                "claim": (
                    f"{getattr(row, 'target_selector')} with "
                    f"{getattr(row, 'target_ablation')} has lower balanced "
                    f"three-action-oracle regret than "
                    f"{getattr(row, 'reference_selector')}"
                ),
                "target_selector": str(getattr(row, "target_selector")),
                "target_ablation": str(getattr(row, "target_ablation")),
                "reference_selector": str(
                    getattr(row, "reference_selector")
                ),
                "reference_ablation": str(
                    getattr(row, "reference_ablation")
                ),
                "effect_target_minus_reference": favorable_effect,
                "dataset_cluster_ci_95": [
                    finite_number(getattr(row, "dataset_ci_lower", None)),
                    ci_upper,
                ],
                "family_cluster_sensitivity_ci_95": [
                    finite_number(getattr(row, "family_ci_lower", None)),
                    finite_number(getattr(row, "family_ci_upper", None)),
                ],
                "paired_sign_flip_pvalue": finite_number(
                    getattr(row, "dataset_sign_flip_pvalue", None)
                ),
                "holm_adjusted_pvalue": adjusted_p,
                "family_holdout_favorable_fraction": fold_stability,
                "tie_no_direction_reversal": tie_stable,
                "full_recoverable_policy_available": full_available,
                "mnist_adverse_policy_bound_available": adverse_available,
                "status": status,
                "reasons": reasons,
            }
        )
    if "claim_status" not in output.columns:
        output["claim_status"] = "descriptive"
    output["claim_status"] = output["comparison_id"].astype(str).map(
        status_by_comparison
    ).fillna("descriptive")
    payload = {
        "generated_at": utc_now(),
        "confirmatory_rule": {
            "effect_direction": "target_minus_reference_below_zero",
            "paired_dataset_cluster_ci_excludes_zero": True,
            "holm_adjusted_pvalue_below": 0.05,
            "minimum_favorable_family_holdout_fraction": 0.80,
            "no_tie_direction_reversal": True,
            "full_common_mnist_sensitivity_required": True,
        },
        "policy_scope_limitation": (
            "Task 02 policy decisions cover only the 14-dataset common grid "
            "without MNIST. Full-grid and MNIST adverse-bound superiority "
            "claims are therefore not identifiable and cannot be confirmatory."
        ),
        "claims": claims,
        "status_counts": dict(
            pd.Series([claim["status"] for claim in claims])
            .value_counts()
            .sort_index()
        ),
    }
    return output, payload


def split_claim_limitation(split_audit: pd.DataFrame) -> dict[str, Any]:
    classifications = (
        split_audit["independence_classification"]
        .fillna("missing")
        .astype(str)
        .value_counts()
        .sort_index()
        .to_dict()
    )
    outer_counts = (
        split_audit.groupby("dataset", observed=True)["genuine_outer_split"]
        .nunique(dropna=True)
        .sort_index()
    )
    one_split = bool(len(outer_counts) and int(outer_counts.max()) <= 1)
    return {
        "independence_classification_counts": {
            str(key): int(value) for key, value in classifications.items()
        },
        "unique_genuine_outer_splits_by_dataset": {
            str(key): int(value) for key, value in outer_counts.items()
        },
        "only_one_genuine_outer_split_per_dataset": one_split,
        "repeated_training_split_claims_prohibited": one_split,
        "allowed_uncertainty_language": (
            "dataset-cluster heterogeneity and conditional fixed-test-split "
            "sampling uncertainty"
            if one_split
            else "repeated outer-split uncertainty"
        ),
    }


def provenance_and_robustness_rows(
    split_audit: pd.DataFrame,
    provenance: pd.DataFrame,
    parity: pd.DataFrame,
    convergence: pd.DataFrame,
    missing_ties: pd.DataFrame,
    policy_ties: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for classification, count in (
        split_audit["independence_classification"]
        .fillna("missing")
        .astype(str)
        .value_counts()
        .sort_index()
        .items()
    ):
        rows.append(
            {
                "analysis_type": "split_independence_audit",
                "category": str(classification),
                "count": int(count),
                "status": (
                    "limitation"
                    if "shared_test" in str(classification)
                    else "reported"
                ),
            }
        )
    for status, count in (
        provenance["provenance_status"]
        .fillna("missing")
        .astype(str)
        .value_counts()
        .sort_index()
        .items()
    ):
        rows.append(
            {
                "analysis_type": "provenance_status",
                "category": str(status),
                "count": int(count),
                "status": "reported",
            }
        )
    if "within_tolerance" in parity.columns:
        within = parity["within_tolerance"].astype(str).str.lower().eq("true")
        maximum = (
            pd.to_numeric(
                parity.get(
                    "maximum_absolute_probability_difference",
                    pd.Series(dtype=float),
                ),
                errors="coerce",
            ).max()
            if len(parity)
            else float("nan")
        )
        rows.append(
            {
                "analysis_type": "calibrator_probability_parity",
                "category": "within_tolerance",
                "count": int(within.sum()),
                "denominator": int(len(parity)),
                "estimate": float(maximum),
                "estimate_name": "maximum_absolute_probability_difference",
                "status": "pass" if bool(within.all()) else "fail",
            }
        )
    if "selected_for_predictions" in convergence.columns:
        selected = (
            convergence["selected_for_predictions"]
            .astype(str)
            .str.lower()
            .eq("true")
        )
        selected_frame = convergence.loc[selected]
        for exit_state, count in (
            selected_frame["exit_state"]
            .fillna("missing")
            .astype(str)
            .value_counts()
            .sort_index()
            .items()
        ):
            rows.append(
                {
                    "analysis_type": "selected_calibrator_convergence",
                    "category": str(exit_state),
                    "count": int(count),
                    "denominator": int(len(selected_frame)),
                    "status": "reported",
                }
            )
    if not missing_ties.empty:
        rows.extend(missing_ties.to_dict(orient="records"))
    if not policy_ties.empty:
        rows.extend(policy_ties.to_dict(orient="records"))
    return pd.DataFrame(rows)


def reviewer_gap_matrix(
    split_summary: Mapping[str, Any],
    policy_macro: pd.DataFrame,
    action_macro: pd.DataFrame,
    diagnostic_table: pd.DataFrame,
    missing_table: pd.DataFrame,
    provenance: pd.DataFrame,
) -> pd.DataFrame:
    confirmatory_count = int(
        (
            policy_macro.loc[
                policy_macro["outcome"].astype(str).eq("balanced_regret"),
                "claim_status",
            ]
            == "confirmatory"
        ).sum()
    )
    optimism_macro = diagnostic_table.loc[
        diagnostic_table["analysis_type"].astype(str).eq(
            "diagnostic_optimism"
        )
        & diagnostic_table["level"].astype(str).eq("dataset_macro")
    ]
    tie_variants = sorted(
        action_macro["tie_variant"].dropna().astype(str).unique()
    )
    rows = [
        {
            "reviewer_concern": "Pseudoreplication across calibration resamples",
            "repair": "One value per dataset after averaging resamples, fractions, and base models",
            "quantitative_evidence": (
                f"{int(action_macro['n_datasets'].max())} datasets; "
                f"{int(action_macro['n_families'].max())} families"
            ),
            "evidence_path": "table_dataset_effects.csv",
            "status": "resolved_for_dataset_macro_inference",
            "remaining_limitation": "Only one genuine outer split per dataset",
        },
        {
            "reviewer_concern": "Repeated-split uncertainty was overstated",
            "repair": "Hash-based split audit and explicit claim prohibition",
            "quantitative_evidence": str(
                split_summary["independence_classification_counts"]
            ),
            "evidence_path": "table_missingness_ties_provenance.csv",
            "status": "limitation_explicit",
            "remaining_limitation": (
                "Repeated-training-split claims prohibited"
                if split_summary["repeated_training_split_claims_prohibited"]
                else ""
            ),
        },
        {
            "reviewer_concern": "AURC changes may merely reflect error changes",
            "repair": "Joint reporting of top-1 error, raw AURC, and excess-AURC",
            "quantitative_evidence": ", ".join(
                sorted(action_macro["outcome"].astype(str).unique())
            ),
            "evidence_path": "table_metric_decomposition.csv",
            "status": "resolved",
            "remaining_limitation": "",
        },
        {
            "reviewer_concern": "Confidence ties change selective-risk conclusions",
            "repair": "All discovered exact, rounded, optimistic, pessimistic, and stable variants",
            "quantitative_evidence": f"{len(tie_variants)} variants: {tie_variants}",
            "evidence_path": "figure_robustness_heatmap_source.csv",
            "status": "resolved_for_observed_grid",
            "remaining_limitation": "Policy decisions were not re-tuned under each tie rule",
        },
        {
            "reviewer_concern": "MNIST omissions induce favorable missingness bias",
            "repair": "Empirical-support and mathematical adverse bounds",
            "quantitative_evidence": (
                f"{len(missing_table)} action-metric-tie bound rows"
            ),
            "evidence_path": "table_missingness_ties_provenance.csv",
            "status": "resolved_for_unconditional_actions",
            "remaining_limitation": "No MNIST policy decisions exist in task 02",
        },
        {
            "reviewer_concern": "In-sample diagnostics are optimistic",
            "repair": "Repeated cross-fitted probe diagnostics and paired dataset-cluster intervals",
            "quantitative_evidence": (
                f"{len(optimism_macro)} diagnostic-action macro estimates"
            ),
            "evidence_path": "table_diagnostic_optimism_and_ablations.csv",
            "status": "resolved",
            "remaining_limitation": "Some small calibration folds are infeasible",
        },
        {
            "reviewer_concern": "Diagnostic association is pooled across dependent cases",
            "repair": "Spearman correlations within dataset followed by dataset-macro synthesis",
            "quantitative_evidence": "Dataset-level rank correlations with family-cluster sensitivity intervals",
            "evidence_path": "table_diagnostic_optimism_and_ablations.csv",
            "status": "resolved",
            "remaining_limitation": "",
        },
        {
            "reviewer_concern": "Policy gains rely on post-fit or resample-identifier features",
            "repair": "LODO feature-group ablations",
            "quantitative_evidence": "Full, remove-resample, remove-postfit, and remove-both contrasts",
            "evidence_path": "table_diagnostic_optimism_and_ablations.csv",
            "status": "resolved",
            "remaining_limitation": "",
        },
        {
            "reviewer_concern": "Unsupported superiority language",
            "repair": "Machine-generated confirmatory gate with Holm adjustment and robustness requirements",
            "quantitative_evidence": f"{confirmatory_count} confirmatory policy claims",
            "evidence_path": "claim_status.json",
            "status": "resolved",
            "remaining_limitation": "Unavailable MNIST policy sensitivity prevents confirmation",
        },
        {
            "reviewer_concern": "Incomplete run provenance",
            "repair": "Row-level provenance status retained and linked",
            "quantitative_evidence": str(
                provenance["provenance_status"]
                .fillna("missing")
                .astype(str)
                .value_counts()
                .to_dict()
            ),
            "evidence_path": "analysis_manifest.json",
            "status": "partial",
            "remaining_limitation": "Task 01 reports partial provenance for cached runs",
        },
    ]
    return pd.DataFrame(rows)


def compact_selector_label(selector: str) -> str:
    replacements = {
        "always_raw": "Always raw",
        "always_temperature_scaled": "Always temperature",
        "always_diagonal_calibrated": "Always diagonal",
        "crossfitted_validation_selector": "Cross-fitted selector",
        "same_calibration_split_selector": "In-sample selector",
        "logistic_policy": "Logistic policy",
        "tree_policy": "Tree policy",
        "ridge_regret_regression": "Ridge regret",
        "temperature_scaled": "Temperature",
        "diagonal_calibrated": "Diagonal",
    }
    return replacements.get(str(selector), str(selector).replace("_", " "))


def save_figure(fig: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight", metadata={"Creator": "run.py"})
    plt.close(fig)


def make_dataset_forest_figure(
    policy_macro: pd.DataFrame,
    policy_dataset: pd.DataFrame,
    output_dir: Path,
) -> pd.DataFrame:
    comparison_ids = (
        policy_macro.loc[
            policy_macro["outcome"].astype(str).eq("balanced_regret")
            & policy_macro["reference_selector"].astype(str).eq("always_raw"),
            "comparison_id",
        ]
        .dropna()
        .astype(str)
        .tolist()
    )
    if not comparison_ids:
        comparison_ids = (
            policy_macro.loc[
                policy_macro["outcome"].astype(str).eq("balanced_regret"),
                "comparison_id",
            ]
            .dropna()
            .astype(str)
            .head(4)
            .tolist()
        )
    comparison_ids = comparison_ids[:4]
    dataset_source = policy_dataset.loc[
        policy_dataset["comparison_id"].astype(str).isin(comparison_ids)
        & policy_dataset["outcome"].astype(str).eq("balanced_regret")
    ].copy()
    macro_source = policy_macro.loc[
        policy_macro["comparison_id"].astype(str).isin(comparison_ids)
        & policy_macro["outcome"].astype(str).eq("balanced_regret")
    ].copy()
    macro_rows: list[dict[str, Any]] = []
    for row in macro_source.itertuples(index=False):
        macro_rows.append(
            {
                "analysis_level": "dataset_macro",
                "comparison_id": str(row.comparison_id),
                "dataset": "Dataset macro",
                "dataset_family": "",
                "target_selector": str(row.target_selector),
                "reference_selector": str(row.reference_selector),
                "effect": float(row.effect),
                "ci_lower": float(row.dataset_ci_lower),
                "ci_upper": float(row.dataset_ci_upper),
            }
        )
    source = dataset_source[
        [
            "comparison_id",
            "dataset",
            "dataset_family",
            "target_selector",
            "reference_selector",
            "effect",
        ]
    ].copy()
    source.insert(0, "analysis_level", "dataset")
    source["ci_lower"] = np.nan
    source["ci_upper"] = np.nan
    source = pd.concat(
        [source, pd.DataFrame(macro_rows)], ignore_index=True, sort=False
    )
    write_csv(output_dir / "figure_dataset_forest_source.csv", source)
    n_panels = max(1, len(comparison_ids))
    fig, axes = plt.subplots(
        1,
        n_panels,
        figsize=(4.0 * n_panels, 7.2),
        sharex=False,
        sharey=True,
        squeeze=False,
    )
    axes_list = list(axes[0])
    for axis, comparison_id in zip(axes_list, comparison_ids):
        panel = dataset_source.loc[
            dataset_source["comparison_id"].astype(str).eq(comparison_id)
        ].sort_values("effect")
        y = np.arange(len(panel))
        colors = [
            "#2a6fbb" if value < 0 else "#c44e52"
            for value in panel["effect"]
        ]
        axis.scatter(panel["effect"], y, c=colors, s=27, zorder=3)
        axis.axvline(0.0, color="black", linewidth=0.8, linestyle="--")
        macro_row = macro_source.loc[
            macro_source["comparison_id"].astype(str).eq(comparison_id)
        ].iloc[0]
        axis.axvspan(
            float(macro_row["dataset_ci_lower"]),
            float(macro_row["dataset_ci_upper"]),
            color="#55a868",
            alpha=0.18,
        )
        axis.axvline(
            float(macro_row["effect"]), color="#2f7f4f", linewidth=2.0
        )
        title = (
            compact_selector_label(str(macro_row["target_selector"]))
            + "\nvs "
            + compact_selector_label(str(macro_row["reference_selector"]))
        )
        axis.set_title(title, fontsize=10)
        axis.set_xlabel("Balanced regret effect\n(target − reference)")
        axis.grid(axis="x", alpha=0.2)
        axis.set_yticks(y)
        if axis is axes_list[0]:
            axis.set_yticklabels(panel["dataset"], fontsize=7)
        else:
            axis.tick_params(labelleft=False)
    fig.suptitle(
        "Per-dataset policy effects with dataset-cluster macro intervals",
        fontsize=12,
    )
    fig.tight_layout()
    save_figure(fig, output_dir / "figure_dataset_forest.pdf")
    return source


def make_policy_regret_figure(
    policy: pd.DataFrame,
    output_dir: Path,
    bootstrap_repeats: int,
) -> pd.DataFrame:
    available = available_policy_configs(policy, PRIMARY_OBJECTIVE_WEIGHT)
    configs: list[PolicyConfig] = []
    for selector, ablation in [
        ("always_raw", "not_applicable"),
        ("always_temperature_scaled", "not_applicable"),
        ("always_diagonal_calibrated", "not_applicable"),
        ("same_calibration_split_selector", "not_applicable"),
        ("crossfitted_validation_selector", "not_applicable"),
        ("logistic_policy", PRIMARY_ABLATION),
        ("tree_policy", PRIMARY_ABLATION),
        ("ridge_regret_regression", PRIMARY_ABLATION),
    ]:
        config = PolicyConfig(selector, ablation)
        if config in available:
            configs.append(config)
    rows: list[dict[str, Any]] = []
    for config in configs:
        selected = select_policy_config(
            policy,
            config,
            PRIMARY_OBJECTIVE_WEIGHT,
            ["balanced_regret"],
        )
        collapsed = (
            selected.groupby(
                ["dataset", "dataset_family"], sort=True, observed=True
            )["balanced_regret"]
            .mean()
            .reset_index()
        )
        values = collapsed["balanced_regret"].to_numpy(dtype=float)
        boot = _bootstrap_dataset_means(
            values,
            bootstrap_repeats,
            ["policy_regret_absolute", config.label],
        )
        for row in collapsed.itertuples(index=False):
            rows.append(
                {
                    "analysis_level": "dataset",
                    "selector": config.selector,
                    "feature_ablation": config.ablation,
                    "label": compact_selector_label(config.selector),
                    "dataset": str(row.dataset),
                    "dataset_family": str(row.dataset_family),
                    "balanced_regret": float(row.balanced_regret),
                    "ci_lower": float("nan"),
                    "ci_upper": float("nan"),
                }
            )
        rows.append(
            {
                "analysis_level": "dataset_macro",
                "selector": config.selector,
                "feature_ablation": config.ablation,
                "label": compact_selector_label(config.selector),
                "dataset": "Dataset macro",
                "dataset_family": "",
                "balanced_regret": float(values.mean()),
                "ci_lower": quantile_or_nan(boot, 0.025),
                "ci_upper": quantile_or_nan(boot, 0.975),
            }
        )
    source = pd.DataFrame(rows)
    write_csv(output_dir / "figure_policy_regret_source.csv", source)
    fig, axis = plt.subplots(figsize=(10.5, 5.6))
    dataset_rows = source.loc[source["analysis_level"].eq("dataset")]
    macro_rows = source.loc[source["analysis_level"].eq("dataset_macro")]
    rng = np.random.default_rng(stable_seed("policy_regret_jitter"))
    for index, config in enumerate(configs):
        label = compact_selector_label(config.selector)
        subset = dataset_rows.loc[
            dataset_rows["selector"].astype(str).eq(config.selector)
            & dataset_rows["feature_ablation"].astype(str).eq(config.ablation)
        ]
        jitter = rng.uniform(-0.16, 0.16, size=len(subset))
        axis.scatter(
            np.full(len(subset), index) + jitter,
            subset["balanced_regret"],
            s=18,
            alpha=0.55,
            color="#4c72b0",
        )
        macro = macro_rows.loc[
            macro_rows["selector"].astype(str).eq(config.selector)
            & macro_rows["feature_ablation"].astype(str).eq(config.ablation)
        ].iloc[0]
        axis.errorbar(
            index,
            float(macro["balanced_regret"]),
            yerr=np.asarray(
                [
                    [
                        float(macro["balanced_regret"])
                        - float(macro["ci_lower"])
                    ],
                    [
                        float(macro["ci_upper"])
                        - float(macro["balanced_regret"])
                    ],
                ]
            ),
            fmt="D",
            color="#c44e52",
            capsize=4,
            markersize=6,
            zorder=5,
        )
    axis.set_xticks(range(len(configs)))
    axis.set_xticklabels(
        [compact_selector_label(config.selector) for config in configs],
        rotation=28,
        ha="right",
    )
    axis.set_ylabel("Balanced regret to three-action oracle")
    axis.set_title(
        "Equal-weight dataset-macro policy regret (95% dataset bootstrap CI)"
    )
    axis.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    save_figure(fig, output_dir / "figure_policy_regret.pdf")
    return source


def make_probe_optimism_figure(
    diagnostic_table: pd.DataFrame,
    output_dir: Path,
) -> pd.DataFrame:
    source = diagnostic_table.loc[
        diagnostic_table["analysis_type"].astype(str).eq(
            "diagnostic_optimism"
        )
        & diagnostic_table["downstream_outcome"].astype(str).isin(
            ["nll", "excess_aurc"]
        )
    ].copy()
    write_csv(output_dir / "figure_probe_optimism_source.csv", source)
    macro = source.loc[source["level"].astype(str).eq("dataset_macro")]
    panels = sorted(macro["downstream_outcome"].astype(str).unique())
    fig, axes = plt.subplots(
        1,
        max(1, len(panels)),
        figsize=(5.2 * max(1, len(panels)), 4.8),
        squeeze=False,
    )
    for axis, metric in zip(axes[0], panels):
        metric_macro = macro.loc[
            macro["downstream_outcome"].astype(str).eq(metric)
        ].sort_values("selector")
        x = np.arange(len(metric_macro))
        estimates = metric_macro["estimate"].to_numpy(dtype=float)
        lower = metric_macro["dataset_ci_lower"].to_numpy(dtype=float)
        upper = metric_macro["dataset_ci_upper"].to_numpy(dtype=float)
        axis.bar(
            x,
            estimates,
            color=["#4c72b0", "#dd8452"][: len(metric_macro)],
            alpha=0.85,
        )
        axis.errorbar(
            x,
            estimates,
            yerr=np.vstack([estimates - lower, upper - estimates]),
            fmt="none",
            ecolor="black",
            capsize=4,
        )
        axis.axhline(0.0, color="black", linewidth=0.8)
        axis.set_xticks(x)
        axis.set_xticklabels(
            [
                compact_selector_label(value)
                for value in metric_macro["selector"]
            ],
            rotation=20,
            ha="right",
        )
        axis.set_title(metric.replace("_", " ").upper())
        axis.set_ylabel("OOF − in-sample diagnostic")
        axis.grid(axis="y", alpha=0.2)
    fig.suptitle("Cross-fitted diagnostic optimism", fontsize=12)
    fig.tight_layout()
    save_figure(fig, output_dir / "figure_probe_optimism.pdf")
    return source


def make_robustness_heatmap(
    action_macro: pd.DataFrame,
    missing_bounds: pd.DataFrame,
    output_dir: Path,
) -> pd.DataFrame:
    preferred_metrics = ["nll", "top1_error", "aurc", "excess_aurc"]
    observed = action_macro.loc[
        action_macro["outcome"].astype(str).isin(preferred_metrics)
    ].copy()
    observed["scenario"] = (
        observed["analysis_grid"].astype(str)
        + "::"
        + observed["tie_variant"].astype(str)
    )
    observed_source = observed[
        [
            "target_selector",
            "outcome",
            "tie_variant",
            "analysis_grid",
            "scenario",
            "effect",
            "dataset_ci_lower",
            "dataset_ci_upper",
        ]
    ].copy()
    observed_source["bound_type"] = "observed"
    bound_source = pd.DataFrame()
    if not missing_bounds.empty:
        bound_source = missing_bounds.loc[
            missing_bounds["outcome"].astype(str).isin(preferred_metrics)
        ][
            [
                "target_selector",
                "outcome",
                "tie_variant",
                "analysis_grid",
                "bound_type",
                "adverse_macro_effect",
                "bounded_macro_lower",
                "bounded_macro_upper",
            ]
        ].copy()
        bound_source["scenario"] = (
            "adverse_"
            + bound_source["bound_type"].astype(str)
            + "::"
            + bound_source["tie_variant"].astype(str)
        )
        bound_source = bound_source.rename(
            columns={
                "adverse_macro_effect": "effect",
                "bounded_macro_lower": "dataset_ci_lower",
                "bounded_macro_upper": "dataset_ci_upper",
            }
        )
    source = pd.concat(
        [observed_source, bound_source],
        ignore_index=True,
        sort=False,
    )
    source["row_label"] = (
        source["target_selector"].map(compact_selector_label)
        + " | "
        + source["outcome"].astype(str)
    )
    source["favorable_signed_effect"] = np.where(
        source["outcome"].map(lower_is_better_metric),
        -pd.to_numeric(source["effect"], errors="coerce"),
        pd.to_numeric(source["effect"], errors="coerce"),
    )
    scale = source.groupby("outcome", observed=True)[
        "favorable_signed_effect"
    ].transform(lambda values: max(float(values.abs().max()), 1e-12))
    source["standardized_favorable_effect"] = (
        source["favorable_signed_effect"] / scale
    )
    write_csv(output_dir / "figure_robustness_heatmap_source.csv", source)
    pivot = source.pivot_table(
        index="row_label",
        columns="scenario",
        values="standardized_favorable_effect",
        aggfunc="first",
    )
    fig_width = max(9.0, 0.42 * max(1, pivot.shape[1]))
    fig_height = max(4.5, 0.55 * max(1, pivot.shape[0]))
    fig, axis = plt.subplots(figsize=(fig_width, fig_height))
    image = axis.imshow(
        pivot.to_numpy(dtype=float),
        aspect="auto",
        cmap="RdBu",
        vmin=-1,
        vmax=1,
        interpolation="nearest",
    )
    axis.set_xticks(np.arange(pivot.shape[1]))
    axis.set_xticklabels(pivot.columns, rotation=60, ha="right", fontsize=7)
    axis.set_yticks(np.arange(pivot.shape[0]))
    axis.set_yticklabels(pivot.index, fontsize=8)
    axis.set_title(
        "Robustness of action effects (blue favors calibrated action)"
    )
    colorbar = fig.colorbar(image, ax=axis, fraction=0.025, pad=0.02)
    colorbar.set_label("Within-metric standardized favorable effect")
    fig.tight_layout()
    save_figure(fig, output_dir / "figure_robustness_heatmap.pdf")
    return source


def summarize_conditional_test_bootstrap(
    bootstrap_outcomes: pd.DataFrame,
) -> pd.DataFrame:
    if "nll_objective_weight" not in bootstrap_outcomes.columns:
        return pd.DataFrame()
    subset = bootstrap_outcomes.loc[
        np.isclose(
            pd.to_numeric(
                bootstrap_outcomes["nll_objective_weight"], errors="coerce"
            ),
            PRIMARY_OBJECTIVE_WEIGHT,
            atol=1e-12,
        )
    ].copy()
    value_columns = discover_prefixed(subset.columns, "mean_")
    rows: list[dict[str, Any]] = []
    grouping = [
        column
        for column in [
            "outer_fold",
            "heldout_family",
            "selector",
            "feature_ablation",
            "uncertainty_scope",
            "evidence_interpretation",
        ]
        if column in subset.columns
    ]
    for keys, group in subset.groupby(grouping, sort=True, observed=True):
        if not isinstance(keys, tuple):
            keys = (keys,)
        metadata = dict(zip(grouping, keys))
        for column in value_columns:
            values = pd.to_numeric(group[column], errors="coerce")
            values = values[np.isfinite(values)]
            if values.empty:
                continue
            rows.append(
                {
                    "analysis_domain": "conditional_test_sampling",
                    "analysis_grid": "common_grid_without_mnist",
                    "tie_variant": "primary",
                    "comparison_id": "",
                    "comparison_role": "conditional_test_bootstrap",
                    "target_selector": str(metadata.get("selector", "")),
                    "target_ablation": str(
                        metadata.get("feature_ablation", "")
                    ),
                    "reference_selector": "",
                    "reference_ablation": "",
                    "objective_nll_weight": PRIMARY_OBJECTIVE_WEIGHT,
                    "outcome": column[len("mean_") :],
                    "lower_is_better": lower_is_better_metric(column),
                    "effect_definition": "absolute_policy_outcome",
                    "distribution_type": "conditional_fixed_test_bootstrap",
                    "family": str(metadata.get("heldout_family", "")),
                    "effect": float(values.mean()),
                    "conditional_ci_lower": float(
                        np.quantile(values, 0.025)
                    ),
                    "conditional_ci_upper": float(
                        np.quantile(values, 0.975)
                    ),
                    "n_bootstrap_repeats": int(len(values)),
                    "uncertainty_scope": str(
                        metadata.get("uncertainty_scope", "")
                    ),
                    "evidence_interpretation": str(
                        metadata.get("evidence_interpretation", "")
                    ),
                    "favorable": float("nan"),
                }
            )
    return pd.DataFrame(rows)


def write_policy_latex(path: Path, policy_macro: pd.DataFrame) -> None:
    subset = policy_macro.loc[
        policy_macro["outcome"].astype(str).eq("balanced_regret")
    ].copy()
    subset["comparison"] = (
        subset["target_selector"].map(compact_selector_label)
        + " vs "
        + subset["reference_selector"].map(compact_selector_label)
    )
    subset["effect_ci"] = subset.apply(
        lambda row: (
            f"{float(row['effect']):.4f} "
            f"[{float(row['dataset_ci_lower']):.4f}, "
            f"{float(row['dataset_ci_upper']):.4f}]"
        ),
        axis=1,
    )
    display = subset[
        [
            "comparison_id",
            "comparison",
            "effect_ci",
            "dataset_sign_flip_pvalue",
            "holm_adjusted_pvalue",
            "family_holdout_favorable_fraction",
            "claim_status",
        ]
    ].rename(
        columns={
            "comparison_id": "ID",
            "comparison": "Comparison",
            "effect_ci": "Effect [95\\% CI]",
            "dataset_sign_flip_pvalue": "Paired $p$",
            "holm_adjusted_pvalue": "Holm $p$",
            "family_holdout_favorable_fraction": "Family stability",
            "claim_status": "Status",
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    latex = display.to_latex(
        index=False,
        escape=True,
        float_format=lambda value: f"{value:.4g}",
        caption="Primary balanced-regret policy comparisons.",
        label="tab:policy_macro",
    )
    temporary.write_text(latex, encoding="utf-8")
    temporary.replace(path)


def make_research_seed(
    policy: pd.DataFrame,
    policy_macro: pd.DataFrame,
) -> dict[str, Any] | None:
    available = available_policy_configs(policy, PRIMARY_OBJECTIVE_WEIGHT)
    crossfit = PolicyConfig(
        "crossfitted_validation_selector", "not_applicable"
    )
    raw = PolicyConfig("always_raw", "not_applicable")
    if crossfit not in available or raw not in available:
        return None
    crossfit_frame = select_policy_config(
        policy,
        crossfit,
        PRIMARY_OBJECTIVE_WEIGHT,
        ["balanced_regret"],
    )
    raw_frame = select_policy_config(
        policy,
        raw,
        PRIMARY_OBJECTIVE_WEIGHT,
        ["balanced_regret"],
    )
    actions = crossfit_frame["selected_action"].dropna().astype(str)
    paired = pair_policy_frames(
        crossfit_frame, raw_frame, "balanced_regret"
    )
    exact_match = bool(
        len(paired)
        and np.max(np.abs(paired["effect"].to_numpy(dtype=float)))
        <= NUMERIC_TOLERANCE
    )
    all_raw = bool(len(actions) and actions.eq(RAW_ACTION).all())
    if not (all_raw and exact_match):
        return None
    macro_match = policy_macro.loc[
        policy_macro["target_selector"].astype(str).eq(crossfit.selector)
        & policy_macro["reference_selector"].astype(str).eq(raw.selector)
        & policy_macro["outcome"].astype(str).eq("balanced_regret")
    ]
    return {
        "title": "The deployment-matched cross-fitted selector collapses to always raw",
        "summary": (
            "Across every common-grid case, the cross-fitted validation "
            "selector chose raw predictions, producing exactly the same "
            "balanced three-action-oracle regret as the always-raw policy. "
            "This negative result suggests that unbiased calibration probes "
            "may contain too little action-discriminating signal under the "
            "available calibration sizes."
        ),
        "seed_type": "surprising_negative_result",
        "trigger": {
            "crossfitted_cases": int(len(actions)),
            "raw_selection_fraction": float(actions.eq(RAW_ACTION).mean()),
            "maximum_absolute_regret_difference_vs_always_raw": float(
                np.max(np.abs(paired["effect"].to_numpy(dtype=float)))
            ),
            "dataset_macro_effect": (
                float(macro_match["effect"].iloc[0])
                if not macro_match.empty
                else 0.0
            ),
        },
        "follow_up_questions": [
            "Does richer repeated cross-fitting recover useful action discrimination without reintroducing optimism?",
            "Which dataset and calibration-size regimes force every cross-fitted estimate to favor raw predictions?",
            "Would a cost-sensitive abstention objective or hierarchical shrinkage improve three-action selection?",
        ],
        "tags": [
            "calibration",
            "cross-fitting",
            "negative-result",
            "policy-selection",
            "selective-classification",
        ],
        "confidence": 0.99,
        "evidence_paths": [
            "remediation/paper_ready/table_dataset_effects.csv",
            "remediation/paper_ready/table_policy_macro.csv",
            "remediation/paper_ready/figure_policy_regret_source.csv",
        ],
    }


def output_success_checks(
    policy_macro: pd.DataFrame,
    policy_dataset: pd.DataFrame,
    fold_table: pd.DataFrame,
    action_macro: pd.DataFrame,
    missing_bounds: pd.DataFrame,
    output_dir: Path,
) -> dict[str, bool]:
    primary = policy_macro.loc[
        policy_macro["outcome"].astype(str).eq("balanced_regret")
    ]
    primary_ids = set(primary["comparison_id"].astype(str))
    dataset_ids = set(
        policy_dataset.loc[
            policy_dataset["outcome"].astype(str).eq("balanced_regret"),
            "comparison_id",
        ].astype(str)
    )
    fold_ids = set(
        fold_table.loc[
            fold_table.get(
                "outcome", pd.Series(index=fold_table.index, dtype=str)
            )
            .astype(str)
            .eq("balanced_regret"),
            "comparison_id",
        ].astype(str)
    )
    outcomes = set(action_macro["outcome"].astype(str).unique())
    required_files = [
        "table_policy_macro.csv",
        "table_policy_macro.tex",
        "table_dataset_effects.csv",
        "table_fold_distributions.csv",
        "table_metric_decomposition.csv",
        "table_diagnostic_optimism_and_ablations.csv",
        "table_missingness_ties_provenance.csv",
        "figure_dataset_forest.pdf",
        "figure_policy_regret.pdf",
        "figure_probe_optimism.pdf",
        "figure_robustness_heatmap.pdf",
        "claim_status.json",
        "reviewer_gap_matrix.csv",
    ]
    return {
        "every_primary_has_dataset_interval": bool(
            len(primary)
            and primary["dataset_ci_lower"].notna().all()
            and primary["dataset_ci_upper"].notna().all()
        ),
        "every_primary_has_adjusted_pvalue": bool(
            len(primary) and primary["holm_adjusted_pvalue"].notna().all()
        ),
        "every_primary_has_per_dataset_effects": primary_ids.issubset(
            dataset_ids
        ),
        "every_primary_has_family_stability": bool(
            len(primary)
            and primary["family_holdout_favorable_fraction"].notna().all()
            and primary_ids.issubset(fold_ids)
        ),
        "aurc_has_error_and_excess_context": {
            "aurc",
            "top1_error",
            "excess_aurc",
        }.issubset(outcomes),
        "full_and_common_grids_present": {
            "full_recoverable_grid",
            "common_grid_without_mnist",
        }.issubset(set(action_macro["analysis_grid"].astype(str))),
        "missingness_bounds_present": bool(len(missing_bounds)),
        "all_expected_outputs_exist": all(
            (output_dir / name).is_file() for name in required_files
        ),
        "unsupported_positive_findings_not_confirmatory": bool(
            not (
                primary.loc[
                    ~primary["full_recoverable_policy_available"].astype(bool)
                    | ~primary[
                        "mnist_adverse_policy_bound_available"
                    ].astype(bool),
                    "claim_status",
                ]
                == "confirmatory"
            ).any()
        ),
    }


def main() -> int:
    args = parse_args()
    started_at = utc_now()
    script_path = Path(__file__).resolve()
    project_root = derive_project_root(script_path)
    output_dir = Path("remediation") / "paper_ready"
    output_dir.mkdir(parents=True, exist_ok=True)
    task01_dir, task02_dir = resolve_upstream_dirs(
        script_path, args.task01_dir, args.task02_dir
    )
    safe_print("Inspecting upstream artifact schemas...")
    artifact_specs: dict[str, tuple[Path, set[str]]] = {
        "canonical_cases": (
            task01_dir / "canonical_cases.csv",
            {
                "case_key",
                "dataset",
                "dataset_family",
                "base_model",
                "calibration_fraction",
                "calibration_resample",
                "action",
            },
        ),
        "common_grid": (
            task01_dir / "common_grid.csv",
            {
                "case_key",
                "dataset",
                "dataset_family",
                "action",
            },
        ),
        "dataset_family_map": (
            task01_dir / "dataset_family_map.csv",
            {"dataset", "dataset_family"},
        ),
        "metrics_long": (
            task01_dir / "metrics_long.csv",
            {
                "case_key",
                "dataset",
                "dataset_family",
                "action",
                "metric_name",
                "tie_variant",
                "value",
            },
        ),
        "missingness_bounds": (
            task01_dir / "missingness_bounds.csv",
            {
                "action",
                "reference_action",
                "metric_name",
                "tie_variant",
            },
        ),
        "mnist_missingness": (
            task01_dir / "mnist_missingness.csv",
            {"dataset", "missing_actions", "classification"},
        ),
        "provenance_gaps": (
            task01_dir / "provenance_gaps.csv",
            {"canonical_key", "dataset", "action", "provenance_status"},
        ),
        "split_independence_audit": (
            task01_dir / "split_independence_audit.csv",
            {
                "dataset",
                "dataset_family",
                "genuine_outer_split",
                "independence_classification",
            },
        ),
        "calibrator_convergence": (
            task02_dir / "calibrator_convergence.csv",
            {
                "case_key",
                "dataset",
                "action",
                "fit_scope",
                "selected_for_predictions",
                "exit_state",
            },
        ),
        "crossfit_diagnostics": (
            task02_dir / "crossfit_diagnostics.csv",
            {
                "case_key",
                "dataset",
                "dataset_family",
                "action",
                "repeat",
            },
        ),
        "fold_manifest": (
            task02_dir / "fold_manifest.csv",
            {
                "outer_fold",
                "heldout_family",
                "dataset_family",
                "role",
            },
        ),
        "policy_decisions": (
            task02_dir / "policy_decisions.csv",
            {
                "case_key",
                "dataset",
                "dataset_family",
                "selector",
                "feature_ablation",
                "nll_objective_weight",
                "selected_action",
            },
        ),
        "policy_outcomes": (
            task02_dir / "policy_outcomes.csv",
            {
                "case_key",
                "dataset",
                "dataset_family",
                "selector",
                "feature_ablation",
                "nll_objective_weight",
                "selected_action",
                "scalar_regret",
                "nll",
                "top1_error",
                "aurc",
                "excess_aurc",
            },
        ),
        "probability_parity": (
            task02_dir / "probability_parity.csv",
            {
                "case_key",
                "action",
                "within_tolerance",
                "maximum_absolute_probability_difference",
            },
        ),
        "test_bootstrap_outcomes": (
            task02_dir / "test_bootstrap_outcomes.csv",
            {
                "heldout_family",
                "selector",
                "feature_ablation",
                "nll_objective_weight",
                "bootstrap_repeat",
                "uncertainty_scope",
            },
        ),
    }
    artifacts: dict[str, LoadedArtifact] = {}
    for name, (path, required) in artifact_specs.items():
        artifacts[name] = inspect_and_load_csv(path, required)
        safe_print(
            f"  {name}: {len(artifacts[name].frame):,} rows, "
            f"{len(artifacts[name].columns)} columns"
        )
    metrics = artifacts["metrics_long"].frame.copy()
    metrics["value"] = pd.to_numeric(metrics["value"], errors="coerce")
    metrics = metrics.loc[np.isfinite(metrics["value"])].copy()
    common_grid = artifacts["common_grid"].frame
    common_case_keys = set(common_grid["case_key"].dropna().astype(str))
    bounds = artifacts["missingness_bounds"].frame
    policy, outcome_columns = prepare_policy_outcomes(
        artifacts["policy_outcomes"].frame
    )
    available_configs = available_policy_configs(
        policy, PRIMARY_OBJECTIVE_WEIGHT
    )
    declarations = declare_primary_comparisons(available_configs)
    if not declarations:
        raise ValueError("No prespecified primary policy comparisons are available")
    safe_print(
        f"Analyzing {len(declarations)} declared primary policy comparisons..."
    )
    policy_macro, policy_dataset, policy_folds = analyze_primary_policies(
        policy,
        outcome_columns,
        declarations,
        args.bootstrap_repeats,
        args.sign_flip_repeats,
    )
    safe_print("Analyzing audited actions on full and common grids...")
    action_macro, action_dataset, action_folds = analyze_action_metrics(
        metrics,
        common_case_keys,
        args.bootstrap_repeats,
        args.sign_flip_repeats,
    )
    mnist_expected_cases = 0
    if "total_expected_cases" in bounds.columns:
        expected = pd.to_numeric(
            bounds["total_expected_cases"], errors="coerce"
        )
        if expected.notna().any():
            mnist_expected_cases = int(expected.max())
    if mnist_expected_cases <= 0:
        canonical = artifacts["canonical_cases"].frame
        non_mnist = canonical.loc[
            ~canonical["dataset"].astype(str).str.contains(
                MNIST_PATTERN, regex=True, na=False
            )
        ]
        base_columns = [
            column
            for column in [
                "base_model",
                "calibration_fraction",
                "calibration_resample",
                "genuine_outer_split",
            ]
            if column in non_mnist.columns
        ]
        mnist_expected_cases = int(
            non_mnist[base_columns].drop_duplicates().shape[0]
        )
    safe_print("Computing MNIST adverse-missingness and tie bounds...")
    missing_bounds = derive_missing_bound_rows(
        bounds,
        metrics,
        action_macro,
        mnist_expected_cases,
    )
    safe_print("Reconstructing primary policy outcomes under every tie rule...")
    policy_ties = analyze_policy_tie_sensitivity(
        policy,
        metrics,
        declarations,
        common_case_keys,
        args.bootstrap_repeats,
        args.sign_flip_repeats,
    )
    policy_macro = add_tie_stability_to_policy_macro(
        policy_macro, policy_ties
    )
    policy_macro, claim_payload = assign_claim_statuses(policy_macro)
    safe_print("Quantifying diagnostic optimism and downstream associations...")
    diagnostic_rows = analyze_diagnostics(
        artifacts["crossfit_diagnostics"].frame,
        metrics,
        args.bootstrap_repeats,
        args.sign_flip_repeats,
    )
    safe_print("Evaluating feature-group ablations...")
    ablation_rows = analyze_policy_ablations(
        policy,
        outcome_columns,
        args.bootstrap_repeats,
        args.sign_flip_repeats,
    )
    diagnostic_table = pd.concat(
        [diagnostic_rows, ablation_rows],
        ignore_index=True,
        sort=False,
    )
    conditional_folds = summarize_conditional_test_bootstrap(
        artifacts["test_bootstrap_outcomes"].frame
    )
    dataset_table = pd.concat(
        [policy_dataset, action_dataset],
        ignore_index=True,
        sort=False,
    )
    fold_table = pd.concat(
        [policy_folds, action_folds, conditional_folds],
        ignore_index=True,
        sort=False,
    )
    split_summary = split_claim_limitation(
        artifacts["split_independence_audit"].frame
    )
    missing_provenance_table = provenance_and_robustness_rows(
        artifacts["split_independence_audit"].frame,
        artifacts["provenance_gaps"].frame,
        artifacts["probability_parity"].frame,
        artifacts["calibrator_convergence"].frame,
        missing_bounds,
        policy_ties,
    )
    sort_columns = [
        column
        for column in [
            "analysis_domain",
            "comparison_id",
            "outcome",
            "tie_variant",
            "analysis_grid",
        ]
        if column in policy_macro.columns
    ]
    policy_macro = policy_macro.sort_values(
        sort_columns, kind="stable"
    ).reset_index(drop=True)
    dataset_table = dataset_table.sort_values(
        [
            column
            for column in [
                "analysis_domain",
                "comparison_id",
                "outcome",
                "tie_variant",
                "analysis_grid",
                "dataset",
            ]
            if column in dataset_table.columns
        ],
        kind="stable",
    ).reset_index(drop=True)
    action_macro = action_macro.sort_values(
        [
            "target_selector",
            "outcome",
            "tie_variant",
            "analysis_grid",
        ],
        kind="stable",
    ).reset_index(drop=True)
    safe_print("Writing paper tables...")
    write_csv(output_dir / "table_policy_macro.csv", policy_macro)
    write_policy_latex(output_dir / "table_policy_macro.tex", policy_macro)
    write_csv(output_dir / "table_dataset_effects.csv", dataset_table)
    write_csv(output_dir / "table_fold_distributions.csv", fold_table)
    write_csv(output_dir / "table_metric_decomposition.csv", action_macro)
    write_csv(
        output_dir / "table_diagnostic_optimism_and_ablations.csv",
        diagnostic_table,
    )
    write_csv(
        output_dir / "table_missingness_ties_provenance.csv",
        missing_provenance_table,
    )
    write_json(output_dir / "claim_status.json", claim_payload)
    reviewer_matrix = reviewer_gap_matrix(
        split_summary,
        policy_macro,
        action_macro,
        diagnostic_table,
        missing_bounds,
        artifacts["provenance_gaps"].frame,
    )
    write_csv(output_dir / "reviewer_gap_matrix.csv", reviewer_matrix)
    safe_print("Rendering figures and source-data CSV files...")
    figure_sources: dict[str, int] = {}
    figure_sources["figure_dataset_forest_source.csv"] = len(
        make_dataset_forest_figure(
            policy_macro, policy_dataset, output_dir
        )
    )
    figure_sources["figure_policy_regret_source.csv"] = len(
        make_policy_regret_figure(
            policy, output_dir, args.bootstrap_repeats
        )
    )
    figure_sources["figure_probe_optimism_source.csv"] = len(
        make_probe_optimism_figure(diagnostic_table, output_dir)
    )
    figure_sources["figure_robustness_heatmap_source.csv"] = len(
        make_robustness_heatmap(
            action_macro, missing_bounds, output_dir
        )
    )
    fold_manifest = artifacts["fold_manifest"].frame
    fold_disjoint = (
        bool(
            fold_manifest["family_sets_pairwise_disjoint"]
            .astype(str)
            .str.lower()
            .eq("true")
            .all()
        )
        if "family_sets_pairwise_disjoint" in fold_manifest.columns
        else None
    )
    decision_frame = artifacts["policy_decisions"].frame
    primary_decisions = decision_frame.loc[
        np.isclose(
            pd.to_numeric(
                decision_frame["nll_objective_weight"], errors="coerce"
            ),
            PRIMARY_OBJECTIVE_WEIGHT,
            atol=1e-12,
        )
    ]
    decision_counts = (
        primary_decisions.groupby(
            ["selector", "feature_ablation", "selected_action"],
            observed=True,
        )
        .size()
        .rename("count")
        .reset_index()
        .to_dict(orient="records")
    )
    warnings: list[str] = []
    if split_summary["repeated_training_split_claims_prohibited"]:
        warnings.append(
            "Only one genuine outer test split exists per dataset; repeated-training-split claims are prohibited."
        )
    warnings.append(
        "Policy decisions are available only on the common grid without MNIST; full-grid and adverse-MNIST policy superiority are not identifiable."
    )
    if (
        artifacts["provenance_gaps"]
        .frame["provenance_status"]
        .astype(str)
        .ne("complete")
        .any()
    ):
        warnings.append(
            "At least one cached run has incomplete provenance; row-level gaps remain linked in task 01."
        )
    if "crossfit_feasible" in artifacts["crossfit_diagnostics"].columns:
        feasible = (
            artifacts["crossfit_diagnostics"]
            .frame["crossfit_feasible"]
            .astype(str)
            .str.lower()
            .eq("true")
        )
        if not feasible.all():
            warnings.append(
                f"{int((~feasible).sum())} cross-fit diagnostic rows were infeasible and were omitted where estimates were unavailable."
            )
    warnings.append(
        "Tie sensitivity holds selected policy actions and primary fold-specific objective scales fixed; policies are not re-tuned under each tie convention."
    )
    output_files = sorted(
        path for path in output_dir.iterdir() if path.is_file()
    )
    analysis_manifest = {
        "task": "Cluster-aware synthesis and paper figures",
        "status": "completed",
        "started_at": started_at,
        "generated_at": utc_now(),
        "seed": SEED,
        "project_root": str(project_root),
        "script_path": str(script_path),
        "configuration": {
            "dataset_cluster_bootstrap_repeats": args.bootstrap_repeats,
            "sign_flip_monte_carlo_repeats": args.sign_flip_repeats,
            "exact_sign_flip_max_clusters": EXACT_SIGN_FLIP_MAX_CLUSTERS,
            "primary_objective_nll_weight": PRIMARY_OBJECTIVE_WEIGHT,
            "primary_policy_ablation": PRIMARY_ABLATION,
            "effect_definition": "target_minus_reference",
            "dataset_macro_weighting": "equal_weight_per_dataset",
            "within_dataset_averaging": [
                "calibration_resample",
                "calibration_fraction",
                "base_model",
            ],
            "dataset_interval": "paired_nonparametric_dataset_cluster_bootstrap_percentile_95",
            "family_interval": "paired_family_cluster_bootstrap_percentile_95_sensitivity",
            "sign_flip_test": "paired_two_sided_exact_when_at_most_20_nonzero_clusters",
            "holm_scope": "declared_primary_balanced_regret_comparisons_only",
        },
        "primary_comparisons": [
            {
                "comparison_id": declaration["comparison_id"],
                "target": declaration["target"].label,
                "reference": declaration["reference"].label,
                "comparison_role": declaration["comparison_role"],
            }
            for declaration in declarations
        ],
        "schema_discovery": {
            name: {
                "path": str(artifact.path),
                "rows": int(len(artifact.frame)),
                "columns": artifact.columns,
                "sha256": artifact.sha256,
            }
            for name, artifact in artifacts.items()
        },
        "metric_discovery": {
            "metric_names": sorted(
                metrics["metric_name"].astype(str).unique(),
                key=natural_metric_key,
            ),
            "risk_at_cov_metrics": sorted(
                [
                    value
                    for value in metrics["metric_name"]
                    .astype(str)
                    .unique()
                    if value.startswith("risk_at_cov_")
                ],
                key=natural_metric_key,
            ),
            "tie_variants_by_metric": {
                str(metric): sorted(
                    group["tie_variant"].dropna().astype(str).unique()
                )
                for metric, group in metrics.groupby(
                    "metric_name", sort=True, observed=True
                )
            },
            "policy_outcomes": outcome_columns,
        },
        "split_claim_limitation": split_summary,
        "nested_fold_family_sets_pairwise_disjoint": fold_disjoint,
        "primary_decision_action_counts": decision_counts,
        "conditional_test_bootstrap_interpretation": (
            "Paired stratified test-example bootstrap on one fixed outer split; not repeated-training evidence."
        ),
        "claim_gate": claim_payload["confirmatory_rule"],
        "figure_source_rows": figure_sources,
        "outputs": {
            path.name: {
                "path": str(path),
                "bytes": int(path.stat().st_size),
                "sha256": sha256_file(path),
            }
            for path in output_files
        },
        "runtime": {
            "python": sys.version,
            "python_executable": sys.executable,
            "packages": {
                "numpy": np.__version__,
                "pandas": pd.__version__,
                "matplotlib": matplotlib.__version__,
                "scikit-learn": package_version("scikit-learn"),
                "torch": package_version("torch"),
                "transformers": package_version("transformers"),
            },
        },
        "warnings": warnings,
    }
    write_json(output_dir / "analysis_manifest.json", analysis_manifest)
    success_checks = output_success_checks(
        policy_macro,
        policy_dataset,
        fold_table,
        action_macro,
        missing_bounds,
        output_dir,
    )
    if not all(success_checks.values()):
        failed = [name for name, passed in success_checks.items() if not passed]
        raise RuntimeError(
            "Post-generation success checks failed: " + ", ".join(failed)
        )
    research_seed = make_research_seed(policy, policy_macro)
    if research_seed is not None:
        write_json(Path("research_seed.json"), research_seed)
    balanced_primary = policy_macro.loc[
        policy_macro["outcome"].astype(str).eq("balanced_regret")
    ].copy()
    optimism_macro = diagnostic_table.loc[
        diagnostic_table["analysis_type"].astype(str).eq(
            "diagnostic_optimism"
        )
        & diagnostic_table["level"].astype(str).eq("dataset_macro")
    ]
    summary = {
        "input_artifact_count": len(artifacts),
        "audited_metric_rows": int(len(metrics)),
        "policy_outcome_rows": int(len(policy)),
        "dataset_count_full_recoverable": int(
            action_macro.loc[
                action_macro["analysis_grid"].astype(str).eq(
                    "full_recoverable_grid"
                ),
                "n_datasets",
            ].max()
        ),
        "dataset_count_common_without_mnist": int(
            action_macro.loc[
                action_macro["analysis_grid"].astype(str).eq(
                    "common_grid_without_mnist"
                ),
                "n_datasets",
            ].max()
        ),
        "dataset_family_count_common": int(
            balanced_primary["n_families"].max()
        ),
        "declared_primary_comparison_count": int(len(balanced_primary)),
        "confirmatory_policy_claim_count": int(
            balanced_primary["claim_status"].eq("confirmatory").sum()
        ),
        "descriptive_policy_claim_count": int(
            balanced_primary["claim_status"].eq("descriptive").sum()
        ),
        "mixed_policy_claim_count": int(
            balanced_primary["claim_status"].eq("mixed").sum()
        ),
        "action_metric_macro_row_count": int(len(action_macro)),
        "per_dataset_effect_row_count": int(len(dataset_table)),
        "family_distribution_row_count": int(len(fold_table)),
        "diagnostic_and_ablation_row_count": int(len(diagnostic_table)),
        "missingness_bound_row_count": int(len(missing_bounds)),
        "diagnostic_optimism_macro_estimates": [
            {
                "action": str(row.selector),
                "metric": str(row.downstream_outcome),
                "oof_minus_in_sample": float(row.estimate),
                "dataset_ci_95": [
                    finite_number(row.dataset_ci_lower),
                    finite_number(row.dataset_ci_upper),
                ],
            }
            for row in optimism_macro.itertuples(index=False)
        ],
        "repeated_training_split_claims_prohibited": split_summary[
            "repeated_training_split_claims_prohibited"
        ],
        "all_success_checks_passed": True,
    }
    results = {
        "task": "Cluster-aware synthesis and paper figures",
        "status": "completed",
        "started_at": started_at,
        "generated_at": utc_now(),
        "seed": SEED,
        "configuration": analysis_manifest["configuration"],
        "inputs": {
            name: str(artifact.path) for name, artifact in artifacts.items()
        },
        "outputs": {
            path.name: str(path)
            for path in sorted(output_dir.iterdir())
            if path.is_file()
        },
        "summary": summary,
        "success_criteria": success_checks,
        "warnings": warnings,
        "research_seed": research_seed,
    }
    write_json(Path("results.json"), results)
    safe_print(
        f"Completed: {len(output_files) + 1} paper-ready artifacts; "
        f"{len(balanced_primary)} primary comparisons; "
        f"{summary['confirmatory_policy_claim_count']} confirmatory claims."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        failure = {
            "task": "Cluster-aware synthesis and paper figures",
            "status": "failed",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path("results.json"), failure)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise SystemExit(1)