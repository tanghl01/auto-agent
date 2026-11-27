# Research Proposal: Top-2 Margin Calibration for Multiclass Selective Classification on Public Tabular Benchmarks

## 1. Motivation
Selective classification aims to improve reliability by allowing a model to abstain on uncertain examples. In practice, this depends less on raw accuracy than on the quality of the ranking score used to decide which predictions to accept. For multiclass tabular problems, the default choice is usually a probability-derived confidence score such as max-softmax or entropy, optionally with temperature scaling. That choice is convenient, but it is not clearly justified by multiclass calibration theory, and it may be suboptimal for abstention.

This project targets a specific gap: there is little direct evidence on whether a margin-based ranking score is better than a probability-based confidence score for multiclass selective classification on modern public tabular benchmarks. The gap is important because tabular ML is widely used in risk-sensitive domains, public benchmark ecosystems now make systematic evaluation possible, and limited-compute empirical studies are still publishable if they answer a clean question well.

Among the candidate directions, this is the best single project because it is feasible with modest compute, novel enough to stand on its own, and practically meaningful. It does not require new theory or expensive large-scale pretraining, but it can still produce a strong empirical result with clear takeaways for selective prediction practice.

## 2. Related Work
The proposal builds on three strands of literature.

First, multiclass calibration theory shows that surrogate design is more delicate than in binary classification. Ramaswamy and Agarwal, *Convex Calibration Dimension for Multiclass Loss Matrices* (2014), and Ávila Pires, Szepesvári, and Ghavamzadeh, *Multiclass Classification Calibration Functions* (2016), establish that multiclass surrogate consistency depends on the decision problem and the structure of the loss. Their results imply that confidence scores used for downstream decisions such as abstention should not be treated as interchangeable.

Second, rejection and abstention have been studied directly in multiclass settings. The most relevant prior paper is *On the Calibration of Multiclass Classification with Rejection* (2019), which analyzes how calibrated confidence estimation relates to abstention behavior. This work motivates the idea that selective classification should be grounded in decision-aware calibration rather than ad hoc score heuristics. However, it does not answer the practical question of whether a simple multiclass margin score, especially top-2 margin, outperforms calibrated probabilities on modern tabular benchmarks.

Third, recent work has made tabular benchmarking much stronger. *DANets: Deep Abstract Networks for Tabular Data Classification and Regression* (2021) and *TabR: Tabular Deep Learning Meets Nearest Neighbors* (2023) provide representative modern deep tabular models. *Benchmarking Distribution Shift in Tabular Data with TableShift* (2023) and *TabArena: A Living Benchmark for Machine Learning on Tabular Data* (2025) provide infrastructure for curated public tabular evaluation. Yet these benchmarks emphasize predictive accuracy and robustness, not multiclass selective risk, risk-coverage tradeoffs, or ranking-score calibration.

This project therefore connects theory on multiclass calibration, rejection-oriented decision making, and modern tabular evaluation. Its core contribution is not inventing an entirely new loss, but testing whether a principled, easy-to-implement margin score is the better selective signal.

## 3. Research Question & Hypothesis
**Research question:**  
For multiclass tabular classification, does a calibrated top-2 margin score provide better selective classification performance than calibrated probability-based confidence scores such as max-softmax?

**Primary hypothesis:**  
Across public multiclass tabular benchmarks, a calibrated top-2 margin score, defined as the difference between the highest and second-highest class scores, will achieve lower selective risk at matched coverage than post-hoc calibrated max-softmax confidence on a majority of datasets and model families.

**Secondary expectation:**  
The gains will be strongest in problems with moderate class overlap or class imbalance, where probability estimates may be poorly ranked for abstention even after standard calibration.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
We need public multiclass tabular datasets with standard train/validation/test splits or enough samples to create stable splits. The initial source should be:

- TableShift tasks that are multiclass and public.
- Additional public multiclass tabular datasets from benchmark collections aligned with TabArena-style curation.
- If needed, classic public tabular datasets from OpenML/UCI can be added, but only if they satisfy multiclass and tabular constraints.

Dataset inclusion criteria:

- Multiclass target with at least 3 classes.
- Tabular feature format, numeric/categorical or mixed.
- Publicly accessible.
- Sufficient validation and test size for risk-coverage estimation.
- Prefer datasets with heterogeneity in size, imbalance, and feature type.

A realistic limited-compute study can target roughly 8-15 datasets rather than a massive benchmark sweep. That is enough to support a strong empirical paper if the protocol is clean and per-dataset results are reported transparently.

### Method: specific algorithms/approaches
The project compares selective scores on the same trained classifiers.

**Model families:**
- Strong simple baseline: MLP for tabular data.
- Modern deep tabular baseline: TabR or DANets.
- Strong non-deep baseline: gradient-boosted trees with multiclass scores.

This mix is important because it keeps compute manageable while testing whether the effect is model-dependent.

**Selective scores to compare:**
- Raw max-softmax confidence.
- Temperature-scaled max-softmax confidence.
- Predictive entropy.
- Raw top-2 margin from logits or class scores.
- Calibrated top-2 margin.

