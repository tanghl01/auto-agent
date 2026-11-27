#!/usr/bin/env python3
"""Exact 30-residue dual certificate for the fractional 720 punctured box.

All arithmetic is fractions.Fraction.  No optimizer is used.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from fractions import Fraction
from pathlib import Path


PERIODS = (5, 3, 2)
PRIMES = (2, 3, 5)
ZERO = (0, 0, 0)
RESIDUES = tuple(itertools.product(*(range(period) for period in PERIODS)))
PUNCTURED_BOX = tuple(residue for residue in RESIDUES if residue != ZERO)


def weight(vector: tuple[int, int, int]) -> Fraction:
    denominator = 1
    for prime, exponent in zip(PRIMES, vector):
        denominator *= prime**exponent
    return Fraction(1, denominator)


def add_mod(left: tuple[int, int, int],
            right: tuple[int, int, int]) -> tuple[int, int, int]:
    return tuple(
        (left[i] + right[i]) % PERIODS[i] for i in range(3)
    )  # type: ignore[return-value]


def dual_residue_multiplier(residue: tuple[int, int, int]) -> Fraction:
    if residue == ZERO:
        return Fraction(0)
    return Fraction(1, len(PUNCTURED_BOX)) / weight(residue)


def coverage_ratio(residue: tuple[int, int, int]) -> Fraction:
    """Return sum_b y(c+b)/w(c), which depends only on c modulo periods."""
    return sum(
        (
            weight(offset)
            * dual_residue_multiplier(add_mod(residue, offset))
            for offset in PUNCTURED_BOX
        ),
        Fraction(0),
    )


def closed_form_coverage_ratio(
    residue: tuple[int, int, int],
) -> Fraction:
    """Independently evaluate the factored residue formula."""
    if residue == ZERO:
        return Fraction(1)
    full_box_sum = Fraction(1)
    for period, prime, coordinate in zip(PERIODS, PRIMES, residue):
        no_wrap = (period - coordinate) * prime**coordinate
        wrap = Fraction(coordinate, prime ** (period - coordinate))
        full_box_sum *= no_wrap + wrap
    negative_residue = tuple(
        (-coordinate) % period
        for coordinate, period in zip(residue, PERIODS)
    )
    removed_terms = Fraction(1, 1) / weight(residue)
    removed_terms += weight(negative_residue)  # type: ignore[arg-type]
    return (full_box_sum - removed_terms) / len(PUNCTURED_BOX)


def render_fraction(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    coverages = {residue: coverage_ratio(residue) for residue in RESIDUES}
    nonzero_minimum = min(
        (value, residue)
        for residue, value in coverages.items()
        if residue != ZERO
    )
    nonzero_minimizers = tuple(
        residue
        for residue, value in coverages.items()
        if residue != ZERO and value == nonzero_minimum[0]
    )
    cell_dual_mass = sum(
        (
            weight(residue) * dual_residue_multiplier(residue)
            for residue in RESIDUES
        ),
        Fraction(0),
    )
    geometric_factor = Fraction(1)
    for prime, period in zip(PRIMES, PERIODS):
        geometric_factor /= 1 - Fraction(1, prime**period)
    total_dual_mass = cell_dual_mass * geometric_factor

    assert len(RESIDUES) == 30
    assert len(PUNCTURED_BOX) == 29
    assert all(
        coverages[residue] == closed_form_coverage_ratio(residue)
        for residue in RESIDUES
    )
    assert coverages[ZERO] == 1
    assert all(
        coverages[residue] > 1 for residue in RESIDUES if residue != ZERO
    )
    assert nonzero_minimum == (Fraction(741, 464), (1, 0, 0))
    assert nonzero_minimizers == ((1, 0, 0),)
    assert cell_dual_mass == 1
    assert geometric_factor == Fraction(450, 403)
    assert total_dual_mass == Fraction(450, 403)

    coverage_records = [
        {
            "residue": residue,
            "coverage_ratio": render_fraction(coverages[residue]),
            "slack": render_fraction(coverages[residue] - 1),
        }
        for residue in RESIDUES
    ]
    digest = hashlib.sha256(
        json.dumps(
            coverage_records, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    payload = {
        "periods": PERIODS,
        "primes": PRIMES,
        "residue_count": len(RESIDUES),
        "punctured_box_size": len(PUNCTURED_BOX),
        "dual_formula": (
            "z(0,0,0)=0; z(r)=1/(29*w(r)) for every nonzero residue"
        ),
        "closed_form_crosscheck": (
            "All direct modular sums agree with the independently factored "
            "30-residue formula."
        ),
        "zero_residue_coverage": render_fraction(coverages[ZERO]),
        "minimum_nonzero_coverage": {
            "residues": nonzero_minimizers,
            "value": render_fraction(nonzero_minimum[0]),
            "strict_slack": render_fraction(nonzero_minimum[0] - 1),
        },
        "cell_dual_mass": render_fraction(cell_dual_mass),
        "geometric_factor": render_fraction(geometric_factor),
        "total_dual_mass": render_fraction(total_dual_mass),
        "coverage_records_sha256": digest,
        "coverage_records": coverage_records,
        "conclusion": (
            "Every feasible nonnegative fractional packing has weighted mass "
            "at most 450/403; equality uniquely forces the standard "
            "(5,3,2)-lattice indicator."
        ),
    }
    rendered = json.dumps(payload, indent=2) + "\n"
    if args.output is not None:
        args.output.write_text(rendered)
    print(rendered, end="")


if __name__ == "__main__":
    main()
