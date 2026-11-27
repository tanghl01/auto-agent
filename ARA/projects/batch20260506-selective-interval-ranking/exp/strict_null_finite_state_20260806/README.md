# Deterministic strict-null finite-state audit

Run from the repository root:

```text
python exp/strict_null_finite_state_20260806/run.py
```

The script evaluates the same 21-bin, 250-observation strict-null mechanism
as the simulation audit.  It does not sample trials.  Instead, independent
Poisson category counts are propagated through the nested thresholds and
then conditioned on total count 250, which is the declared multinomial law.
Exact integer arithmetic determines every binomial rejection boundary.

The calculation is repeated with binary64 and NumPy `longdouble`.  The
Poisson kernels are truncated only beyond the cutoffs recorded in
`results.json`; that file also reports a union bound for the omitted mass
after conditioning.  The calculation supports only this finite mechanism.
It is not a proof about arbitrary score distributions, threshold families,
sample sizes, or risks.

An implementation-independent numerical cross-check uses full Poisson
kernels and two-dimensional FFT convolution:

```text
python exp/strict_null_finite_state_20260806/independent_check.py
```

It fails unless both reported crossing probabilities agree with the primary
finite-state implementation within `1e-12`.
