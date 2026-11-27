#!/usr/bin/env python3
"""Exact optimization and finite falsification for the round-3 #148 audit.

This script treats the published f_4 bounds only as positive pointwise
majorants.  It certifies their exponent envelope, the critical-window
barrier, the refined arithmetic-progression bound, and the fixed-tail
coefficient arithmetic.  Finite scans do not prove any counting theorem.
"""

from __future__ import annotations

import argparse
import json
from fractions import Fraction as Q
from pathlib import Path


PRIMITIVE = {
    "A=N^(3/2)M^(-3/4)": (Q(3, 2), -Q(3, 4)),
    "D=N^(8/5)M^(-1)": (Q(8, 5), -Q(1)),
    "B=N^(4/3)M^(-2/3)": (Q(4, 3), -Q(2, 3)),
    "C=N^(28/17)M^(-8/5)": (Q(28, 17), -Q(8, 5)),
    "E=(N/M)^(5/3)": (Q(5, 3), -Q(5, 3)),
    "R=(N/M)^(28/17)": (Q(28, 17), -Q(28, 17)),
}


def affine(name: str, s: Q) -> Q:
    intercept, slope = PRIMITIVE[name]
    return intercept + slope * s


def complete_majorants(s: Q, include_recovered_family: bool = False) -> dict[str, Q]:
    a = affine("A=N^(3/2)M^(-3/4)", s)
    d = affine("D=N^(8/5)M^(-1)", s)
    b = affine("B=N^(4/3)M^(-2/3)", s)
    c = affine("C=N^(28/17)M^(-8/5)", s)
    e = affine("E=(N/M)^(5/3)", s)
    result = {
        "A": a,
        "D": d,
        "B+C": max(b, c),
        "B+E": max(b, e),
    }
    if include_recovered_family:
        r = affine("R=(N/M)^(28/17)", s)
        result["B+R (recovered delta family)"] = max(b, r)
    return result


def balance_system_certificate() -> dict[str, object]:
    """Solve the three active exponent equations over the rationals."""
    # Equality of A=3/2+theta/4 with the two tail exponents gives
    # delta=1/2+11 theta/4 and delta=9/8-17 theta/16.
    determinant = Q(11, 4) + Q(17, 16)
    assert determinant != 0
    theta = (Q(9, 8) - Q(1, 2)) / determinant
    delta = Q(1, 2) + Q(11, 4) * theta
    exponents = {
        "small_u": Q(3, 2) + theta / 4,
        "large_G": Q(4, 3) + delta / 3 - Q(2, 3) * theta,
        "large_H": (12 - 4 * delta) / 5 - Q(3, 5) * theta,
    }
    assert len(set(exponents.values())) == 1
    c = exponents["small_u"]
    assert (theta, delta, c) == (Q(10, 61), Q(58, 61), Q(94, 61))
    return {
        "equations": [
            "3/2+theta/4 = 4/3+delta/3-2theta/3",
            "3/2+theta/4 = (12-4delta)/5-3theta/5",
        ],
        "equivalent_affine_relations": [
            "delta=1/2+11theta/4",
            "delta=9/8-17theta/16",
        ],
        "nonzero_slope_difference": str(determinant),
        "unique_solution": {
            "theta": str(theta),
            "delta": str(delta),
            "c": str(c),
        },
        "active_exponents_at_solution": {
            name: str(value) for name, value in exponents.items()
        },
    }


