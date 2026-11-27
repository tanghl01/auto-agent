#!/usr/bin/env python3
"""Finite falsifier for the p-adic descent in the #148 x3 residual.

This imports only the exact relative-gcd reconstruction from the earlier
probe, then independently checks the new identities on every central,
large-first-slack solution with the unique p factor in x3.  It is not an
asymptotic proof.
"""

from __future__ import annotations

import json
from collections import Counter
from math import ceil, floor, gcd

from round7_probe_late_prime_residual import parameters, valuation


def main(p: int = 17) -> None:
    X = p * p
    U = X ** (10 / 61)
    V = X ** (58 / 61)
    ulo, uhi = max(1, ceil(U)), floor(2 * U)
    vlo, vhi = ceil(V), floor(2 * V)
    alpha = 133 / 183

    checked = 0
    stats: Counter[str] = Counter()
    min_z = None
    max_z = 0
    min_r = None
    max_r = 0

    for u in range(ulo, uhi + 1):
        N = p * (p + u)
        first_v = vlo + ((-N - vlo) % u)
        for v in range(first_v, vhi + 1, u):
            w = (N + v) // u
            if w % p == 0:
                continue
            B = N * w
            g = gcd(v, B)
            m, P = v // g, B // g
            assert valuation(P, p) == 1 and m % p

            for t1 in range(P // m + 1, (3 * P) // m + 1):
                num, den = m * t1 - P, P * t1
                gg = gcd(num, den)
                num, den = num // gg, den // gg
                t2lo = max(t1, den // num + 1)
                t2hi = (2 * den) // num
                for t2 in range(t2lo, t2hi + 1):
                    divisor = num * t2 - den
                    numerator = den * t2
                    if divisor <= 0 or numerator % divisor:
                        continue
                    t3 = numerator // divisor
                    if not t1 < t2 < t3:
                        continue

                    q = parameters(m, P, t1, t2, t3)
                    R = P / m
                    if not 0.5 * R ** (1 / 3) <= q["d"] < 2 * R ** (1 / 3):
                        continue
                    locations = [
                        name
                        for name in (
                            "x1", "x2", "x3", "h12", "h13", "h23", "h123"
                        )
                        if q[name] % p == 0
                    ]
                    if locations != ["x3"]:
                        continue
                    s = m * t1 - P
                    if s < P / p**alpha:
                        continue

                    checked += 1
                    P0 = P // p
                    assert t3 % p == 0
                    z = t3 // p

                    # Unique maximal p-adic valuation at t3, followed by
                    # reduction of m/P, forces exactly one p in t3.
                    assert gcd(p, t1 * t2 * z) == 1
                    assert valuation(t3, p) == 1

                    # Removing the p-bearing last denominator gives a
                    # two-term equation with an integral positive numerator.
                    assert (m * z - P0) % p == 0
                    ell = (m * z - P0) // p
                    assert ell > 0
                    assert ell * t1 * t2 == P0 * z * (t1 + t2)

                    # The second slack is p-free and has two exact forms.
                    r = s * t2 - P * t1
                    assert r > 0 and r % p
                    assert r * z == P0 * t1 * t2
                    r_monomial = (
                        q["x1"] ** 2
                        * q["x2"] ** 2
                        * q["h12"] ** 3
                        * q["h13"]
                        * q["h23"]
                        * q["h123"] ** 2
                        * q["d"]
                        * q["y12"] ** 2
                    )
                    assert r == r_monomial

                    residue = (P0 * pow(m, -1, p)) % p
                    assert z % p == residue != 0
                    stats["z_lt_p" if z < p else "z_ge_p"] += 1
                    D = R ** (1 / 3)
                    balanced_cutoff = p * D ** (191 / 108)
                    stats[
                        "z_le_balanced_cutoff"
                        if z <= balanced_cutoff
                        else "z_gt_balanced_cutoff"
                    ] += 1
                    stats["r_lt_p" if r < p else "r_ge_p"] += 1
                    min_z = z if min_z is None else min(min_z, z)
                    max_z = max(max_z, z)
                    min_r = r if min_r is None else min(min_r, r)
                    max_r = max(max_r, r)

    result = {
        "schema": "erdos148.round7.x3_padic_descent.v1",
        "finite_falsifier_only": True,
        "p": p,
        "central_large_slack_x3_checked": checked,
        "stats": dict(sorted(stats.items())),
        "z_range": [min_z, max_z],
        "r_range": [min_r, max_r],
        "identities": [
            "gcd(p,t1*t2*z)=1",
            "m*z == P0 (mod p)",
            "ell*t1*t2 = P0*z*(t1+t2)",
            "r*z = P0*t1*t2",
            "r = x1^2*x2^2*h12^3*h13*h23*h123^2*d*y12^2",
        ],
        "status": "PASS" if checked else "EMPTY",
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
