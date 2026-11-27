# Research Proposal: Regularized Classwise Temperature Scaling for Multiclass Selective Classification on Public Tabular Benchmarks

## 1. Motivation

Selective classification is only useful when model confidence is reliable enough to support abstention decisions. This is especially important in multiclass tabular problems, where practitioners often want a model to defer on uncertain cases rather than force a prediction. Yet most tabular-learning research emphasizes accuracy, ranking, or representation quality, not the quality of confidence scores for selective prediction.

A straightforward idea is to calibrate each class separately using classwise temperature scaling rather than a single global temperature. The problem is that public tabular benchmarks often contain class imbalance, and minority classes may not provide enough validation examples to estimate a stable class-specific temperature. That creates a practical tension: classwise flexibility may help selective decisions, but it may also overfit.

This project targets that gap directly. Among the candidate directions, it is the best balance of feasibility, novelty, and impact: it can be studied with public benchmarks and modest compute, but still asks a sharper question than a broad benchmark comparison. The core contribution is to determine when classwise calibration improves multiclass selective classification on tabular data, and when regularization is necessary to make it work.

## 2. Related Work

Recent tabular-learning work provides strong predictive backbones but does not directly study selective calibration. DANets introduced a deep architecture specialized for tabular classification and regression, showing that neural tabular models can be competitive on structured data (Huang et al., 2021). TabR later showed that retrieval-augmented tabular learning can also be highly competitive, suggesting that confidence behavior may depend on model family rather than accuracy alone (Gorishniy et al., 2023).

On the benchmark side, OpenML Benchmarking Suites established a reproducible framework for public tabular evaluation (OpenML, 2017). More recently, TableShift argued that robustness under distribution shift is central in tabular ML (Ye et al., 2023), and TabArena emphasized the need for continuously maintained benchmark ecosystems for tabular methods (TabArena, 2025). These papers motivate using diverse public datasets and careful protocols rather than single-dataset claims.

For uncertainty estimation, the key conceptual point is that good classification accuracy does not imply good probability estimation. Theoretical work on multiclass class-probability estimation with deep ReLU networks reinforces that distinction (2021). That matters for selective classification, because abstention decisions depend directly on calibrated confidence. However, the provided literature does not appear to test whether classwise temperature scaling helps multiclass selective classification on public tabular benchmarks, nor whether such gains survive class imbalance without regularization.

This project therefore builds on prior tabular architectures and benchmark methodology, but contributes a new empirical and methodological result: regularized classwise temperature scaling as a low-cost post-hoc tool for improving selective classification in multiclass tabular settings.

## 3. Research Question & Hypothesis

**Research question:**  
Does classwise temperature scaling improve multiclass selective classification on public tabular benchmarks under class imbalance, and if so, under what level of regularization and calibration-set size?

**Hypothesis:**  
Classwise temperature scaling improves selective performance relative to global temperature scaling and raw confidence only when the classwise temperatures are regularized or pooled toward a global temperature. Unregularized classwise scaling will often overfit minority classes and degrade per-class abstention quality, especially when calibration data are limited.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it

We will construct a benchmark suite of public multiclass tabular datasets using reproducible sources such as OpenML Benchmarking Suites. Dataset inclusion criteria:

- Multiclass classification only
- Publicly downloadable with fixed preprocessing or reproducible preprocessing recipes
- Moderate sample size so experiments remain tractable on a single GPU or CPU-heavy workstation
- Variation in class imbalance severity
- Prefer datasets with heterogeneous feature types and real-world skew

Datasets will be tagged by:
- Number of classes
- Number of samples
- Feature dimensionality
- Imbalance ratio
- Minority-class sample count

Each dataset will be split into:
- Training set for model fitting
- Validation set for early stopping and model selection
- Calibration set for post-hoc temperature estimation
- Test set for final selective evaluation

A repeated-seed protocol will be used to reduce split variance.

### Method: specific algorithms/approaches

We will evaluate a small but representative set of base predictors with limited compute:

- Gradient-boosted trees as a strong classical baseline
- A modern deep tabular model, ideally DANets or a comparable lightweight neural tabular architecture
- A simple MLP baseline for interpretability of score behavior

For each trained base model, compare the following confidence treatments:

- Raw uncalibrated confidence
- Global temperature scaling
- Unregularized classwise temperature scaling
- Shrinkage classwise scaling:
  classwise temperatures penalized toward a shared global temperature
- Frequency-aware shrinkage:
  stronger pooling for rare classes, weaker pooling for common classes
