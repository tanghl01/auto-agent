# Research Proposal: When Should We Skip Post-hoc Calibration? A Low-Compute Decision Rule for Selective Classification on OpenML Tabular Tasks

## 1. Motivation
Post-hoc calibration is often treated as a default improvement step for probabilistic classifiers, but that assumption is weak when labeled calibration data are scarce. On tabular benchmarks, practitioners frequently work with small validation splits, moderate class imbalance, and downstream use cases where selective classification matters as much as probability accuracy. In that regime, a calibrator can improve negative log-likelihood (NLL) while harming abstention quality, or even degrade both.

The most useful gap to fill is not merely whether calibration can fail, but whether we can predict when it should be skipped. This is the best project under limited compute because it converts the broader split-sensitivity question into a practical decision problem with compact experiments: given a trained model and a small calibration split, should we apply calibration at all? A successful answer would produce a reproducible, benchmark-backed rule that is immediately actionable for tabular ML practice.

## 2. Related Work
Guo et al. (2017) established that modern classifiers are often miscalibrated and showed that temperature scaling is a strong post-hoc baseline for improving probabilistic accuracy, especially NLL. That paper supports the premise that calibration can help, but it does not address whether calibration should be conditionally skipped under limited data.

Kumar et al. (2019) emphasized sample efficiency and finite-sample guarantees in calibration, showing that the choice of calibrator matters when calibration data are limited. This is directly relevant because the proposed project focuses on the regime where variance in the calibration map may outweigh its benefits.

Kull et al. (2019) proposed Dirichlet calibration as a more flexible multiclass method than scalar scaling. That flexibility is useful, but it also suggests a realistic source of overfitting when calibration splits are small, especially on multiclass tabular tasks.

Geifman and El-Yaniv (2017) framed selective classification as a confidence-based abstention problem. More recent theory by Zhou et al. (2024) characterizes population AURC as a weighted risk functional, and Zhou et al. (2025) sharpens the link between calibration and selective classification while keeping them distinct objectives. Together, these works justify evaluating both NLL and AURC: good probability calibration is not the same as good abstention ranking.

Tomani et al. (2021) showed that post-hoc calibration can fail under domain drift, reinforcing the broader point that calibration is not universally beneficial outside ideal in-domain, data-rich settings. The proposed work builds on this by studying a simpler and more common failure mode: limited labeled calibration data on standard OpenML tabular tasks.

Relative to this literature, the proposal’s novelty is operational rather than purely descriptive. Instead of only plotting when calibration helps or hurts, it learns a simple policy that chooses among `raw` and `calibrated` predictions using only signals available from the calibration split.

## 3. Research Question & Hypothesis
**Research question:**
Can a simple, data-dependent decision rule determine when post-hoc calibration should be skipped on OpenML tabular classification tasks, yielding a better NLL-AURC trade-off than always calibrating or never calibrating?

**Hypothesis:**
A lightweight skip rule based on calibration-set size, class count, and uncertainty in estimated calibration gain will outperform both `always calibrate` and `always use raw confidence` baselines in expected downstream performance. Specifically, when calibration data are scarce or class count is high relative to calibration size, the rule will prefer raw confidence often enough to reduce regret relative to an oracle that picks the better option per task and split size.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
Use the OpenML benchmark ecosystem, prioritizing a compact subset of OpenML-CC18 style tabular classification tasks. To keep compute limited while preserving diversity, select roughly 20 to 30 tasks spanning:

- binary and multiclass classification
- low, medium, and high sample sizes
- varying class counts
- varying imbalance levels

For each task, use official train/test splits when available. Within each training fold, reserve a calibration subset with fractions such as 1%, 2%, 5%, 10%, and 20%. The remaining training data are used for model fitting.

Task meta-features to record:

- number of training examples
- number of classes
- effective calibration samples per class
- class imbalance ratio
- feature dimensionality
- base model confidence dispersion or margin statistics

These are easy to extract and do not require extra data collection.

### Method: specific algorithms/approaches
Train a compact but representative set of base tabular classifiers:

- logistic regression
- random forest
- gradient boosting model such as LightGBM or XGBoost
- shallow MLP if compute permits

Use a small calibrator set chosen for coverage and practicality:

- temperature scaling
- isotonic regression
- beta scaling or Platt scaling for binary tasks
- Dirichlet calibration for multiclass tasks

For each model-task-split combination:

1. Train the base classifier on the proper training subset.
2. Compute raw confidence scores and predicted probabilities on the calibration and test sets.
3. Fit each post-hoc calibrator on the calibration set.
4. Evaluate calibrated and raw outputs on the test set.

The core contribution is the **skip policy**. The simplest version is a transparent rule; a slightly stronger version is a lightweight meta-model.

