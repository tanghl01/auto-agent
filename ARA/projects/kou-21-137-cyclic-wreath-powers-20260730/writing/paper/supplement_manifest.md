# Computational supplement manifest

This directory is the computational supplement to *Power-Value Closure in
Prime Cyclic Wreath Products: An Exact Criterion and a Minimum-Order
Exponent-Eight 2-Group Classification*.  It contains the complete local evidence needed to
inspect and rerun the three computer-assisted classification theorems.
Paths below are relative to the directory containing `main.tex`.

## Scope and result

The certified scope is every SmallGroups catalogue coordinate at orders
`1, 2, 4, 8, 16, 32, 64, 128`, a total of 2669 isomorphism types.  The
target predicate is:

1. the group has exponent exactly 8;
2. its raw square-value set is closed under the group operation;
3. that value subgroup is nonabelian.

The certificate records no hit below order 128 and the ordered order-128
hit list

```text
928, 929, 930, 931, 932, 933, 934, 935, 936, 937
```

## Included files

| File | Bytes | SHA-256 |
|---|---:|---|
| `../../result_bundle/artifacts/all_cayley_tables.txt.gz` | 15,789,051 | `c740fdcc2899e076798d8540a690503dd3464e5b20fbf6c4ab3be0ef283a624f` |
| `supplement/classification_certificate.json` | 946,412 | `dde78d035b2ba833538a6dfb743a685c8b1a1b4b16a69084afd11043da45805f` |
| `supplement/enumerate_smallgroups_tables.g` | 2,363 | `7bbc763ba4de79b953f8a5a965c5df61b883402cc7d3b6487934dcbee7444c6d` |
| `supplement/gap_predicate_crosscheck.g` | 5,002 | `33d364f9f1775ce1b2bc0db1c679df5fc8e41435613df6eb9dd02c765c0a84f2` |
| `supplement/gap_predicate_crosscheck.txt` | 14,268 | `2d6c709df7b94d3160a9ccefeddfd93bce1ffd1738ac5f6adedba61f9c63636e` |
| `supplement/verify_smallgroups_classification.py` | 26,164 | `b960f9c6ebc2dfd7c2abe67c902ae91a583c3b4e211b28f0ef0c604a27f82807` |
| `supplement/requirements-replay.txt` | 13 | `7bd6b8946940b79948c548c8048e545684b91c8edc9444d8dfc0c8f76a97c0a7` |
| `supplement/validate_order128_structure.g` | 15,112 | `67b021115d53646a52975fcf3439289ad5efa5b191136bfc7320fff1e3cd9a8e` |
| `supplement/validate_order128_parameter_orbits.g` | 8,818 | `a2cfb64dde30695380783f301881bb9d3518f56494a8519bc59c86048548daad` |
| `supplement/order128_structure.txt` | 262 | `2b3a27a96043d4b1640dd2ce735f1940e717d6f16de7d5aed39daac2e09cc60f` |
| `supplement/order128_parameter_orbits.txt` | 109 | `0567e3888c461c040e9446cab2c12b1c462747ba44163b9a9ac9765114e8f58c` |
| `supplement/validate_general_prime_wreath_criterion.g` | 2,605 | `3b1916734ea982a87e4b8eed3de4ba3439687f3a81a0ee412e2f61c9c0a17374` |
| `supplement/validate_general_prime_finite_seeds.g` | 3,893 | `0d664e16dfe84ed80229464171b3477eaf9b8a16c34ae670b9d0b4ec14188490` |
| `supplement/validate_semiextraspecial_square_surjectivity.g` | 6,042 | `ac1ffd3e032b97cb093e40ecb2847668d95ec2a00a88c929a7d18162838b4623` |
| `supplement/verification_summary.md` | 2,552 | `f7036555b7064bb3fdf8daaf20eca3a86f06cdd7cd01dcb6676480d15deea386` |

The JSON certificate is intentionally detailed rather than a summary.  It
contains an outcome and a multiplication-table hash for each of the 2669
coordinates, full invariants for all ten hits, the per-order summaries,
software versions, method declarations, and hashes of the generating
programs and raw streams.

## Exact full replay

The recorded environment used GAP 4.12.1, SmallGrp 1.5.3, Python 3, and
NumPy 2.3.5.  The Python dependency is pinned in
`supplement/requirements-replay.txt`.  The replay program accepts the GAP
executable and GAP root as command-line arguments, so the portable form
from the paper directory is:

