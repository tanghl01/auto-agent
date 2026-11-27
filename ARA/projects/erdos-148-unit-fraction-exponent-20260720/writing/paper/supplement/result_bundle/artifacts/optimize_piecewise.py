#!/usr/bin/env python3
"""Exact exponent certificate for the round-4 Erdős #148 audit.

The script performs only rational arithmetic.  It checks:

* the dyadic recovery of the uniform B+R four-term majorant;
* the additional route obtained from the other published f_3 estimate;
* the two-level critical point (outer u and inner v);
* the exact m-anisotropic envelope of the audited positive-majorant method;
* the exponents in the residue-sensitive refinement.

It does not count solutions and it does not establish literature novelty.
"""

from __future__ import annotations

import json
from fractions import Fraction as Q


def s(value: Q) -> str:
    return str(value)


theta = Q(10, 61)
delta = Q(58, 61)
point = Q(84, 61)
total = Q(94, 61)


def published_at_critical() -> dict[str, str]:
    x = theta
    a = Q(3, 2) - Q(3, 4) * x
    d = Q(8, 5) - x
    b = Q(4, 3) - Q(2, 3) * x
    c = Q(28, 17) - Q(8, 5) * x
    e = Q(5, 3) * (1 - x)
    r = Q(28, 17) * (1 - x)

    g = Q(4, 3) + delta / 3 - Q(5, 3) * x
    h = (12 - 4 * delta) / 5 - Q(8, 5) * x

    assert a == r == g == h == point
    assert d > point
    assert max(b, c) > point
    assert max(b, e) > point
    return {
        "A=N^(3/2)M^(-3/4)": s(a),
        "D=N^(8/5)M^(-1)": s(d),
        "B+C": s(max(b, c)),
        "B+E": s(max(b, e)),
        "B+R_dyadic_recovery": s(max(b, r)),
        "delta_family_G": s(g),
        "delta_family_H": s(h),
        "best_pointwise_exponent": s(point),
    }


def recovered_f4_certificate() -> dict[str, object]:
    # For V>=M, the direct Lemma-B shell bound is
    # G=N^(4/3)M^(-5/3)V^(1/3), while the high-v parameter bound is
    # H=N^(12/5)M^(-8/5)V^(-4/5).
    weight_g = Q(12, 17)
    weight_h = Q(5, 17)
    assert weight_g * Q(1, 3) + weight_h * (-Q(4, 5)) == 0
    n_exp = weight_g * Q(4, 3) + weight_h * Q(12, 5)
    m_exp = weight_g * (-Q(5, 3)) + weight_h * (-Q(8, 5))
    assert n_exp == Q(28, 17)
    assert m_exp == -Q(28, 17)

    # Repeating the shell argument with the other published f_3 bound gives
    # B0+Q0=N^(6/5)M^(-3/5)+N^(12/7)M^(-8/5).
    weight_g2 = Q(4, 7)
    weight_h2 = Q(3, 7)
    assert weight_g2 * Q(3, 5) + weight_h2 * (-Q(4, 5)) == 0
    n_exp2 = weight_g2 * Q(6, 5) + weight_h2 * Q(12, 5)
    m_exp2 = -Q(8, 5)
    assert n_exp2 == Q(12, 7)

    alternate_at_critical = max(
        Q(6, 5) - Q(3, 5) * theta,
        Q(12, 7) - Q(8, 5) * theta,
    )
    assert alternate_at_critical > point

    return {
        "direct_shell_for_V_le_M": "N^(4/3) M^(-2/3)",
        "direct_shell_for_V_ge_M": "N^(4/3) M^(-5/3) V^(1/3)",
        "high_V_bound": "N^(12/5) M^(-8/5) V^(-4/5)",
        "geometric_weights_G_H": [s(weight_g), s(weight_h)],
        "V_cancelling_result": "N^(28/17) M^(-28/17)",
        "uniform_complete_majorant": (
            "f_4(M,N) << N^epsilon "
            "[N^(4/3)M^(-2/3)+(N/M)^(28/17)]"
        ),
        "other_f3_route": {
            "geometric_weights": [s(weight_g2), s(weight_h2)],
            "complete_majorant": (
                "N^(6/5)M^(-3/5)+N^(12/7)M^(-8/5)"
            ),
            "critical_exponent": s(alternate_at_critical),
            "improves_critical_point": False,
        },
    }