def exponent_envelope() -> dict[str, object]:
    candidates = {Q(0), Q(1, 2)}
    names = list(PRIMITIVE)
    for index, first in enumerate(names):
        a, b = PRIMITIVE[first]
        for second in names[index + 1 :]:
            c, d = PRIMITIVE[second]
            if b == d:
                continue
            crossing = (c - a) / (b - d)
            if Q(0) <= crossing <= Q(1, 2):
                candidates.add(crossing)

    def build(include_recovered: bool) -> dict[str, object]:
        rows = []
        for s in sorted(candidates):
            branches = complete_majorants(s, include_recovered)
            pointwise = min(branches.values())
            rows.append(
                {
                    "s": str(s),
                    "pointwise_exponent": str(pointwise),
                    "shell_sum_exponent": str(pointwise + s),
                    "active_complete_majorants": [
                        name
                        for name, value in branches.items()
                        if value == pointwise
                    ],
                }
            )
        best = max(rows, key=lambda row: Q(row["shell_sum_exponent"]))
        critical_s = Q(best["s"])
        critical_pointwise = Q(best["pointwise_exponent"])
        at_critical = {
            name: str(value)
            for name, value in complete_majorants(
                critical_s, include_recovered
            ).items()
        }
        assert all(
            Q(value) >= critical_pointwise for value in at_critical.values()
        )
        return {
            "candidate_breakpoints": rows,
            "unique_maximizer": best,
            "complete_majorants_at_critical_point": at_critical,
            "critical_window_cardinality_exponent": str(critical_s),
            "barrier_exponent": best["shell_sum_exponent"],
        }

    published = build(False)
    recovered = build(True)
    assert Q(published["unique_maximizer"]["s"]) == Q(50, 289)
    assert Q(published["barrier_exponent"]) == Q(446, 289)
    assert Q(recovered["unique_maximizer"]["s"]) == Q(10, 61)
    assert Q(recovered["unique_maximizer"]["pointwise_exponent"]) == Q(84, 61)
    assert Q(recovered["barrier_exponent"]) == Q(94, 61)

    return {
        "domain": "m=1, X=n^2, u in a dyadic shell X^s, 0<=s<=1/2",
        "primitive_affine_exponents": {
            name: [str(pair[0]), str(pair[1])]
            for name, pair in PRIMITIVE.items()
        },
        "published_final_corollaries_only": published,
        "including_recovered_delta_family": recovered,
    }


def symbolic_refinement() -> dict[str, object]:
    solved = balance_system_certificate()["unique_solution"]
    theta = Q(solved["theta"])
    delta = Q(solved["delta"])
    c = Q(solved["c"])

    small_first = Q(3, 2)
    small_density = Q(3, 2) + theta / 4
    g_n_exponent = Q(4, 3) + delta / 3
    h_n_exponent = (12 - 4 * delta) / 5
    large_g_first = g_n_exponent - Q(5, 3) * theta
    large_g_density = g_n_exponent - Q(2, 3) * theta
    large_h_first = h_n_exponent - Q(8, 5) * theta
    large_h_density = h_n_exponent - Q(3, 5) * theta
    large_b_first = Q(4, 3) - Q(2, 3) * theta
    large_b_density_in_x = Q(3, 2)

    assert delta == (16 + theta) / 17
    assert g_n_exponent == Q(302, 183)
    assert h_n_exponent == Q(100, 61)
    assert small_density == large_g_density == large_h_density == c
    assert large_g_first == large_h_first == Q(84, 61)
    assert large_b_first == Q(224, 183)
    assert small_first == large_b_density_in_x == Q(3, 2)
    assert c - Q(3, 2) == Q(5, 122)

    return {
        "theta": str(theta),
        "delta": str(delta),
        "c": str(c),
        "small_AP": {
            "first_point_X_exponent": str(small_first),
            "density_X_exponent_with_factor_1/m": str(small_density),
        },
        "large_G_AP": {
            "term": "N^(4/3+delta/3)M^(-5/3)",
            "N_exponent": str(g_n_exponent),
            "first_point_X_exponent": str(large_g_first),
            "density_X_exponent_with_factor_1/m": str(large_g_density),
        },
        "large_H_AP": {
            "term": "N^((12-4delta)/5)M^(-8/5)",
            "N_exponent": str(h_n_exponent),
            "first_point_X_exponent": str(large_h_first),
            "density_X_exponent_with_factor_1/m": str(large_h_density),
        },
        "large_B_AP": {
            "first_point_X_exponent": str(large_b_first),
            "density_term": "X^(3/2)m^(-5/6)",
        },
        "simplified_anisotropic_bound": (
            "f_5(m,n) << n^epsilon (X^(94/61)/m + X^(3/2))"
        ),
        "large_m_transition": "m >= X^(5/122) implies f_5 << n^epsilon X^(3/2)",
        "anisotropic_factor_does_not_further_lower_uniform_exponent_because": (
            "m=1"
        ),
        "strict_improvement_over_round2": str(Q(446, 289) - c),
        "source_equations": (
            "Elsholtz-Planitzer arXiv:1805.02945 proof of Theorem 2, "
            "equations labelled geometric sum bound consequence and "
            "f4 delta bound, before delta=16/17 is selected"
        ),
    }


def localization_certificate() -> dict[str, str]:
    """Savings outside a multiplicative power window around theta."""
    return {
        "window": "X^(theta-rho) < u <= X^(theta+rho)",
        "low_range_saving": "rho/4",
        "high_recovered_family_saving": "11rho/17",
        "large_B_density_fixed_saving": "5/122",
        "outside_total_saving": "min(rho/4, 5/122)",
        "sufficient_next_lemma": (
            "critical-window f_4 sum << n^epsilon X^(94/61-eta)"
        ),
        "result_if_lemma_holds": (
            "f_5 << n^epsilon X^(94/61-min(eta,rho/4,5/122))"
        ),
    }


