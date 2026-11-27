# Replay instructions

## Environment

The deposited snapshot was tested with CPython 3.12.3 on Linux. Create an
isolated environment and install the two direct dependencies:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r environment/requirements.txt
```

All exact certificate arithmetic uses Python integers, `fractions.Fraction`,
or SymPy exact domains. Floating-point output, where present, is diagnostic
only.

## Complete curated replay

Run the reduction checks:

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

