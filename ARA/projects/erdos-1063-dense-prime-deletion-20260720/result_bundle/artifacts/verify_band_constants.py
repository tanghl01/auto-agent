#!/usr/bin/env python3
"""Exact rational interval check for the round-five #1063 band constants."""

from __future__ import annotations

from fractions import Fraction
import json


def log_fraction_interval(value: Fraction, terms: int = 80) -> tuple[Fraction, Fraction]:
    """Enclose log(value) using the atanh series with an exact tail bound."""
    if value <= 0:
        raise ValueError("log input must be positive")
    z = (value - 1) / (value + 1)
    partial = Fraction(0)
    for n in range(terms):
        partial += Fraction(2) * z ** (2 * n + 1) / (2 * n + 1)
    tail_abs = (
        Fraction(2)
        * abs(z) ** (2 * terms + 1)
        / ((2 * terms + 1) * (1 - z * z))
    )
    return partial - tail_abs, partial + tail_abs


def main() -> None:
    eta = Fraction(3, 20)
    q = Fraction(2, 25)

    log_23_20_lo, log_23_20_hi = log_fraction_interval(Fraction(23, 20))
    log_17_20_lo, log_17_20_hi = log_fraction_interval(Fraction(17, 20))

    # a = 2(eta-log(1+eta)).
    a_lo = 2 * (eta - log_23_20_hi)
    a_hi = 2 * (eta - log_23_20_lo)

    # b = (1+eta)log(1+eta)+(1-eta)log(1-eta).
    b_lo = Fraction(23, 20) * log_23_20_lo + Fraction(17, 20) * log_17_20_lo
    b_hi = Fraction(23, 20) * log_23_20_hi + Fraction(17, 20) * log_17_20_hi

    # log(q/a) is monotone in q/a; q/a >= q/a_hi.
    log_q_over_a_lo, _ = log_fraction_interval(q / a_hi)
    remainder_margin_lo = q * (log_q_over_a_lo - 1) - b_hi
    exponent_margin = (eta - q) / 2 - Fraction(1, 30)

    assert a_lo > 0
    assert b_lo > 0
    assert remainder_margin_lo > 0
    assert exponent_margin > 0
    assert q < eta
    assert Fraction(2) * eta / (1 + eta) < 1

    payload = {
        "schema_version": "amra.erdos1063.round5.band_constants.v1",
        "eta": str(eta),
        "q": str(q),
        "log_series_terms": 80,
        "exact_assertions": {
            "a_lower_positive": a_lo > 0,
            "b_lower_positive": b_lo > 0,
            "remainder_margin_lower_positive": remainder_margin_lo > 0,
            "headline_exponent_margin_positive": exponent_margin > 0,
            "q_less_than_eta": q < eta,
            "maximum_bad_density_less_than_one": Fraction(2) * eta / (1 + eta) < 1,
        },
        "decimal_summary": {
            "a_lower": float(a_lo),
            "a_upper": float(a_hi),
            "b_lower": float(b_lo),
            "b_upper": float(b_hi),
            "remainder_margin_lower": float(remainder_margin_lo),
            "saving_per_k_before_rounding": float((eta - q) / 2),
            "margin_over_1_30": float(exponent_margin),
        },
        "status": "PASS",
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
