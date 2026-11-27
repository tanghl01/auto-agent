#!/usr/bin/env python3
"""Exact checks and one small exhaustive sample for Erdős problem 148.

The exact parts use only integer/Fraction arithmetic.  The sample enumerates all
ordered three-term tails in one rounded critical box.  The relative-gcd check
uses the disjoint refinement in the manuscript and explicitly replays the
small counterexample to the overlapping printed gcd prescription.  It is
evidence about identities and the location of mass, not an asymptotic proof.
"""

from __future__ import annotations

import json
from collections import Counter
from fractions import Fraction
from math import ceil, floor, gcd


def fs(q: Fraction) -> str:
    return str(q.numerator) if q.denominator == 1 else f"{q.numerator}/{q.denominator}"


def critical_identities() -> dict[str, str]:
    s = Fraction(10, 61)
    t = Fraction(58, 61)
    b = 2 - s  # B = N(N+v)/u
    ratio = b - t
    d = ratio / 3
    pair_count = t
    be_tail = 2 * ratio / 3
    return {
        "outer_u_exponent": fs(s),
        "inner_v_exponent": fs(t),
        "B_exponent": fs(b),
        "B_over_v_exponent": fs(ratio),
        "central_d_exponent": fs(d),
        "number_of_uv_pairs_exponent": fs(pair_count),
        "BE_per_pair_exponent": fs(be_tail),
        "total_pointwise_exponent": fs(pair_count + be_tail),
        "repeated_tail_total_exponent": fs(pair_count),
        "gap_between_pointwise_and_repeated": fs(be_tail),
    }


