# Research Proposal: Calibrated Margin-Based Abstention as a Strong Baseline for Lightweight Tabular Classification

## 1. Motivation
Selective classification is useful when a model should predict only when confident and abstain otherwise. This is especially relevant for tabular problems in applied domains where lightweight models are preferred because they are cheap to train, easy to deploy, and often competitive with larger architectures. Despite this, tabular benchmark research has mostly focused on accuracy, log loss, and robustness, not on the risk-coverage tradeoff under abstention.

The central gap is simple but important: we do not know whether a calibrated margin threshold is already a strong abstention rule for lightweight tabular models, or whether meaningful gains require heavier uncertainty machinery such as ensembles, Bayesian approximations, or conformal wrappers. If simple calibrated margins are sufficient on standard in-distribution tabular tasks, that would establish a practical baseline that is cheap, reproducible, and immediately useful. If they are not sufficient, the project will still clarify when added uncertainty modeling is worth the cost.

Given the priorities of limited compute, novelty, and impact, this is the strongest hypothesis to pursue because it is experimentally tractable, addresses a clean missing baseline, and can produce a publishable benchmark result without needing a large new model.

## 2. Related Work
Recent tabular learning work has improved architectures and evaluation quality, but not selective prediction. DANets (2021) studied deep abstract feature learning for tabular classification and provides a representative neural baseline for testing whether abstention behavior depends on model class. TabR (2023) showed that competitive tabular learning can be achieved with representation learning plus retrieval, making it a useful modern lightweight baseline with different score geometry from standard MLPs.

On benchmarking, OpenML Benchmarking Suites (2017) established reproducible tabular task collections and evaluation practice. TableShift (2023) extended tabular evaluation to distribution shift, though the present proposal focuses first on in-distribution selective prediction because it is the most feasible starting point. TabArena (2025) argued for continuously updated tabular benchmarks, reinforcing the need for protocols that go beyond raw accuracy.

On abstention and reliability, Explicit Abstention Knobs for Predictable Reliability in Video Question Answering (2025) demonstrates increasing interest in controllable abstention, but in multimodal QA rather than tabular classification. The 2026 stroke-imaging abstention framework similarly shows the applied importance of abstention-aware prediction, but not for lightweight tabular models. This proposal builds on those reliability ideas while testing a narrower and still unanswered question: whether simple calibrated score margins are already competitive on tabular benchmarks.

The main contribution relative to this literature is not a new architecture. It is a rigorous empirical account of whether calibrated margin-based abstention is a strong baseline, when it works, and when more expensive uncertainty methods materially improve selective risk.

## 3. Research Question & Hypothesis
**Research question:** For lightweight tabular classifiers on standard in-distribution benchmarks, how competitive is a calibrated margin-based abstention rule compared with more complex uncertainty estimators?

**Hypothesis:** For lightweight tabular classifiers on in-distribution benchmarks, a calibrated margin-based abstention rule will match or outperform more complex uncertainty estimators on selective risk at moderate coverage levels.

More concretely, the expectation is that after standard post-hoc calibration, the top-1 minus top-2 class score margin will provide an abstention signal that is as effective as deep ensembles, MC dropout, or conformal-derived rejection rules on many small-to-medium tabular tasks, especially when coverage is between roughly 60% and 95%.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
Use a curated collection of small-to-medium tabular classification datasets from OpenML-style benchmark suites. Selection criteria should prioritize reproducibility and low computational burden:

- Binary and multiclass classification tasks
- Small-to-medium sample sizes, for example roughly \(10^3\) to \(10^5\) rows
- Mixed numerical/categorical and all-numerical datasets
- A range of class imbalance levels
- Publicly accessible tasks with standard train/validation/test splits or reproducible resampling

A practical starting benchmark would include 15 to 30 datasets. This is enough for statistically meaningful aggregation while keeping compute manageable. Data can be obtained directly from OpenML benchmark tasks or equivalent public tabular repositories with fixed preprocessing rules.

Recommended preprocessing:
- Standardize numeric features
- One-hot encode low-cardinality categoricals or use native categorical handling where appropriate
- Fit preprocessing on training folds only
- Use fixed seeds and repeated folds for stability

### Method: specific algorithms/approaches
Study lightweight models that are common and computationally affordable:

- Logistic regression
- Gradient-boosted trees
- Small MLP
- DANets-style compact neural baseline
- TabR if implementation cost is manageable; otherwise include a kNN-augmented neural baseline as a proxy

