#!/usr/bin/env python3
"""Falsification checks for the generalized multi-layer deletion lemma.

This script is not a proof.  It chooses primes from arbitrary layers
  k/(u+1) < p < k/u,  p > sqrt(k),
checks the common-multiplier certificate exactly, and then verifies all
p-adic branches.  Small cases are independently checked with math.comb.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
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


def layer_data(k: int, p: int) -> tuple[int, int, int]:
    """Return u=floor(k/p), allowed width a, and bad width c."""
    u = k // p
    a = k - u * p
    c = p - a
    assert 1 <= a < p
    assert c == (u + 1) * p - k
    return u, a, c


def choose_deleted(k: int, primes: list[int], cap: Fraction) -> list[int]:
    candidates = []
    for p in primes:
        if p >= k:
            break
        if p <= math.isqrt(k) or k % p == 0:
            continue
        _, _, c = layer_data(k, p)
        candidates.append((Fraction(c, p), p))
    candidates.sort()
    chosen: list[int] = []
    alpha = Fraction()
    for cost, p in candidates:
        if alpha + cost > cap:
            continue
        alpha += cost
        chosen.append(p)
    return chosen


def construct(k: int, lcm_value: int, deleted: list[int]) -> dict | None:
    if not deleted:
        return None
    product = math.prod(deleted)
    assert lcm_value % product == 0
    base = k * (lcm_value // product)
    data = [layer_data(k, p) for p in deleted]
    alpha = sum((Fraction(c, p) for p, (_, _, c) in zip(deleted, data)), Fraction())
    bsum = sum(c for _, _, c in data)
    assert alpha <= Fraction(1, 4)
    t_cap = 2 * bsum
    assert t_cap * alpha + bsum < t_cap
    good = [
        t
        for t in range(1, t_cap + 1)
        if all((t * base) % p < a for p, (_, a, _) in zip(deleted, data))
    ]
    assert good
    t = good[0]
    return {
        "n": t * base,
        "t": t,
        "T": t_cap,
        "B": bsum,
        "alpha": alpha,
        "P": product,
        "layers": sorted({u for u, _, _ in data}),
    }


def check_padic(k: int, n: int, deleted: list[int], primes: list[int]) -> None:
    deleted_set = set(deleted)
    failed = [False] * k
    for q in primes:
        if q > k:
            break
        choose_value = vbinom(n, k, q)
        values = [vp(n - i, q) for i in range(k)]
        if q in deleted_set:
            u, a, _ = layer_data(k, q)
            r = n % q
            assert r < a
            positions = [r + j * q for j in range(u + 1)]
            assert positions[-1] < k
            assert r + (u + 1) * q >= k
            assert [i for i, value in enumerate(values) if value] == positions
            assert choose_value == max(values)
        elif k % q:
            assert all(value <= choose_value for value in values)
        else:
            assert values[0] > choose_value
            assert all(value <= choose_value for value in values[1:])
        for i, value in enumerate(values):
            if value > choose_value:
                failed[i] = True
    assert [i for i, value in enumerate(failed) if value] == [0]


def direct_failure_set(k: int, n: int) -> list[int]:
    value = math.comb(n, k)
    return [i for i in range(k) if value % (n - i)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kmin", type=int, default=40)
    parser.add_argument("--kmax", type=int, default=1200)
    parser.add_argument("--padic-kmax", type=int, default=500)
    parser.add_argument("--direct-kmax", type=int, default=140)
    args = parser.parse_args()

    primes = sieve(args.kmax + 100)
    lcm_value = 1
    checked = 0
    padic_checked = 0
    direct_checked = 0
    multi_layer_checked = 0
    below_2k = 0
    max_deleted = 0
    max_layer = 0
    examples = []

    for k in range(2, args.kmax + 1):
        lcm_value = math.lcm(lcm_value, k - 1)
        if k < args.kmin:
            continue
        deleted = choose_deleted(k, primes, Fraction(6, 25))
        result = construct(k, lcm_value, deleted)
        if result is None:
            continue
        checked += 1
        layers = result["layers"]
        max_deleted = max(max_deleted, len(deleted))
        max_layer = max(max_layer, max(layers))
        if len(layers) >= 2:
            multi_layer_checked += 1
        n = int(result["n"])
        if n < 2 * k:
            below_2k += 1
            continue
        if k <= args.padic_kmax:
            check_padic(k, n, deleted, primes)
            padic_checked += 1
        if k <= args.direct_kmax:
            assert direct_failure_set(k, n) == [0]
            direct_checked += 1
        if len(examples) < 10 and len(layers) >= 2:
            examples.append(
                {
                    "k": k,
                    "deleted": deleted,
                    "layers": layers,
                    "alpha": float(result["alpha"]),
                    "B": result["B"],
                    "T": result["T"],
                    "t": result["t"],
                }
            )

    print(
        json.dumps(
            {
                "schema_version": "amra.erdos1063.round3.generalized_check.v1",
                "range": [args.kmin, args.kmax],
                "checked": checked,
                "padic_checked": padic_checked,
                "direct_checked": direct_checked,
                "multi_layer_checked": multi_layer_checked,
                "below_2k": below_2k,
                "max_deleted": max_deleted,
                "max_layer_u": max_layer,
                "examples": examples,
                "result": "PASS",
                "scope": "Finite falsification only; the all-k theorem is symbolic.",
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
