#!/usr/bin/env python3
"""Finite audits for the round-4 Erdos 1063 lemmas.

This checks two exact statements used in the proof:

1. The high-order Bonferroni/CRT lower bound for avoiding arbitrary
   forbidden residue sets.
2. The one-copy p-adic deletion criterion for selected primes at arbitrary
   prime-power depth in L_k.

The finite output is falsification evidence only.  The all-k proofs are
symbolic and are written in the report.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import itertools
import json
import math


def sieve(n: int) -> list[int]:
    flags = bytearray(b"\x01") * (n + 1)
    flags[:2] = b"\x00\x00"
    for p in range(2, math.isqrt(n) + 1):
        if flags[p]:
            flags[p * p : n + 1 : p] = b"\x00" * (((n - p * p) // p) + 1)
    return [p for p in range(2, n + 1) if flags[p]]


def vp(n: int, p: int) -> int:
    value = 0
    while n % p == 0:
        n //= p
        value += 1
    return value


def vfactorial(n: int, p: int) -> int:
    value = 0
    while n:
        n //= p
        value += n
    return value


def vbinom(n: int, k: int, p: int) -> int:
    return vfactorial(n, p) - vfactorial(k, p) - vfactorial(n - k, p)


def ceil_div(a: int, b: int) -> int:
    return (a + b - 1) // b


def top_power_data(k: int, p: int) -> tuple[int, int, int, int, int]:
    """Return e, q=p^e, top remainder, allowed p-digits, forbidden digits."""
    assert p < k and k % p
    e = 0
    q = 1
    while q * p <= k - 1:
        q *= p
        e += 1
    assert e >= 1 and q <= k - 1 < q * p
    remainder = k % q
    assert 1 <= remainder < q
    allowed = ceil_div(remainder, q // p)
    forbidden = p - allowed
    assert 1 <= allowed <= p
    return e, q, remainder, allowed, forbidden


def choose_multiscale_deleted(k: int, primes: list[int], cap: Fraction) -> list[int]:
    candidates: list[tuple[Fraction, int]] = []
    for p in primes:
        if p >= k:
            break
        if k % p == 0:
            continue
        _, _, _, _, forbidden = top_power_data(k, p)
        candidates.append((Fraction(forbidden, p), p))
    candidates.sort()
    chosen: list[int] = []
    alpha = Fraction()
    for cost, p in candidates:
        if alpha + cost <= cap:
            alpha += cost
            chosen.append(p)
    return chosen


def construct_multiscale(k: int, lcm_value: int, deleted: list[int]) -> dict[str, object]:
    product = math.prod(deleted)
    assert lcm_value % product == 0
    base = k * (lcm_value // product)
    rows = []
    alpha = Fraction()
    bsum = 0
    for p in deleted:
        e, q, remainder, allowed, forbidden = top_power_data(k, p)
        assert vp(base, p) == e - 1
        unit = base // (p ** (e - 1))
        assert unit % p
        bad = {t for t in range(p) if (t * unit) % p >= allowed}
        assert len(bad) == forbidden
        alpha += Fraction(forbidden, p)
        bsum += forbidden
        rows.append(
            {
                "p": p,
                "e": e,
                "q": q,
                "remainder": remainder,
                "allowed": allowed,
                "forbidden": forbidden,
                "unit_mod_p": unit % p,
            }
        )
    assert alpha <= Fraction(1, 5)
    if bsum == 0:
        multiplier = 1
        cap = 1
    else:
        cap = 2 * bsum
        multiplier = next(
            t
            for t in range(1, cap + 1)
            if all(
                (t * int(row["unit_mod_p"])) % int(row["p"])
                < int(row["allowed"])
                for row in rows
            )
        )
    n = multiplier * base
    return {
        "n": n,
        "t": multiplier,
        "T": cap,
        "alpha": alpha,
        "rows": rows,
    }


def check_selected_prime(k: int, n: int, row: dict[str, int]) -> None:
    p = row["p"]
    e = row["e"]
    for j in range(1, e + 1):
        modulus = p**j
        assert n % modulus < k % modulus
    values = [vp(n - i, p) for i in range(k)]
    assert vbinom(n, k, p) == max(values)


def check_all_prime_branches(k: int, n: int, deleted: list[int], primes: list[int]) -> None:
    deleted_set = set(deleted)
    failed = [False] * k
    for p in primes:
        # Primes p>k never occur in k!, so they cannot create a failure.
        if p > k:
            break
        value = vbinom(n, k, p)
        values = [vp(n - i, p) for i in range(k)]
        if p in deleted_set:
            assert value == max(values)
        elif p <= k and k % p:
            assert all(v <= value for v in values)
        elif p <= k:
            assert values[0] > value
            assert all(v <= value for v in values[1:])
        for i, v in enumerate(values):
            if v > value:
                failed[i] = True
    assert [i for i, flag in enumerate(failed) if flag] == [0]


def direct_failure_set(k: int, n: int) -> list[int]:
    value = math.comb(n, k)
    return [i for i in range(k) if value % (n - i)]


def crt_pair(a: int, m: int, b: int, n: int) -> tuple[int, int]:
    """Return the least nonnegative CRT solution and modulus; gcd(m,n)=1."""
    step = ((b - a) * pow(m, -1, n)) % n
    modulus = m * n
    return (a + m * step) % modulus, modulus


def intersection_count(
    limit: int, moduli: list[int], forbidden: list[set[int]], subset: tuple[int, ...]
) -> int:
    residues = [(0, 1)]
    for index in subset:
        new: list[tuple[int, int]] = []
        p = moduli[index]
        for a, m in residues:
            for b in forbidden[index]:
                new.append(crt_pair(a, m, b, p))
        residues = new
    count = 0
    for residue, modulus in residues:
        first = residue if residue > 0 else modulus
        if first <= limit:
            count += (limit - first) // modulus + 1
    return count


def bonferroni_audit() -> dict[str, object]:
    moduli = [101, 103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157]
    forbidden = [{(17 * i + 3 * j + 1) % p for j in range(1)} for i, p in enumerate(moduli)]
    sizes = [len(values) for values in forbidden]
    alpha = sum((Fraction(c, p) for c, p in zip(sizes, moduli)), Fraction())
    csum = sum(sizes)
    ell = math.ceil(8 * (float(alpha) + 1))
    if ell % 2 == 0:
        ell += 1
    assert ell <= len(moduli)
    bound = math.ceil(4 * math.exp(2 * float(alpha)) * ell * (csum**ell))

    intersection_sums = [bound]
    density_sums = [Fraction(1)]
    error_caps = [0]
    for degree in range(1, ell + 1):
        actual = 0
        density = Fraction()
        error = 0
        for subset in itertools.combinations(range(len(moduli)), degree):
            actual += intersection_count(bound, moduli, forbidden, subset)
            cprod = math.prod(sizes[i] for i in subset)
            pprod = math.prod(moduli[i] for i in subset)
            density += Fraction(cprod, pprod)
            error += cprod
        assert abs(Fraction(actual) - bound * density) <= error
        intersection_sums.append(actual)
        density_sums.append(density)
        error_caps.append(error)

    partial_actual = sum((-1) ** j * intersection_sums[j] for j in range(ell + 1))
    partial_density = sum((-1) ** j * density_sums[j] for j in range(ell + 1))
    rho = math.prod(Fraction(p - c, p) for p, c in zip(moduli, sizes))
    assert partial_actual > 0
    assert partial_density > 0
    assert partial_density <= rho

    exact_good = 0
    for degree in range(len(moduli) + 1):
        term = 0
        for subset in itertools.combinations(range(len(moduli)), degree):
            term += intersection_count(bound, moduli, forbidden, subset)
        exact_good += (-1) ** degree * term
    assert exact_good >= partial_actual > 0
    return {
        "moduli": moduli,
        "forbidden_sizes": sizes,
        "alpha": float(alpha),
        "ell": ell,
        "theoretical_T": bound,
        "bonferroni_lower_bound": partial_actual,
        "exact_good_count": exact_good,
        "result": "PASS",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kmin", type=int, default=40)
    parser.add_argument("--kmax", type=int, default=260)
    parser.add_argument("--full-prime-kmax", type=int, default=150)
    parser.add_argument("--direct-kmax", type=int, default=90)
    args = parser.parse_args()

    primes = sieve(200000)
    lcm_value = 1
    constructed = 0
    multiscale = 0
    selected_checks = 0
    full_branch_checks = 0
    direct_checks = 0
    max_depth = 0
    examples = []
    for k in range(2, args.kmax + 1):
        lcm_value = math.lcm(lcm_value, k - 1)
        if k < args.kmin:
            continue
        deleted = choose_multiscale_deleted(k, primes, Fraction(1, 5))
        if not deleted:
            continue
        result = construct_multiscale(k, lcm_value, deleted)
        n = int(result["n"])
        if n < 2 * k:
            continue
        constructed += 1
        rows = result["rows"]
        depths = {int(row["e"]) for row in rows}
        if any(depth >= 2 for depth in depths):
            multiscale += 1
        max_depth = max(max_depth, max(depths))
        for row in rows:
            check_selected_prime(k, n, row)
            selected_checks += 1
        if k <= args.full_prime_kmax:
            check_all_prime_branches(k, n, deleted, primes)
            full_branch_checks += 1
        if k <= args.direct_kmax:
            assert direct_failure_set(k, n) == [0]
            direct_checks += 1
        if len(examples) < 8 and any(depth >= 2 for depth in depths):
            examples.append(
                {
                    "k": k,
                    "deleted": deleted,
                    "depths": sorted(depths),
                    "t": result["t"],
                    "T": result["T"],
                    "alpha": float(result["alpha"]),
                }
            )

    print(
        json.dumps(
            {
                "schema_version": "amra.erdos1063.round4.audit.v1",
                "bonferroni": bonferroni_audit(),
                "padic_one_copy": {
                    "range": [args.kmin, args.kmax],
                    "constructed": constructed,
                    "using_depth_at_least_2": multiscale,
                    "selected_prime_checks": selected_checks,
                    "full_prime_branch_checks": full_branch_checks,
                    "direct_binomial_checks": direct_checks,
                    "max_depth": max_depth,
                    "examples": examples,
                    "result": "PASS",
                },
                "scope": "Finite falsification only; no finite result is used as an all-k proof.",
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
