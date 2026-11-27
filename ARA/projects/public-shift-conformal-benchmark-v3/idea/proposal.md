# Target-domain recalibration rescues conformal coverage under public health deployment shifts

## Research question

This project asks whether conformal prediction intervals or sets that are valid under exchangeability remain reliable when a tabular health model is deployed under realistic source-to-target shifts, and whether small target-domain calibration sets can restore nominal coverage without requiring access to private ICU/EHR data.

## Study design

The empirical study uses only public datasets:

- BRFSS multiyear diabetes survey data, 2011-2023, n = 420,000.
- NHANES multicycle diabetes survey data, 2011-2018, n = 36,943.
- UCI diabetes readmission data, n = 71,515.

Across these datasets, the benchmark defines clinically and operationally motivated shifts by time, geography, age, obesity status, race proxies, and admission source. Pseudo-random splits are retained as exchangeable controls but excluded from the primary deployment-shift claim.

The primary experiment contains 12 non-pseudo deployment shifts, 5 random seeds, and 60 non-pseudo shift-run pairs. All workflows target 90% marginal coverage.

## Methods compared

The experiment evaluates:

- Source split conformal prediction.
- Source Mondrian conformal prediction.
- Importance-weighted source split conformal prediction.
- Target-domain recalibrated split conformal prediction with target calibration fractions from 0.5% to 20%.
- Target-domain recalibrated Mondrian conformal prediction with the same target calibration fractions.

Outcome measures include marginal coverage, coverage shortfall, singleton rate, mean set size, class coverage gap, maximum subgroup coverage gap, effective sample size for weighting, and subgroup shift diagnostics.

## Core empirical results

The public benchmark contains 528,458 records. Under exchangeable random controls, source split conformal prediction achieves 0.9009 average coverage and no mean shortfall. Under deployment shifts, the same source split workflow drops to 0.8620 average coverage with 0.0380 average shortfall over 60 non-pseudo shift-run pairs.

The paired source-shift versus random-control coverage-error difference has median 0.0509 with 95% bootstrap confidence interval 0.0357 to 0.0747 and Wilcoxon p = 1.63e-11.

Source importance weighting does not materially fix the failure mode: source-weighted split conformal prediction has 0.8620 average coverage, 0.0380 average shortfall, and Wilcoxon p = 0.870 for shortfall difference relative to unweighted source split conformal prediction.

Using a small target-domain calibration set substantially restores coverage. With 10% target calibration, target-recalibrated split conformal prediction reaches 0.9011 average coverage and zero mean shortfall. Target-recalibrated Mondrian conformal prediction reaches 0.9012 average coverage, zero mean shortfall, and class coverage gap 0.0100. The paired target 10% versus source shortfall reduction has median -0.0332 with 95% confidence interval -0.0697 to -0.0275 and Wilcoxon p = 1.69e-08.

Dropping shift-defining features does not remove the problem: ablated source split conformal prediction still has 0.8695 average coverage and 0.0305 average shortfall, whereas 10% target recalibration restores average coverage to 0.9008 with zero mean shortfall.

## Supported claims

1. Source-calibrated conformal predictors can look valid under random exchangeable controls but under-cover substantially under realistic public health deployment shifts.
2. Small target-domain calibration sets restore marginal coverage across the public benchmark more reliably than source-only importance weighting.
3. Mondrian target recalibration improves class-conditional coverage gaps relative to ordinary split recalibration, at the cost of larger prediction sets.
4. The failure is not explained away by simply dropping the features used to define the shifts.

## Claims that must not be made

This is not a real ICU/EHR deployment study. It does not prove bedside clinical utility, impact on patient outcomes, regulatory readiness, or validity under all hospital-system shifts. The appropriate framing is a public-data benchmark and empirical stress test that motivates target-domain recalibration before clinical deployment.

## Publication positioning

The expected contribution is an empirical methods paper or benchmark paper for biomedical machine learning, clinical informatics, or health AI reliability venues. The strongest target framing is:

> Public-data evidence that exchangeability controls can mask a deployment-shift coverage failure in conformal health classifiers, and that small target-domain recalibration is a practical correction that source weighting does not replace.

The result is not a purely new conformal algorithm, but it is more than a standard demonstration because it combines multi-dataset public health shifts, pseudo-random exchangeability controls, target calibration budget curves, class and subgroup diagnostics, feature-ablation robustness, and a negative source-weighting result.

