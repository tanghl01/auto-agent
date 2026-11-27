# Missingness-pattern calibration: negative-result and priority audit

Date: 2026-08-20

Decision: stop the present method as an independent Q2/Q1 paper

Evidence boundary: the frozen external result is retained unchanged; no confirmatory or manuscript claim is unlocked.

## What was tested

The development study tested unshrunk missingness-pattern temperatures on three datasets and found no mean worst-pattern improvement over global temperature scaling. A frozen exploratory repair then selected partial pooling with prior effective sample size 100. Its development improvement was only `0.0005060307798444794` in worst-pattern ECE.

Before opening external outcomes, the project froze four UCI datasets, three split seeds, two classifiers, a support threshold of 30, the selected shrinkage strength, and a practical-effect gate. The primary method had to improve mean worst-pattern ECE by at least 0.005 on identifiable natural-missingness datasets while preserving global ECE and NLL.

## External result

Only Adult and In-Vehicle Coupon produced eligible natural-missingness groups in every model/seed cell. Mammographic Mass and Credit Approval were valid sparse boundary cases but did not meet the frozen identifiability criterion.

Across the 12 identifiable dataset-model-seed cells:

- 7 cells improved and 5 worsened;
- the cell deltas ranged from `-0.0459169649710881` to `0.026207551667414036` (negative favors the selected method);
- both identifiable datasets improved on average;
- macro mean worst-pattern ECE improvement was `0.004340621566045344`, below the frozen 0.005 threshold;
- global ECE and NLL non-inferiority conditions passed.

The result is therefore a preregistered no-go, not a near-pass to be rounded upward. It says partial pooling is usually safe and sometimes useful, but the effect is small and unstable across model/seed cells.

## Why the proposed negative/identifiability pivot is insufficient

The earlier novelty gate required a four-part publishable unit: an identifiability result, a support-aware estimator with analysis, a broad leakage-controlled benchmark, and honest sparse-pattern boundaries. The present evidence supplies only a simple shrinkage heuristic and a four-dataset boundary experiment.

For the implemented estimator, an unsupported group equals the global calibrator by definition. Proving that exact fallback equality is useful documentation but not a substantive identifiability theorem. A meaningful theory would need to characterize estimable group-specific calibration gaps, borrowing bias, and support-dependent uncertainty under distribution shift; that theory is not present.

The benchmark is also too small for a standalone negative-results paper: only two datasets contribute to the primary estimand, and natural missingness is rare (about 0.32% and 0.26% of feature cells in those datasets). The observed 7/5 sign split does not establish a general boundary law.

## Current priority landscape

The remaining methodological space is already occupied by stronger work:

- MOSAIC explicitly performs inter-pattern calibration and borrowing under blockwise missingness, proves non-asymptotic bounds involving effective sample size, calibration gap, and representation error, and evaluates ICU mortality, emotion recognition, and glaucoma prediction: <https://arxiv.org/abs/2607.01821>.
- Multicalibration already treats calibration over computationally identifiable subpopulations and gives general algorithms and guarantees: <https://proceedings.mlr.press/v80/hebert-johnson18a.html>.
- Pattern-stratified prediction-powered inference develops a general missingness-pattern framework with asymptotic normality and efficiency analysis: <https://arxiv.org/abs/2508.15162>.

The local scalar-temperature shrinkage rule is substantially narrower than these approaches and did not pass its own practical-effect gate.

## Decision

Do not add datasets after seeing the frozen no-go, retune the prior strength, or convert the fallback rule into an inflated theory claim. Do not update the manuscript to claim method superiority.

A new project could study a genuinely different estimator with formal uncertainty-aware pooling and a much larger cross-domain natural-missingness benchmark. That would be a new protocol and method, not completion of the present paper. The existing result should remain a transparent negative boundary finding.
