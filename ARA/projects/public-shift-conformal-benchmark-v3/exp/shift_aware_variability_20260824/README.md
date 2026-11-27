# Shift-aware coverage variability

This derived analysis quantifies coverage variation for seven methods in the
matched 300-observation deployment-shift comparison. For each of the 12 shift
conditions, it reports the sample standard deviation across five seed-level
coverage means and the mean, across seeds, of the sample standard deviation
over five matched draws within a seed.

The input artifacts are the committed replicate metrics from
`shift_aware_baselines_20260813` and `lrqr_baseline_20260824`. Run `python
run.py` to regenerate the two CSV summaries and `python verify.py` to
independently reconstruct and compare them. `python verify.py --write-receipt`
writes a new verification receipt.

Seeds, draws, shifts, and reused records are not independent deployment
populations. These statistics describe algorithmic variation within the fixed
three-dataset benchmark and are not population uncertainty intervals.
