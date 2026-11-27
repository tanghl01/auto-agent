# Replay instructions

## Canonical replay

From the extracted archive root, run exactly:

```bash
bash replay_all.sh
```

This command first validates every deposited byte against
`MANIFEST.sha256`, requires CPython 3.12.3, creates an isolated environment,
installs the exact direct and transitive versions in
`environment/requirements.txt`, and runs all
five reduction tests and all 42 endpoint tests from their required working
directories.  It then runs the nineteen-entry claim audit in
`claim_audit.py`.  It exits nonzero on any manifest, environment, test, suite
count, or claim mismatch.  Its final standard-output line is a JSON object
with `"status": "PASS"`, `"manifest": "PASS"`, `"total_tests": 47`,
`"claim_audit": "PASS"`, and `"claim_count": 19`.
That JSON line is the canonical machine-readable success criterion.

## Environment

The deposited snapshot was tested with CPython 3.12.3 on Linux.  The
canonical script performs the following environment setup.  For diagnostic
manual replay only, the equivalent commands are:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r environment/requirements.txt
```

All exact certificate arithmetic uses Python integers, `fractions.Fraction`,
or SymPy exact domains. Floating-point output, where present, is diagnostic
only.

## Complete curated replay

The canonical route is `bash replay_all.sh`.  To diagnose one suite
separately, run the reduction checks:

```bash
cd code/q1_reduction
../../.venv/bin/python -m pytest -q
cd ../..
```

Run every bottom- and top-endpoint test in the curated final snapshot:

```bash
cd code/final_opg1757
../../.venv/bin/python -m pytest -q
cd ../..
```

The working-directory changes are significant because several independent
tests intentionally import only sibling reconstruction modules.

## Claim-oriented replay

With the pinned environment active, run from the archive root:

```bash
.venv/bin/python claim_audit.py
```

This validates `MANIFEST.sha256`, reads `CLAIM_SCHEMA.json`, and runs the
mapped exact tests for the ten parity-specific third-through-seventh
bottom-layer claims and nine individual top depths.  It emits a
claim-by-claim JSON result including each input identity, certificate output,
stable range, residual set, proof source, verifier, and independent verifier
where applicable.  This is an orchestration of the deposited exact
verifiers, not a proof-assistant formalization.

## Theorem-focused short route

From `code/final_opg1757/`, run:

```bash
python -m pytest -q \
  test_verify_first_active_newton_theorem.py \
  independent_newton_audit_2026-07-30/test_independent_verify_newton.py \
  third_layer_2026-07-30/test_verify_third_active_newton.py \
  fourth_layer_2026-07-30/test_verify_fourth_active_newton.py \
  fifth_layer_2026-07-30/test_verify_fifth_active_newton.py \
  sixth_layer_2026-07-30/test_verify_sixth_active_newton.py \
  seventh_layer_2026-07-30/test_verify_seventh_active_newton.py \
  test_verify_fixed_depth_asymptotic.py \
  fixed_depth_independent_audit/test_independent_verify_fixed_depth.py \
  test_verify_growing_depth_heat.py \
  growing_depth_independent_audit/test_independent_verify_growing_depth.py \
  test_verify_critical_sqrt_bottom_window.py \
  test_independent_verify_critical_sqrt_bottom_window.py \
  top_newton_tail_2026-07-30/test_verify_top_six_newton_tail.py \
  top_newton_tail_2026-07-30/test_verify_top_nine_newton_tail.py \
  top_newton_tail_2026-07-30/test_independent_verify_top_nine.py \
  top_newton_tail_2026-07-30/test_verify_explicit_polynomial_top_window.py \
  top_newton_tail_2026-07-30/test_independent_verify_explicit_polynomial_top_window.py
```

## Standalone certificate regeneration

Representative independent certificates can be printed with:

```bash
cd code/final_opg1757
python independent_verify_critical_sqrt_bottom_window.py
python growing_depth_independent_audit/independent_verify_growing_depth.py
python top_newton_tail_2026-07-30/independent_verify_top_nine.py
python top_newton_tail_2026-07-30/independent_verify_explicit_polynomial_top_window.py
```

Compare all files to the deposited manifest:

```bash
sha256sum -c MANIFEST.sha256
```

The manifest command must be run from the archive root.
