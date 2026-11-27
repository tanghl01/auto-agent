#!/usr/bin/env python3
"""Independent small falsification checks for the round-five #1063 proof."""

from __future__ import annotations

from decimal import Decimal, getcontext
from fractions import Fraction
from itertools import combinations
from math import comb, gcd
import json


def primes_upto(n: int) -> list[int]:
    sieve = bytearray(b"\x01") * (n + 1)
    if n >= 0:
        sieve[0] = 0
    if n >= 1:
        sieve[1] = 0
    for p in range(2, int(n**0.5) + 1):
        if sieve[p]:
            sieve[p * p : n + 1 : p] = b"\x00" * (((n - p * p) // p) + 1)
    return [p for p in range(2, n + 1) if sieve[p]]


def lcm_upto(n: int) -> int:
    ans = 1
    for m in range(1, n + 1):
        ans = ans // gcd(ans, m) * m
    return ans


def elementary(values: list[Fraction], degree: int) -> Fraction:
    total = Fraction(0)
    for idx in combinations(range(len(values)), degree):
        product = Fraction(1)
        for i in idx:
            product *= values[i]
        total += product
    return total


def check_bonferroni() -> dict:
    moduli = [3, 5, 7, 11]
    forbidden = [{0}, {1, 4}, {0, 2, 5}, {3, 7, 10}]
    deltas = [Fraction(len(s), p) for p, s in zip(moduli, forbidden)]
    rho = Fraction(1)
    for d in deltas:
        rho *= 1 - d

    checks = 0
    for ell in [1, 3]:
        odd_density_sum = sum(
            ((-1) ** j) * elementary(deltas, j) for j in range(ell + 1)
        )
        remainder = elementary(deltas, ell + 1)
        assert odd_density_sum >= rho - remainder
        for T in range(1, 101):
            intersection_sums = [T]
            for j in range(1, ell + 1):
                level = 0
                for idx in combinations(range(len(moduli)), j):
                    level += sum(
                        all(t % moduli[i] in forbidden[i] for i in idx)
                        for t in range(1, T + 1)
                    )
                intersection_sums.append(level)
            odd_count_sum = sum(
                ((-1) ** j) * intersection_sums[j] for j in range(ell + 1)
            )
            good = sum(
                all(t % p not in s for p, s in zip(moduli, forbidden))
                for t in range(1, T + 1)
            )
            assert good >= odd_count_sum
            checks += 1
    return {
        "systems": 1,
        "T_values": 100,
        "odd_orders": [1, 3],
        "checks": checks,
        "status": "PASS",
    }


def check_band_constants() -> dict:
    getcontext().prec = 80
    eta = Decimal(3) / Decimal(20)
    q = Decimal(2) / Decimal(25)
    one = Decimal(1)
    a = Decimal(2) * (eta - (one + eta).ln())
    b = (one + eta) * (one + eta).ln() + (one - eta) * (one - eta).ln()
    remainder_margin = q * ((q / a).ln() - one) - b
    saving_per_k = (eta - q) / Decimal(2)
    headline_margin = saving_per_k - Decimal(1) / Decimal(30)
    assert a > 0
    assert b > 0
    assert remainder_margin > 0
    assert headline_margin > 0
    return {
        "a": str(a),
        "b": str(b),
        "remainder_margin": str(remainder_margin),
        "saving_per_k": str(saving_per_k),
        "margin_over_1_30": str(headline_margin),
        "status": "PASS",
    }


def check_small_constructions() -> dict:
    all_primes = primes_upto(300)
    cases = []
    for k in range(20, 161):
        band = [p for p in all_primes if 2 * p > k and 40 * p <= 23 * k]
        if not band:
            continue
        L = lcm_upto(k - 1)
        P = 1
        for p in band:
            P *= p
        assert L % P == 0
        base = k * (L // P)
        t = None
        for candidate in range(1, 100001):
            if all((candidate * base) % p < k - p for p in band):
                t = candidate
                break
        assert t is not None
        n = t * base
        if n < 2 * k:
            continue
        value = comb(n, k)
        failures = [i for i in range(k) if value % (n - i)]
        assert failures == [0]
        cases.append(
            {
                "k": k,
                "prime_count": len(band),
                "t": t,
                "failure_set": failures,
            }
        )
    assert cases
    return {
        "case_count": len(cases),
        "k_min": cases[0]["k"],
        "k_max": cases[-1]["k"],
        "max_prime_count": max(case["prime_count"] for case in cases),
        "max_t": max(case["t"] for case in cases),
        "sample_tail": cases[-5:],
        "status": "PASS",
    }


def main() -> None:
    payload = {
        "schema_version": "amra.erdos1063.round5.qa_checks.v1",
        "bonferroni": check_bonferroni(),
        "band_constants": check_band_constants(),
        "small_constructions": check_small_constructions(),
        "status": "PASS",
        "scope": "Finite falsification and independent high-precision constants only.",
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
