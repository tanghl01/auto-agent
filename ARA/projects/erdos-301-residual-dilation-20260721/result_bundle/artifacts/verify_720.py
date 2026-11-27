#!/usr/bin/env python3
"""Exact, self-contained verifier for the 720 divisor-block certificate.

All reciprocal identities are converted to integer subset sums using 720/d.
The maximum independent set is then computed by exact exhaustive recursion.
"""

from collections import defaultdict
from fractions import Fraction
from functools import lru_cache


D = [
    2, 3, 4, 5, 6, 8, 9, 10, 12, 15, 16, 18, 20, 24, 30, 36,
    40, 45, 48, 60, 72, 80, 90, 120, 144, 180, 240, 360, 720,
]

CLAIMED_ALPHA = [
    1, 2, 3, 4, 4, 5, 6, 7, 7, 7, 8, 9, 9, 9, 9,
    10, 10, 10, 10, 10, 11, 11, 11, 11, 11, 11, 11, 11, 11,
]

# Lower-bound witnesses printed in the preprint; every one is checked below.
WITNESSES = {
    1:[2], 2:[2,3], 3:[2,3,4], 4:[2,3,4,5], 5:[2,3,4,5],
    6:[2,3,4,5,8], 7:[2,3,4,5,8,9], 8:[2,3,4,5,8,9,10],
    9:[3,4,5,6,8,9,10], 10:[3,4,5,6,8,9,10],
    11:[3,4,5,6,8,9,10,16], 12:[2,4,5,8,9,10,15,16,18],
    13:[2,5,8,9,10,12,15,16,18], 14:[2,5,8,9,10,12,15,16,18],
    15:[2,3,5,8,9,12,15,16,30],
    16:[2,5,8,9,10,15,16,20,24,36],
    17:[2,4,8,9,15,16,18,20,36,40],
    18:[2,9,10,12,16,18,20,24,40,45],
    19:[2,5,8,10,15,16,18,20,24,45],
    20:[2,3,4,8,9,15,16,36,40,45],
    21:[2,3,4,5,8,15,16,18,40,45,72],
    22:[2,3,4,5,9,15,16,24,30,36,80],
    23:[2,3,4,5,15,16,24,30,45,72,80],
    24:[2,3,4,5,9,15,16,24,30,36,80],
    25:[2,4,8,9,40,45,48,60,80,90,144],
    26:[2,3,4,5,9,15,16,36,80,90,144],
    27:[2,3,4,8,9,15,16,20,36,40,90],
    28:[2,4,8,9,10,24,30,36,60,144,360],
    29:[2,3,4,8,9,15,20,36,40,80,90],
}


def minimal_edges(edges):
    out = []
    for edge in sorted(set(edges), key=lambda e: (e.bit_count(), e)):
        if not any((small & edge) == small for small in out):
            out.append(edge)
    return tuple(out)


