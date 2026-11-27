"""Deterministic finite-state audit of the strict-null threshold search.

The score bin is uniform on 21 bins and is independent of a Bernoulli error
with probability 0.1005.  Conditioning independent Poisson category counts
on their total being 250 recovers the exact 42-cell multinomial law used by
the Monte Carlo audit.  We propagate the two-dimensional cumulative
(correct, error) state across score bins and delete a state as soon as its
exact lower-tail binomial p-value crosses the relevant boundary.

The binomial rejection boundary is determined with integer arithmetic.
The remaining state probabilities are evaluated independently with IEEE
binary64 and NumPy long double.  Poisson kernels are truncated only after
their omitted mass is below 1e-35 per category and bin; the reported union
bound conditions this omission on the fixed total of 250.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from pathlib import Path
from typing import Any

import mpmath
import numpy as np


RUN_DIR = Path(__file__).resolve().parent
CALIBRATION_SIZE = 250
THRESHOLD_COUNT = 21
TRUE_RISK_NUMERATOR = 201
TRUE_RISK_DENOMINATOR = 2000
TARGET_RISK_NUMERATOR = 1
TARGET_RISK_DENOMINATOR = 10
NOMINAL_ALPHA_DENOMINATOR = 20
BONFERRONI_ALPHA_DENOMINATOR = (
    NOMINAL_ALPHA_DENOMINATOR * THRESHOLD_COUNT
)
CORRECT_KERNEL_CUTOFF = 72
ERROR_KERNEL_CUTOFF = 33


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def exact_rejection_boundaries(alpha_denominator: int) -> list[int]:
    """Return max k with P_{Bin(n,0.1)}(K <= k) <= 1/alpha_denominator."""

    boundaries = [-1]
    for accepted in range(1, CALIBRATION_SIZE + 1):
        denominator = TARGET_RISK_DENOMINATOR**accepted
        cumulative_numerator = 0
        boundary = -1
        for errors in range(accepted + 1):
            cumulative_numerator += (
                math.comb(accepted, errors)
                * TARGET_RISK_NUMERATOR**errors
                * (TARGET_RISK_DENOMINATOR - TARGET_RISK_NUMERATOR)
                ** (accepted - errors)
            )
            if alpha_denominator * cumulative_numerator <= denominator:
                boundary = errors
            else:
                break
        boundaries.append(boundary)
    return boundaries


def poisson_kernel(
    mean: np.floating[Any], cutoff: int, dtype: type[np.floating[Any]]
) -> np.ndarray:
    values = np.empty(cutoff + 1, dtype=dtype)
    values[0] = np.exp(-mean)
    for index in range(cutoff):
        values[index + 1] = values[index] * mean / dtype(index + 1)
    return values


def poisson_tail(mean: mpmath.mpf, cutoff: int) -> mpmath.mpf:
    term = mpmath.exp(-mean)
    total = term
    for index in range(cutoff):
        term *= mean / (index + 1)
        total += term
    return 1 - total


def finite_state_crossing_probability(
    alpha_denominator: int, dtype: type[np.floating[Any]]
) -> np.floating[Any]:
    boundaries = exact_rejection_boundaries(alpha_denominator)
    risk = dtype(TRUE_RISK_NUMERATOR) / dtype(TRUE_RISK_DENOMINATOR)
    state = np.zeros(
        (CALIBRATION_SIZE + 1, CALIBRATION_SIZE + 1), dtype=dtype
    )
    state[0, 0] = dtype(1)
    correct_kernel = poisson_kernel(
        dtype(CALIBRATION_SIZE) * (dtype(1) - risk) / dtype(THRESHOLD_COUNT),
        CORRECT_KERNEL_CUTOFF,
        dtype,
    )
    error_kernel = poisson_kernel(
        dtype(CALIBRATION_SIZE) * risk / dtype(THRESHOLD_COUNT),
        ERROR_KERNEL_CUTOFF,
        dtype,
    )
    indices = np.arange(CALIBRATION_SIZE + 1)
    feasible = indices[:, None] + indices[None, :] <= CALIBRATION_SIZE

    for _ in range(THRESHOLD_COUNT):
        after_correct = np.zeros_like(state)
        for increment, probability in enumerate(correct_kernel):
            after_correct[increment:, :] += (
                probability * state[: CALIBRATION_SIZE + 1 - increment, :]
            )
        after_correct[~feasible] = dtype(0)

        after_error = np.zeros_like(state)
        for increment, probability in enumerate(error_kernel):
            after_error[:, increment:] += (
                probability
                * after_correct[:, : CALIBRATION_SIZE + 1 - increment]
            )
        after_error[~feasible] = dtype(0)

        for accepted, boundary in enumerate(boundaries):
            for errors in range(boundary + 1):
                after_error[accepted - errors, errors] = dtype(0)
        state = after_error

    poisson_total_probability = dtype(
        math.exp(
            -CALIBRATION_SIZE
            + CALIBRATION_SIZE * math.log(CALIBRATION_SIZE)
            - math.lgamma(CALIBRATION_SIZE + 1)
        )
    )
    survival = (
        np.sum(
            np.asarray(
                [
                    state[CALIBRATION_SIZE - errors, errors]
                    for errors in range(CALIBRATION_SIZE + 1)
                ],
                dtype=dtype,
            ),
            dtype=dtype,
        )
        / poisson_total_probability
    )
    return dtype(1) - survival


def exact_fixed_threshold_probability(accepted_bin_count: int) -> tuple[int, int]:
    """Return an exact rational numerator/denominator for one fixed test."""

    if not 1 <= accepted_bin_count <= THRESHOLD_COUNT:
        raise ValueError("accepted_bin_count is outside the fixed family")
    boundaries = exact_rejection_boundaries(NOMINAL_ALPHA_DENOMINATOR)
    error_weight = accepted_bin_count * TRUE_RISK_NUMERATOR
    correct_weight = accepted_bin_count * (
        TRUE_RISK_DENOMINATOR - TRUE_RISK_NUMERATOR
    )
    rejected_weight = (THRESHOLD_COUNT - accepted_bin_count) * TRUE_RISK_DENOMINATOR
    denominator = (THRESHOLD_COUNT * TRUE_RISK_DENOMINATOR) ** CALIBRATION_SIZE
    numerator = 0
    factorial_n = math.factorial(CALIBRATION_SIZE)
    for accepted in range(1, CALIBRATION_SIZE + 1):
        for errors in range(boundaries[accepted] + 1):
            correct = accepted - errors
            rejected = CALIBRATION_SIZE - accepted
            multinomial = factorial_n // (
                math.factorial(errors)
                * math.factorial(correct)
                * math.factorial(rejected)
            )
            numerator += (
                multinomial
                * error_weight**errors
                * correct_weight**correct
                * rejected_weight**rejected
            )
    divisor = math.gcd(numerator, denominator)
    return numerator // divisor, denominator // divisor


def decimal_ratio(numerator: int, denominator: int) -> str:
    mpmath.mp.dps = 80
    return mpmath.nstr(mpmath.mpf(numerator) / denominator, 22)


def main() -> None:
    mpmath.mp.dps = 80
    binary64_uncorrected = finite_state_crossing_probability(
        NOMINAL_ALPHA_DENOMINATOR, np.float64
    )
    longdouble_uncorrected = finite_state_crossing_probability(
        NOMINAL_ALPHA_DENOMINATOR, np.longdouble
    )
    binary64_bonferroni = finite_state_crossing_probability(
        BONFERRONI_ALPHA_DENOMINATOR, np.float64
    )
    longdouble_bonferroni = finite_state_crossing_probability(
        BONFERRONI_ALPHA_DENOMINATOR, np.longdouble
    )

    fixed_probabilities: list[dict[str, Any]] = []
    for accepted_bins in range(1, THRESHOLD_COUNT + 1):
        numerator, denominator = exact_fixed_threshold_probability(accepted_bins)
        fixed_probabilities.append(
            {
                "accepted_bin_count": accepted_bins,
                "threshold": f"{THRESHOLD_COUNT - accepted_bins}/{THRESHOLD_COUNT}",
                "probability": decimal_ratio(numerator, denominator),
                "exact_rational_numerator": str(numerator),
                "exact_rational_denominator": str(denominator),
            }
        )
    maximum_fixed = max(
        fixed_probabilities, key=lambda item: mpmath.mpf(item["probability"])
    )

    correct_mean = (
        mpmath.mpf(CALIBRATION_SIZE)
        * (1 - mpmath.mpf(TRUE_RISK_NUMERATOR) / TRUE_RISK_DENOMINATOR)
        / THRESHOLD_COUNT
    )
    error_mean = (
        mpmath.mpf(CALIBRATION_SIZE)
        * mpmath.mpf(TRUE_RISK_NUMERATOR)
        / TRUE_RISK_DENOMINATOR
        / THRESHOLD_COUNT
    )
    correct_tail = poisson_tail(correct_mean, CORRECT_KERNEL_CUTOFF)
    error_tail = poisson_tail(error_mean, ERROR_KERNEL_CUTOFF)
    poisson_total = mpmath.exp(-CALIBRATION_SIZE) * (
        mpmath.mpf(CALIBRATION_SIZE) ** CALIBRATION_SIZE
    ) / mpmath.factorial(CALIBRATION_SIZE)
    conditional_truncation_union_bound = (
        THRESHOLD_COUNT * (correct_tail + error_tail) / poisson_total
    )

    result = {
        "schema_version": "ara.strict_null_finite_state.v1",
        "mechanism": {
            "calibration_size": CALIBRATION_SIZE,
            "threshold_count": THRESHOLD_COUNT,
            "score_bin_mass": "1/21",
            "target_risk": "1/10",
            "true_risk": "201/2000",
            "nominal_alpha": "1/20",
        },
        "method": {
            "description": "Poissonized two-dimensional finite-state boundary crossing conditioned on total count",
            "binomial_boundaries": "exact integer arithmetic",
            "probability_arithmetic": ["IEEE binary64", "NumPy long double"],
            "correct_kernel_cutoff": CORRECT_KERNEL_CUTOFF,
            "error_kernel_cutoff": ERROR_KERNEL_CUTOFF,
            "conditional_truncation_union_bound": mpmath.nstr(
                conditional_truncation_union_bound, 8
            ),
        },
        "results": {
            "uncorrected_search_probability_binary64": format(
                float(binary64_uncorrected), ".17g"
            ),
            "uncorrected_search_probability_longdouble": np.format_float_scientific(
                longdouble_uncorrected, precision=18, unique=False, trim="k"
            ),
            "uncorrected_precision_difference": mpmath.nstr(
                abs(
                    mpmath.mpf(str(binary64_uncorrected))
                    - mpmath.mpf(str(longdouble_uncorrected))
                ),
                8,
            ),
            "bonferroni_holm_probability_binary64": format(
                float(binary64_bonferroni), ".17g"
            ),
            "bonferroni_holm_probability_longdouble": np.format_float_scientific(
                longdouble_bonferroni, precision=18, unique=False, trim="k"
            ),
            "maximum_fixed_threshold": maximum_fixed,
            "high_to_low_fixed_sequence_first_gate": fixed_probabilities[0],
            "all_fixed_thresholds": fixed_probabilities,
        },
        "interpretation": [
            "Under the strict null, the uncorrected search probability exceeds 0.05 without Monte Carlo error.",
            "When all nulls are true, Holm and Bonferroni have the same any-rejection event at the first alpha/21 cutoff.",
            "The high-to-low fixed sequence can reject only if its first, one-bin gate rejects.",
            "This calculation is specific to the declared finite mechanism and is not a universal adaptive-risk theorem.",
        ],
        "runtime": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "longdouble_mantissa_bits": int(np.finfo(np.longdouble).nmant),
        },
        "command": "python exp/strict_null_finite_state_20260806/run.py",
    }

    results_path = RUN_DIR / "results.json"
    results_path.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    table = (
        "\\begin{tabular}{lrr}\\toprule\n"
        "Procedure & Deterministic probability & Monte Carlo estimate \\\\\n"
        "\\midrule\n"
        f"Uncorrected search & {float(longdouble_uncorrected):.8f} & 0.13341650 \\\\\n"
        f"Bonferroni / Holm & {float(longdouble_bonferroni):.8f} & 0.00744000 \\\\\n"
        f"Largest fixed threshold & {float(mpmath.mpf(maximum_fixed['probability'])):.8f} & 0.03775400 \\\\\n"
        f"High-to-low first gate & {float(mpmath.mpf(fixed_probabilities[0]['probability'])):.9f} & 0.00000050 \\\\\n"
        "\\bottomrule\\end{tabular}\n"
    )
    (RUN_DIR / "table_strict_null_deterministic.tex").write_text(
        table, encoding="utf-8"
    )
    result["artifacts"] = {
        "run_py_sha256": sha256_file(Path(__file__)),
        "results_json_sha256_before_artifact_field": sha256_file(results_path),
        "table_sha256": sha256_file(RUN_DIR / "table_strict_null_deterministic.tex"),
    }
    results_path.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