```bash
python3 -m pip install -r supplement/requirements-replay.txt
KOU_GAP_BIN=/path/to/gap
KOU_GAP_ROOT=/path/to/gap-root
python3 supplement/verify_smallgroups_classification.py \
  --gap-binary "$KOU_GAP_BIN" \
  --gap-root "$KOU_GAP_ROOT" \
  --exporter supplement/enumerate_smallgroups_tables.g \
  --crosscheck supplement/gap_predicate_crosscheck.g \
  --output-dir replay
```

Here `/path/to/gap-root` is the directory that a local GAP installation
accepts after `gap -l`.  No user-specific path is required by the replay
format.  For exact provenance, the recorded AMRA run used the same command
with the version-pinned GAP 4.12.1 binary and root exposed as environment
variables:

```bash
python3 supplement/verify_smallgroups_classification.py \
  --gap-binary "$KOU_GAP_BIN" \
  --gap-root "$KOU_GAP_ROOT" \
  --exporter supplement/enumerate_smallgroups_tables.g \
  --crosscheck supplement/gap_predicate_crosscheck.g \
  --output-dir replay
```

The verifier is fail-closed.  It maintains the exact expected set of
`(order, catalogue_id)` coordinates and rejects missing, duplicate, or
out-of-range coordinates; duplicate header, metadata, count, or completion
records; an unexpected catalogue count; a malformed table; a row or column
that is not a permutation; a missing two-sided identity or inverse; any
failed associativity triple; a table-hash mismatch; an incomplete exporter
envelope; or disagreement between the Python/table and GAP predicate
results.

The expected principal outputs are:

```text
replay/classification_certificate.json
  dde78d035b2ba833538a6dfb743a685c8b1a1b4b16a69084afd11043da45805f
replay/gap_predicate_crosscheck.txt
  2d6c709df7b94d3160a9ccefeddfd93bce1ffd1738ac5f6adedba61f9c63636e
replay/all_cayley_tables.txt.gz
  c740fdcc2899e076798d8540a690503dd3464e5b20fbf6c4ab3be0ef283a624f
```

The gzip output is deterministic (`mtime=0`).  A reviewer may first check
the supplied packet without rerunning:

```bash
sha256sum ../../result_bundle/artifacts/all_cayley_tables.txt.gz \
  supplement/classification_certificate.json \
  supplement/gap_predicate_crosscheck.txt
```

## Structural replay

The common-quotient and lift-orbit checks use the same caller-supplied GAP
variables as the full replay:

```bash
KOU_GAP_BIN=/path/to/gap
KOU_GAP_ROOT=/path/to/gap-root
mkdir -p replay

"$KOU_GAP_BIN" -l "$KOU_GAP_ROOT" -q \
  supplement/validate_order128_structure.g \
  | tee replay/order128_structure.txt

"$KOU_GAP_BIN" -l "$KOU_GAP_ROOT" -q \
  supplement/validate_order128_parameter_orbits.g \
  | tee replay/order128_parameter_orbits.txt
```

The expected terminal records are:

```text
PASS|Q_presentation_order=64|Q_id=[64,138]|target_iff_central_cover=10|D_types=6|Q_types=4|Camina_bases=5|near_misses=4|ordinary_wreath_endpoints=[928,937]
PARAMETERS|D=[ 928, 931, 929, 932, 929, 932, 930, 933 ]|Q=[ 934, 936, 935, 936, 935, 936, 935, 937 ]
DONE
PASS|D_action=S2_on_(a,b)_with_c_fixed|D_orbits=6|Q_action=GL(2,2)_on_(a+c,b+c)_with_c_fixed|Q_orbits=4
DONE
```

These complete outputs are archived as `order128_structure.txt` and
`order128_parameter_orbits.txt`; their hashes appear in the inventory
above.

## Independence and verification boundary

The two minimum-order implementations are independent at the
target-predicate level: the Python route receives raw tables and rebuilds
all operations and predicates, while the GAP route uses native group
objects and predicates.  They share the SmallGroups catalogue and export
environment.  Their agreement therefore catches predicate, parser, and
transport discrepancies, but cannot detect a catalogue error common to
both.  The two structural scripts provide additional relation-level and
presentation-level checks, but also use GAP.

These artifacts support computer-assisted theorems.  They are not a Lean
formalization or independent external replication.  The unchanged packet is
publicly archived as Zenodo version 1.0.0 at the immutable Version DOI
`10.5281/zenodo.21700749`; its archive SHA-256 is
`26c2225a296d4b6dfdbcb6b05478795c8b7c7d3030711e025f52c02953800974`.
