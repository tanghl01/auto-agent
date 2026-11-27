# Cross-Dataset Calibration Summary

Benchmark coverage: 15 datasets, 19 dataset-model-seed units, 5 calibration methods. Primary comparison metric: `test_aurc`.
Minority diagnostic metric: `test_minority_risk_at_cov_0.95`.

## Main Findings
- Global scaling is sufficient in 16 of 19 full-calibration units.
- Unregularized classwise scaling helps in 0 units.
- Regularization is necessary in 3 units.

## Paired Results vs Global Scaling
- Raw: mean improvement 0.000381 (95% CI -0.000391, 0.001556); wins/losses/ties = 7/9/3.
- Classwise: mean improvement -0.003887 (95% CI -0.010685, 0.001313); wins/losses/ties = 2/7/10.
- Shrinkage: mean improvement -0.003887 (95% CI -0.010685, 0.001313); wins/losses/ties = 2/7/10.
- Freq-aware: mean improvement -0.003887 (95% CI -0.010685, 0.001313); wins/losses/ties = 2/7/10.

## Regime by Imbalance Stratum
- balanced: dominant regime `global_sufficient` over 12 units (global=12, classwise=0, regularized=0).
- extreme: dominant regime `regularization_necessary` over 4 units (global=2, classwise=0, regularized=2).
- high: dominant regime `global_sufficient` over 1 units (global=1, classwise=0, regularized=0).
- moderate: dominant regime `regularization_necessary` over 2 units (global=1, classwise=0, regularized=1).

## Output Files
- `results.json` for the machine-readable summary.
- `tables/aggregate_method_metrics.csv` for bootstrapped method-level aggregates.
- `tables/paired_method_comparisons.csv` for paired win/loss and CI summaries.
- `tables/regime_assignments.csv` and `figures/regime_map.png` for the final regime map.
