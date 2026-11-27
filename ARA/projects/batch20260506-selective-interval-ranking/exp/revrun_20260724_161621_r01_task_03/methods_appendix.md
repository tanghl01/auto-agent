# Methods appendix

## Inferential targets and orientation

- Estimand: Population accepted-set error risk p for a prespecified accepted set or threshold.
- Risk endpoint: U_alpha(k,n).
- Coverage event: U_alpha(K,n) >= p with K distributed Binomial(n,p).
- Reported accuracy endpoint: 1 - U_alpha(k,n).
- Endpoint clipping: [0,1].
- Fixed-p results concern a prespecified accepted set. Pointwise bounds do not inherit nominal control after label-dependent threshold selection.
- Synthetic adaptive outcomes use analytic population risk from fixed rational probability tables. Real-data test error fractions are noisy proxies, not population-bound noncoverage labels.

## Bound definitions

### Wilson (`wilson`)

- Definition: (p_hat+z^2/(2n)+z*sqrt(p_hat(1-p_hat)/n+z^2/(4n^2)))/(1+z^2/n), z=Phi^-1(1-alpha)
- Endpoint type: one-sided Wilson score upper endpoint
- Exact finite-sample guarantee asserted: False.

### Jeffreys (`jeffreys`)

- Definition: Beta quantile Q_(1-alpha)[Beta(k+1/2,n-k+1/2)]
- Endpoint type: one-sided Jeffreys posterior upper endpoint evaluated for frequentist coverage
- Exact finite-sample guarantee asserted: False.
- Boundary Convention: No ad-hoc replacement at k=n; the posterior quantile is retained, so p=1 coverage is explicitly audited.

### Clopper–Pearson (`clopper_pearson`)

- Definition: Q_(1-alpha)[Beta(k+1,n-k)] for k<n and 1 for k=n
- Endpoint type: one-sided exact Clopper-Pearson upper confidence bound
- Exact finite-sample guarantee asserted: True.

### Bootstrap percentile (`bootstrap_percentile`)

- Definition: Q_(1-alpha)[K*/n], K* distributed Binomial(n,k/n)
- Endpoint type: ordinary nonparametric percentile-bootstrap upper endpoint computed from its exact conditional distribution
- Exact finite-sample guarantee asserted: False.

### Bootstrap basic (`bootstrap_basic`)

- Definition: clip(2k/n - Q_alpha[K*/n],0,1), K* distributed Binomial(n,k/n)
- Endpoint type: ordinary nonparametric basic-bootstrap upper endpoint computed from its exact conditional distribution
- Exact finite-sample guarantee asserted: False.

### Bootstrap BCa (`bootstrap_bca`)

- Definition: BCa-adjusted nearest-rank quantile of B nonparametric bootstrap means K*/n with strict-less-than bias correction and delete-one jackknife acceleration
- Endpoint type: not documented
- Exact finite-sample guarantee asserted: False.
- Operational Fallback: U_alpha=1 whenever the BCa endpoint is undefined; raw endpoint remains missing and is flagged.
- Undefined Rule: Bias correction is undefined at empirical proportions 0 or 1; acceleration is undefined for a flat jackknife; singular or nonfinite adjustment is also undefined.
- Bias Correction Ties: strict: number of bootstrap estimates less than k/n divided by B

### Smoothed percentile (`smoothed_percentile`)

- Definition: p_s=(k+1/2)/(n+1); K* distributed Binomial(n,p_s); U_alpha=Q_(1-alpha)[K*/n]
- Endpoint type: plug-in parametric bootstrap smoothed-percentile comparator
- Exact finite-sample guarantee asserted: False.
- Finite B Versions: Nearest-rank quantiles are reported only in bootstrap_sensitivity.csv.
- Distinction: this is a plug-in parametric bootstrap with p_s=(k+1/2)/(n+1). It is neither a Beta posterior quantile nor a beta-binomial posterior-predictive mixture, and no exact frequentist guarantee is asserted.

## Fixed-threshold pseudocode

```text
INPUT: accepted count n, error count k, one-sided alpha, method
if n == 0: return U = 1
compute the documented method endpoint U_alpha(k,n)
clip U to [0,1]
report risk upper bound U and accuracy lower bound 1-U
for fixed-p validity, sum Binomial(n,p) mass over k with U_alpha(k,n) >= p
```

