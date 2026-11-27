# External selective-risk benchmark

The benchmark freezes three classifiers on each of three public multiclass
datasets, evaluates three confidence scores whose rankings are checked for
non-equivalence, and draws independent calibration subsets before evaluating
on an untouched fixed test set. Exact fixed-family Bonferroni and Holm controls
are paired with sample-induced SGR. The fixed finite test set makes this an
external descriptive check, not a replacement for the known-population
simulation.

OpenML raw data and fitted model weights are deliberately not committed. The
script records immutable OpenML identifiers and provider checksums. Derived
calibration draws and test confidence/error arrays are stored so every reported
selection decision and metric can be reconstructed without retraining.
