#!/usr/bin/env python3
"""Exact finite-pool selective-risk certification and exhaustive verification."""

from __future__ import annotations

import argparse
import functools
import itertools
import json
import math
from dataclasses import dataclass

from scipy.stats import beta, hypergeom


@functools.lru_cache(maxsize=None)
def exact_hypergeom_cdf(
    errors: int, accepted_pool: int, pool_errors: int, accepted_audited: int
) -> float:
    return float(
        hypergeom.cdf(errors, accepted_pool, pool_errors, accepted_audited)
    )


def exact_upper_error_count(
    errors: int, accepted_audited: int, accepted_pool: int, alpha: float
) -> int:
    """Nonrandomized one-sided upper bound for errors in an accepted pool."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must lie in (0,1)")
    if accepted_pool <= 0 or not 0 <= errors <= accepted_audited <= accepted_pool:
        raise ValueError("infeasible observed counts")
    lower = errors
    upper = accepted_pool - (accepted_audited - errors)
    best = lower
    while lower <= upper:
        candidate = (lower + upper) // 2
        probability = exact_hypergeom_cdf(
            errors, accepted_pool, candidate, accepted_audited
        )
        if probability >= alpha:
            best = candidate
            lower = candidate + 1
        else:
            upper = candidate - 1
    return best


def unsafe_risk_p_value(
    errors: int,
    accepted_audited: int,
    accepted_pool: int,
    risk_target: float,
) -> float:
    """Exact lower-tail p-value for H0: accepted-pool risk exceeds target."""
    if not 0.0 <= risk_target < 1.0:
        raise ValueError("risk_target must lie in [0,1)")
    if accepted_pool <= 0 or not 0 <= errors <= accepted_audited <= accepted_pool:
        raise ValueError("infeasible observed counts")
    first_unsafe = math.floor(risk_target * accepted_pool) + 1
    feasible_min = max(first_unsafe, errors)
    feasible_max = accepted_pool - (accepted_audited - errors)
    if feasible_min > feasible_max:
        return 0.0
    return exact_hypergeom_cdf(
        errors, accepted_pool, feasible_min, accepted_audited
    )


def holm_rejections(p_values: list[float], alpha: float) -> list[int]:
    """Return rejected indices under strict, arbitrary-dependence Holm testing."""
    ordered = sorted(range(len(p_values)), key=lambda index: (p_values[index], index))
    rejected = []
    for rank, index in enumerate(ordered):
        if p_values[index] < alpha / (len(p_values) - rank):
            rejected.append(index)
        else:
            break
    return rejected


@dataclass(frozen=True)
class ThresholdAudit:
    accepted_pool: int
    accepted_audited: int
    observed_errors: int


def select_bonferroni(
    audits: list[ThresholdAudit], risk_target: float, alpha: float
) -> int | None:
    """Select the largest certified accepted set using simultaneous bounds."""
    if not audits:
        return None
    per_threshold_alpha = alpha / len(audits)
    certified = []
    for index, row in enumerate(audits):
        if row.accepted_pool <= 0:
            continue
        upper = exact_upper_error_count(
            row.observed_errors,
            row.accepted_audited,
            row.accepted_pool,
            per_threshold_alpha,
        )
        if upper / row.accepted_pool <= risk_target:
            certified.append(index)
    return max(certified, key=lambda index: audits[index].accepted_pool, default=None)


def select_holm(
    audits: list[ThresholdAudit], risk_target: float, alpha: float
) -> int | None:
    """Select the largest accepted set among exact Holm-certified thresholds."""
    if not audits:
        return None
    p_values = [
        unsafe_risk_p_value(
            row.observed_errors,
            row.accepted_audited,
            row.accepted_pool,
            risk_target,
        )
        for row in audits
    ]
    rejected = holm_rejections(p_values, alpha)
    return max(rejected, key=lambda index: audits[index].accepted_pool, default=None)


def select_fixed_sequence(
    audits: list[ThresholdAudit], risk_target: float, alpha: float
) -> int | None:
    """Test a predeclared low-to-high-coverage sequence, stopping at first failure."""
    rejected = []
    for index, row in enumerate(audits):
        p_value = unsafe_risk_p_value(
            row.observed_errors,
            row.accepted_audited,
            row.accepted_pool,
            risk_target,
        )
        if p_value < alpha:
            rejected.append(index)
        else:
            break
    return max(rejected, key=lambda index: audits[index].accepted_pool, default=None)


def prefix_audits(error_vector: tuple[int, ...], sample: tuple[int, ...]) -> list[ThresholdAudit]:
    sampled = set(sample)
    audits = []
    accepted_audited = 0
    observed_errors = 0
    for index, error in enumerate(error_vector):
        if index in sampled:
            accepted_audited += 1
            observed_errors += error
        audits.append(
            ThresholdAudit(
                accepted_pool=index + 1,
                accepted_audited=accepted_audited,
                observed_errors=observed_errors,
            )
        )
    return audits


def exhaustive_selection_check(
    max_population: int, alpha: float, risk_target: float
) -> dict:
    """Enumerate every error arrangement and SRSWOR sample for nested prefixes."""
    methods = {
        "bonferroni": select_bonferroni,
        "holm": select_holm,
    }
    worst = {
        name: {"failure_probability": 0.0, "case": None} for name in methods
    }
    configurations = 0
    samples_checked = 0
    for population in range(1, max_population + 1):
        for draws in range(population + 1):
            samples = list(itertools.combinations(range(population), draws))
            for error_vector in itertools.product((0, 1), repeat=population):
                configurations += 1
                failures = {name: 0 for name in methods}
                prefix_errors = []
                running = 0
                for value in error_vector:
                    running += value
                    prefix_errors.append(running)
                for sample in samples:
                    audits = prefix_audits(error_vector, sample)
                    for name, selector in methods.items():
                        selected = selector(audits, risk_target, alpha)
                        if selected is not None:
                            true_risk = prefix_errors[selected] / (selected + 1)
                            failures[name] += true_risk > risk_target
                    samples_checked += 1
                for name in methods:
                    probability = failures[name] / len(samples)
                    if probability > worst[name]["failure_probability"]:
                        worst[name] = {
                            "failure_probability": probability,
                            "case": {
                                "population": population,
                                "draws": draws,
                                "error_vector": "".join(map(str, error_vector)),
                            },
                        }
    return {
        "status": "pass"
        if all(row["failure_probability"] <= alpha + 1e-12 for row in worst.values())
        else "fail",
        "max_population": max_population,
        "alpha": alpha,
        "risk_target": risk_target,
        "configurations": configurations,
        "audit_samples_checked": samples_checked,
        "worst": worst,
    }


def cross_check_legacy(max_population: int, alpha: float) -> dict:
    """Cross-check the binary-search implementation against exhaustive inversion."""
    checks = 0
    for population in range(1, max_population + 1):
        for draws in range(population + 1):
            for observed in range(draws + 1):
                feasible_max = population - (draws - observed)
                expected = max(
                    successes
                    for successes in range(observed, feasible_max + 1)
                    if exact_hypergeom_cdf(
                        observed, population, successes, draws
                    ) >= alpha
                )
                actual = exact_upper_error_count(
                    observed, draws, population, alpha
                )
                if actual != expected:
                    raise AssertionError(
                        (population, draws, observed, actual, expected)
                    )
                checks += 1
    return {"status": "pass", "checks": checks, "max_population": max_population}


def nonvacuity_table(
    accepted_pool: int, audited_counts: list[int], alpha: float
) -> list[dict]:
    rows = []
    for audited in audited_counts:
        if audited > accepted_pool:
            continue
        for errors in (0, 1, 2):
            if errors > audited:
                continue
            finite_upper = exact_upper_error_count(
                errors, audited, accepted_pool, alpha
            )
            iid_upper = float(beta.ppf(1.0 - alpha, errors + 1, audited - errors))
            rows.append(
                {
                    "accepted_pool": accepted_pool,
                    "accepted_audited": audited,
                    "observed_errors": errors,
                    "finite_pool_upper_error_count": finite_upper,
                    "finite_pool_upper_risk": finite_upper / accepted_pool,
                    "iid_clopper_pearson_upper_risk": iid_upper,
                    "risk_bound_reduction": iid_upper
                    - finite_upper / accepted_pool,
                }
            )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-population", type=int, default=9)
    parser.add_argument("--alpha", type=float, default=0.10)
    parser.add_argument("--risk-target", type=float, default=0.20)
    parser.add_argument("--nonvacuity-pool", type=int, default=1000)
    args = parser.parse_args()
    output = {
        "schema_version": "ara.finite-pool-selective-verification.v1",
        "cross_check": cross_check_legacy(45, args.alpha),
        "exhaustive_selection": exhaustive_selection_check(
            args.max_population, args.alpha, args.risk_target
        ),
        "nonvacuity": nonvacuity_table(
            args.nonvacuity_pool, [25, 50, 100, 200, 500, 900], 0.05
        ),
    }
    print(json.dumps(output, indent=2))
    return 0 if output["exhaustive_selection"]["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
