# Research Proposal: Missingness-Conditional Calibration for Reliable Tabular Uncertainty

## 1. Motivation
Tabular models are often deployed in settings where missing values are not incidental noise but a signal of process failure, sparsity, or selection bias. Standard calibration methods, however, treat the input as a complete feature vector and optimize only global probability reliability. That is a poor fit for tabular systems, where confidence can look reasonable on average while becoming badly miscalibrated in specific missingness regimes.

This project fills a concrete gap: calibration failure under structured missingness is not well characterized, and current post-hoc calibration methods do not explicitly condition on the observed missingness pattern. If missingness patterns are predictive of error, then a missingness-aware calibrator should improve both probability calibration and selective classification without needing large new models or heavy compute.

## 2. Related Work
This proposal builds on four threads:

- **Modern calibration**: Guo et al. (ICML 2017), *On Calibration of Modern Neural Networks*, showed that modern models are often overconfident and that temperature scaling is a strong baseline.
- **Calibration survey**: Silva Filho et al. (Machine Learning 2023), *Classifier calibration: a survey on how to assess and improve predicted class probabilities*, summarizes standard calibration metrics and post-hoc methods.
- **Selective classification**: Geifman and El-Yaniv (NeurIPS 2017), *Selective Classification for Deep Neural Networks*, established risk-coverage tradeoffs for abstention; Fisch et al. (arXiv 2022), *Calibrated Selective Classification*, reframed selective prediction around calibrated risk control.
- **Structured missingness**: Mitra et al. (Nature Machine Intelligence 2023), *Learning from data with structured missingness*, argues that missingness often has structure and should be treated as a first-class phenomenon rather than a nuisance.
- **Calibration with missing covariates**: Shin et al. (Biostatistics 2022), *Assessing risk model calibration with missing covariates*, shows that missing predictors alter calibration assessment itself.
- **Tabular uncertainty**: Malinin et al. (ICLR 2021), *Uncertainty in Gradient Boosting via Ensembles*, and Brophy and Lowd (NeurIPS 2022), *Instance-Based Uncertainty Estimation for Gradient-Boosted Regression Trees*, show that strong tabular models still need explicit uncertainty treatment.

The key novelty here is to connect these lines: instead of calibrating only on predicted score, calibrate on score plus missingness signature.

## 3. Research Question & Hypothesis
**Research question:** Does conditioning calibration on missingness patterns improve reliability and selective prediction for tabular classifiers compared with standard global calibration?

**Hypothesis:** Tabular miscalibration is driven more by structured missingness patterns than by class imbalance alone, and a missingness-conditional calibrator will reduce calibration error and silent high-confidence failures relative to global temperature scaling or isotonic regression.

## 4. Proposed Methodology

### Data
Use publicly available tabular classification datasets with natural missingness or the ability to simulate it.

- **Natural-missingness datasets**: EHR-style datasets, credit scoring, clinical risk prediction, insurance or fraud data if available.
- **Benchmark datasets with controlled corruption**: standard UCI/OpenML tabular classification tasks where we inject missingness.
- **Missingness regimes**:
  - MCAR
  - MAR based on feature correlations
  - structured missingness by subgroup, category rarity, or feature block
  - sparse-category stress tests and imputation variants

### Method
1. Train a strong tabular baseline:
   - LightGBM or CatBoost as the primary model
   - optionally a simple MLP or tabular transformer as a secondary model
2. Produce out-of-fold predictions on a calibration split.
3. Compare calibration methods:
   - temperature scaling
   - isotonic regression
   - beta calibration
   - **proposed method**: missingness-conditional calibration
4. Missingness-conditional calibration variants:
   - separate calibrators by missingness signature
   - hierarchical calibrator that shares strength across rare patterns
   - feature input = predicted score + summary of missingness pattern
     - count missing
     - missingness mask embedding
     - block-wise missingness indicators
     - rarity indicators for observed categorical values

A lightweight and feasible version is a logistic or spline calibrator on top of the model score plus missingness features.

### Evaluation
Report both global and subgroup-specific reliability:

- **Calibration**
  - ECE
  - adaptive ECE
  - Brier score
  - NLL
  - calibration slope/intercept
- **Selective classification**
  - risk-coverage curves
  - area under risk-coverage curve
  - selective risk at fixed coverage
  - silent-failure rate among high-confidence predictions
- **Stratified analysis**
  - by missingness pattern
  - by missingness rate
  - by category rarity
  - by corruption type
- **Baselines**
  - uncalibrated model
  - temperature scaling
  - isotonic regression
  - beta calibration
  - score-only selective abstention
  - confidence + entropy + density heuristic if used as an auxiliary comparison

## 5. Expected Results
Results supporting the hypothesis would show:

- global calibration methods improve average ECE but still fail on specific missingness strata
- missingness-conditional calibration improves:
  - subgroup calibration
  - selective risk at fixed coverage
  - detection of silent high-confidence errors
- gains are largest under structured missingness and sparse categorical regimes

Results rejecting the hypothesis would show:

- no consistent improvement over temperature scaling
- gains limited to one dataset type only
- missingness patterns add little predictive value beyond the raw confidence score

## 6. Feasibility Assessment

### Compute requirements
Low to moderate.

- baseline models: LightGBM/CatBoost on CPU
- calibration models: negligible cost
- experiments: feasible on a single workstation or small GPU, mostly CPU-bound

### Data availability
Strong.

- public tabular datasets are abundant
- missingness can be injected systematically
- natural-missingness datasets are common in medical and credit domains

### Timeline estimate
1. Select 8-12 datasets and define missingness protocols
2. Train baseline tabular models with out-of-fold predictions
3. Implement global calibrators and the missingness-conditional calibrator
4. Evaluate calibration and selective classification metrics
5. Run stratified ablations by missingness type and severity
6. Sanity-check against imputation choices and model families
7. Write up results and failure cases

### Key risks
- Missingness may be too weakly predictive in some datasets.
- Gains may depend on careful design of missingness features.
- Synthetic missingness may overstate improvements relative to natural missingness.
- If the base model already handles missingness well, calibration gains may be modest.

Overall, this is the best choice because it is feasible with limited compute, genuinely novel for tabular reliability, and likely to produce actionable results even if the hypothesis only partially holds.