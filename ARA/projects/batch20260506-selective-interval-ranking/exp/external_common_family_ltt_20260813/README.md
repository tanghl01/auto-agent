# Common-family LTT-style external comparison

This experiment compares five procedures on exactly the same predeclared
threshold family, public external score tensors, calibration draws, and total
label budgets.  It adds two valid fixed-sequence controls, including a
pilot-ordered split procedure, and an empirical fixed-grid SGR search to the
existing Bonferroni and Holm controls.

The 27 cells cross three public classification datasets, three frozen model
families, and three non-rank-equivalent confidence scores.  For each cell and
each calibration size (`m=100` and `m=250`), 200 stored calibration draws are
evaluated.  Every method receives `m` labels.  The pilot-ordered procedure
uses `floor(m/2)` labels only to choose a fixed testing order and the remaining
labels for fixed-sequence testing at level 0.05.  The predeclared sequence is
ordered from the narrowest to the broadest selective set.  The fixed-grid SGR
procedure uses the same candidate family but is reported as an empirical
comparator rather than assigned a theorem that was proved for a different,
sample-induced family.

The experiment does not instantiate adaptive Learn-then-Test (aLTT).  In the
one-shot selective-classification observation model, each labeled example
jointly reveals its error and membership in every nested threshold set;
candidate-specific sequential acquisition costs therefore do not correspond
to the query model of aLTT.  The pilot-ordered procedure is the strongest
directly applicable LTT-style comparison under the existing fixed label
budget and one-shot data structure.

Run from this directory with:

```bash
python run.py
python verify.py
```

`verify.py` does not import producer functions.  It reconstructs every saved
decision, selected threshold, count, p-value, bound, testing cost, and external
test metric, and also checks the all-feasible, all-infeasible, and mixed
search geometries.  The external test results are descriptive: repeated
calibration draws reuse fixed finite calibration pools and test sets.

