# Research Proposal: Bootstrap vs. Classical One-Sided Binomial Bounds for Small-Sample Selective Prediction Risk Control

## 1. Motivation
Selective prediction systems abstain on uncertain examples and only return predictions when confidence is high. In practice, the final decision rule is often chosen by calibrating a risk bound on a held-out calibration set. The statistical bottleneck is that, at stringent confidence thresholds, the accepted subset can be very small and may contain boundary outcomes such as `0/5`, `1/8`, or `0/12` observed errors.

This creates a mismatch between modern selective prediction methods and the inferential tools used inside them. The selective prediction literature has focused mainly on algorithmic constructions and finite-sample guarantees, while the older binomial-interval literature has studied small-sample confidence bounds in isolation. What is still missing is a targeted comparison of interval choices in the exact regime induced by abstention: tiny accepted sets, discrete outcomes, and many boundary cases.

Among the candidate directions, this project is the best one to pursue first because it is the most feasible with limited compute, still novel, and practically useful. The core question is narrow and testable: are bootstrap lower bounds reliable enough for selective risk control in the small-sample regimes that matter most, or should practitioners default to classical one-sided binomial bounds such as Wilson, Jeffreys, and Clopper-Pearson?

## 2. Related Work
Selective prediction and abstention have been studied extensively as prediction-with-rejection problems. SelectiveNet introduced a deep learning architecture with an integrated reject option and emphasized the coverage-risk tradeoff in selective classification (Geifman and El-Yaniv, 2019). Gangrade et al. (2021) studied one-sided selective classification, formalizing settings where only one type of prediction is retained. Feng et al. (2023) extended the idea to selective prediction sets with coverage guarantees. More recent calibration-oriented work moved closer to the current problem: Learn-Then-Test (Angelopoulos et al.) proposed a general framework for finite-sample risk control, and Conformal Risk Control (Angelopoulos et al.) showed how bounded monotone losses can be calibrated with formal guarantees. Very recent Selective Conformal Risk Control explicitly combines selection and risk control.

These papers establish why small accepted-set calibration events matter, but they generally do not isolate the confidence-bound choice itself as the main research object. In most pipelines, the bound is treated as a technical detail rather than a primary design variable.

The statistical foundation comes from the binomial interval literature. Brown, Cai, and DasGupta (2001, 2002) showed that the Wald interval is unreliable, especially at small `n` and near the boundaries, and recommended Wilson and equal-tailed Jeffreys intervals as strong default choices. Clopper-Pearson remains attractive as an exact conservative method, but its conservativeness often reduces efficiency. Hofer and Held (2022) compared binomial intervals using interval scores and found strong overall performance for Wilson-type and Bayesian intervals, with regime dependence near extreme proportions.

Bootstrap methods are the most uncertain part of this landscape. For generic smooth problems, bootstrap intervals can work well, but proportions are not smooth in the right way, especially near the boundaries. Andersson (2013) showed severe failures for bootstrap confidence intervals for proportions, including pathological coverage behavior for percentile intervals. That warning is directly relevant here because selective prediction deliberately creates the exact stress regime where bootstrap instability is most plausible: small sample size, discreteness, ties, and many zero-error subsets.

This proposal builds on those two literatures by joining them directly. It does not try to invent a new selective prediction algorithm. Instead, it asks which inferential primitive is actually trustworthy inside existing selective risk-control pipelines.

## 3. Research Question & Hypothesis
**Research question:**
When selective prediction calibrates risk on small accepted subsets, how do one-sided Wilson, Jeffreys, Clopper-Pearson, and bootstrap lower bounds compare in terms of empirical validity, retained coverage, stability, and efficiency?

**Hypothesis:**
Bootstrap percentile and BCa lower bounds will be substantially less reliable than Wilson, Jeffreys, and Clopper-Pearson for selective prediction when accepted-set sizes are below roughly 30 or when observed errors are at the boundary, even if bootstrap methods appear competitive in smoother or larger-sample settings.

More concretely, I expect:
1. Bootstrap-based lower bounds to show elevated violation rates or instability in tiny accepted-set regimes.
2. Wilson and Jeffreys to provide the best tradeoff between validity and efficiency in most non-boundary small-sample settings.
3. Clopper-Pearson to remain the most conservative reference, with fewer violations but materially lower retained coverage.

## 4. Proposed Methodology

### Data
The project should use two complementary data sources.

**Simulated data**
We need controlled score distributions where the true accepted-set risk is known. Simulations should vary:
- Acceptance-set size
- True error probability
- Score separation between correct and incorrect predictions
- Degree of score discreteness and ties
- Calibration quality
- Class imbalance
- Overdispersion via beta-binomial sampling

A minimal simulation suite can use:
- Bernoulli error generation with fixed `p`
- Beta-binomial models for extra variability
- Synthetic confidence scores generated from two overlapping distributions, one for correct predictions and one for errors
- Quantized scores to induce ties and discrete threshold effects

**OpenML-derived data**
We also need realistic score distributions from standard classification tasks. OpenML provides enough medium-size tabular datasets without requiring heavy compute. A practical setup is:
- Select 20 to 40 OpenML classification datasets
- Restrict to small and medium tabular problems
- Use standard train/calibration/test splits
- Train lightweight probabilistic models such as logistic regression, random forest, and gradient boosting
- Extract confidence scores such as maximum class probability, margin, and negative entropy

This is enough to produce realistic accepted-set score distributions while staying computationally modest.

