# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
# Research Proposal: Bootstrap vs. Classical One-Sided Binomial Bounds for Small-Sample Selective Prediction Risk Control

## 1. Motivation
Selective prediction systems abstain on uncertain examples and only return predictions when confidence is high. In practice, the final decision rule is often chosen by calibrating a risk bound on a held-out calibration set. The statistical bottleneck is that, at stringent confidence thresholds, the accepted subset can be very small and may contain boundary outcomes such as `0/5`, `1/8`, or `0/12` observed errors.

This creates a mismatch between modern selective prediction methods and the inferential tools used inside them. The selective prediction literature has focused mainly on algorithmic constructions and finite-sample guarantees, while the older binomial-interval literature has studied small-sample confidence bounds in isolation. What is still missing is a targeted comparison of interval choices in the exact regime induced by abstention: tiny accepted sets, discrete outcomes, and many boundary cases.

Among the candidate directions, this project is the best one to pursue first because it is the most feasible with limited compute, still novel, and practically useful. The core question is narrow and testable: are bootstrap lower bounds reliable enough for selective risk control in the small-sample regimes that matter most, or should practitioners default to classical one-sided binomial bounds such as Wilson, Jeffreys, and Clopper-Pearson?

## 2. Related Work
Selective prediction and abstention have been studied extensively as prediction-with-rejection problems. SelectiveNet introduced a deep learning architecture with an integrated reject option and emphasized the coverage-risk tradeoff in selective classification (Geifman and El-Yaniv, 2019). Gangrade et al. (2021) studied one-sided selective classification, formalizing settings where only one type of prediction is retained. Feng et al. (2023) extended the idea to selective prediction sets with coverage guarantees. More recent calibration-oriented work moved closer to the current problem: Learn-Then-Test (Angelopoulos et al.) proposed a general framework for finite-sample risk control, and Conformal Risk Control (Angelopoulos et al.) showed how bounded monotone losses can be calibrated with formal guarantees. Very recent Selective Conformal Risk Control explicitly combines selection and risk control.

These papers establish why small accepted-set calibration events matter, but they generally do not isolate the confidence-bound choice itself as the main research object. In most pipelines, the bound is treated as a technical detail rather than a primary design variable.

The statistical foundation comes from the binomial interval literature. Brown, Cai, and DasGupta (2001, 2002) showed that the Wald interval is unreliable, especially at small `n` and near the boundaries, and recommended Wilson and equal-tailed Jeffreys intervals as strong default choices. Clopper-Pearson remains attractive as an exact conservative method, but its conservativeness often reduces efficiency. Hofer and Held (2022) compared binomial intervals using interval scores and found strong overall performance for Wilson-type and Bayesian intervals, with regime dependence near extreme proportions.

Bootstrap methods are the most uncertain part of this landscape. For generic smooth problems, bootstrap intervals can work well, but proportions are not smooth in the right way, especially near the boundaries. Andersson (2013) showed severe failures for bootstrap confidence intervals for proportions, including pathological coverage behavior for percentile intervals. That warning is directly relevant here because selective prediction deliberately creates the exact stress regime where bootstrap instability is most plausible: small sample size, discreteness, ties, and many zero-error subsets.

This proposal builds on those two literatures by joining them directly. It does not try to invent a new selective prediction algorithm. Instead, it asks which inferential primitive is actually trustworthy inside existing selective risk-control pipelines.

## 3. Research Question & Hypothesis
**Research question:**
When selective prediction calibrates risk on small accepted subsets, how do one-sided Wilson, Jeffreys, Clopper-Pearson, and bootstrap lower bounds compare in terms of empirical validity, retained coverage, stability, and efficiency?

**Hypothesis:**
Bootstrap percentile and BCa lower bounds will be substantially less reliable than Wilson, Jeffreys, and Clopper-Pearson for selective prediction when accepted-set sizes are below roughly 30 or when observed errors are at the boundary, even if bootstrap methods appear competitive in smoother or larger-sample settings.

More concretely, I expect:
1. Bootstrap-based lower bounds to show elevated violation rates or instability in tiny accepted-set regimes.
2. Wilson and Jeffreys to provide the best tradeoff between validity and efficiency in most non-boundary small-sample settings.
3. Clopper-Pearson to remain the most conservative reference, with fewer violations but materially lower retained coverage.

