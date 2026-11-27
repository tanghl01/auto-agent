# Research Proposal: Finite-Sample Calibration of Entropy Thresholds for Abstaining Binary Classifiers

## 1. Motivation
Abstaining binary classifiers are attractive in high-stakes settings because they can defer uncertain cases instead of forcing a potentially wrong prediction. In practice, this is usually implemented by thresholding a scalar uncertainty score such as predictive entropy. The problem is that most work evaluates the *final* risk-coverage tradeoff, while treating the abstention threshold itself as a nuisance hyperparameter rather than a statistical estimator.

That omission matters. In realistic deployments, threshold calibration is often done on a modest validation set, sometimes under class imbalance or low event rates. In those regimes, the chosen entropy threshold can be unstable, biased, and highly sensitive to the calibration method. This creates a gap between theoretical reject-option behavior and what practitioners actually obtain.

Among the candidate directions, this is the strongest project because it is computationally light, methodologically clean, and meaningfully underexplored. It fills the gap between selective-classification theory and finite-sample operating characteristics of abstention threshold selection.

## 2. Related Work
The classical foundation is Chow (1970), which characterizes optimal reject decisions under a cost-sensitive decision rule: abstain when the posterior is insufficiently decisive relative to rejection cost. This establishes that abstention is fundamentally a decision-theoretic thresholding problem.

Selective-classification work later reframed this as a risk-coverage tradeoff. El-Yaniv and Wiener (2010) and Wiener and El-Yaniv (2011) formalized selective prediction and studied guarantees for classifiers that can refuse to answer. However, their focus is primarily on the selective mechanism and guarantees, not on finite-sample threshold calibration error.

Modern ML work shows why this is a practical problem. Guo et al. (2017) demonstrated that predictive probabilities from contemporary models are often miscalibrated, so any abstention rule based on those probabilities or their entropy inherits that error. Geifman and El-Yaniv (2019) improved abstention by jointly learning a selection function in SelectiveNet, but this moves away from the simple post-hoc thresholding pipeline that remains common in low-compute or tabular settings.

More recent work is closer in spirit. Fisch et al. (2022) argued that selective systems should themselves be calibrated, not just accurate. Feng et al. (2023) studied improved selective-classification scoring and training strategies. Still, neither line isolates the abstention threshold as an estimator whose sampling distribution depends on validation size, class prevalence, score calibration, and model misspecification.

This proposal builds on those papers by asking a narrower but important question: when abstention is implemented by entropy thresholding in binary classification, how accurately can that threshold be estimated from limited calibration data, and can simple smoothed estimators outperform the usual empirical plug-in rule?

## 3. Research Question & Hypothesis
**Research question:**  
How does finite-sample uncertainty in entropy-threshold calibration affect the selective risk and coverage of abstaining binary classifiers, and can smoothed threshold estimators improve robustness when validation data are limited or imbalanced?

**Hypothesis:**  
For abstaining binary classifiers, entropy-threshold calibration error scales nonlinearly with validation-set size and class prevalence, and bootstrap- or Bayesian-smoothed threshold estimators will yield lower threshold variance and more stable downstream selective performance than naive empirical plug-in thresholds, especially under small validation sets and rare-event regimes.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
This project can be done primarily with simulation, which is the right choice because the ground-truth posterior and Bayes-optimal reject rule are then known.

Use several synthetic binary data generators:
- Gaussian class-conditional models with controllable overlap
- Logistic single-index models with correct specification
- Nonlinear decision boundaries with model misspecification
- Mixture models to induce local heteroscedastic uncertainty
- Class-imbalance settings with prevalence ranging from balanced to rare-event

Experimental factors:
- Training size
- Validation size used for calibration
- Test size large enough to estimate downstream performance precisely
- Signal-to-noise ratio / Bayes error
- Class prevalence
- Label noise
- Calibration shift between train and validation/test if needed as a secondary stress test

For realism and external sanity checks, add 2-3 small public binary datasets with modest size and low compute cost, such as:
- UCI Adult
- Breast Cancer Wisconsin
- Default of Credit Card Clients or another moderate tabular dataset

These datasets are easy to obtain from UCI/OpenML and are small enough for repeated resampling.

### Method: specific algorithms/approaches
Base classifiers:
- Logistic regression
- Random forest
- Gradient-boosted trees
- Small multilayer perceptron