Candidate policy inputs:

- calibration fraction
- number of classes
- calibration samples per class
- bootstrap confidence interval for estimated delta-NLL on calibration data
- rank-distortion proxy between raw and calibrated confidence on calibration data
- calibrator complexity class (scalar monotone vs flexible vector-level)

Two policy designs should be compared:

- **Rule-based policy:** calibrate only if estimated calibration gain exceeds a threshold and uncertainty/rank-distortion remain below limits.
- **Meta-learned policy:** a shallow logistic regression or small tree predicting whether calibration will beat raw confidence on the test set, trained across tasks using only calibration-set observables.

To avoid leakage, learn the policy with leave-one-task-out or leave-group-of-tasks-out evaluation.

### Evaluation: metrics and baselines
Primary test metrics:

- NLL
- AURC

Secondary diagnostics:

- ECE or adaptive ECE
- Brier score
- Spearman or Kendall rank correlation between raw and calibrated confidence
- probability of harm relative to raw confidence

Baselines:

- always raw confidence
- always apply a fixed calibrator
- oracle selector choosing the better of raw vs calibrated on the test set
- optional heuristic baseline: calibrate only above a fixed calibration fraction

Key summary statistics:

- average delta-NLL and delta-AURC versus `always raw`
- fraction of task-split-model cases where the policy avoids harmful calibration
- regret to oracle
- policy behavior stratified by class count and calibration size

A compact and strong final result would be a simple frontier such as: below a certain effective samples-per-class threshold, skip flexible calibration by default.

## 5. Expected Results
Results supporting the hypothesis would look like this:

- The skip policy beats `always calibrate` on mean test AURC while matching or improving its mean NLL.
- The skip policy beats `always raw` on mean test NLL without introducing large AURC regressions.
- Regret to the oracle is meaningfully smaller than either unconditional baseline.
- Harm from calibration is concentrated in predictable regions, especially low calibration-sample-per-class settings and flexible multiclass calibrators.
- Simple observables from the calibration set, especially bootstrap uncertainty and class-count-adjusted sample size, explain a substantial fraction of when calibration fails.

Results rejecting the hypothesis would include:

- The learned or rule-based policy performs no better than a trivial baseline such as always using temperature scaling.
- Calibration harm is too noisy across tasks to predict from calibration-set observables.
- A policy that improves NLL consistently causes unacceptable AURC degradation, or vice versa, with no stable trade-off.

Even a negative result would still be informative if it shows that skip decisions are fundamentally task-idiosyncratic at this scale.

## 6. Feasibility Assessment

### Compute requirements
This project is feasible with limited compute because it uses standard tabular models and post-hoc calibrators on moderate-sized OpenML tasks. No deep large-scale training is required. The dominant cost is repeated resampling across tasks and calibration fractions, but that can be controlled by:

- limiting the number of tasks to 20 to 30
- using 3 models instead of 4 if needed
- using 3 to 5 random resamples per task rather than extensive repeats
- keeping hyperparameter tuning minimal and fixed across tasks

This is tractable on a single multi-core workstation.

### Data availability
Data availability is strong. OpenML tasks and benchmark metadata are public and standardized. The proposal depends only on reproducible tabular classification datasets and standard train/calibration/test partitioning, so no new data collection is needed.

### Timeline estimate (in experiment steps, not calendar time)
1. Assemble 20 to 30 OpenML tasks and standardize preprocessing.
2. Train base models and establish raw-confidence baselines.
3. Add post-hoc calibrators and verify NLL/AURC evaluation pipeline.
4. Run calibration-fraction sweeps for all task-model combinations.
5. Build calibration-set diagnostics and bootstrap uncertainty estimates.
6. Implement rule-based skip policy.
7. Implement cross-task meta-policy and compare against rule-based policy.
8. Run leave-one-task-out evaluation and summarize regret-to-oracle results.
9. Perform ablations by class count, calibrator family, and samples-per-class threshold.
10. Package reproducible code, tables, and compact decision recommendations.

### Key risks
- AURC estimates may be noisy on very small or very easy tasks, making policy learning unstable.
- Some calibrators, especially isotonic or Dirichlet variants, may require careful implementation choices to avoid artifacts from ties or numerical instability.
- Cross-task heterogeneity may be large enough that a universal skip rule is only weakly predictive.
- The best policy may differ by metric, forcing an explicit choice between NLL-priority and AURC-priority operating modes.

Overall, this is the best hypothesis to pursue because it is the most decision-relevant, requires less compute than a full descriptive benchmark of all sensitivity phenomena, and still yields novel insight: not just when calibration fails, but how to act under that uncertainty.