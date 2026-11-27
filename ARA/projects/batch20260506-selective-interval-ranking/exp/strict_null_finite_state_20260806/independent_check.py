"""Independent full-kernel FFT check of the finite-state calculation."""

from __future__ import annotations

import json
import math
import platform
from pathlib import Path

import numpy as np
import scipy
from scipy.signal import fftconvolve


RUN_DIR = Path(__file__).resolve().parent
N = 250
M = 21
P = 0.1005


def rejection_boundaries(alpha_denominator: int) -> list[int]:
    values = [-1]
    for accepted in range(1, N + 1):
        denominator = 10**accepted
        cumulative = 0
        boundary = -1
        for errors in range(accepted + 1):
            cumulative += math.comb(accepted, errors) * 9 ** (accepted - errors)
            if alpha_denominator * cumulative <= denominator:
                boundary = errors
            else:
                break
        values.append(boundary)
    return values


def full_poisson_kernel(mean: float) -> np.ndarray:
    values = np.empty(N + 1, dtype=np.float64)
    values[0] = math.exp(-mean)
    for index in range(N):
        values[index + 1] = values[index] * mean / (index + 1)
    return values


def crossing_probability(alpha_denominator: int) -> float:
    kernel = np.outer(
        full_poisson_kernel(N * (1 - P) / M),
        full_poisson_kernel(N * P / M),
    )
    state = np.zeros((N + 1, N + 1), dtype=np.float64)
    state[0, 0] = 1.0
    indices = np.arange(N + 1)
    feasible = indices[:, None] + indices[None, :] <= N
    boundaries = rejection_boundaries(alpha_denominator)
    for _ in range(M):
        state = fftconvolve(state, kernel, mode="full")[: N + 1, : N + 1]
        state = np.maximum(state, 0.0)
        state[~feasible] = 0.0
        for accepted, boundary in enumerate(boundaries):
            for errors in range(boundary + 1):
                state[accepted - errors, errors] = 0.0
    poisson_total = math.exp(-N + N * math.log(N) - math.lgamma(N + 1))
    survival = sum(state[N - errors, errors] for errors in range(N + 1))
    return 1.0 - survival / poisson_total


def main() -> None:
    primary = json.loads((RUN_DIR / "results.json").read_text(encoding="utf-8"))
    expected_uncorrected = float(
        primary["results"]["uncorrected_search_probability_longdouble"]
    )
    expected_bonferroni = float(
        primary["results"]["bonferroni_holm_probability_longdouble"]
    )
    uncorrected = crossing_probability(20)
    bonferroni = crossing_probability(420)
    uncorrected_difference = abs(uncorrected - expected_uncorrected)
    bonferroni_difference = abs(bonferroni - expected_bonferroni)
    if max(uncorrected_difference, bonferroni_difference) >= 1e-12:
        raise RuntimeError("Independent FFT and primary finite-state results disagree")
    output = {
        "schema_version": "ara.strict_null_finite_state_independent_check.v1",
        "method": "full Poisson kernels with two-dimensional FFT convolution",
        "uncorrected_search_probability": format(uncorrected, ".17g"),
        "bonferroni_holm_probability": format(bonferroni, ".17g"),
        "uncorrected_difference_from_primary": format(
            uncorrected_difference, ".17g"
        ),
        "bonferroni_difference_from_primary": format(
            bonferroni_difference, ".17g"
        ),
        "tolerance": "1e-12",
        "status": "PASS",
        "runtime": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
        },
        "command": "python exp/strict_null_finite_state_20260806/independent_check.py",
    }
    (RUN_DIR / "independent_check.json").write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