## 4. Proposed Methodology

### Data
The project should use two complementary data sources.

**Simulated data**
We need controlled score distributions where the true accepted-set risk is known. Simulations should vary:
- Acceptance-set size
- True error probability
- Score separation between correct and incorrect predictions
- Degree of score discreteness and ties
- Calibration quality
- Class imbalance
- Overdispersion via beta-binomial sampling

A minimal simulation suite can use:
- Bernoulli error generation with fixed `p`
- Beta-binomial models for extra variability
- Synthetic confidence scores generated from two overlapping distributions, one for correct predictions and one for errors
- Quantized scores to induce ties and discrete threshold effects

**OpenML-derived data**
We also need rea

## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Produce full fixed-p coverage curves over a dense p grid for every method and alpha, reporting maximum excess miscoverage, average coverage, and expected endpoint. Include the analytic k=0 lower bound on undercoverage for ordinary bootstrap.
   rationale: Averages over 25 grid cells can hide the worst cases that determine whether a confidence procedure is valid.
2. [high] new_analysis: Recompute the main validity analysis using population selective risk where it is known. For real-data experiments, either use sufficiently replicated or large evaluation samples with uncertainty correction, or explicitly report empirical test exceedance as a noisy proxy and avoid interpreting it as confidence-bound noncoverage.
   rationale: The present primary outcome does not measure the coverage property that the central claims concern.
3. [high] new_analysis: Replace Monte Carlo percentile and basic endpoints with exact quantiles of Binomial(n,k/n), and perform a bootstrap-replicate and random-seed sensitivity study for BCa and the smoothed construction.
   rationale: B=400 is too coarse for reliable 0.99 quantiles, and avoidable Monte Carlo error may affect the reported rankings.
4. [high] new_analysis: Report method-level, paired validity-efficiency results at matched accepted-set configurations and adaptive risk-coverage frontiers. Include uncertainty intervals clustered by dataset or simulation scenario and disclose all regime cells, including the n=101-250, k=0-1 slice highlighted in the evidence packet.
   rationale: Family averages and widths at different selected thresholds obscure heterogeneity, dependence, and deployment-coverage confounding.
5. [high] missing_baseline: Add adaptive baselines that provide valid control after threshold search, including at least one split-sample certification method and one simultaneous or fixed-sequence testing method, and report target failure, selected-bound failure, deployment probability, and retained coverage.
   rationale: Showing that uncorrected pointwise intervals fail adaptively does not establish how selective risk should actually be controlled or permit a fair utility comparison.
6. [medium] new_data_or_model: If the paper retains broad claims about modern selective prediction, add multiple contemporary models and datasets with repeated independent splits; otherwise explicitly restrict the empirical claim to the supplied tabular artifacts, synthetic mechanisms, and single SST-2 configuration.
   rationale: One incompletely specified SST-2 configuration does not establish generality across modern selective NLP or deep-learning systems.
7. [high] method_clarification: Specify whether the smoothed procedure takes a beta posterior quantile, a beta-binomial posterior-predictive quantile, or a genuinely smoothed bootstrap quantile. Give pseudocode, its inferential target, and any frequentist coverage rationale, then revise affected labels and results if necessary.
   rationale: The current description may duplicate the Jeffreys bound or define a different posterior-predictive object, making the family comparison uninterpretable.

## 3. Revision Objective
Design only the minimal set of additional experiments, analyses, baselines, or data/model extensions needed to address the scientific blockers above. Prioritize high-leverage tasks that materially improve publishability. Do not restate completed work unless it is necessary for dependency tracking.
- The concrete target for this remediation loop is to reach a local self-review overall score of at least 7.0.

