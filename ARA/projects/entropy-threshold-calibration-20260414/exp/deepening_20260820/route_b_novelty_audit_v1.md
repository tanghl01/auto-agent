# Route B novelty audit

Date: 2026-08-20. Decision: conditional continuation, not yet a headline claim.

## Closest established components

- Exact confidence bounds for an unknown binary count in a finite population
  under simple random sampling without replacement are classical. Young (2015)
  explicitly studies hypergeometric tolerance intervals and exact
  nonrandomized confidence bounds for the unknown count.
- O'Neill (2025) derives finite-population order-statistic laws under sampling
  without replacement. Therefore neither the order-statistic correction nor
  the appearance of a hypergeometric law is novel.
- Geifman and El-Yaniv (NeurIPS 2017) provide high-probability selective-risk
  control for confidence-thresholded classifiers in the ordinary sampled-data
  setting.
- Learn-then-Test (Angelopoulos et al., 2022) reframes risk-control calibration
  over parameter families as multiple hypothesis testing. Consequently the
  use of Bonferroni, fixed-sequence, Holm, or other FWER procedures is also not
  independently novel.
- Waudby-Smith and Ramdas develop confidence sequences for sampling without
  replacement, covering a more general sequential finite-population inference
  problem than a fixed-time bound.

## Narrow gap that remains plausible

The candidate contribution is the end-to-end transductive deployment problem:
all unlabelled pool scores and exact pool coverage are known; only a simple
random subset of pool labels is bought; tied thresholds form a frozen nested
family; exact finite-population p-values certify realised accepted-set error;
and a maximum-coverage threshold is selected with familywise validity. The
operational comparison against i.i.d. binomial, concentration, SGR/LTT, and
without-replacement confidence-sequence baselines may be useful when the audit
fraction is not negligible.

This is an application-and-synthesis contribution. The current theorem alone is
unlikely to support a top conference or a theory journal. A credible Q2-level
paper requires all of:

1. a demonstrable coverage or label-budget advantage in finite-pool regimes;
2. exact handling of tied score bands and zero sampled accepted items;
3. Holm/LTT and without-replacement confidence-sequence comparators;
4. simulation calibrated to pool size, audit fraction, risk, ties, and error
   localization, plus real finite-batch audits; and
5. explicit evidence that the benefit disappears as the sampling fraction tends
   to zero, rather than presenting a finite-population correction as universal.

## Go/no-go for the next stage

Continue only if the executable proof checks pass and a frozen development grid
shows a material label-budget or coverage gain over the strongest valid
comparator in regimes that correspond to realistic finite batches. Otherwise
retain Route B as a correctness repair, not as a new paper contribution.

## Primary sources

- Young (2015), *Tolerance Intervals for Hypergeometric and Negative
  Hypergeometric Variables*, Sankhya B, DOI 10.1007/s13571-014-0086-7.
- O'Neill (2025), *The Distribution of Order Statistics Under Sampling Without
  Replacement*, Journal of Statistical Theory and Applications 24:663-698;
  preprint https://arxiv.org/abs/2207.00270.
- Geifman and El-Yaniv (2017), *Selective Classification for Deep Neural
  Networks*, NeurIPS: https://papers.nips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html.
- Angelopoulos, Bates, Candès, Jordan, and Lei (2022), *Learn then Test:
  Calibrating Predictive Algorithms to Achieve Risk Control*:
  https://people.eecs.berkeley.edu/~angelopoulos/publications/downloads/ltt.pdf.
- Waudby-Smith and Ramdas (2020/2023), *Confidence sequences for sampling
  without replacement*: https://arxiv.org/abs/2006.04347.
