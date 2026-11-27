#!/usr/bin/env python3
"""Finite falsification checks for quadratic_over_log_lower_bound.md.

This verifies only the exact q-cell algebra and finite endpoint accounting.
It is not evidence for the asymptotic prime theorem used in the proof.
"""

from fractions import Fraction
from math import ceil, floor, log


def positive_part(x: Fraction) -> Fraction:
    return max(x, Fraction(0))


def audit_case(k: int, n: int) -> tuple[Fraction, Fraction, int, Fraction]:
    h = max(1, floor(k ** (3 / 5)))
    if h >= k:
        raise AssertionError((k, h))

    lam = Fraction(n, k)
    rmax = lam * h / (k - h)
    q_stop = ceil(Fraction(n, k - h)) + 1

    q_good = []
    actual_length = Fraction(0)
    for q in range(2, q_stop + 1):
        cell_left = Fraction(n, q + 1)
        cell_right = Fraction(n, q)
        band_left = Fraction(k - h)
        band_right = Fraction(k)
        if max(cell_left, band_left) >= min(cell_right, band_right):
            continue

        threshold = Fraction(n - k, q - 1)
        if Fraction(q) <= lam:
            # The complete cell must satisfy the bad inequality p <= R_q.
            assert threshold >= cell_right, (k, n, q)
            continue

        q_good.append(q)
        assert 0 < Fraction(q) - lam <= rmax, (k, n, q, rmax)
        upper = min(cell_right, band_right)
        lower = max(cell_left, band_left, threshold)
        actual_length += positive_part(upper - lower)

        gq = Fraction(k) * (Fraction(q) - lam) / (q * (q - 1))
        assert positive_part(upper - lower) <= gq, (k, n, q)

    assert len(q_good) <= rmax + 1, (k, n, len(q_good), rmax)

    algebraic_bound = (
        Fraction(k) * lam / (lam - 1) * Fraction(h * h, (k - h) ** 2)
        + Fraction(k * h, 1) / ((lam - 1) * (k - h))
    )
    assert actual_length <= algebraic_bound, (
        k,
        n,
        actual_length,
        algebraic_bound,
    )
    return actual_length, algebraic_bound, len(q_good), rmax


def exhaustive_audit() -> int:
    cases = 0
    for k in range(8, 241):
        for n in range(2 * k, 31 * k + 1):
            audit_case(k, n)
            cases += 1
    return cases


def asymptotic_probe() -> list[str]:
    rows = []
    for exponent in (6, 9, 12, 15):
        k = 10**exponent
        h = k ** (3 / 5)
        lam = k / log(k)
        r = lam * h / (k - h)
        length_bound = (
            k * lam / (lam - 1) * h * h / (k - h) ** 2
            + k * h / ((lam - 1) * (k - h))
        )
        prime_scale = h / log(k)
        rows.append(
            "k=1e%d cells/prime_scale=%.9f length/prime_scale=%.9f"
            % (exponent, (r + 1) / prime_scale, length_bound / prime_scale)
        )
    return rows


def main() -> None:
    cases = exhaustive_audit()
    print("status=PASS")
    print(f"exact_cell_cases={cases}")
    for row in asymptotic_probe():
        print(row)
    print("scope=finite q-cell falsification only; no prime theorem is tested")


if __name__ == "__main__":
    main()
