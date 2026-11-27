#!/usr/bin/env python3
"""Exact certificate for the residual second layer in Erdos Problem #301.

The first layer is Wang's Div(720)-minus-{1} configuration.  Its standard
valuation packing occupies exactly the nonzero residues modulo (5,3,2) at
the primes (2,3,5).  This verifier constructs pairwise disjoint
unit-fraction triples entirely in the zero residue, checks a finite
29-triple certificate, and evaluates its countable geometric extension.

All theorem constants use fractions.Fraction.  The optional finite search
at the end exhausts a precisely stated 63-vertex binary macro box and is not
used to justify the stronger countable extension.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from fractions import Fraction
from functools import lru_cache
from math import prod
from pathlib import Path


BASE_UPPER = Fraction(667, 806)
D720 = (
    2, 3, 4, 5, 6, 8, 9, 10, 12, 15, 16, 18, 20, 24, 30,
    36, 40, 45, 48, 60, 72, 80, 90, 120, 144, 180, 240, 360, 720,
)
ORIGINAL_PRIMES = (2, 3, 5)
ORIGINAL_PERIODS = (5, 3, 2)

MACRO_BASES = (32, 25, 7, 13, 19, 31)
MACRO_NAMES = ("32", "25", "7", "13", "19", "31")


def valuation(n: int, prime: int) -> int:
    answer = 0
    while n % prime == 0:
        n //= prime
        answer += 1
    return answer


def fraction_text(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def zero_mod_density(prime: int, period: int) -> Fraction:
    """Density of nonnegative valuations congruent to zero mod period."""
    return Fraction(prime - 1, prime) / (
        1 - Fraction(1, prime**period)
    )


def reciprocal_identity(edge: tuple[int, int, int]) -> bool:
    target, right_one, right_two = edge
    return Fraction(1, target) == (
        Fraction(1, right_one) + Fraction(1, right_two)
    )


def finite_edges() -> list[dict[str, object]]:
    """The 29 pairwise vertex-disjoint triples in the finite certificate."""
    records: list[dict[str, object]] = []

    def append(family: str, parameters: dict[str, int], scale: int,
               base_edge: tuple[int, int, int]) -> None:
        edge = tuple(scale * value for value in base_edge)
        records.append({
            "family": family,
            "parameters": parameters,
            "scale": scale,
            "vertices": edge,
            "maximum": max(edge),
            "weight": fraction_text(Fraction(1, max(edge))),
        })

    # 1/31 = 1/32 + 1/992.
    append("31+1=32", {}, 1, (31, 32, 992))

    # 1/175 = 1/224 + 1/800, translated by 7^i 31^j.
    for i, j in itertools.product(range(2), repeat=2):
        append(
            "7+25=32",
            {"i7": i, "j31": j},
            7**i * 31**j,
            (175, 224, 800),
        )

    # 1/247 = 1/416 + 1/608, translated in four independent axes.
    for a, b, c, d in itertools.product(range(2), range(3), range(2), range(2)):
        append(
            "13+19=32",
            {"a25": a, "b7": b, "c13": c, "d31": d},
            25**a * 7**b * 13**c * 31**d,
            (247, 416, 608),
        )

    return records


def verify_finite_certificate() -> dict[str, object]:
    records = finite_edges()
    edges = [tuple(record["vertices"]) for record in records]
    flattened = [value for edge in edges for value in edge]

    assert len(records) == 29
    assert all(len(set(edge)) == 3 for edge in edges)
    assert all(reciprocal_identity(edge) for edge in edges)
    assert len(flattened) == 87
    assert len(set(flattened)) == 87

    # Every second-layer vertex is in the zero original residue.  Conversely,
    # Div(720)-minus-{1} runs through all 29 nonzero original residues.
    zero = (0, 0, 0)
    second_residues = {
        tuple(valuation(d, p) % period for p, period in
              zip(ORIGINAL_PRIMES, ORIGINAL_PERIODS))
        for d in flattened
    }
    first_residues = {
        tuple(valuation(d, p) % period for p, period in
              zip(ORIGINAL_PRIMES, ORIGINAL_PERIODS))
        for d in D720
    }
    all_original_residues = set(itertools.product(
        *(range(period) for period in ORIGINAL_PERIODS)
    ))
    assert second_residues == {zero}
    assert first_residues == all_original_residues - {zero}

    # These residues uniquely decode every vertex of the finite second layer,
    # proving disjointness of mD for scaling factors whose valuations are zero
    # modulo the listed periods.
    decode_primes = (2, 5, 7, 13, 19, 31)
    decode_periods = (10, 4, 3, 3, 2, 2)
    decode_records = {
        d: tuple(valuation(d, p) % period for p, period in
                 zip(decode_primes, decode_periods))
        for d in flattened
    }
    assert len(set(decode_records.values())) == len(flattened)

    density = prod(
        (
            zero_mod_density(2, 10),
            zero_mod_density(3, 3),
            zero_mod_density(5, 4),
            zero_mod_density(7, 3),
            zero_mod_density(13, 3),
            zero_mod_density(19, 2),
            zero_mod_density(31, 2),
        ),
        start=Fraction(1),
    )
    score = sum((Fraction(1, max(edge)) for edge in edges), Fraction())
    gain = density * score
    upper_bound = BASE_UPPER - gain

    assert density == Fraction(1225, 6039)
    assert score == Fraction(163, 34720)
    assert gain == Fraction(5705, 5990688)
    assert upper_bound == Fraction(64374043, 77878944)

    edge_digest = hashlib.sha256(json.dumps(
        records, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    return {
        "edge_count": len(edges),
        "vertex_count": len(flattened),
        "all_vertices_distinct": True,
        "all_reciprocal_identities_exact": True,
        "original_first_layer_residue_count": len(first_residues),
        "original_second_layer_residues": [zero],
        "decode_primes": decode_primes,
        "decode_periods": decode_periods,
        "finite_scaling_density": fraction_text(density),
        "finite_reciprocal_maximum_sum": fraction_text(score),
        "finite_additional_omission": fraction_text(gain),
        "finite_joint_upper_bound": fraction_text(upper_bound),
        "edge_records_sha256": edge_digest,
        "edges": records,
    }


def verify_countable_extension() -> dict[str, object]:
    """Evaluate the explicit geometric exhaustion of the finite pattern."""
    density = prod(
        (
            zero_mod_density(2, 10),
            zero_mod_density(3, 3),
            zero_mod_density(5, 4),
            Fraction(6, 7),   # v_7(m)=0 exactly
            Fraction(12, 13), # v_13(m)=0 exactly
            zero_mod_density(19, 2),
            zero_mod_density(31, 2),
        ),
        start=Fraction(1),
    )
    family_31 = Fraction(1, 992)
    family_7_25 = (
        Fraction(1, 800) * Fraction(7, 6) * Fraction(32, 31)
    )
    family_13_19 = (
        Fraction(1, 608)
        * Fraction(26, 25)
        * Fraction(7, 6)
        * Fraction(13, 12)
        * Fraction(32, 31)
    )
    score = family_31 + family_7_25 + family_13_19
    gain = density * score
    upper_bound = BASE_UPPER - gain

    assert density == Fraction(34200, 169169)
    assert score == Fraction(20123, 4240800)
    assert gain == Fraction(20123, 20976956)
    assert upper_bound == Fraction(17339219, 20976956)

    # Finite collision checks for the first four levels in both unbounded axes.
    # The written proof supplies the general exponent-pattern injection; this
    # bounded check is only a falsification test and is not extrapolated.
    sample_edges: list[tuple[int, int, int]] = [(31, 32, 992)]
    for i, j in itertools.product(range(4), range(2)):
        scale = 7**i * 31**j
        sample_edges.append(tuple(scale * x for x in (175, 224, 800)))
    for a, b, c, d in itertools.product(range(2), range(4), range(4), range(2)):
        scale = 25**a * 7**b * 13**c * 31**d
        sample_edges.append(tuple(scale * x for x in (247, 416, 608)))
    sample_vertices = [x for edge in sample_edges for x in edge]
    assert len(sample_vertices) == len(set(sample_vertices))
    assert all(reciprocal_identity(edge) for edge in sample_edges)

    return {
        "scaling_conditions": [
            "v2=0 mod 10", "v3=0 mod 3", "v5=0 mod 4",
            "v7=0 exactly", "v13=0 exactly", "v19=0 mod 2",
            "v31=0 mod 2",
        ],
        "scaling_density": fraction_text(density),
        "family_reciprocal_sums": {
            "31+1=32": fraction_text(family_31),
            "7+25=32": fraction_text(family_7_25),
            "13+19=32": fraction_text(family_13_19),
        },
        "total_reciprocal_maximum_sum": fraction_text(score),
        "additional_omission": fraction_text(gain),
        "joint_upper_bound": fraction_text(upper_bound),
        "sample_falsification_levels": {"v7": 4, "v13": 4},
        "sample_edge_count": len(sample_edges),
        "sample_vertices_pairwise_distinct": True,
    }


def exhaustive_binary_box_search() -> dict[str, object]:
    """Exhaust all two-term identities and exact matchings in one finite box.

    Complete range: all 63 nonidentity monomials 32^a 25^b 7^c 13^d
    19^e 31^f with every exponent in {0,1}; all triples (x,y,z) from
    this set satisfying 1/x=1/y+1/z; and all vertex-disjoint subsets of
    the resulting identity list (by exact memoized include/exclude recursion).
    """
    vectors = [
        vector for vector in itertools.product((0, 1), repeat=6)
        if any(vector)
    ]
    vectors.sort(key=lambda vector: prod(
        base**exponent for base, exponent in zip(MACRO_BASES, vector)
    ))
    values = [
        prod(base**exponent for base, exponent in zip(MACRO_BASES, vector))
        for vector in vectors
    ]
    edges: list[tuple[int, int, int]] = []
    for target_index, target in enumerate(values):
        for left_index, right_index in itertools.combinations(
            range(target_index + 1, len(values)), 2
        ):
            if Fraction(1, target) == (
                Fraction(1, values[left_index])
                + Fraction(1, values[right_index])
            ):
                edges.append((target_index, left_index, right_index))
    assert len(values) == 63
    assert len(edges) == 32

    weights = [Fraction(1, max(values[i] for i in edge)) for edge in edges]
    neighborhoods: list[int] = []
    for edge in edges:
        edge_set = set(edge)
        mask = 0
        for index, other in enumerate(edges):
            if edge_set.intersection(other):
                mask |= 1 << index
        neighborhoods.append(mask)

    nodes = 0

    @lru_cache(None)
    def optimum(mask: int) -> tuple[Fraction, int]:
        nonlocal nodes
        nodes += 1
        if mask == 0:
            return Fraction(), 0
        candidates = [i for i in range(len(edges)) if mask >> i & 1]
        pivot = max(
            candidates,
            key=lambda i: ((neighborhoods[i] & mask).bit_count(), weights[i]),
        )
        excluded_value, excluded_set = optimum(mask & ~(1 << pivot))
        included_value, included_set = optimum(mask & ~neighborhoods[pivot])
        included_value += weights[pivot]
        included_set |= 1 << pivot
        if included_value > excluded_value:
            return included_value, included_set
        return excluded_value, excluded_set

    optimum_value, optimum_mask = optimum((1 << len(edges)) - 1)
    chosen = [i for i in range(len(edges)) if optimum_mask >> i & 1]
    chosen_vertex_sets = [set(edges[i]) for i in chosen]
    assert all(
        chosen_vertex_sets[i].isdisjoint(chosen_vertex_sets[j])
        for i in range(len(chosen_vertex_sets))
        for j in range(i + 1, len(chosen_vertex_sets))
    )
    assert optimum_value == Fraction(14237, 3298400)
    assert len(chosen) == 11
    assert nodes == 6229

    edge_records = [
        {
            "vertices": [values[i] for i in edge],
            "weight": fraction_text(weight),
        }
        for edge, weight in zip(edges, weights)
    ]
    digest = hashlib.sha256(json.dumps(
        edge_records, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    return {
        "scope": (
            "All 63 nonidentity monomials in the binary macro box; all "
            "two-right-term reciprocal identities among them; all "
            "vertex-disjoint identity subsets. No claim beyond this box."
        ),
        "macro_bases": MACRO_BASES,
        "vertex_count": len(values),
        "identity_count": len(edges),
        "exact_dynamic_program_states": nodes,
        "optimum_matching_edge_count": len(chosen),
        "optimum_reciprocal_maximum_sum": fraction_text(optimum_value),
        "chosen_edge_indices": chosen,
        "identity_records_sha256": digest,
        "identity_records": edge_records,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    payload = {
        "schema_version": "amra.erdos301.joint_residual_certificate.v1",
        "scope_boundary": (
            "The original problem remains open. The certificate combines the "
            "published/preprint 720 first layer with a new disjoint residual "
            "second layer; it neither proves the conjectural 1/2 asymptotic nor "
            "certifies the forum value 319/390."
        ),
        "finite_certificate": verify_finite_certificate(),
        "countable_extension": verify_countable_extension(),
        "complete_finite_search": exhaustive_binary_box_search(),
    }
    rendered = json.dumps(payload, indent=2) + "\n"
    if args.output is not None:
        args.output.write_text(rendered)
    print(rendered, end="")


if __name__ == "__main__":
    main()