## 4. Constraints
- This is a remediation plan for an existing paper, not a fresh project.
- Prefer 1-3 tasks total unless the reviewer explicitly requires more.
- Hard task budget: do not exceed 3 tasks.
- Hard runtime budget: estimated total runtime must stay within 120 minutes.
- Highest allowed per-task compute level: medium.
- Do not include training or full retraining tasks.
- Tasks must be executable locally in the existing ARA experiment framework.
- If a task uses execution.kind="external_command", every command must be an exact allowlisted command line that can be executed as argv in the configured repository; never write prose placeholders such as "documented scanner command".
- For scanner commands that return nonzero when findings are present, use success_returncodes as a JSON integer array such as [0, 1], not explanatory text.
- If the exact external command is uncertain, make the task a Python analysis over existing ARA artifacts instead of an external_command task.
- Reuse existing artifacts, datasets, and outputs whenever possible.
- Strongly prefer compact evaluation, recomputation, and baseline comparison over new training.
- Do not introduce model fine-tuning or new dataset collection unless it is clearly unavoidable.
- At least one task should produce quantitative evidence directly tied to the blocking review items.
- End with an analysis task that aggregates the remediation results into figures or tables usable by the paper.

## 4.5 Score-Uplift Strategy
Current mode: 5-to-6 plateau repair
Detected blocker types:
- inferential_incoherence
- missing_baseline
- scope_external_validity
- implementation_ambiguity
- overclaim

Priority ladder:
- Lock down the inferential unit before adding breadth: First repair repeated-split or multi-seed stability, confidence intervals, multiplicity control, and any theory-to-protocol mismatch. A 5-point paper usually does not move to 6 if the statistical unit of inference is still ambiguous.
- Add one genuinely strong baseline, not another cosmetic comparison: Prefer one established or stronger baseline that can falsify the main claim over many weak score variants. Separate fixed-score baselines from learned rejectors or conformal-style methods in the narrative.
- Use one compact scope extension when narrowness remains the blocker: If the paper is bottlenecked by narrow benchmark scope, add one high-leverage extension such as multiple operating targets, one extra modern model family, or a cleaner multi-dataset audit instead of a broad rerun.
- Make the protocol auditable: Spell out the exact split protocol, fitting objective, tie handling, and dataset/accounting details so the repaired evidence is actually credible.
- Downgrade unsupported positives instead of defending them: When a positive effect is weak or non-confirmatory, mark it descriptive and move the main claim to the more defensible benchmark-conditional guidance.

Claim discipline:
- Do not turn borderline or post-hoc positive effects into headline claims.
- When a result survives only descriptively, label it descriptive and move the main claim to the stronger, narrower finding.
- Prefer benchmark-conditional practical guidance over broad deployment claims when scope remains limited.
- Separate fixed-score baselines from supervised or conformal-style baselines so readers can see which regime actually wins.
- If only one compact scope extension fits the budget, make the paper explicitly conditional on that repaired benchmark rather than pretending breadth.

Preferred task blueprint:
- Task 1: produce inferential evidence tied directly to the blocker, usually repeated-split robustness, approximation error, or uncertainty summaries.
- Task 2: add one genuinely stronger baseline or operating-control method that can falsify the current recommendation.
- Task 3: aggregate the repaired evidence into one table/figure set and rewrite the claims to make confirmatory versus descriptive findings explicit.

## 5. Current Review Summary
Scores: {
  "clarity": 6,
  "soundness": 3,
  "significance": 5,
  "novelty": 3,
  "overall": 3
}
Blocking reason: The main validity metric does not measure population-risk coverage, and the adaptive procedure lacks a valid post-selection control or baseline.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 6,
    "soundness": 3,
    "significance": 5,
    "novelty": 3,
    "overall": 3
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "reject",
        "label": "Reject",
        "confidence": "high",
        "rationale": "The problem is relevant and the boundary diagnostics are useful, but the central empirical validity claim relies on a metric that is not confidence-bound coverage, adaptive thresholding is knowingly performed without a valid control baseline, and the aggregate evidence lacks the detail and uncertainty required for a top-tier empirical contribution. The strongest ordinary-bootstrap result is also an immediate consequence of k=0 degeneracy, limiting novelty in the absence of new theory or a valid adaptive method.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "reject_and_resubmit",
      "label": "Reject and Resubmit",
      "confidence": "high",
      "rationale": "The paper could become a useful audit after a fundamentally revised analysis: formalize the estimands, replace the primary metric, add valid adaptive baselines, disaggregate method-level results, establish reproducibility, and either broaden the real-model evidence or narrow the scope. These changes require substantial new analysis and experiments and therefore warrant a new review cycle rather than an ordinary revision.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
