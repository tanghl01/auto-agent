#!/usr/bin/env python3
"""Exact rational audit of constants in the proportional-band application.

The script checks arithmetic among already-proved asymptotic inequalities.
It does not prove the prime number theorem or any asymptotic threshold.
"""

from fractions import Fraction
import json


def main() -> None:
    eta = Fraction(1, 1000)

    # For all sufficiently large x, the proof establishes:
    # log(P) >= (eta/8)x,
    # log(t) <= 10 eta^2 x,
    # log(k) <= (eta/32)x.
    product_gain = eta / 8
    multiplier_cost = 10 * eta * eta
    k_factor_cost = eta / 32
    net_saving = product_gain - multiplier_cost - k_factor_cost
    claimed_x_saving = eta / 16
    claimed_k_saving = eta / 32

    assert eta < Fraction(1, 320)
    assert net_saving > claimed_x_saving
    assert claimed_k_saving == claimed_x_saving / 2

    # The Bonferroni truncation fits inside the selected-prime count because
    # ell <= 4 eta^2 x/log(x)+10 whereas R >= eta x/(8 log(x)).
    asymptotic_ell_to_R_coefficient = 32 * eta
    assert asymptotic_ell_to_R_coefficient < 1

    print(
        json.dumps(
            {
                "schema_version": "amra.erdos1063.round4.constants.v1",
                "eta": str(eta),
                "coefficient_log_P_lower_per_x": str(product_gain),
                "coefficient_log_t_upper_per_x": str(multiplier_cost),
                "coefficient_log_k_budget_per_x": str(k_factor_cost),
                "net_saving_coefficient_per_x": str(net_saving),
                "claimed_saving_coefficient_per_x": str(claimed_x_saving),
                "claimed_saving_coefficient_per_k": str(claimed_k_saving),
                "asymptotic_ell_over_R_coefficient_upper": str(
                    asymptotic_ell_to_R_coefficient
                ),
                "all_exact_rational_checks": "PASS",
                "scope": "Arithmetic audit only; asymptotic inequalities are proved in the report.",
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