def two_level_certificate() -> dict[str, str]:
    outer = theta
    inner = delta

    # Direct shell bounds after counting v in one residue class modulo M.
    be_direct = Q(4, 3) - Q(5, 3) * outer + inner / 3
    ep_direct = Q(6, 5) - Q(8, 5) * outer + Q(3, 5) * inner
    high = Q(12, 5) - Q(8, 5) * outer - Q(4, 5) * inner
    a_cap = Q(3, 2) - Q(3, 4) * outer

    assert be_direct == high == a_cap == point
    assert ep_direct == Q(92, 61) > point
    assert point + outer == total

    return {
        "outer_shell_s": s(outer),
        "inner_shell_t": s(inner),
        "A_cap": s(a_cap),
        "Browning_Elsholtz_f3_direct_shell": s(be_direct),
        "Elsholtz_Planitzer_f3_direct_shell": s(ep_direct),
        "high_v_parameter_bound": s(high),
        "pointwise_minimum": s(point),
        "outer_shell_cardinality": s(outer),
        "summed_exponent": s(total),
    }


def arbitrary_delta_certificate() -> dict[str, str]:
    x = theta
    # G grows and H decreases with delta.
    # Solving G=H gives the unique minimax delta.
    solved_delta = (16 + x) / 17
    g = Q(4, 3) + solved_delta / 3 - Q(5, 3) * x
    h = (12 - 4 * solved_delta) / 5 - Q(8, 5) * x
    assert solved_delta == delta
    assert g == h == point
    return {
        "unique_minimax_delta": s(solved_delta),
        "min_delta_max_G_H": s(g),
        "shell_sum_after_outer_cardinality": s(g + x),
    }


def anisotropic_certificate() -> dict[str, object]:
    transition = total - Q(3, 2)
    assert transition == Q(5, 122)

    # The method envelope for m=X^r is max(3/2,total-r).
    # The critical shell gives total-r; a possible first residue point gives 3/2.
    first_outer = Q(0)
    first_inner = Q(1, 2)
    first_a = Q(3, 2)
    first_be_direct = (
        Q(4, 3)
        - Q(2, 3) * first_outer
        - Q(2, 3) * first_inner
        + max(Q(0), first_inner - first_outer)
    )
    first_ep_direct = (
        Q(6, 5)
        - Q(3, 5) * first_outer
        - Q(2, 5) * first_inner
        + max(Q(0), first_inner - first_outer)
    )
    assert first_a == first_be_direct == first_ep_direct == Q(3, 2)

    test_r = [
        Q(0),
        transition,
        theta,
        Q(1, 2),
        Q(1),
    ]
    rows = []
    for r in test_r:
        value = max(Q(3, 2), total - r)
        rows.append({"r": s(r), "envelope": s(value)})

    return {
        "parameterization": "m=X^r, 0<=r<=1",
        "exact_method_envelope": "max(3/2,94/61-r)",
        "transition_r": s(transition),
        "realizing_upper_bound": "X^(3/2)+X^(94/61)/m",
        "outer_shell_domain": "0<=s<=(1+r)/2",
        "first_residue_barrier_cell": {
            "outer_s": s(first_outer),
            "inner_t": s(first_inner),
            "pointwise_exponent": s(first_a),
        },
        "sample_exact_values": rows,
    }