**Calibration strategies:**
- Global monotone calibration on validation data for the selective score.
- Prefer simple post-hoc calibrators with low variance:
  - isotonic regression on correctness vs score
  - Platt-style logistic mapping where appropriate
- Optional class-conditional calibration only as an ablation, since it may overfit in smaller tabular regimes.

**Core design choice:**  
Treat selective classification as a ranking problem over examples. The calibration target is not multiclass probability estimation per se, but the mapping from score to expected correctness. This aligns the calibration step with abstention.

**Training protocol:**
- Train each model once per split using standard multiclass loss.
- Do not introduce expensive custom objectives in the first paper.
- Keep model tuning minimal and fixed across datasets to preserve feasibility and fairness.
- Run a small number of random seeds, such as 3, rather than exhaustive hyperparameter sweeps.

This design is deliberate: the project’s contribution is a clean score-level comparison, not a full model-architecture competition.

### Evaluation: metrics and baselines
Primary metrics should directly reflect selective performance:

- Area under the risk-coverage curve (AURC or normalized AURC).
- Selective risk at fixed coverage levels.
- Coverage at target risk thresholds.
- Excess AURC relative to an oracle ranking if feasible.

Calibration diagnostics for the selective score:

- Abstention calibration error: bin predicted acceptance confidence and compare with empirical correctness.
- Reliability plots for selective score vs conditional accuracy.
- Spearman rank correlation between score and correctness as a supporting diagnostic.

Baselines:

- Max-softmax with and without temperature scaling.
- Entropy-based abstention.
- Possibly top-label probability calibration baselines if available in the same framework.

Statistical analysis:

- Paired comparison across datasets.
- Bootstrap confidence intervals for AURC differences.
- Win-rate analysis: fraction of datasets where calibrated top-2 margin is best.
- Meta-analysis by dataset properties such as class count, imbalance, and sample size.

## 5. Expected Results
Results would support the hypothesis if:

- Calibrated top-2 margin outperforms temperature-scaled max-softmax on most datasets in AURC.
- The improvement is consistent across at least two model families, not just one.
- The gain is largest at moderate-to-high coverage, where ranking quality matters most.
- Selective calibration diagnostics show that top-2 margin is better aligned with empirical correctness than raw or calibrated probability confidence.

Results would weaken or reject the hypothesis if:

- Temperature-scaled max-softmax matches or beats calibrated top-2 margin on most datasets.
- Any advantage of top-2 margin disappears after proper probability calibration.
- Margin gains are inconsistent and only appear in isolated datasets or one architecture.
- The margin score is too unstable in smaller datasets, producing no reliable improvement.

A plausible mixed outcome is also scientifically useful: top-2 margin may help mainly in imbalanced or ambiguous multiclass tasks. That would still yield a publishable contribution because it identifies when practitioners should prefer margin-based abstention.

## 6. Feasibility Assessment

### Compute requirements
This project is intentionally compute-light.

- Small-to-medium tabular datasets.
- 3 model families.
- About 8-15 datasets.
- 3 seeds per configuration.
- Mostly standard supervised training plus cheap post-hoc calibration.

This is feasible on a small number of GPUs, and much of it can be done on CPU if tree models dominate the baseline set. The calibration step itself is negligible in cost. Compared with the other candidate hypotheses, this is substantially cheaper than designing and validating new multiclass margin losses or running extensive shift-heavy evaluations.

### Data availability
Data availability is good, with one caveat: the set of public multiclass tabular tasks may be smaller than the full benchmark branding suggests. That is manageable because the paper only needs a well-curated subset, not maximal coverage. The main work is dataset filtering and establishing a reproducible inclusion protocol.

### Timeline estimate (in experiment steps, not calendar time)
1. Curate eligible public multiclass tabular datasets and define inclusion rules.
2. Implement a unified training and evaluation pipeline with fixed splits and logging.
3. Train baseline models and extract logits/class scores.
4. Implement post-hoc calibration for max-softmax and top-2 margin.
5. Compute risk-coverage metrics and selective calibration diagnostics.
6. Run seed repetition and bootstrap uncertainty estimates.
7. Perform ablations on calibration method and class-conditional versus global calibration.
8. Analyze failure cases by dataset properties and model family.
9. Write up benchmark protocol, main results, and practical recommendations.

### Key risks
- The number of suitable multiclass public tabular benchmarks may be limited.
- Gains over temperature-scaled max-softmax may be modest rather than dramatic.
- Some non-neural baselines may not expose directly comparable logits, requiring care in score construction.
- Calibration improvements may be sensitive to validation size, especially on smaller datasets.

These risks are acceptable. Even a negative result would be valuable if the study is well controlled, because current practice often assumes probability-based confidence is the natural abstention score. A careful empirical comparison could settle that assumption for tabular multiclass settings.

Overall, this is the strongest project to pursue first: it asks a precise and underexplored question, can be executed with limited compute, and is likely to produce a clear empirical contribution with immediate practical relevance.