def fixed_tail_certificate(max_tail: int) -> dict[str, object]:
    c = Q(94, 61)
    coefficient = c / 8
    rows = []
    for tail in range(5, max_tail + 1):
        n_exponent = 2 * c * (2 ** (tail - 5))
        tail_coefficient = n_exponent * Q(2) ** (1 - tail)
        prefix_overhead = Q(2) ** (1 - tail)
        assert tail_coefficient == coefficient
        rows.append(
            {
                "tail_length": tail,
                "lifted_n_exponent": str(n_exponent),
                "tail_coefficient": str(tail_coefficient),
                "prefix_overhead_before_L_to_infinity": str(prefix_overhead),
            }
        )
    return {
        "five_term_exponent": str(c),
        "official_coefficient": str(coefficient),
        "rows": rows,
        "conclusion": (
            "Increasing a fixed tail while using only the lifted five-term "
            "bound leaves the tail coefficient exactly c/8."
        ),
        "general_base_r_rule": (
            "A uniform f_r bound (n^2/m)^d propagated by doubling gives "
            "official tail coefficient d/2^(r-2)."
        ),
    }


def greedy_prefix_certificate(max_prefix: int = 8) -> dict[str, object]:
    values = [None, 1]
    for _ in range(1, max_prefix + 1):
        values.append(values[-1] * (values[-1] + 1))

    rows = []
    for length in range(1, max_prefix + 1):
        denominators = [values[index] + 1 for index in range(1, length + 1)]
        partial_sum = sum((Q(1, denominator) for denominator in denominators), Q(0))
        residual_denominator = values[length + 1]
        assert Q(1) - partial_sum == Q(1, residual_denominator)
        assert residual_denominator >= denominators[-1]
        rows.append(
            {
                "prefix_length": length,
                "last_prefix_denominator": denominators[-1],
                "residual": f"1/{residual_denominator}",
            }
        )
    return {
        "rows": rows,
        "identity": (
            "sum_{j<=K} 1/(v_j+1) = 1-1/v_(K+1), "
            "where v_(j+1)=v_j(v_j+1)"
        ),
        "threshold_observation": (
            "In any tail of length at least two representing 1/v_(K+1), "
            "every tail denominator is strictly larger than v_(K+1), "
            "hence the last greedy-prefix denominator threshold is automatic."
        ),
        "method_barrier": (
            "A single greedy prefix already has residual scale that produces "
            "the c/8 exponent when the uniform lifted tail majorant is used."
        ),
    }


def finite_ap_scan(max_n: int) -> dict[str, object]:
    c = 94 / 61
    theta = 10 / 61
    delta = 58 / 61
    checked_pairs = 0
    checked_u = 0
    maximum = (0.0, 0, 0)

    for n in range(5, max_n + 1):
        for m in range(1, 5 * n + 1):
            checked_pairs += 1
            x = n * n / m
            cut = x**theta
            contribution = 0.0
            for u in range(1, 4 * n + 1):
                if (u + n) % m:
                    continue
                checked_u += 1
                if u <= cut:
                    contribution += x**1.5 * u ** (-0.75)
                else:
                    contribution += (
                        x ** (4 / 3) * u ** (-2 / 3)
                        + x ** (4 / 3 + delta / 3) * u ** (-5 / 3)
                        + x ** ((12 - 4 * delta) / 5) * u ** (-8 / 5)
                    )
            scale = x**c / m + x**1.5
            ratio = contribution / scale
            if ratio > maximum[0]:
                maximum = (ratio, n, m)

    return {
        "max_n": max_n,
        "checked_pairs": checked_pairs,
        "checked_residue_points": checked_u,
        "maximum_raw_majorant_sum_over_refined_scale": {
            "ratio": maximum[0],
            "n": maximum[1],
            "m": maximum[2],
        },
        "role": "finite falsification of the refined AP scale only",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-n", type=int, default=300)
    parser.add_argument("--max-tail", type=int, default=16)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = {
        "balance_system": balance_system_certificate(),
        "exponent_envelope": exponent_envelope(),
        "anisotropic_refinement": symbolic_refinement(),
        "critical_localization": localization_certificate(),
        "fixed_tail": fixed_tail_certificate(args.max_tail),
        "greedy_prefix": greedy_prefix_certificate(),
        "finite_AP_scan": finite_ap_scan(args.max_n),
    }
    rendered = json.dumps(output, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