def check_lifting_quadratic() -> dict[str, int | bool]:
    checks = 0
    for n in range(2, 21):
        for u in range(1, n):
            z = n + u
            N = n * z
            # These w make v positive and cover values both close to and far from N/u.
            for w in (N // u + 1, N // u + 2, 2 * (N // u + 1)):
                v = u * w - N
                B = N * w
                assert v > 0
                # p(T)=n^2 T^2+(nv-B)T+nB has roots z=n+u and w.
                def p(T: int) -> int:
                    return n * n * T * T + (n * v - B) * T + n * B

                assert p(z) == 0 and p(w) == 0
                discriminant = (B - n * v) ** 2 - 4 * n**3 * B
                assert discriminant == n**4 * (w - z) ** 2
                checks += 1
    return {"passed": True, "integer_instances": checks}


def relative_gcd_d(m: int, nb: int, a: int, b: int, c: int) -> int:
    """Recover the manuscript's disjoint shell parameter for a reduced triple."""
    x123 = gcd(gcd(a, b), c)
    x12 = gcd(a, b) // x123
    x13 = gcd(a, c) // x123
    x23 = gcd(b, c) // x123
    x1 = a // (x12 * x13 * x123)
    x2 = b // (x12 * x23 * x123)
    x3 = c // (x13 * x23 * x123)
    base = nb // (x1 * x2 * x3)
    h12 = gcd(base, x12)
    h13 = gcd(base, x13)
    h23 = gcd(base, x23)
    h123 = base // (h12 * h13 * h23)
    assert base == h12 * h13 * h23 * h123
    assert x123 % h123 == 0
    d = x123 // h123
    y12 = x12 // h12
    y13 = x13 // h13
    y23 = x23 // h23
    assert (
        m * d * y12 * y13 * y23
        == x1 * x2 * h12 * y12
        + x1 * x3 * h13 * y13
        + x2 * x3 * h23 * y23
    )
    return d


def check_disjoint_refinement() -> dict[str, object]:
    """Verify the explicit overlap example and its disjoint repair."""
    m, nb, a, b, c = 5, 6, 2, 4, 12
    assert Fraction(m, nb) == Fraction(1, a) + Fraction(1, b) + Fraction(1, c)

    x123 = gcd(gcd(a, b), c)
    x12 = gcd(a, b) // x123
    x13 = gcd(a, c) // x123
    x23 = gcd(b, c) // x123
    x1 = a // (x12 * x13 * x123)
    x2 = b // (x12 * x23 * x123)
    x3 = c // (x13 * x23 * x123)
    base = nb // (x1 * x2 * x3)

    printed_h23 = gcd(base, x23)
    printed_h123 = gcd(base, x123)
    printed_product = x1 * x2 * x3 * printed_h23 * printed_h123
    assert printed_product != nb

    repaired_d = relative_gcd_d(m, nb, a, b, c)
    return {
        "passed": True,
        "representation": "5/6=1/2+1/4+1/12",
        "printed_overlap_factor": 2,
        "printed_product": printed_product,
        "true_denominator": nb,
        "disjoint_parameter_d": repaired_d,
    }


def sample_box(n0: int = 17) -> dict[str, object]:
    X = n0 * n0
    U = X ** (10 / 61)
    V = X ** (58 / 61)
    ulo, uhi = max(1, ceil(U)), floor(2 * U)
    vlo, vhi = ceil(V), floor(2 * V)

    pairs = triples = strict = repeated = nonzero = 0
    d_count: Counter[int] = Counter()
    bands: Counter[str] = Counter()
    top_pairs: list[tuple[int, int, int, int, Fraction]] = []

    for u in range(ulo, uhi + 1):
        N = n0 * (n0 + u)
        first_v = vlo + ((-N - vlo) % u)
        for v in range(first_v, vhi + 1, u):
            w = (N + v) // u
            B = N * w
            g = gcd(v, B)
            m, nb = v // g, B // g
            pair_all = pair_strict = 0

            # If a<=b<=c and m/nb=1/a+1/b+1/c, then
            # nb/m<a<=3nb/m.  After fixing a, enumerate the binary tail exactly.
            for a in range(nb // m + 1, (3 * nb) // m + 1):
                p, q = m * a - nb, nb * a
                gg = gcd(p, q)
                p, q = p // gg, q // gg
                blo = max(a, q // p + 1)
                bhi = (2 * q) // p
                for b in range(blo, bhi + 1):
                    denominator = p * b - q
                    numerator = q * b
                    if denominator <= 0 or numerator % denominator:
                        continue
                    c = numerator // denominator
                    if c < b:
                        continue

                    # Exact equation and repeated-denominator factor identities.
                    assert m * a * b * c == nb * (a * b + a * c + b * c)
                    if a == b:
                        assert (m * a - 2 * nb) * (m * c - nb) == 2 * nb * nb
                    if b == c:
                        assert (m * a - nb) * (m * b - 2 * nb) == 2 * nb * nb

                    pair_all += 1
                    is_strict = a < b < c
                    pair_strict += int(is_strict)
                    d = relative_gcd_d(m, nb, a, b, c)
                    d_count[d] += 1
                    central = float(Fraction(nb, m)) ** (1 / 3)
                    ratio = d / central
                    band = (
                        "<1/4"
                        if ratio < 0.25
                        else "1/4-1/2"
                        if ratio < 0.5
                        else "1/2-1"
                        if ratio < 1
                        else "1-2"
                        if ratio < 2
                        else "2-4"
                        if ratio < 4
                        else ">=4"
                    )
                    bands[band] += 1

            pairs += 1
            triples += pair_all
            strict += pair_strict
            repeated += pair_all - pair_strict
            if pair_all:
                nonzero += 1
                top_pairs.append((pair_all, pair_strict, u, v, Fraction(nb, m)))

    top_pairs.sort(reverse=True)
    return {
        "n": n0,
        "X": X,
        "rounded_u_range": [ulo, uhi],
        "rounded_v_range": [vlo, vhi],
        "uv_pairs": pairs,
        "nonzero_pairs": nonzero,
        "all_ordered_triples": triples,
        "strict_triples": strict,
        "repeated_triples": repeated,
        "strict_fraction": fs(Fraction(strict, triples)),
        "top_d_values": [[d, count] for d, count in d_count.most_common(20)],
        "d_over_R_cuberoot_bands": dict(sorted(bands.items())),
        "top_pairs": [
            {
                "all": a,
                "strict": s,
                "u": u,
                "v": v,
                "reduced_B_over_v": fs(r),
            }
            for a, s, u, v, r in top_pairs[:20]
        ],
    }


def main() -> None:
    result = {
        "schema": "erdos148.round7.disjoint_critical_window_check.v2",
        "exact_critical_identities": critical_identities(),
        "disjoint_relative_gcd_check": check_disjoint_refinement(),
        "lifting_quadratic_check": check_lifting_quadratic(),
        "exhaustive_sample_is_not_asymptotic_proof": True,
        "sample": sample_box(),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