For each model, compare abstention scores built from:

- Raw top-1 minus top-2 probability margin
- Maximum softmax probability
- Temperature-scaled margin
- Deep ensemble uncertainty with a small ensemble size, such as 5 models
- MC dropout for neural models
- Split-conformal confidence sets converted to abstain/accept decisions

Calibration procedure:
- Reserve a validation split for calibration and threshold selection
- Apply temperature scaling or vector scaling where appropriate
- For tree ensembles, compare raw probabilities and calibrated probabilities
- Tune abstention thresholds on validation coverage targets

The key design choice is to separate prediction training from abstention scoring and calibration, so the study isolates whether simple post-hoc margin rules are enough.

### Evaluation: metrics and baselines
Primary metrics:
- Risk-coverage curves
- Area Under the Risk-Coverage curve (AURC)
- Selective risk at fixed coverage levels
- Coverage at fixed risk targets

Secondary reliability metrics:
- Negative log-likelihood
- Expected calibration error
- Selective ECE or coverage-conditioned calibration
- Brier score where appropriate

Baselines:
- No abstention
- Maximum softmax probability thresholding
- Ensemble uncertainty
- MC dropout
- Conformal rejection rule

Analysis dimensions:
- Aggregate across datasets using average ranks and paired tests
- Stratify by dataset size, class imbalance, number of classes, and feature type mix
- Compare calibrated versus uncalibrated variants to quantify how much the benefit comes from calibration rather than from the uncertainty method itself

A strong experimental protocol would use repeated seeds for neural models and repeated resampling or benchmark-defined folds for all models.

## 5. Expected Results
Results that would support the hypothesis:

- Calibrated margin thresholding achieves AURC and selective risk statistically indistinguishable from or better than heavier methods on most datasets
- Margin-based abstention remains especially competitive at moderate-to-high coverage
- Post-hoc calibration substantially improves margin-based abstention, often closing most of the gap to ensembles
- Performance advantages of heavier methods appear only on a minority of tasks, such as highly imbalanced multiclass datasets or very small noisy datasets

Results that would reject the hypothesis:

- Ensembles, MC dropout, or conformal methods consistently and materially outperform calibrated margins across datasets and coverage levels
- Margin-based abstention remains unstable even after calibration
- Gains from more complex methods are large enough to justify their compute cost in routine tabular settings

Even a partial rejection would still be valuable if it identifies the dataset regimes where simple margins fail.

## 6. Feasibility Assessment

### Compute requirements
This project is feasible with limited compute because it does not require training large models.

Expected setup:
- CPU is sufficient for logistic regression and tree models
- One modest GPU is helpful but not strictly necessary for small MLPs and compact neural tabular baselines
- Ensemble and MC-dropout baselines increase cost, but only for a subset of lightweight models

A realistic scope is:
- 15 to 30 datasets
- 4 to 6 model families
- 5 abstention methods
- 3 to 5 random seeds for neural models

This is manageable on a small lab setup if experiments are staged carefully.

### Data availability
Data availability is strong. OpenML benchmark tasks and similar public tabular datasets are already available, standardized, and widely used. No new data collection is required.

### Timeline estimate (in experiment steps, not calendar time)
1. Curate benchmark datasets and define preprocessing/splitting protocol.
2. Implement lightweight model training pipeline with fixed reproducibility settings.
3. Add calibration layer and basic abstention scores.
4. Run first-pass experiments on a small subset of datasets to validate the pipeline.
5. Add heavier uncertainty baselines: small ensembles, MC dropout, and conformal rejection.
6. Run full benchmark experiments.
7. Aggregate metrics, stratify by dataset properties, and perform paired statistical comparisons.
8. Perform ablations on calibration choice and threshold selection.
9. Write up findings and release code and benchmark protocol.

### Key risks
- Calibration may dominate the result, making the paper look like a calibration study rather than an abstention study.
- Some strong baselines, especially TabR, may add implementation complexity beyond their incremental value.
- Results may vary substantially across datasets, requiring careful aggregation and claims that are conditional rather than universal.
- Conformal baselines may be hard to compare fairly unless the accept/reject conversion is specified very clearly.

Overall, this is the best project to pursue because it has the strongest feasibility-to-novelty ratio. It asks a concrete question that the literature has not answered cleanly, can be tested with modest resources, and would produce a useful benchmark baseline even if the hypothesis is only partly confirmed.