# Reviewable supplementary proof package

This directory is part of the manuscript source supplied for review. It is a
review copy of theorem sources and exact verifiers used by the manuscript; it
is not a proof-assistant formalization.

## Provenance

- Published support snapshot: Zenodo version 1.1.0,
  DOI `10.5281/zenodo.21712313`.
- `supplement/ZENODO_V1_1_MANIFEST.sha256` is the manifest shipped in that
  published snapshot.
- `supplement/CLAIM_SCHEMA.json` is the deposited claim-level map for the ten
  parity-specific third-through-seventh bottom-layer statements and the
  nine individual top-depth identities, for nineteen claims in total.
- The files copied from the record preserve their bytes and relative
  theorem/verifier names.
- `supplement/proof_sources/FIXED_TOP_DEPTH_ASYMPTOTIC_THEOREM.md` is a
  manuscript-local proof source from the final AMRA campaign. Its marked
  finite-loss lemma and determinant cancellation are reproduced in
  `sections/top_window.tex`; it is not represented as part of Zenodo v1.1.0.

## Canonical deposited replay

After downloading and extracting the cited Zenodo archive, the only
canonical full-package command is:

```text
bash replay_all.sh
```

It validates the published manifest, builds the fully version-pinned
CPython 3.12.3 environment, runs all 47 deposited tests, checks the exact
suite counts, and emits a machine-readable JSON `PASS` record. The local
command below is a smaller review-copy convenience and is not an alternate
definition of the deposited replay.

## Claim-to-file map

| Claim | Human proof source | Exact verifier |
|---|---|---|
| Complete-split and first-spoke reduction | `supplement/proof_sources/fixed_page_general_structure.md`; `supplement/proof_sources/base4_newton_extraction.md` | `supplement/code/q1_reduction/` |
| Support and first active layer | `supplement/proof_sources/first_active_newton_theorem.md`; `supplement/proof_sources/first_active_newton_independent_audit.md` | exact base-four reconstruction under `supplement/code/q1_reduction/` |
| Third active layer | `supplement/proof_sources/THIRD_LAYER_OR_FIXED_R_THEOREM.md` | `supplement/code/third_layer_2026-07-30/`; independent reconstruction under `supplement/code/independent_newton_audit_2026-07-30/` |
| Fourth active layer | `supplement/proof_sources/FOURTH_ACTIVE_NEWTON_THEOREM.md` | `supplement/code/fourth_layer_2026-07-30/` |
| Fifth active layer | `supplement/proof_sources/FIFTH_ACTIVE_NEWTON_THEOREM.md` | `supplement/code/fifth_layer_2026-07-30/` |
| Sixth active layer | `supplement/proof_sources/SIXTH_ACTIVE_NEWTON_THEOREM.md` | `supplement/code/sixth_layer_2026-07-30/` |
| Seventh active layer | `supplement/proof_sources/SEVENTH_ACTIVE_NEWTON_THEOREM.md` | `supplement/code/seventh_layer_2026-07-30/` |
| Uniform bottom heat estimate | `supplement/proof_sources/growing_depth_theorem.md` | theorem and independent tests in the published record |
| Marked top-degree cancellation | `supplement/proof_sources/FIXED_TOP_DEPTH_ASYMPTOTIC_THEOREM.md` | exact profile reconstruction in the top-tail directory |
| Top nine and growing top window | top theorem/audit files under `supplement/proof_sources/` | `supplement/code/top_newton_tail_2026-07-30/` |

## Local replay

From the manuscript directory:

```text
python -m pytest -q \
  supplement/code/q1_reduction \
  supplement/code/independent_newton_audit_2026-07-30 \
  supplement/code/third_layer_2026-07-30 \
  supplement/code/fourth_layer_2026-07-30 \
  supplement/code/fifth_layer_2026-07-30 \
  supplement/code/sixth_layer_2026-07-30 \
  supplement/code/seventh_layer_2026-07-30 \
  supplement/code/top_newton_tail_2026-07-30
```

All computations use integer or rational arithmetic for proof premises.
Floating-point illustrations, where present in the wider research archive,
are not used by the manuscript theorems.

## Theorem-specific local replay

The full deposited replay remains `bash replay_all.sh`. For a targeted
review of one finite theorem group in the manuscript source tree, run:

```text
python3 -m pytest -q supplement/code/third_layer_2026-07-30/test_verify_third_active_newton.py
python3 -m pytest -q supplement/code/fourth_layer_2026-07-30/test_verify_fourth_active_newton.py
python3 -m pytest -q supplement/code/fifth_layer_2026-07-30/test_verify_fifth_active_newton.py
python3 -m pytest -q supplement/code/sixth_layer_2026-07-30/test_verify_sixth_active_newton.py
python3 -m pytest -q supplement/code/seventh_layer_2026-07-30/test_verify_seventh_active_newton.py
python3 -m pytest -q supplement/code/top_newton_tail_2026-07-30/test_verify_top_nine_newton_tail.py supplement/code/top_newton_tail_2026-07-30/test_independent_verify_top_nine.py
```

The five bottom commands respectively certify schema IDs
`bottom_layer_3_{odd,even}` through `bottom_layer_7_{odd,even}`. The final
command certifies `top_depth_0` through `top_depth_8`. The exact identifiers,
stable ranges, residual sets, proof sources, and verifier outputs are
enumerated in `supplement/CLAIM_SCHEMA.json`.
The machine-readable `supplement/LOCAL_PATH_MAP.json` gives the two
prefix rewrites that turn every deposited proof-source and verifier path
in that schema into a path inside the relocated review subset.
