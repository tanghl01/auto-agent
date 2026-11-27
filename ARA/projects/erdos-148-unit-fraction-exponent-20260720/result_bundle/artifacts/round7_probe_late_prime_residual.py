#!/usr/bin/env python3
"""Finite audit for the late-prime residual in the #148 critical box.

This replays the n=17 box from round 5, reconstructs the relative-gcd
parameters, and records where the unique surviving factor 17 of the reduced
tail denominator is allocated.  It is a falsifier for the exact case split,
not evidence for an asymptotic bound.
"""

from __future__ import annotations

import json
from collections import Counter
from math import ceil, floor, gcd


def valuation(a: int, p: int) -> int:
    out = 0
    while a % p == 0:
        a //= p
        out += 1
    return out


def parameters(m: int, P: int, a: int, b: int, c: int) -> dict[str, int]:
    x123 = gcd(gcd(a, b), c)
    x12 = gcd(a, b) // x123
    x13 = gcd(a, c) // x123
    x23 = gcd(b, c) // x123
    x1 = a // (x12 * x13 * x123)
    x2 = b // (x12 * x23 * x123)
    x3 = c // (x13 * x23 * x123)
    base = P // (x1 * x2 * x3)
    h12 = gcd(base, x12)
    h13 = gcd(base, x13)
    h23 = gcd(base, x23)
    h123 = base // (h12 * h13 * h23)
    d = x123 // h123
    y12 = x12 // h12
    y13 = x13 // h13
    y23 = x23 // h23
    out = dict(
        x1=x1,
        x2=x2,
        x3=x3,
        h12=h12,
        h13=h13,
        h23=h23,
        h123=h123,
        d=d,
        y12=y12,
        y13=y13,
        y23=y23,
    )
    assert x1 * x2 * x3 * h12 * h13 * h23 * h123 == P
    assert (
        m * d * y12 * y13 * y23
        == x1 * x2 * h12 * y12
        + x1 * x3 * h13 * y13
        + x2 * x3 * h23 * y23
    )
    return out


def main(p: int = 17) -> None:
    X = p * p
    U = X ** (10 / 61)
    V = X ** (58 / 61)
    ulo, uhi = max(1, ceil(U)), floor(2 * U)
    vlo, vhi = ceil(V), floor(2 * V)

    pair_classes: Counter[str] = Counter()
    triple_classes: Counter[str] = Counter()
    central_classes: Counter[str] = Counter()
    central_slack_classes: Counter[str] = Counter()
    checks = 0

    for u in range(ulo, uhi + 1):
        N = p * (p + u)
        first_v = vlo + ((-N - vlo) % u)
        for v in range(first_v, vhi + 1, u):
            w = (N + v) // u
            B = N * w
            outer_kind = "p_divides_w" if w % p == 0 else "p_not_divides_w"
            pair_classes[outer_kind] += 1
            g = gcd(v, B)
            m, P = v // g, B // g

            for a in range(P // m + 1, (3 * P) // m + 1):
                num, den = m * a - P, P * a
                gg = gcd(num, den)
                num, den = num // gg, den // gg
                blo = max(a, den // num + 1)
                bhi = (2 * den) // num
                for b in range(blo, bhi + 1):
                    divisor = num * b - den
                    numerator = den * b
                    if divisor <= 0 or numerator % divisor:
                        continue
                    c = numerator // divisor
                    if not a < b < c:
                        continue

                    z = parameters(m, P, a, b, c)
                    checks += 1
                    if valuation(P, p) != 1:
                        triple_classes["p_not_unique_in_reduced_P"] += 1
                        continue
                    locations = [name for name in (
                        "x1", "x2", "x3", "h12", "h13", "h23", "h123"
                    ) if z[name] % p == 0]
                    assert len(locations) == 1
                    loc = locations[0]
                    side = "smallest_side" if loc in {
                        "x1", "h12", "h13", "h123"
                    } else "late_side"
                    triple_classes[f"{side}:{loc}"] += 1

                    R = P / m
                    if 0.5 * R ** (1 / 3) <= z["d"] < 2 * R ** (1 / 3):
                        central_classes[f"{side}:{loc}"] += 1
                        alpha = 133 / 183
                        slack = m * a - P
                        slack_kind = (
                            "large_slack"
                            if slack >= P / p**alpha
                            else "small_slack"
                        )
                        central_slack_classes[
                            f"{outer_kind}:{side}:{loc}:{slack_kind}"
                        ] += 1
                        if side == "smallest_side":
                            S1 = z["x1"] * z["h12"] * z["h13"] * z["h123"]
                            assert S1 % p == 0
                            assert z["y12"] * z["y13"] * S1 * z["d"] <= 3 * R

    result = {
        "schema": "erdos148.round7.late_prime_residual.v1",
        "finite_falsifier_only": True,
        "p": p,
        "X": X,
        "u_range": [ulo, uhi],
        "v_range": [vlo, vhi],
        "strict_triples_checked": checks,
        "pair_classes": dict(sorted(pair_classes.items())),
        "all_strict_triple_classes": dict(sorted(triple_classes.items())),
        "central_strict_triple_classes": dict(sorted(central_classes.items())),
        "central_slack_classes": dict(sorted(central_slack_classes.items())),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