Post-hoc calibration methods:
- None
- Platt scaling
- Isotonic regression
- Temperature scaling where applicable

Abstention score:
- Predictive entropy of the calibrated binary posterior

Threshold estimators to compare:
- Naive empirical plug-in threshold chosen on validation data to meet a target criterion
- Smoothed threshold from kernel-smoothed or isotonic-smoothed risk-coverage curves
- Bootstrap threshold estimator using repeated resampling of the validation set
- Bayesian threshold estimator based on posterior uncertainty over conditional risk or over calibrated probabilities
- Oracle threshold from the known data-generating posterior in simulation

Target calibration tasks:
- Fixed target coverage
- Fixed maximum selective risk
- Fixed expected utility under a simple abstention cost

The key design choice is to treat the threshold as the object of inference. For each simulation condition, repeat train/validate/test resampling many times and estimate:
- Sampling distribution of the chosen threshold
- Bias relative to oracle threshold
- Variance and RMSE
- Frequency of violating the target coverage/risk constraint on test data

### Evaluation: metrics and baselines
Primary metrics:
- Selective risk at achieved coverage
- Coverage at target risk
- Utility under abstention cost
- Threshold bias, variance, RMSE
- Stability across repetitions
- Constraint-violation probability

Secondary metrics:
- Expected calibration error and Brier score
- Risk-coverage AUC
- Difference from Bayes-optimal reject behavior in simulation

Baselines:
- No abstention
- Naive empirical entropy threshold
- Probability-threshold equivalent rule as a sanity check
- Oracle Bayes reject rule in simulation

Ablations:
- Effect of calibration method holding classifier fixed
- Effect of classifier family holding calibration method fixed
- Effect of validation size under balanced vs imbalanced settings

## 5. Expected Results
Results supporting the hypothesis would show:
- Sharp degradation of plug-in threshold quality when validation sets are small
- Disproportionate instability under low prevalence or noisy settings
- Lower threshold variance and fewer downstream coverage/risk violations for bootstrap or Bayesian-smoothed estimators
- Strong dependence of abstention quality on the interaction between probability calibration and threshold estimation

Results that would weaken or reject the hypothesis would show:
- Naive plug-in thresholds performing comparably to smoothed alternatives across most sample-size regimes
- Threshold variance shrinking smoothly and rapidly with little practical consequence
- Minimal downstream benefit from more principled threshold estimators once standard calibration is applied

A plausible outcome is that smoothed estimators matter most in the exact settings where abstention is most operationally valuable: small validation sets, rare positive class, and moderate model miscalibration.

## 6. Feasibility Assessment

### Compute requirements
Low to moderate. The study uses small synthetic datasets and standard classifiers. The main cost is repeated resampling, not large-model training. This is feasible on a CPU workstation; a single GPU is optional for the small neural network but not necessary.

### Data availability
Very high. Synthetic data are generated directly. Real-data validation can rely on widely available UCI/OpenML binary datasets with no licensing or scale barriers.

### Timeline estimate (in experiment steps, not calendar time)
1. Implement simulation generators and oracle reject-rule computation.
2. Train baseline classifiers and calibration pipelines.
3. Implement naive plug-in threshold calibration for target coverage/risk.
4. Implement bootstrap-smoothed and Bayesian/smoothed threshold estimators.
5. Run repeated simulation sweeps over validation size, prevalence, and noise.
6. Analyze threshold sampling distributions and downstream selective metrics.
7. Validate trends on a small set of public binary datasets.
8. Write up finite-sample scaling laws, practical recommendations, and failure cases.

### Key risks
- The Bayesian threshold estimator may add complexity without enough empirical gain.
- Some effects may mostly reflect probability miscalibration rather than threshold estimation per se.
- Real-data results may be noisier than simulation due to unknown ground truth.

These risks are manageable. If Bayesian smoothing is too heavy, the project remains strong with bootstrap and curve-smoothing methods alone. If calibration error dominates, that is still a publishable result: it would clarify that threshold estimation and probability calibration cannot be analyzed independently.

The best hypothesis to pursue is therefore **G2**: it offers the best balance of feasibility, novelty, and impact, and it is well suited to a rigorous simulation paper with clear practical recommendations.