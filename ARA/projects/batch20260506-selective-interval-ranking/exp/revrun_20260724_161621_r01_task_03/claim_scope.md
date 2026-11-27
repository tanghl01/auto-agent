# Claim-scope gate

Only claims passing the status and scope below may be promoted into the revision. Method-level evidence replaces family-only averages.

| Claim ID | Status | Permitted statement | Scope | Gate reason |
|---|---|---|---|---|
| CLM-FIXED-CP-NOMINAL | confirmatory | Clopper-Pearson meets one-sided nominal coverage at every audited n, p-grid point, and alpha. | Exact fixed-p binomial audit only. | Worst-case exact coverage, not average coverage, determines this status. |
| CLM-ORDINARY-BOOTSTRAP-BOUNDARY | confirmatory | Exact conditional ordinary percentile and basic bootstrap endpoints have severe worst-case undercoverage on the audited fixed-p grid. | The two named ordinary nonparametric bootstrap methods; not BCa or smoothing. | Maximum excess miscoverage by method: {'bootstrap_basic': 0.9875024987503124, 'bootstrap_percentile': 0.9875024987503124}. |
| CLM-ADAPTIVE-VALID-CONTROLS | confirmatory | Split-sample and Bonferroni Clopper-Pearson controls show no scenario-cell failure beyond Monte Carlo uncertainty. | Three known-risk synthetic mechanisms, two calibration sizes, declared targets and alphas. | Gate uses the lower Wilson limit for the worst selected-bound-failure cell. |
| CLM-METHOD-UTILITY | mixed | Efficiency conclusions are row-specific paired comparisons; no family-wide efficiency ordering is supported. | Deployment-weighted retained coverage versus Bonferroni CP in audited synthetic cells. | 0 valid-control rows have a paired advantage CI excluding zero; 18 rows include zero. Uncorrected methods remain descriptive even when their utility difference excludes zero. |
| CLM-BCA-STABILITY | descriptive | BCa endpoint and ranking sensitivity is descriptive Monte Carlo evidence. | Documented B grid and seeds only; U=1 operational fallbacks are retained. | The BCa reference endpoint is seeded at B=50,000 rather than exact given k,n. |
| CLM-REAL-POPULATION-VALIDITY | indeterminate | Population-bound validity is not identified by the available real test proxy. | Single SST-2 artifact pair with three score constructions. | Only 1 dataset/model cluster is available; test error is a noisy proxy. |
| CLM-CROSS-DATASET-GENERALITY | unsupported | Generalization across modern selective-prediction datasets or models is unsupported. | No extrapolation beyond audited synthetic mechanisms and the available SST-2 configuration. | No broader repeated-split dataset/model evidence was found. |
| CLM-FAMILY-DOMINANCE | unsupported | A blanket classical-versus-bootstrap dominance claim is unsupported. | Methods must be named individually. | The synthesis does not average method families and preserves heterogeneous method behavior. |
| CLM-UNEVALUATED-MANUSCRIPT-METHODS | unsupported | Current-remediation conclusions cannot include manuscript methods that were not evaluated in task_01/task_02. | Current revision evidence only. | Methods detected but absent from current audit: ['agresti_coull']. |

## Evidence tiers

- Confirmatory: exact fixed-p enumeration for endpoints exact given (k,n), and known-population-risk synthetic outcomes under the declared mechanisms.
- Descriptive: seeded BCa endpoint calculations and B/seed sensitivity, incompatible or overdispersed legacy artifacts, and real-data test proxies.
- Indeterminate: real population validity with one dataset/model cluster, or conditional coverage when no method deploys.
- Unsupported: cross-dataset/model generality, family-wide dominance, and methods named in the manuscript but absent from the current remediation audit.

## Permitted scope

- Fixed-p binomial audit: 7 named methods, 174 n values, alpha=[0.01, 0.05, 0.1, 0.2], and the complete p grid.
- Adaptive synthetic audit: scenarios=['smooth_monotone_risk', 'heavily_tied_scores', 'low_risk_boundary_slice'], targets=[0.01, 0.05, 0.1], alpha=[0.05, 0.01].
- Real proxy: datasets=['glue/sst2'], artifact pairs=1, score constructions=['margin', 'max_prob', 'neg_entropy'].
- Assumptions: binary losses; iid or exchangeable calibration observations; predictor and score fixed independently of calibration; accept score >= threshold; no distribution shift.

## Explicit restrictions

- Do not call an empirical real-test exceedance confidence-bound noncoverage.
- Do not claim nominal adaptive control for uncorrected pointwise threshold search.
- Do not use average coverage to override a worst-case coverage failure.
- Do not call a smaller endpoint at a method-specific selected threshold an efficiency advantage; use paired endpoints or deployment-weighted coverage.
- Do not pool classical or bootstrap families for headline validity language.
- Do not generalize to dependent data, distribution shift, learned-score uncertainty, other model families, or other datasets.

## Artifact breadth audit

- Candidate artifacts audited: 99.
- Compatible real artifact pairs: 1.
- Excluded artifacts: 97.
- Dataset/model clusters available for real cluster inference: 1.
- Because there is only one SST-2 dataset/model configuration and no repeated independent split collection, the real cluster interval is degenerate and cannot support a population-validity or breadth claim.

## Manuscript-name audit

- Manuscript source inspected: writing/paper/main.tex.
- Method names detected: ['agresti_coull', 'wilson', 'jeffreys', 'clopper_pearson', 'bootstrap_percentile', 'bootstrap_bca', 'smoothed_percentile'].
- Detected methods absent from current audit: ['agresti_coull'].
