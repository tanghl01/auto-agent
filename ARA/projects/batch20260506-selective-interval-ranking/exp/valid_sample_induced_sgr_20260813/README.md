# Valid sample-induced SGR comparator

This experiment adds the original SGR search geometry to the canonical paired
count tensor. Thresholds are induced by calibration confidence values, ties are
included, the search makes `ceil(log2(m))` visits, and each exact binomial upper
bound receives `delta/ceil(log2(m))`. The result is compared on common draws
with fixed-grid Bonferroni and Holm procedures. `verify.py` reconstructs every
visited threshold, final bound, and action independently.
