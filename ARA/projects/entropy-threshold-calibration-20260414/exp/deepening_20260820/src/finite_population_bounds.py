#!/usr/bin/env python3
"""Exact finite-population one-sided bounds used for Route B prototyping."""

from __future__ import annotations

import argparse
import math


def hypergeom_pmf(x: int, population: int, successes: int, draws: int) -> float:
    """P(X=x) for sampling ``draws`` items without replacement."""
    if not (0 <= successes <= population and 0 <= draws <= population):
        raise ValueError("infeasible hypergeometric parameters")
    lower = max(0, draws - (population - successes))
    upper = min(draws, successes)
    if not lower <= x <= upper:
        return 0.0
    return (
        math.comb(successes, x)
        * math.comb(population - successes, draws - x)
        / math.comb(population, draws)
    )


def hypergeom_cdf(x: int, population: int, successes: int, draws: int) -> float:
    upper = min(x, draws, successes)
    lower = max(0, draws - (population - successes))
    if upper < lower:
        return 0.0
    return math.fsum(
        hypergeom_pmf(value, population, successes, draws)
        for value in range(lower, upper + 1)
    )


def upper_success_count(
    observed: int, population: int, draws: int, alpha: float
) -> int:
    """Exact nonrandomized (1-alpha) upper bound on population successes."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must lie strictly between zero and one")
    if not 0 <= observed <= draws <= population:
        raise ValueError("observed/draws/population are infeasible")
    feasible_min = observed
    feasible_max = population - (draws - observed)
    accepted = [
        successes
        for successes in range(feasible_min, feasible_max + 1)
        if hypergeom_cdf(observed, population, successes, draws) >= alpha
    ]
    return max(accepted, default=feasible_min)


def exhaustive_coverage_check(max_population: int, alpha: float) -> dict:
    """Enumerate small finite populations and verify one-sided coverage."""
    worst_failure_probability = 0.0
    worst_case: dict[str, int | float] | None = None
    states = 0
    for population in range(1, max_population + 1):
        for draws in range(1, population + 1):
            for successes in range(population + 1):
                failure_probability = 0.0
                lower = max(0, draws - (population - successes))
                upper = min(draws, successes)
                for observed in range(lower, upper + 1):
                    bound = upper_success_count(observed, population, draws, alpha)
                    if bound < successes:
                        failure_probability += hypergeom_pmf(
                            observed, population, successes, draws
                        )
                states += 1
                if failure_probability > worst_failure_probability:
                    worst_failure_probability = failure_probability
                    worst_case = {
                        "population": population,
                        "draws": draws,
                        "successes": successes,
                        "failure_probability": failure_probability,
                    }
    return {
        "states_checked": states,
        "max_population": max_population,
        "alpha": alpha,
        "worst_failure_probability": worst_failure_probability,
        "worst_case": worst_case,
        "valid": worst_failure_probability <= alpha + 1e-12,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-population", type=int, default=35)
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args()
    result = exhaustive_coverage_check(args.max_population, args.alpha)
    print(result)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