def enumerate_edges():
    weights = [720 // d for d in D]
    by_sum = defaultdict(list)
    by_sum[0] = [0]
    # Every target is at most 360, so larger partial sums are irrelevant.
    for i, weight in enumerate(weights):
        additions = []
        for total, masks in list(by_sum.items()):
            new_total = total + weight
            if new_total <= max(weights):
                additions.extend((new_total, mask | (1 << i)) for mask in masks)
        for total, mask in additions:
            by_sum[total].append(mask)

    edges = []
    for i, weight in enumerate(weights):
        target_bit = 1 << i
        for rhs in by_sum[weight]:
            if rhs and not (rhs & target_bit):
                edges.append(rhs | target_bit)
    return minimal_edges(edges)


def independent(mask, edges):
    return not any(mask & edge == edge for edge in edges)


def maximum_independent_set(n, edges):
    """Return an exact maximum set, exploring both branches at every vertex."""
    full = (1 << n) - 1
    edges_by_vertex = [[] for _ in range(n)]
    for edge in edges:
        bits = edge
        while bits:
            bit = bits & -bits
            edges_by_vertex[bit.bit_length() - 1].append(edge)
            bits ^= bit

    best_mask = 0
    nodes = 0

    @lru_cache(None)
    def search(chosen, candidates):
        nonlocal best_mask, nodes
        nodes += 1
        if chosen.bit_count() + candidates.bit_count() <= best_mask.bit_count():
            return
        if not candidates:
            if chosen.bit_count() > best_mask.bit_count():
                best_mask = chosen
            return

        # Branch on the candidate occurring in most currently relevant edges.
        cand_bits = candidates
        vertex = -1
        score = -1
        while cand_bits:
            bit = cand_bits & -cand_bits
            i = bit.bit_length() - 1
            current_score = sum(
                1 for edge in edges_by_vertex[i]
                if (edge & ~(chosen | candidates)) == 0
            )
            if current_score > score:
                vertex, score = i, current_score
            cand_bits ^= bit

        bit = 1 << vertex
        rest = candidates ^ bit
        with_vertex = chosen | bit
        if all(with_vertex & edge != edge for edge in edges_by_vertex[vertex]):
            search(with_vertex, rest)
        search(chosen, rest)

    search(0, full)
    return best_mask, nodes


def independent_set_exists(n, target, edges):
    """Exact decision search; returns whether a target-set exists and node count."""
    full = (1 << n) - 1
    degree = [0] * n
    incident = [[] for _ in range(n)]
    for edge in edges:
        bits = edge
        while bits:
            bit = bits & -bits
            i = bit.bit_length() - 1
            degree[i] += 1
            incident[i].append(edge)
            bits ^= bit
    nodes = 0

    @lru_cache(None)
    def search(chosen, candidates):
        nonlocal nodes
        nodes += 1
        if chosen.bit_count() >= target:
            return True
        if chosen.bit_count() + candidates.bit_count() < target:
            return False
        bits = candidates
        vertex = -1
        best_degree = -1
        while bits:
            bit = bits & -bits
            i = bit.bit_length() - 1
            if degree[i] > best_degree:
                vertex, best_degree = i, degree[i]
            bits ^= bit
        bit = 1 << vertex
        rest = candidates ^ bit
        new_chosen = chosen | bit
        if all(new_chosen & edge != edge for edge in incident[vertex]):
            if search(new_chosen, rest):
                return True
        return search(chosen, rest)

    answer = search(0, full)
    return answer, nodes


def verify():
    full_edges = enumerate_edges()
    print(f"minimal_hyperedges={len(full_edges)}")
    alphas = []
    weighted_sum = Fraction()
    index = {d:i for i,d in enumerate(D)}
    for j in range(1, len(D) + 1):
        prefix = (1 << j) - 1
        edges = tuple(edge for edge in full_edges if not edge & ~prefix)
        alpha = CLAIMED_ALPHA[j-1]
        witness = sum(1 << index[d] for d in WITNESSES[j])
        assert witness.bit_count() == alpha and independent(witness, edges)
        larger_exists, nodes = independent_set_exists(j, alpha + 1, edges)
        assert not larger_exists
        alphas.append(alpha)
        values = [D[i] for i in range(j) if witness >> i & 1]
        print(f"j={j:2d} d={D[j-1]:3d} alpha={alpha:2d} "
              f"edges={len(edges):4d} nodes={nodes:8d} witness={values}")
        next_recip = Fraction(1, D[j]) if j < len(D) else Fraction()
        weighted_sum += (j - alpha) * (Fraction(1, D[j - 1]) - next_recip)

    assert alphas == CLAIMED_ALPHA, (alphas, CLAIMED_ALPHA)
    density = (
        Fraction(1, 2) / (1 - Fraction(1, 2**5))
        * Fraction(2, 3) / (1 - Fraction(1, 3**3))
        * Fraction(4, 5) / (1 - Fraction(1, 5**2))
    )
    omitted = density * weighted_sum
    print(f"weighted_sum={weighted_sum}")
    print(f"dilation_density={density}")
    print(f"forced_omission_density={omitted}")
    print(f"upper_bound={1-omitted}")
    assert weighted_sum == Fraction(139, 240)
    assert density == Fraction(120, 403)
    assert omitted == Fraction(139, 806)


if __name__ == "__main__":
    verify()
