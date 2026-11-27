# Computational artifact review packet

## What is computer-assisted

Only the following manuscript results depend centrally on exhaustive
computation:

- minimum order 128 and the ten identifiers `SmallGroup(128,928..937)`;
- the characterization by centre of order 2 and quotient
  `SmallGroup(64,138)`;
- the two presentation patterns and their `6+4` parameter orbits.

The arbitrary-group closure criterion, the finite-seed reduction, the
semi-extraspecial square-map theorem, and the diagonal/augmentation theorem
have natural-language proofs in the manuscript.  Their bounded searches
are regression checks, not substitutes for those proofs.

## Inspectable attachment status

The complete computational attachment is present under `supplement/` in
the same manuscript tree as `main.tex`.  It includes the 15,789,051-byte
Cayley-table stream, the 946,412-byte per-group certificate, the
predicate-free table exporter, the table-only verifier, the native GAP
cross-check and transcript, and both order-128 structural verifiers.
`supplement_manifest.md` gives every byte size, SHA-256 digest, exact
command, expected output, and the evidence boundary.

Principal integrity records:

```text
all_cayley_tables.txt.gz
c740fdcc2899e076798d8540a690503dd3464e5b20fbf6c4ab3be0ef283a624f

classification_certificate.json
dde78d035b2ba833538a6dfb743a685c8b1a1b4b16a69084afd11043da45805f

gap_predicate_crosscheck.txt
2d6c709df7b94d3160a9ccefeddfd93bce1ffd1738ac5f6adedba61f9c63636e
```

## Evidence chain for the minimum theorem

1. `enumerate_smallgroups_tables.g` requires the catalogue counts
   `1,1,2,5,14,51,267,2328`, traverses every coordinate, and exports only
   raw multiplication tables and table hashes.  It never queries the
   target predicates.
2. `verify_smallgroups_classification.py` requires the exact set of 2669
   `(order, catalogue_id)` coordinates, each exactly once.  It rejects
   duplicate and out-of-range identifiers and duplicate envelope records.
   For every table it checks row and column permutations, the unique
   two-sided identity, two-sided inverses, element orders, and every
   ordered associativity triple.  It then reconstructs the raw square set,
   closure, noncommutativity, the derived subgroup, and the Frattini
   subgroup.
3. `gap_predicate_crosscheck.g` separately evaluates exponent, square-set
   closure, noncommutativity, and hit invariants using GAP group objects.
4. The certificate is written only if all per-order summaries and the
   ordered hit list agree.  It contains all 2669 outcomes rather than only
   the ten positive cases.
5. The certified result is

```json
{
  "scope": {
    "orders": [1, 2, 4, 8, 16, 32, 64, 128],
    "total_groups": 2669
  },
  "result": {
    "no_hit_below_128": true,
    "order_128_hit_ids": [928, 929, 930, 931, 932, 933, 934, 935, 936, 937]
  },
  "software": {
    "gap": "4.12.1",
    "smallgrp": "1.5.3"
  }
}
```

The per-order certificate summary is:

| order | groups | exponent 8 | closed squares among exponent-8 groups | nonabelian raw squares among exponent-8 groups | hits |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 0 | 0 | 0 | 0 |
| 2 | 1 | 0 | 0 | 0 | 0 |
| 4 | 2 | 0 | 0 | 0 | 0 |
| 8 | 5 | 1 | 1 | 0 | 0 |
| 16 | 14 | 5 | 5 | 0 | 0 |
| 32 | 51 | 21 | 11 | 0 | 0 |
| 64 | 267 | 137 | 60 | 4 | 0 |
| 128 | 2328 | 1269 | 493 | 55 | 10 |

## Evidence chain for the common quotient and lifts

`validate_order128_structure.g` constructs the displayed quotient
presentation, verifies order 64 and catalogue ID `[64,138]`, tests both
sides of the common-quotient equivalence across all 2328 order-128
catalogue groups, identifies exactly ten central covers, checks their stem
condition and common lower quotient, constructs all sixteen parameter
presentations, and identifies the resulting catalogue IDs.

More explicitly, the two sides are computed as separate complete ID
lists.  One list uses exponent, the raw square set, equality with its
generated subgroup, and noncommutativity.  The other uses
`Size(Centre(G)) = 2` and `IdGroup(G/Centre(G)) = [64,138]`.  The script
requires each list to equal `[928..937]`; it does not test the quotient
condition only on groups already selected by the target predicate.

Its terminal certificate is:

```text
PASS|Q_presentation_order=64|Q_id=[64,138]|target_iff_central_cover=10|D_types=6|Q_types=4|Camina_bases=5|near_misses=4|ordinary_wreath_endpoints=[928,937]
PARAMETERS|D=[ 928, 931, 929, 932, 929, 932, 930, 933 ]|Q=[ 934, 936, 935, 936, 935, 936, 935, 937 ]
DONE
```

`validate_order128_parameter_orbits.g` independently tests the normalized
generating changes at the relation level.  For each source presentation it
enumerates the six ordered bases of the relevant two-dimensional
`F_2`-space, all order-two lifts in the outside derived coset, and all
derived-subgroup corrections of two generators.  It verifies all seven
power relations, all twenty-one ordered commutator relations, and
generation before accepting a change.  Accepted changes therefore provide
explicit within-orbit isomorphisms.  Distinct SmallGroups IDs of orbit
representatives supply the logically separate certificate that no further
abstract isomorphisms merge the orbits.  The script returns:

```text
PASS|D_action=S2_on_(a,b)_with_c_fixed|D_orbits=6|Q_action=GL(2,2)_on_(a+c,b+c)_with_c_fixed|Q_orbits=4
DONE
```

The complete outputs are archived as
`supplement/order128_structure.txt` and
`supplement/order128_parameter_orbits.txt`; their hashes are recorded in
`supplement_manifest.md`.

## Calibration

The table and GAP implementations share the SmallGroups catalogue and GAP
export environment; they are separate predicate implementations, not
fully independent catalogue replications.  The structural verifiers add a
different presentation/relation check but remain GAP-based.  No
proof-assistant verification or external replication is claimed.

The artifact packet is inspectable as part of the manuscript tree and has
also been published unchanged as Zenodo version 1.0.0 under CC BY 4.0.
The immutable Version DOI is
<https://doi.org/10.5281/zenodo.21700749>; the deposited ZIP has SHA-256
`26c2225a296d4b6dfdbcb6b05478795c8b7c7d3030711e025f52c02953800974`.

The ARA pipeline retains the schema filename
`formal_proof_support_manifest.json` for compatibility.  In this project
the file is an evidence index, not a formal-proof artifact:
`target_theorems: []`, the six `allowed_claims` entries provide the
operative mapping, and `verification_status` is
`not_formally_verified`.