Ordinary percentile and basic bootstrap primary endpoints use exact conditional Binomial(n,k/n) quantiles and are seed-independent. BCa uses the documented B=50,000 seeded reference; an undefined raw endpoint is reported separately and the operational endpoint falls back to U=1. Discrete and finite-resample quantile conventions: `{"exact_discrete": "infimum x such that CDF(x) >= q, as scipy.stats.binom.ppf", "finite_resample": "nearest-rank empirical quantile: order statistic ceil(q B), clamped to ranks 1 through B"}`.

## Threshold grid, ties, and no-deployment rule

- Thresholds: [0.0, 0.05, 0.1, 0.15000000000000002, 0.2, 0.25, 0.30000000000000004, 0.35000000000000003, 0.4, 0.45, 0.5, 0.55, 0.6000000000000001, 0.65, 0.7000000000000001, 0.75, 0.8, 0.8500000000000001, 0.9, 0.9500000000000001, 1.0].
- Tie rule: accept score >= threshold.
- Candidate tie break: Candidates are nested. Select the first (lowest) threshold among eligible thresholds, which maximizes empirical retained coverage; this also predeclares the tie break when accepted counts tie..
- No feasible threshold: If no threshold is certified, deploy no threshold and report U=1..
- Identical accepted sets remain separate predeclared thresholds for the Bonferroni count M; selection chooses the first, lowest threshold among eligible candidates.

## Adaptive procedures

### Uncorrected pointwise selection

```text
for each of M fixed thresholds in ascending order:
    accept observations with score >= threshold
    set U=1 if accepted n=0; otherwise compute pointwise U_alpha(k,n)
eligible = thresholds with U <= target risk
deploy the first eligible threshold (maximum empirical retained coverage)
if none is eligible: abstain globally and report U=1
```

This is a benchmark, not a valid post-selection confidence procedure.

### Split-sample Clopper–Pearson certification

```text
split calibration observations into independent selection/certification halves
on selection half, choose first threshold with n>0 and k/n <= target
on certification half, compute one-sided CP U_alpha for that candidate
deploy only if U_alpha <= target; otherwise abstain globally
```

### Simultaneous Bonferroni Clopper–Pearson

```text
for every one of the M predeclared thresholds:
    compute one-sided CP bound at alpha/M on the full calibration sample
eligible = thresholds whose simultaneous bound is <= target
deploy the first eligible threshold; otherwise abstain globally
```

## Metrics and denominators

- Deployment probability = deployments / all repetitions.
- Unconditional target failure = count(deploy and population risk > target) / all repetitions.
- Unconditional selected-bound failure = count(deploy and population risk > reported U) / all repetitions.
- Conditional retained coverage = sum(population retained coverage among deployments) / deployments.
- Deployment-weighted retained coverage = sum(deploy × population retained coverage) / all repetitions.
- Conditional coverage is undefined, rather than set to zero, when there are no deployments.

## Pairing and clustered uncertainty

- Bootstrap resamples: 2000; deterministic seed: 2026072503.
- Synthetic cluster: scenario × calibration size. All repetitions, thresholds, and method outcomes within a selected cluster remain together.
- Fixed-threshold method differences are formed on matched (scenario, calibration size, repetition, threshold, alpha) configurations before cluster aggregation.
- Adaptive differences resample the same cluster indices for every method; ratio metrics are recomputed after resampling cluster numerators and denominators.
- Real cluster: dataset × artifact-pair/model configuration. Score constructions remain within that cluster.
- Available real dataset/model clusters: 1. With one cluster, resampling is degenerate and is explicitly non-inferential.

## Reproducibility protocol

- Synthetic scenarios: ['smooth_monotone_risk', 'heavily_tied_scores', 'low_risk_boundary_slice'].
- Calibration sizes: [50, 250].
- Risk targets: [0.01, 0.05, 0.1].
- Alpha values: [0.05, 0.01].
- Repetitions per scenario-size cell: 5000.
- Simulation master seed: 20260725.
- Fixed-threshold matched keys: ['scenario', 'calibration_size', 'repetition', 'threshold'].
- Real datasets: ['glue/sst2']; score constructions: ['margin', 'max_prob', 'neg_entropy'].

All table aggregates are method-level. No classical-versus-bootstrap family average is used for a validity or efficiency claim.
