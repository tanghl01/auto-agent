# Shift-aware conformal baselines on the frozen public-health benchmark

This experiment adds contemporary shift-aware comparators without changing the
model fits, role assignments, or target test sets used by the frozen benchmark.
Each of the 60 dataset--shift--seed prediction frames contributes five
deterministic replicates.  Within a replicate, all matched methods use the same
300 labeled source records and 300 target-pool records.  The target-pool labels
are exposed only to the two labeled-target reference methods.

The eight methods are full-source split and Mondrian conformal prediction, a
300-record source split comparator, 300-record target split and Mondrian
references, plug-in label-shift weighting, plug-in score-space covariate
weighting, and a free-form reproduction of the min/max weighted-CDF procedure
in Algorithm 2 of Correia and Louizos (NeurIPS 2025).  The score-space method
fits a cubic polynomial in the logit of the fixed model probability to
discriminate source from target-pool records.  Estimated likelihood ratios are
clipped to [0.05, 20].  This is a deliberately low-dimensional plug-in
implementation and does not inherit an exact finite-sample coverage guarantee.

The optimal-transport reproduction uses the true-label nonconformity score for
300 source records, the minimum and maximum candidate-label scores for 300
unlabeled target-pool records, free-form mean-one calibration weights, a unit
test-point weight, a Gaussian KDE, a 401-point integration grid, and 1,000 Adam
steps at learning rate 0.001.  It is an independent implementation of the
published algorithm, not a claim that the authors' software was executed.

Run from the repository root:

```bash
python projects/public-shift-conformal-benchmark-v3/exp/shift_aware_baselines_20260813/run.py
python projects/public-shift-conformal-benchmark-v3/exp/shift_aware_baselines_20260813/verify.py
```

`verify.py` reconstructs all deterministic samples and all 2,400 reported
method rows from the frozen prediction frames.  It independently recomputes
the non-OT estimators, thresholds, target-test metrics, learned OT weights, the
final weighted-CDF objectives, all aggregation levels, and the legacy
shift-effect variability table.  It does not rerun the OT optimizer trajectory;
that limitation is stated in `validation_receipt.json`.

The equal-dataset summaries are descriptive.  The three datasets are the
highest aggregation units; shifts, model seeds, and repeated draws are not
treated as independent deployment populations.  In particular, an acceptable
equal-dataset mean must not be interpreted as uniform per-shift validity.
