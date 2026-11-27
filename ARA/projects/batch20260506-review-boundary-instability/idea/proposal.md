# Research Proposal: Modeling Decision-Boundary Instability in Automated Paper Self-Review

## 1. Motivation
Automated paper self-review is most dangerous when small, seemingly harmless rubric changes flip a submission from accept to reject or vice versa. That failure mode is not just generic “LLM instability”; it is a thresholded decision problem. If flips are concentrated in a narrow region near the decision boundary, then the system can be audited, modeled, and operationally improved without solving the much harder problem of absolute review correctness.

This project fills a specific gap: current robustness work in automated peer review shows that perturbations matter, but it does not appear to explicitly model the local accept/reject boundary or estimate how flip probability grows as a paper’s pre-perturbation margin to the threshold shrinks. That makes the boundary itself the most feasible and novel target for a compact research project using archived ARA review traces.

## 2. Related Work
The closest domain-specific prior work is **Li et al. (2025), “Aspect-Guided Multi-Level Perturbation Analysis of Large Language Models in Automated Peer Review”** (arXiv preprint). It introduces a perturbation framework over papers, reviews, and rebuttals, and shows that LLM-based peer review is sensitive to controlled manipulations. That is strong evidence that automated review pipelines are not robust, but the contribution is primarily perturbation analysis, not explicit modeling of threshold-local decision instability.

A second key foundation is **Cho et al. (2026), “LLMORPH: Automated Metamorphic Testing of Large Language Models”** (ASE 2025 / arXiv). Its main relevance is methodological: when gold labels are expensive or unavailable, controlled transformations can still reveal inconsistent model behavior. This is a good match for automated self-review, where “correct acceptance” may be ambiguous but local consistency under rubric-preserving perturbations is still measurable.

For the search strategy, **Udeshi et al. (2018), “Automated Directed Fairness Testing”** is important because it treats decision flips under small, targeted input changes as an audit object. Although the paper is about fairness in ML systems rather than peer review, its core idea transfers well: directed search can identify regions where a black-box decision system is especially brittle.

Finally, **Mökander et al. (2021), “Ethics-Based Auditing of Automated Decision-Making Systems: Nature, Scope, and Limitations”** provides the governance framing. In high-stakes automated decisions, instability and opacity are themselves auditing concerns. This supports treating accept/reject flips near a rubric boundary as an actionable system property, not merely a modeling nuisance.

Relative to this literature, the proposed work contributes a narrower but sharper claim: automated self-review has a measurable local instability region around the decision threshold, and archived ARA traces are sufficient to estimate it.

## 3. Research Question & Hypothesis
**Research question:**
Are accept/reject flips induced by small rubric perturbations concentrated in a narrow region around the decision threshold in automated paper self-review?

**Hypothesis:**
In archived ARA self-review traces, the probability that a small rubric perturbation flips the final accept/reject decision rises sharply as the original score margin to the decision threshold approaches zero, and this relationship can be modeled accurately with a simple boundary model.

A stronger version of the hypothesis is that a low-dimensional model using only pre-perturbation margin and perturbation magnitude will explain most flip behavior, making boundary instability easy to estimate with limited compute.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
The project only needs archived ARA review traces for papers that already went through automated self-review. Each trace should contain:

- Original paper text or paper features available to the reviewer
- Rubric definition used for scoring
- Aspect-level scores if available
- Final aggregate score and accept/reject decision
- Review rationale text if available
- Any existing repeated runs, seeds, or alternative prompts if already logged

The core dataset can be built from existing ARA logs without collecting new human annotations. If multiple historical rubric versions exist, those can be used directly; otherwise, perturbations will be synthesized from the archived rubric.

A practical inclusion rule is to keep only traces with complete score, decision, and rubric metadata. The main analysis should focus on papers within a broad score band around the threshold to avoid wasting budget on obviously accepted or rejected cases.

### Method: specific algorithms/approaches
The project has three stages.

**1. Construct local rubric perturbations.**
Create a small library of rubric-preserving perturbations with low semantic drift, for example:

- Lexical paraphrases of criterion wording
- Mild changes in criterion ordering
- Small aspect-weight adjustments that keep total weight fixed
- Minor scoring-template changes such as coarser versus finer score bins

Because compute is limited, the initial project should prioritize a compact perturbation set, especially wording and small weight changes. The goal is not to exhaust the perturbation space, but to probe the local neighborhood of the original rubric.