### Method
The project studies interval choice inside a simple selective prediction calibration pipeline.

**Selective prediction setup**
For each trained model and score function:
1. Sort candidate abstention thresholds over the calibration set.
2. For each threshold, define the accepted subset.
3. Compute observed calibration errors among accepted examples.
4. Form a one-sided upper confidence bound on accepted-set risk using each candidate method.
5. Select thresholds that satisfy a target risk level `alpha`.

The interval families to compare are:
- One-sided Wilson
- One-sided Jeffreys
- One-sided Clopper-Pearson
- Bootstrap percentile
- Bootstrap basic
- Bootstrap BCa
- Optional smoothed bootstrap variant

Because the user’s original framing says “lower bounds,” but the selective risk-control use case is naturally about controlling error rates, the operational object should be the **one-sided upper bound on risk**. Equivalently, if formulated in terms of accuracy, it becomes a one-sided lower bound. The proposal should stay explicit about which parameterization is used.

**Stress-test regimes**
The experiments should deliberately emphasize:
- Very small accepted sets: `n_accept` in `{5, 8, 10, 12, 20, 30}`
- Boundary counts: `0` or `1` observed errors
- Score ties and threshold plateaus
- Low-target-risk operating points where abstention is aggressive

**Bootstrap implementation**
To keep compute limited:
- Use `B = 1000` bootstrap resamples as the default
- Repeat selected experiments across multiple random seeds to measure instability
- Record failure cases where resampling degenerates or the bound becomes numerically erratic

### Evaluation
The evaluation should compare both inferential validity and selective prediction utility.

**Primary metrics**
- Empirical violation rate: frequency with which true accepted-set risk exceeds the claimed bound
- Excess violation above nominal level
- Retained coverage: fraction of test points accepted after calibration
- Accepted-set size
- Bound width
- One-sided interval score or analogous proper score
- Seed-to-seed variability for bootstrap methods

**Baselines**
The main baselines are the four interval families above. Clopper-Pearson serves as the conservative anchor; Wilson and Jeffreys are the classical strong alternatives; bootstrap variants are the stress-test baselines.

**Analysis slices**
Results should be broken out by:
- Accepted-set size
- Boundary vs. interior observed counts
- Simulated vs. OpenML-derived distributions
- Score type
- Model class

The key figure should be a regime map showing which method performs best as a function of accepted-set size and observed error count.

## 5. Expected Results
The hypothesis would be supported if the results show the following pattern:

1. Bootstrap methods have materially worse empirical validity in the smallest and most boundary-heavy regimes.
2. Bootstrap bounds show higher variance across seeds than classical intervals.
3. Wilson and Jeffreys dominate bootstrap on the joint criterion of near-nominal validity and useful retained coverage.
4. Clopper-Pearson is safest but overly conservative, leading to systematically lower acceptance.

The hypothesis would be weakened or rejected if:
1. Bootstrap percentile or BCa intervals match classical methods on violation control across tiny accepted subsets.
2. Bootstrap methods remain stable at boundary cases such as `0/5` and `1/8`.
3. The apparent failures of bootstrap disappear on realistic OpenML-derived score distributions even when they appear in simulation.

A likely nuanced outcome is that bootstrap performs acceptably once accepted-set sizes are moderate, but breaks exactly in the low-`n`, boundary-heavy region that selective prediction often visits. That would still be a meaningful result.

## 6. Feasibility Assessment

### Compute Requirements
This project is intentionally lightweight.

- Models: logistic regression, random forest, and small gradient-boosted trees are sufficient
- Datasets: 20 to 40 OpenML tasks is enough for a credible benchmark
- Simulation: cheap, embarrassingly parallel, and easy to scale down
- Bootstrap: the main extra cost, but manageable because accepted subsets are small and models are trained only once per split

This is feasible on a single workstation or modest cloud instance. No deep learning is required.

### Data Availability
Data availability is strong.

- OpenML provides public benchmark classification datasets
- Simulated data can be generated directly
- No licensing or annotation bottleneck is expected

### Timeline Estimate
1. Implement one-sided Wilson, Jeffreys, Clopper-Pearson, and bootstrap bounds.
2. Build a synthetic selective prediction simulator with controllable score distributions.
3. Validate interval implementations on known binomial edge cases.
4. Run small-grid simulations over accepted-set size and boundary counts.
5. Assemble an OpenML benchmark and standard train/calibration/test pipeline.
6. Run selective calibration experiments across datasets, models, and score functions.
7. Aggregate results into regime-based comparisons and ablations.
8. Write up recommendations and failure-case analysis.

### Key Risks
- The strongest risk is that the result is “only” confirmatory: bootstrap may fail in ways already suggested by the proportion literature. The mitigation is that the selective prediction regime itself is the novel contribution, especially with abstention-induced thresholding and realistic score distributions.
- Another risk is that bootstrap variants look bad only in toy simulations but not on realistic tasks. That would still be informative, but the project should ensure enough boundary-heavy OpenML cases are included.
- A third risk is metric ambiguity: whether to express the target as an upper bound on error or a lower bound on accuracy. This is not a conceptual blocker, but the paper must define the target clearly and keep the one-sided direction consistent.

Overall, this is the best hypothesis to pursue first. It is narrow enough to execute cleanly with limited compute, grounded in a credible prior evidence chain, and likely to produce an actionable result for practitioners choosing calibration bounds in selective prediction systems.