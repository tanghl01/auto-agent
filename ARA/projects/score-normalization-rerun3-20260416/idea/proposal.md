# Research Proposal: Class-Conditional Score Normalization for Multiclass Selective Classification on Public Tabular Benchmarks

## 1. Motivation
Selective classification aims to improve reliability by allowing a model to abstain on uncertain predictions. This is especially useful in tabular decision settings such as medicine, credit, and policy, where an incorrect prediction can be more costly than deferring to a human or downstream system.

For tabular multiclass problems, this area is underdeveloped. Public benchmark research has focused mostly on predictive accuracy, robustness, and reproducibility, not on whether confidence scores are comparable enough to support abstention. Raw scores from different classes are often not directly comparable because of class imbalance, heterogeneous feature structure, and model-specific score geometry. A single global threshold on maximum predicted probability can therefore produce uneven class coverage and unstable risk-coverage tradeoffs.

The most promising project under limited compute is to test whether simple class-conditional score normalization improves multiclass selective classification on public tabular benchmarks. This fills a concrete gap between mature tabular benchmarking and largely missing methodology for multiclass abstention.

## 2. Related Work
Recent tabular learning work provides strong predictive models but does not treat selective classification or score normalization as a first-class objective. DANets (2021) studies deep architectures for tabular classification and regression, while TabR (2023) introduces a retrieval-style inductive bias for tabular deep learning. These are useful base learners, but neither paper studies how their confidence outputs should be normalized for abstention.

Benchmark infrastructure is now strong enough to support this research. OpenML Benchmarking Suites (2017) established reproducible public benchmark protocols for tabular ML. TableShift (2023) showed that tabular performance can degrade substantially under real distribution shift, reinforcing the need for confidence-aware decision rules. TabArena (2025) further emphasizes living benchmark infrastructure and standardized evaluation across tabular settings.

The closest theoretical relevance comes from Convergence Rates of Deep ReLU Networks for Multiclass Classification (2021), which studies when learned probabilities approach true class probabilities. That matters because selective classification implicitly assumes confidence scores track error risk. But this theory is not focused on finite-sample multiclass abstention on real tabular datasets. The acoustic scene classification score-fusion paper (2018) is only indirectly relevant: it suggests multiclass score handling matters, but in a domain-specific ensemble context rather than general tabular selective classification.

This proposal builds directly on these strands: strong tabular predictors, public benchmark suites, and the unresolved problem of making multiclass confidence scores usable for abstention through normalization.

## 3. Research Question & Hypothesis
**Research question:**  
Can class-conditional score normalization improve multiclass selective classification on public tabular benchmarks relative to raw confidence scores and standard global calibration methods?

**Hypothesis:**  
A class-conditional normalization scheme that rescales confidence scores using per-class validation score distributions will achieve better selective performance than raw maximum probability and global temperature scaling. Specifically, it will reduce selective risk at fixed coverage, improve area under the risk-coverage curve, and produce more balanced retained coverage across classes.

## 4. Proposed Methodology

### Data: what data we need and how to obtain it
Use only public multiclass tabular datasets with modest size so the project is feasible on limited compute.

Primary sources:
- OpenML benchmark-style multiclass datasets
- Public tasks overlapping with TableShift where multiclass and tabular splits are available
- Optionally a small subset of TabArena-compatible public tasks if the data and pipelines are accessible

Dataset inclusion criteria:
- Tabular feature matrix
- Multiclass target with at least 3 classes
- Sufficient validation/test examples per class
- No extreme scale that would require distributed training
- Preference for datasets with varied class counts and imbalance patterns

A realistic suite would contain roughly 15 to 30 datasets. Fixed train/validation/test splits should be used where available; otherwise create reproducible stratified splits.

### Method: specific algorithms/approaches
Train a small but representative set of tabular classifiers:
- Gradient-boosted trees, e.g. XGBoost or LightGBM
- A strong classical baseline, e.g. random forest
- One compact tabular neural model, preferably a lightweight implementation rather than an extensive architecture sweep

