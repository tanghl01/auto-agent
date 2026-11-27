# Missingness-conditional calibration: novelty and external-data gate

Frozen on 2026-08-20, before opening outcomes on the four external datasets in
`natural_missingness_external_protocol_v3.json`.

## What the literature already covers

- Standard post-hoc calibration already includes temperature scaling, isotonic
  regression, and richer score-dependent maps. A contribution cannot be based
  merely on applying a scalar temperature after a classifier.
- Multicalibration already asks for calibration on many computationally
  identifiable subpopulations and supplies general algorithms and guarantees.
  Missingness-defined groups are therefore a special, scientifically motivated
  subgroup family, not a new calibration concept by themselves.
- Missing-data prediction work already studies imputation, prediction-time
  missing covariates, informative masks, and robustness to missingness shift.
  Related conformal work also studies partially observed features.
- Recent work studies group-conditional post-hoc calibration in other contexts.
  The defensible gap is consequently narrower: whether sparse, deployment-visible
  missingness patterns admit useful post-hoc probability correction, and how
  partial pooling controls the variance/fallback trade-off.

## Candidate contribution after this audit

The publishable unit must combine all of the following rather than market the
grouping trick alone:

1. an explicit identifiability result showing when a constant or unsupported
   mask descriptor forces equality with a global calibrator;
2. a partial-pooling estimator tied to group support, together with a finite-
   sample or stability analysis;
3. a leakage-controlled benchmark containing natural and controlled missingness,
   calibration-to-deployment shifts, and strong global/group/multicalibration
   comparators; and
4. honest boundary results showing when group calibration cannot help because
   the natural missing groups are too rare.

The three-dataset synthetic-mask repair improved mean worst-pattern ECE by only
0.000506. That magnitude is not practically meaningful. The external gate thus
requires an absolute mean improvement of at least 0.005, improvement on at least
75% of datasets in which a non-complete missingness group is statistically
identifiable, and global ECE/NLL non-inferiority. At least two identifiable
datasets are required; the two small datasets remain deliberate boundary tests.
Failure closes the
method-superiority route; it does not authorize choosing replacement datasets or
retuning the shrinkage constant.

## Frozen external datasets

The four datasets are UCI Adult, In-Vehicle Coupon Recommendation, Mammographic
Mass, and Credit Approval. All are classification datasets with naturally
missing predictors and official UCI landing pages, DOIs, and CC BY 4.0 licenses.
Adult and In-Vehicle Coupon supply enough incomplete rows to test group behavior;
Mammographic Mass and Credit Approval deliberately probe the sparse-group
boundary. The official CSV byte hashes, target fields, exclusions, and split
seeds are frozen in the JSON protocol.

## Primary sources used for the gate

- Hebert-Johnson, Kim, Reingold, and Rothblum (ICML 2018), *Multicalibration:
  Calibration for the (Computationally-Identifiable) Masses*:
  https://proceedings.mlr.press/v80/hebert-johnson18a.html
- Gupta and Ramdas (ICLR 2022), *Top-label calibration and multiclass-to-binary
  reductions*: https://openreview.net/forum?id=WqoBaaPHS-
- Widmann, Lindsten, and Zachariah (NeurIPS 2019), *Calibration tests in
  multi-class classification: A unifying framework*:
  https://proceedings.neurips.cc/paper/2019/hash/1c336b8080f82bcc2cd2499b4c57261d-Abstract.html
- Mertens, Banzato, and de Wreede, *Construction and assessment of prediction
  rules for binary outcome in the presence of missing predictor data*:
  https://arxiv.org/abs/1810.05099
- Saar-Tsechansky and Provost (JMLR 2007), *Handling Missing Values when
  Applying Classification Models*: https://jmlr.org/papers/v8/saar-tsechansky07a.html
- UCI dataset records and licenses are identified by the four DOI and landing
  page entries in the frozen JSON protocol.

This is a bounded novelty audit, not a claim that no closer paper exists. A full
submission will require a second targeted search after the external gate and
before the contribution statement is finalized.
