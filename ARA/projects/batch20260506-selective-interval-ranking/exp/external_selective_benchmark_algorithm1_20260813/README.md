# External selective-risk benchmark with Algorithm 1 SGR

This immutable experiment supersedes the SGR rows in
`external_selective_benchmark_20260813`. It freezes three classifiers on each
of three public multiclass datasets, evaluates three non-rank-equivalent
confidence scores, and draws calibration subsets before evaluation on an
untouched fixed test set. Exact fixed-family Bonferroni and Holm controls are
paired with the sample-induced SGR comparator implemented in the published
ascending-confidence position coordinate.

OpenML raw data and fitted model weights are deliberately not committed. The
script records immutable OpenML identifiers and provider checksums. Derived
calibration draws and test confidence/error arrays are stored so every
reported selection decision and metric can be reconstructed without
retraining. `verify.py` independently reconstructs SGR in complementary
descending-rank coordinates and runs hand-worked search-path regressions. The
fixed finite test set makes the comparison descriptive rather than a
replacement for the known-population simulation.