- Optional empirical-Bayes style pooling if implementation remains simple

Selective prediction rule:
- Predict when confidence exceeds threshold
- Abstain otherwise
- Sweep thresholds to produce full risk-coverage curves

The main technical contribution is the regularized classwise calibrator. A practical formulation is:

\[
\min_{T_1,\dots,T_K} \; \mathcal{L}_{\text{NLL}}(T_1,\dots,T_K) + \lambda \sum_{k=1}^K w_k (T_k - T_{\text{global}})^2
\]

where:
- \(T_k\) is the classwise temperature
- \(T_{\text{global}}\) is the global temperature
- \(w_k\) depends on class frequency or inverse uncertainty in estimating \(T_k\)
- \(\lambda\) controls shrinkage strength

This keeps the method computationally cheap and easy to reproduce.

We will also run calibration-set-size ablations by subsampling the calibration split. That directly tests sample-complexity limits of classwise calibration.

### Evaluation: metrics and baselines

Primary evaluation targets selective classification, not just calibration.

Baselines:
- Raw confidence
- Global temperature scaling
- Unregularized classwise scaling

Primary metrics:
- Risk-coverage curve
- Area under the risk-coverage curve (AURC) or equivalent selective-risk summary
- Selective accuracy at fixed coverage levels
- Coverage at fixed risk targets

Calibration metrics:
- Negative log-likelihood
- Expected calibration error
- Class-conditional ECE
- Brier score if feasible

Minority-class diagnostics:
- Per-class coverage
- Per-class selective recall
- Macro-averaged selective risk
- Abstention rate by class

Analysis:
- Aggregate win/loss statistics across datasets
- Stratification by imbalance severity
- Sensitivity to calibration-set size
- Sensitivity by model family

## 5. Expected Results

Results supporting the hypothesis would show:

- Unregularized classwise temperature scaling is unstable on imbalanced datasets, especially for rare classes
- Regularized or pooled classwise scaling improves AURC and selective risk relative to both raw confidence and global temperature scaling
- Gains are strongest on datasets with moderate imbalance, where per-class miscalibration exists but some calibration data remain available
- Minority-class per-class coverage and selective recall become more stable under shrinkage than under unconstrained classwise fitting
- As calibration-set size shrinks, regularized classwise methods degrade more gracefully than unregularized ones

Results that would weaken or reject the hypothesis:

- Global temperature scaling matches or outperforms regularized classwise methods on most datasets
- Classwise methods show no consistent benefit even with enough calibration data
- Improvements in overall selective metrics come only from majority classes while minority-class behavior worsens
- The effect disappears after averaging across seeds and datasets

A strong outcome would be a clear regime map:
- When global scaling is sufficient
- When classwise scaling helps
- When regularization is necessary

## 6. Feasibility Assessment

### Compute requirements

This project is intentionally low-compute.

- Public tabular datasets are generally small enough for repeated experiments on a single workstation
- Tree models can run on CPU
- Neural tabular baselines can run on one modest GPU or even CPU with smaller datasets
- Post-hoc temperature fitting is negligible compared with base-model training

A realistic setup is:
- 1 GPU for neural baselines, optional
- 8 to 32 CPU cores for parallel dataset/model runs
- No need for large-scale pretraining or foundation models

### Data availability

Feasibility is high.

- OpenML provides public, reproducible tabular datasets
- No proprietary data are required
- The main work is dataset curation and consistent splitting, not data acquisition

### Timeline estimate (in experiment steps, not calendar time)

1. Build benchmark suite and define inclusion criteria.
2. Implement train/validation/calibration/test protocol with repeated seeds.
3. Train base tabular models on all datasets.
4. Implement global, unregularized classwise, and regularized classwise temperature scaling.
5. Run selective evaluation and calibration metrics.
6. Run imbalance-stratified analysis.
7. Run calibration-set-size ablations.
8. Summarize regime map, robustness checks, and error analysis.

### Key risks

- Some datasets may be too small for reliable per-class calibration analysis.
- Results may be sensitive to split definitions, especially calibration-set size.
- Neural tabular baselines may add engineering overhead without changing conclusions much.
- If classwise gains are inconsistent, the contribution may shift from “improvement method” to “negative result plus practical guidance.”

Even with that risk, the project remains worthwhile because a careful negative result would still be publishable if it establishes that unconstrained classwise calibration is unreliable on imbalanced tabular benchmarks and identifies when simpler global scaling is preferable.