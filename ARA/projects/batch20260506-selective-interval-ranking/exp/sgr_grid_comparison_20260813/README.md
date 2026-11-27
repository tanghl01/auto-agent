# Fixed-grid SGR comparison

This experiment adds the closest literature-anchored adaptive comparator requested
by the manuscript review. It applies the binary-search and confidence-allocation
semantics of Geifman and El-Yaniv's SGR Algorithm 1 to the same ordered family of
21 predeclared thresholds used by the existing benchmark.

The comparison is deliberately paired. It regenerates the exact 50,000 calibration
count arrays for each of the six scenario--sample-size base cells from the original
5,000 saved trials and the declared deterministic extension seed. A complete
Bonferroni action reconstruction must match all 1.8 million archived reporting-cell
actions before any SGR result is written.

Run from the project root:

```bash
python exp/sgr_grid_comparison_20260813/run.py
python exp/sgr_grid_comparison_20260813/verify.py
```

The run took 2.73 seconds in the recorded environment. Across the 36 cells, the
largest observed SGR unsafe-deployment probability was 0.00198 and its 95%
simultaneous upper confidence limit over all 108 method cells was 0.00273. These
Monte Carlo values are evidence about the declared benchmark, not a replacement
for the finite-sample SGR union-bound argument.

Mean utility across the equally weighted cells was 0.17476 for grid-matched SGR,
0.17771 for Bonferroni Clopper--Pearson, and 0.18008 for exact-binomial Holm.
SGR had positive paired mean utility differences in seven cells and negative
differences in six cells relative to each multiplicity comparator; the remaining
cells were tied. Thus the added comparator does not support a uniform utility
ordering. In particular, its five-step binary-search path can omit the most
permissive grid endpoint even when it is feasible, whereas it can be much less
conservative in tied-score cells.

The term "grid-matched SGR" is essential. The original SGR procedure searches
thresholds induced by the sorted calibration examples; this implementation instead
searches the common fixed grid to isolate the effect of adaptive path length while
holding the candidate family, calibration draws, targets, and confidence levels
fixed.

Key files:

- `run.py`: primary implementation and provenance checks.
- `verify.py`: independent reconstruction of every SGR action, bound, and visit.
- `paired_threshold_counts_50000.npz`: materialized per-trial accepted/error counts.
- `sgr_paired_actions.npz`: SGR, Bonferroni, and Holm paired actions and SGR paths.
- `sgr_comparison_cells.csv`: 108 method-cell summaries.
- `sgr_visit_frequencies.csv`: threshold visits by binary-search iteration.
- `results.json`: design, aggregate results, validations, hashes, and environment.
- `validation_receipt.json`: independent PASS receipt.

Limitations: all scenarios are synthetic and use the manuscript's 21-point grid;
the result does not establish an ordering for arbitrary confidence distributions,
candidate families, or neural classifiers. The Monte Carlo design reuses the
previously declared random draws to maximize paired precision rather than adding
independent replications.