The core comparison is among post-hoc scoring rules for selective classification:
- Raw maximum predicted probability
- Raw margin score between top-1 and top-2 classes
- Global temperature scaling
- Vector scaling or classwise affine calibration if feasible
- Classwise z-score normalization of predicted class scores
- Classwise quantile normalization using validation-set score CDFs
- A simple class-conditional normalized confidence:
  - For a prediction with class \( \hat y \) and score \( s_{\hat y} \), map \( s_{\hat y} \) to its percentile within validation scores for class \( \hat y \)
  - Use that normalized score for abstention thresholding

This is intentionally simple. The project should prioritize low-complexity normalization methods that can be applied uniformly across models.

Selective prediction rule:
- Retain prediction if normalized confidence exceeds threshold
- Sweep thresholds to obtain full coverage-risk curves
- Also evaluate threshold selection for target coverage and target risk settings

### Evaluation: metrics and baselines
Primary metrics:
- Selective risk at fixed coverage levels
- Area under the risk-coverage curve
- Coverage at fixed target risk
- Target-risk violation frequency
- Macro-averaged retained coverage across classes

Secondary metrics:
- Calibration error among retained predictions
- Classwise retention disparity
- Robustness under mild class imbalance and dataset heterogeneity

Baselines:
- Always predict
- Raw max probability thresholding
- Margin thresholding
- Global temperature scaling
- Best single non-class-conditional calibration baseline

Statistical analysis:
- Per-dataset paired comparisons
- Average rank across datasets
- Wilcoxon signed-rank or bootstrap confidence intervals for key pairwise differences

## 5. Expected Results
Results supporting the hypothesis would include:
- Lower selective risk than raw confidence and global temperature scaling at the same coverage
- Better area under the risk-coverage curve across a majority of datasets
- More stable classwise retention, especially on imbalanced multiclass tasks
- Consistent gains across at least two model families, suggesting the method is not architecture-specific

Results that would weaken or reject the hypothesis:
- No meaningful improvement over raw max probability
- Gains only on one model family or a narrow subset of datasets
- Stronger baselines such as vector scaling consistently outperform class-conditional normalization
- Normalization improves calibration but not actual selective decision quality

A likely outcome is not universal dominance, but a robust empirical result that class-conditional normalization is a strong low-cost default for multiclass tabular selective classification.

## 6. Feasibility Assessment

### Compute requirements
This project is feasible on limited compute because it is mostly post-hoc evaluation:
- Small-to-medium tabular datasets
- A small model set
- No need for large hyperparameter sweeps
- Normalization methods are cheap to fit on validation outputs

A single workstation with CPU and optionally one modest GPU is sufficient. If needed, the study can be run fully on CPU using tree models and lightweight neural baselines.

### Data availability
Data availability is strong:
- OpenML provides many public multiclass tabular datasets
- TableShift offers public benchmark structure for shift-aware extensions
- The study does not require proprietary labels, human annotation, or synthetic simulation as a primary data source

### Timeline estimate (in experiment steps, not calendar time)
1. Curate 15 to 30 public multiclass tabular datasets and define reproducible splits.
2. Train baseline tabular models and save validation/test score outputs.
3. Implement post-hoc normalization methods and selective thresholding pipeline.
4. Run in-distribution evaluation on all datasets.
5. Analyze per-class retention behavior and aggregate cross-dataset comparisons.
6. Add a small shift-robustness extension on a subset of TableShift-like tasks if time permits.
7. Perform ablations on class count, imbalance, and model family.
8. Write up benchmark protocol, empirical findings, and practical recommendations.

### Key risks
- Some datasets may be too small per class for stable class-conditional score estimation.
- Improvements may be modest if strong calibrators already remove most of the problem.
- Neural tabular baselines may add engineering cost without changing the main conclusion.
- If dataset heterogeneity is too large, results may look noisy unless metrics and aggregation are chosen carefully.

Overall, this is the best hypothesis to pursue because it balances feasibility, novelty, and impact well. It is substantially more executable than theory-heavy work, more novel than simply releasing a benchmark, and more likely to produce actionable findings than a harder model-aware meta-selection project.