def piecewise_optimality_certificate() -> dict[str, object]:
    """Record an exact endpoint/slope proof, not a sampled optimization."""

    # For 0 <= s <= theta, the A-majorant after summing the outer shell is
    # 3/2+s/4.  It is increasing and reaches total exactly at theta.
    small_left = Q(3, 2)
    small_right = Q(3, 2) + theta / 4
    assert small_right == total

    # For theta <= s <= 1/2, the recovered B and R branches after shell
    # summation are 4/3+s/3 and 28/17-11s/17.  The first is increasing but
    # reaches only 3/2; the second is decreasing from total.
    b_left = Q(4, 3) + theta / 3
    b_right = Q(4, 3) + Q(1, 2) / 3
    r_left = Q(28, 17) - Q(11, 17) * theta
    r_right = Q(28, 17) - Q(11, 17) * Q(1, 2)
    assert b_left < b_right == Q(3, 2) < total
    assert r_left == total > r_right

    return {
        "kind": "exact rational endpoint-and-slope proof",
        "not_a_grid_search": True,
        "small_s_piece": {
            "domain": "0<=s<=10/61",
            "formula": "3/2+s/4",
            "slope": "1/4",
            "left_value": s(small_left),
            "right_value": s(small_right),
        },
        "large_s_B_piece": {
            "domain": "10/61<=s<=1/2",
            "formula": "4/3+s/3",
            "slope": "1/3",
            "left_value": s(b_left),
            "right_value": s(b_right),
        },
        "large_s_R_piece": {
            "domain": "10/61<=s<=1/2",
            "formula": "28/17-11s/17",
            "slope": "-11/17",
            "left_value": s(r_left),
            "right_value": s(r_right),
        },
        "critical_lower_cell": {
            "outer_s": s(theta),
            "inner_t": s(delta),
            "pointwise": s(point),
            "outer_cardinality": s(theta),
            "total": s(total),
            "scope": "the explicitly audited positive-majorant calculus",
        },
    }


def residue_refinement_certificate() -> dict[str, object]:
    b_first = Q(4, 3) - Q(2, 3) * theta
    r_first = Q(28, 17) - Q(28, 17) * theta
    a_density = Q(3, 2) + theta / 4
    r_density = Q(28, 17) - Q(11, 17) * theta
    assert b_first == Q(224, 183)
    assert r_first == point
    assert a_density == r_density == total

    # The B-density term is X^(3/2)m^(-5/6).  It is absorbed by
    # X^(94/61)/m for r<=15/61 and by X^(84/61) for r>=9/61.
    absorb_by_density_until = Q(15, 61)
    absorb_by_first_from = Q(9, 61)
    assert absorb_by_first_from < absorb_by_density_until

    return {
        "cutoff_U_exponent": s(theta),
        "small_A_density_exponent_with_1_over_m": s(a_density),
        "large_R_first_point_exponent": s(r_first),
        "large_R_density_exponent_with_1_over_m": s(r_density),
        "large_B_first_point_exponent": s(b_first),
        "large_B_density_term": "X^(3/2)m^(-5/6)",
        "B_density_absorption": {
            "by_X^(94/61)/m_when_r_at_most": s(absorb_by_density_until),
            "by_X^(84/61)_when_r_at_least": s(absorb_by_first_from),
            "cover_all_r": True,
        },
        "simplified_residue_sensitive_bound": (
            "f_5(m,n) << n^epsilon ["
            "1_(rho<=U) X^(3/2)rho^(-3/4)"
            "+X^(94/61)/m+X^(84/61)]"
        ),
    }


def main() -> None:
    output = {
        "certificate_kind": "exact_fraction_identities_not_numerical_search",
        "parameters": {
            "theta": s(theta),
            "delta": s(delta),
            "critical_pointwise_exponent": s(point),
            "five_term_exponent": s(total),
        },
        "published_complete_majorants_at_critical": published_at_critical(),
        "arbitrary_delta": arbitrary_delta_certificate(),
        "recovered_f4": recovered_f4_certificate(),
        "two_level_dyadic_LP": two_level_certificate(),
        "piecewise_method_optimality": piecewise_optimality_certificate(),
        "m_anisotropic_method_optimum": anisotropic_certificate(),
        "residue_sensitive_refinement": residue_refinement_certificate(),
        "conclusion": {
            "strictly_below_94_over_61_from_audited_inputs": False,
            "why": (
                "At outer s=10/61 and inner t=58/61 every audited "
                "positive pointwise/shell majorant is at least X^(84/61); "
                "the outer shell has X^(10/61) points when m=1."
            ),
            "does_not_prove": [
                "a lower bound for f_4 or f_5",
                "optimality of methods using new average or distinct-tail information",
                "literature novelty",
                "closure of Erdos problem 148",
            ],
        },
    }
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
