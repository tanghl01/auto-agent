# Matched borrowing controls

This experiment evaluates nine source-only, target-only, pooled, shrinkage, and
nested borrowing conformal procedures under one common protocol. Every method
uses the same outcome-blind source refit, source-calibration role, target pool,
target test, and target-label draw within a dataset-shift-seed-replicate.

The benchmark contains 12 dataset-shift conditions, five model seeds, and 20
target draws at a 10% target-label budget. Aggregation is descriptive and gives
equal weight to datasets after averaging replicates, seeds, and shifts. No pooled
shift-level hypothesis test is performed. Only target-only procedures retain
their usual target-exchangeability validity scope; borrowing procedures are
empirical comparators.

Run `python run.py` followed by `python verify.py`. The verifier reconstructs all
target draws and thresholds and recomputes target-test coverage and set size for
all 10,800 method rows.