**2. Replay self-review under perturbations.**
For each archived paper, rerun the self-review pipeline under a fixed number of perturbations. Store:

- Perturbed final score
- Perturbed accept/reject decision
- Score delta from original
- Whether the decision flipped

This yields a per-paper empirical flip rate and a per-run observation linked to the original margin from the threshold.

**3. Fit a boundary model.**
Let margin be the signed distance between the original score and the accept threshold. Fit simple, interpretable models for flip probability:

- Logistic regression: `P(flip) = f(|margin|, perturbation type, perturbation magnitude)`
- Piecewise logistic or spline model to test whether there is a sharp boundary zone
- Mixed-effects logistic model with random intercepts for paper and perturbation template if sample size allows

Primary model comparison should be simple. The point is to estimate whether a narrow near-threshold band explains most instability. A secondary analysis can estimate a “critical band width,” defined as the smallest margin interval containing, for example, 80% of observed flips.

### Evaluation: metrics and baselines
The project does not need a human ground-truth accept label as its primary target. The main evaluation target is instability prediction.

**Main metrics**
- Flip rate under perturbation
- AUROC / AUPRC for predicting whether a perturbation causes a flip
- Calibration of predicted flip probability
- Concentration measure: share of all flips occurring within margin band `[-d, d]`
- Estimated boundary width needed to capture a target fraction of flips

**Baselines**
- Uniform-instability baseline: assume flip probability is constant across papers
- Score-only linear baseline without threshold-local structure
- Random ranking baseline for identifying flip-prone cases
- If aspect scores exist, compare margin-only versus margin-plus-aspect-dispersion

**Sanity checks**
- Far-from-threshold papers should exhibit very low flip rates
- Higher perturbation magnitude should weakly increase flip probability
- Results should replicate across perturbation families and trace subsets

## 5. Expected Results
The hypothesis would be supported if the study finds:

- Most accept/reject flips occur within a small score band near the threshold
- Margin-to-threshold is the dominant predictor of flip probability
- A simple interpretable model predicts flip risk substantially better than uniform or non-boundary baselines
- The estimated instability band is stable across held-out papers or perturbation templates

The hypothesis would be weakened or rejected if:

- Flips are distributed broadly across the score range rather than concentrated near the boundary
- Margin contributes little predictive value after accounting for paper identity or perturbation type
- Different perturbation families produce unrelated flip patterns, suggesting no coherent local boundary model
- The measured instability is so noisy that the boundary width cannot be estimated reliably

A plausible positive result is not “the model is robust,” but rather “instability is structured and predictable.” That would already be useful.

## 6. Feasibility Assessment

### Compute requirements
This is the strongest reason to choose this hypothesis. It is much cheaper than aggregation or abstention-policy projects because it only needs repeated replay over a modest perturbation set.

A practical budget is:

- Filter to a threshold-adjacent subset first
- Use a small number of perturbations per paper
- Fit low-parameter statistical models rather than large learned predictors

This keeps compute roughly linear in the number of papers times perturbations, with no expensive training loop beyond standard regression.

### Data availability
The project is feasible if archived ARA traces include rubric, score, and decision metadata. It becomes stronger if aspect-level scores or rationales are also available, but those are not strictly necessary for the main hypothesis. No new human labeling is required.

### Timeline estimate (in experiment steps, not calendar time)
1. Audit archived ARA traces and define the usable subset.
2. Formalize the decision threshold and compute original score margins.
3. Build a small perturbation library for local rubric edits.
4. Replay self-review on a pilot subset to verify logging and flip detection.
5. Run the full perturbation experiment on the filtered dataset.
6. Fit boundary models and compare against simple baselines.
7. Run robustness checks across perturbation families and trace splits.
8. Summarize the estimated instability band and failure cases.

### Key risks
- **Trace incompleteness:** if original rubric or score metadata are missing, margin cannot be reconstructed reliably.
- **Perturbation validity:** some rubric edits may accidentally change intent rather than probe local robustness.
- **Threshold ambiguity:** if the final decision rule is not a simple threshold, margin must be redefined carefully.
- **Low flip incidence:** if flips are extremely rare, the project may need targeted sampling near the threshold.
- **Pipeline drift:** if archived traces were produced by different reviewer versions, version effects must be controlled.

Overall, this is the best hypothesis to pursue because it is the most feasible under limited compute, still meaningfully novel relative to current perturbation-based peer-review work, and likely to produce a reusable auditing primitive for automated self-review systems.