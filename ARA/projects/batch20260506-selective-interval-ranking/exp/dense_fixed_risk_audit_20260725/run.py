from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import platform
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any, Iterable

import numpy as np
import scipy
from scipy.stats import binom


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
REFERENCE_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260724_161621_r02_task_01"
    / "run.py"
)

ALPHAS = (0.01, 0.05)
N_VALUES = tuple(range(1, 251))
RISK_MIN = 0.0001
RISK_MAX = 0.20
GRID_STEP = 0.0001
RISK_GRID = np.round(
    np.arange(RISK_MIN, RISK_MAX + GRID_STEP / 2.0, GRID_STEP), 10
)
SENTINEL_N = (1, 2, 5, 10, 20, 50, 100, 150, 200, 250)
FINITE_BCA_SEEDS = tuple(20260725 + 104729 * index for index in range(20))
DETERMINISTIC_METHODS = (
    "wilson",
    "jeffreys",
    "clopper_pearson",
    "bootstrap_percentile",
    "bootstrap_basic",
    "smoothed_percentile",
    "bootstrap_bca_exact_law",
)
METHOD_LABELS = {
    "wilson": "Wilson",
    "jeffreys": "Jeffreys",
    "clopper_pearson": "Clopper--Pearson",
    "bootstrap_percentile": "Percentile bootstrap",
    "bootstrap_basic": "Basic bootstrap",
    "smoothed_percentile": "Smoothed percentile",
    "bootstrap_bca_exact_law": "BCa, exact bootstrap law",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_path(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    return tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary_name = atomic_path(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise ValueError(f"Refusing to write empty CSV: {path}")
    descriptor, temporary_name = atomic_path(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
            writer.writeheader()
            writer.writerows(materialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_text(path: Path, text: str) -> None:
    descriptor, temporary_name = atomic_path(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def load_reference() -> Any:
    specification = importlib.util.spec_from_file_location(
        "ara_fixed_risk_reference", REFERENCE_PATH
    )
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import canonical reference: {REFERENCE_PATH}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def exact_law_bca_endpoint(
    reference: Any,
    n: int,
    k: int,
    alpha: float,
) -> float:
    """BCa endpoint with the conditional bootstrap law enumerated exactly.

    The boundary fallback is deliberately identical to the canonical
    finite-resample implementation.  For nondegenerate Bernoulli samples,
    the bias probability and final quantile use the exact Binomial(n,k/n)
    law, removing algorithmic Monte Carlo randomness.
    """

    acceleration = reference.jackknife_acceleration(k, n)
    if acceleration is None:
        return 1.0
    bootstrap_pmf = reference.binomial_pmf(n, k / n)
    strict_less_probability = float(bootstrap_pmf[:k].sum())
    if not 0.0 < strict_less_probability < 1.0:
        return 1.0
    normal = NormalDist()
    z0 = normal.inv_cdf(strict_less_probability)
    z_alpha = normal.inv_cdf(1.0 - alpha)
    denominator = 1.0 - acceleration * (z0 + z_alpha)
    if not math.isfinite(denominator) or abs(denominator) <= 1e-14:
        return 1.0
    adjusted_probability = normal.cdf(
        z0 + (z0 + z_alpha) / denominator
    )
    if not math.isfinite(adjusted_probability):
        return 1.0
    adjusted_probability = min(1.0, max(0.0, adjusted_probability))
    return (
        reference.discrete_binomial_quantile(
            n, k / n, adjusted_probability
        )
        / n
    )


def endpoint_vector(
    reference: Any,
    method: str,
    n: int,
    alpha: float,
) -> np.ndarray:
    if method == "bootstrap_bca_exact_law":
        values = [
            exact_law_bca_endpoint(reference, n, k, alpha)
            for k in range(n + 1)
        ]
    else:
        values = [
            reference.deterministic_endpoint(method, n, k, alpha)
            for k in range(n + 1)
        ]
    endpoints = np.asarray(values, dtype=np.float64)
    if not np.isfinite(endpoints).all():
        raise AssertionError(f"Nonfinite endpoint for {method}, n={n}, alpha={alpha}")
    if np.any((endpoints < 0.0) | (endpoints > 1.0)):
        raise AssertionError(f"Endpoint outside [0,1] for {method}, n={n}")
    return endpoints


def finite_bca_endpoint_vector(
    reference: Any,
    n: int,
    alpha: float,
    seed: int,
) -> np.ndarray:
    output = np.empty(n + 1, dtype=np.float64)
    for k in range(n + 1):
        counts, less, unique, acceleration, reason = (
            reference.bca_resample_counts(n, k, seed)
        )
        result = reference.bca_endpoint_from_counts(
            counts,
            less,
            unique,
            acceleration,
            reason,
            n,
            alpha,
        )
        output[k] = float(result["upper"])
    if not np.isfinite(output).all():
        raise AssertionError(f"Nonfinite finite-BCa endpoint for n={n}, seed={seed}")
    return output


def _boundary_excluding_zero_pattern(endpoints: np.ndarray) -> bool:
    return (
        len(endpoints) >= 2
        and endpoints[0] >= RISK_MAX
        and np.all(np.diff(endpoints[1:]) >= -1e-12)
    )


def coverage_on_grid(n: int, endpoints: np.ndarray) -> np.ndarray:
    """Exact Binomial coverage on the declared dense risk grid."""

    if np.all(np.diff(endpoints) >= -1e-12):
        first_covered = np.searchsorted(endpoints, RISK_GRID, side="left")
        return binom.sf(first_covered - 1, n, RISK_GRID)
    if _boundary_excluding_zero_pattern(endpoints):
        first_positive_covered = (
            np.searchsorted(endpoints[1:], RISK_GRID, side="left") + 1
        )
        return (
            binom.pmf(0, n, RISK_GRID)
            + binom.sf(first_positive_covered - 1, n, RISK_GRID)
        )
    support = np.arange(n + 1)
    probabilities = binom.pmf(support[None, :], n, RISK_GRID[:, None])
    return (
        probabilities
        * (endpoints[None, :] >= RISK_GRID[:, None])
    ).sum(axis=1)


def _middle_mass(n: int, j: int, p: float) -> float:
    if j < 1:
        return 0.0
    return float(binom.cdf(j, n, p) - binom.pmf(0, n, p))


def exact_worst_case(
    n: int,
    endpoints: np.ndarray,
    alpha: float,
) -> dict[str, Any]:
    """Find the coverage infimum over the declared risk interval.

    For monotone endpoints, noncoverage is a lower Binomial tail and its
    supremum occurs immediately to the right of an endpoint.  The canonical
    BCa boundary fallback covers K=0 while the positive-count endpoints are
    monotone; there the uncovered event is 1<=K<=j.  Its derivative has one
    interior root, which is checked in each endpoint interval.  A dense exact
    Binomial fallback is retained for any unanticipated endpoint pattern.
    """

    tolerance = 1e-12
    candidates: list[tuple[float, float, str]] = []
    if np.all(np.diff(endpoints) >= -tolerance):
        initial_j = int(np.searchsorted(endpoints, RISK_MIN, side="left") - 1)
        initial_mass = (
            0.0
            if initial_j < 0
            else float(binom.cdf(initial_j, n, RISK_MIN))
        )
        candidates.append((initial_mass, RISK_MIN, "risk_interval_left"))
        unique_values = np.unique(endpoints)
        for value in unique_values:
            p = float(value)
            if p < RISK_MIN - tolerance or p >= RISK_MAX - tolerance:
                continue
            j = int(np.searchsorted(endpoints, p, side="right") - 1)
            mass = float(binom.cdf(j, n, p))
            candidates.append((mass, p, "endpoint_right_limit"))
        pattern = "monotone_lower_tail"
    elif _boundary_excluding_zero_pattern(endpoints):
        positive = endpoints[1:]
        boundaries = [
            float(value)
            for value in np.unique(positive)
            if RISK_MIN - tolerance <= value < RISK_MAX - tolerance
        ]
        interval_starts = [RISK_MIN] + [
            max(RISK_MIN, value) for value in boundaries
        ]
        interval_starts = sorted(set(interval_starts))
        for start_index, low in enumerate(interval_starts):
            just_right = low > RISK_MIN + tolerance
            probe = np.nextafter(low, math.inf) if just_right else low
            if probe > RISK_MAX:
                continue
            j = int(np.searchsorted(positive, probe, side="left"))
            if j < 1:
                candidates.append((0.0, low, "empty_middle_interval"))
                continue
            later_boundaries = [value for value in boundaries if value > low + tolerance]
            high = min(later_boundaries[0], RISK_MAX) if later_boundaries else RISK_MAX
            combination = math.comb(n - 1, j)
            root = 1.0 / (1.0 + combination ** (1.0 / j))
            maximizing_p = min(high, max(low, root))
            candidates.append(
                (
                    _middle_mass(n, j, maximizing_p),
                    maximizing_p,
                    "bca_middle_mass_interval",
                )
            )
        pattern = "covered_zero_plus_monotone_positive_tail"
    else:
        grid_coverage = coverage_on_grid(n, endpoints)
        index = int(np.argmin(grid_coverage))
        candidates.append(
            (
                1.0 - float(grid_coverage[index]),
                float(RISK_GRID[index]),
                "dense_grid_fallback",
            )
        )
        pattern = "nonmonotone_dense_fallback"

    noncoverage, risk, source = max(candidates, key=lambda item: item[0])
    return {
        "coverage_infimum": max(0.0, 1.0 - noncoverage),
        "noncoverage_supremum": min(1.0, noncoverage),
        "signed_excess_miscoverage": noncoverage - alpha,
        "positive_excess_miscoverage": max(0.0, noncoverage - alpha),
        "attaining_risk_or_limit": risk,
        "attainment_type": source,
        "endpoint_pattern": pattern,
    }


def write_latex_table(
    deterministic_rows: list[dict[str, Any]],
    seeded_summary: list[dict[str, Any]],
) -> None:
    aggregate: dict[tuple[str, float], dict[str, Any]] = {}
    for row in deterministic_rows:
        key = (str(row["method"]), float(row["alpha"]))
        current = aggregate.get(key)
        if current is None or float(row["signed_excess_miscoverage"]) > float(
            current["signed_excess_miscoverage"]
        ):
            aggregate[key] = row
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Accepted-count audit over every \(n=1,\ldots,250\) and "
        r"\(p\in[10^{-4},0.20]\). Entries are the exact supremum of excess "
        r"miscoverage over \(n\) and \(p\); BCa uses its exactly enumerated "
        r"conditional bootstrap law rather than a finite Monte Carlo cache.}",
        r"\label{tab:dense-fixed-risk}",
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"Method & \(\alpha=.01\) & worst \(n\) & \(\alpha=.05\) & worst \(n\) \\",
        r"\midrule",
    ]
    for method in DETERMINISTIC_METHODS:
        first = aggregate[(method, 0.01)]
        second = aggregate[(method, 0.05)]
        lines.append(
            f"{METHOD_LABELS[method]} & "
            f"{float(first['signed_excess_miscoverage']):.4f} & "
            f"{int(first['n'])} & "
            f"{float(second['signed_excess_miscoverage']):.4f} & "
            f"{int(second['n'])} \\\\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table*}",
            "",
            r"\begin{table}[t]",
            r"\centering",
            r"\small",
            r"\caption{Finite-\(B\) BCa seed sensitivity on ten prespecified "
            r"accepted counts. ``Integrated'' averages exact conditional "
            r"coverage over 20 independently seeded \(B=10{,}000\) endpoint "
            r"caches before taking the dense-grid worst case.}",
            r"\label{tab:bca-seed-sensitivity}",
            r"\begin{tabular}{lrrr}",
            r"\toprule",
            r"\(\alpha\) & integrated excess & seed median & seed range \\",
            r"\midrule",
        ]
    )
    for row in seeded_summary:
        lines.append(
            f"{float(row['alpha']):.2f} & "
            f"{float(row['integrated_max_excess']):.4f} & "
            f"{float(row['per_seed_max_excess_median']):.4f} & "
            f"[{float(row['per_seed_max_excess_min']):.4f}, "
            f"{float(row['per_seed_max_excess_max']):.4f}] \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}", ""])
    atomic_text(RUN_DIR / "table_dense_fixed_risk.tex", "\n".join(lines))


def main() -> None:
    started = time.time()
    reference = load_reference()
    deterministic_rows: list[dict[str, Any]] = []
    endpoint_hash = hashlib.sha256()
    monotonicity_failures: list[dict[str, Any]] = []

    for n in N_VALUES:
        for alpha in ALPHAS:
            for method in DETERMINISTIC_METHODS:
                endpoints = endpoint_vector(reference, method, n, alpha)
                endpoint_hash.update(method.encode("utf-8"))
                endpoint_hash.update(np.asarray([n, alpha], dtype=np.float64).tobytes())
                endpoint_hash.update(endpoints.tobytes())
                if method != "bootstrap_bca_exact_law":
                    monotone = bool(np.all(np.diff(endpoints) >= -1e-12))
                else:
                    monotone = bool(
                        _boundary_excluding_zero_pattern(endpoints)
                    )
                if not monotone:
                    monotonicity_failures.append(
                        {"method": method, "n": n, "alpha": alpha}
                    )
                worst = exact_worst_case(n, endpoints, alpha)
                deterministic_rows.append(
                    {
                        "method": method,
                        "n": n,
                        "alpha": alpha,
                        "risk_min": RISK_MIN,
                        "risk_max": RISK_MAX,
                        **worst,
                    }
                )
        if n == 1 or n % 25 == 0:
            print(f"[deterministic] completed n={n}/250", flush=True)

    atomic_csv(RUN_DIR / "dense_fixed_risk_results.csv", deterministic_rows)

    seed_rows: list[dict[str, Any]] = []
    integrated_rows: list[dict[str, Any]] = []
    endpoint_comparisons = 0
    endpoint_exact_matches = 0
    endpoint_absolute_differences: list[float] = []
    finite_bca_nonmonotone_rows: list[dict[str, Any]] = []
    for n in SENTINEL_N:
        for alpha in ALPHAS:
            ideal = endpoint_vector(
                reference, "bootstrap_bca_exact_law", n, alpha
            )
            seed_coverages: list[np.ndarray] = []
            for seed in FINITE_BCA_SEEDS:
                endpoints = finite_bca_endpoint_vector(
                    reference, n, alpha, seed
                )
                canonical_pattern = _boundary_excluding_zero_pattern(endpoints)
                if not canonical_pattern:
                    differences = np.diff(endpoints[1:])
                    finite_bca_nonmonotone_rows.append(
                        {
                            "n": n,
                            "alpha": alpha,
                            "seed": seed,
                            "positive_count_monotonicity_violations": int(
                                np.count_nonzero(differences < -1e-12)
                            ),
                            "largest_downward_step": float(
                                min(0.0, np.min(differences))
                            ),
                        }
                    )
                differences = np.abs(endpoints - ideal)
                endpoint_comparisons += int(len(differences))
                endpoint_exact_matches += int(np.count_nonzero(differences == 0.0))
                endpoint_absolute_differences.extend(differences.tolist())
                worst = exact_worst_case(n, endpoints, alpha)
                seed_rows.append(
                    {
                        "n": n,
                        "alpha": alpha,
                        "seed": seed,
                        "positive_count_endpoints_monotone": canonical_pattern,
                        **worst,
                    }
                )
                seed_coverages.append(coverage_on_grid(n, endpoints))
            integrated = np.mean(np.vstack(seed_coverages), axis=0)
            index = int(np.argmin(integrated))
            integrated_rows.append(
                {
                    "n": n,
                    "alpha": alpha,
                    "seed_count": len(FINITE_BCA_SEEDS),
                    "bca_resamples": int(reference.BCA_RESAMPLES),
                    "grid_step": GRID_STEP,
                    "coverage_minimum": float(integrated[index]),
                    "integrated_excess_miscoverage": max(
                        0.0, 1.0 - float(integrated[index]) - alpha
                    ),
                    "attaining_grid_risk": float(RISK_GRID[index]),
                }
            )
        print(f"[finite-bca] completed n={n}", flush=True)

    atomic_csv(RUN_DIR / "bca_seed_worst_cases.csv", seed_rows)
    atomic_csv(RUN_DIR / "bca_seed_integrated_grid.csv", integrated_rows)
    if finite_bca_nonmonotone_rows:
        atomic_csv(
            RUN_DIR / "bca_seed_nonmonotonicity.csv",
            finite_bca_nonmonotone_rows,
        )

    seeded_summary: list[dict[str, Any]] = []
    for alpha in ALPHAS:
        alpha_seed_rows = [
            row for row in seed_rows if float(row["alpha"]) == alpha
        ]
        per_seed_maxima = []
        for seed in FINITE_BCA_SEEDS:
            per_seed_maxima.append(
                max(
                    float(row["positive_excess_miscoverage"])
                    for row in alpha_seed_rows
                    if int(row["seed"]) == seed
                )
            )
        alpha_integrated = [
            row for row in integrated_rows if float(row["alpha"]) == alpha
        ]
        seeded_summary.append(
            {
                "alpha": alpha,
                "integrated_max_excess": max(
                    float(row["integrated_excess_miscoverage"])
                    for row in alpha_integrated
                ),
                "integrated_worst_n": int(
                    max(
                        alpha_integrated,
                        key=lambda row: float(
                            row["integrated_excess_miscoverage"]
                        ),
                    )["n"]
                ),
                "per_seed_max_excess_min": float(np.min(per_seed_maxima)),
                "per_seed_max_excess_median": float(np.median(per_seed_maxima)),
                "per_seed_max_excess_max": float(np.max(per_seed_maxima)),
            }
        )

    method_summary: list[dict[str, Any]] = []
    for method in DETERMINISTIC_METHODS:
        for alpha in ALPHAS:
            subset = [
                row
                for row in deterministic_rows
                if row["method"] == method and float(row["alpha"]) == alpha
            ]
            worst = max(
                subset,
                key=lambda row: float(row["signed_excess_miscoverage"]),
            )
            method_summary.append(
                {
                    "method": method,
                    "alpha": alpha,
                    "worst_n": int(worst["n"]),
                    "worst_risk_or_limit": float(
                        worst["attaining_risk_or_limit"]
                    ),
                    "maximum_signed_excess_miscoverage": float(
                        worst["signed_excess_miscoverage"]
                    ),
                    "maximum_positive_excess_miscoverage": float(
                        worst["positive_excess_miscoverage"]
                    ),
                    "accepted_counts_with_positive_excess": sum(
                        float(row["signed_excess_miscoverage"]) > 1e-12
                        for row in subset
                    ),
                }
            )
    atomic_csv(RUN_DIR / "dense_fixed_risk_summary.csv", method_summary)
    write_latex_table(deterministic_rows, seeded_summary)

    absolute = np.asarray(endpoint_absolute_differences, dtype=np.float64)
    results = {
        "schema_version": "ara.dense_fixed_risk_audit.v1",
        "status": "completed",
        "created_at_utc": utc_now(),
        "scope": {
            "accepted_counts": [min(N_VALUES), max(N_VALUES)],
            "accepted_count_count": len(N_VALUES),
            "risk_interval": [RISK_MIN, RISK_MAX],
            "alphas": list(ALPHAS),
            "deterministic_method_count": len(DETERMINISTIC_METHODS),
            "exact_worst_case_search": True,
            "bca_exact_law_definition": (
                "Conditional Binomial(n,k/n) bootstrap law enumerated exactly; "
                "canonical conservative boundary fallback retained."
            ),
        },
        "method_summary": method_summary,
        "finite_bca_seed_sensitivity": {
            "accepted_counts": list(SENTINEL_N),
            "seeds": list(FINITE_BCA_SEEDS),
            "seed_count": len(FINITE_BCA_SEEDS),
            "resamples_per_endpoint": int(reference.BCA_RESAMPLES),
            "integrated_coverage_grid": {
                "risk_min": RISK_MIN,
                "risk_max": RISK_MAX,
                "step": GRID_STEP,
                "point_count": int(len(RISK_GRID)),
            },
            "summary": seeded_summary,
            "endpoint_comparisons_to_exact_law": endpoint_comparisons,
            "endpoint_exact_match_fraction": (
                endpoint_exact_matches / endpoint_comparisons
            ),
            "endpoint_absolute_difference_median": float(np.median(absolute)),
            "endpoint_absolute_difference_p95": float(
                np.quantile(absolute, 0.95)
            ),
            "endpoint_absolute_difference_max": float(np.max(absolute)),
            "nonmonotone_seed_n_alpha_count": len(
                finite_bca_nonmonotone_rows
            ),
            "nonmonotone_endpoint_details": finite_bca_nonmonotone_rows,
        },
        "validation": {
            "unexpected_endpoint_pattern_count": len(monotonicity_failures),
            "unexpected_endpoint_patterns": monotonicity_failures,
            "all_results_finite": all(
                math.isfinite(float(row["coverage_infimum"]))
                for row in deterministic_rows + seed_rows
            ),
            "clopper_pearson_has_no_positive_excess": all(
                float(row["positive_excess_miscoverage"]) <= 1e-12
                for row in deterministic_rows
                if row["method"] == "clopper_pearson"
            ),
        },
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "canonical_reference_path": str(
                REFERENCE_PATH.relative_to(PROJECT_ROOT)
            ),
            "canonical_reference_sha256": sha256_file(REFERENCE_PATH),
            "endpoint_stream_sha256": endpoint_hash.hexdigest(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/dense_fixed_risk_audit_20260725/run.py"
            ),
        },
        "outputs": [
            "dense_fixed_risk_results.csv",
            "dense_fixed_risk_summary.csv",
            "bca_seed_worst_cases.csv",
            "bca_seed_integrated_grid.csv",
            "bca_seed_nonmonotonicity.csv",
            "table_dense_fixed_risk.tex",
        ],
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(
        f"[done] rows={len(deterministic_rows)} "
        f"seed_rows={len(seed_rows)} runtime={time.time() - started:.1f}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
