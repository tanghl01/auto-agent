# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
# Research Proposal: When Should We Skip Post-hoc Calibration? A Low-Compute Decision Rule for Selective Classification on OpenML Tabular Tasks

## 1. Motivation
Post-hoc calibration is often treated as a default improvement step for probabilistic classifiers, but that assumption is weak when labeled calibration data are scarce. On tabular benchmarks, practitioners frequently work with small validation splits, moderate class imbalance, and downstream use cases where selective classification matters as much as probability accuracy. In that regime, a calibrator can improve negative log-likelihood (NLL) while harming abstention quality, or even degrade both.

The most useful gap to fill is not merely whether calibration can fail, but whether we can predict when it should be skipped. This is the best project under limited compute because it converts the broader split-sensitivity question into a practical decision problem with compact experiments: given a trained model and a small calibration split, should we apply calibration at all? A successful answer would produce a reproducible, benchmark-backed rule that is immediately actionable for tabular ML practice.

## 2. Related Work
Guo et al. (2017) established that modern classifiers are often miscalibrated and showed that temperature scaling is a strong post-hoc baseline for improving probabilistic accuracy, especially NLL. That paper supports the premise that calibration can help, but it does not address whether calibration should be conditionally skipped under limited data.

Kumar et al. (2019) emphasized sample efficiency and finite-sample guarantees in calibration, showing that the choice of calibrator matters when calibration data are limited. This is directly relevant because the proposed project focuses on the regime where variance in the calibration map may outweigh its benefits.

Kull et al. (2019) proposed Dirichlet calibration as a more flexible multiclass method than scalar scaling. That flexibility is useful, but it also suggests a realistic source of overfitting when calibration splits are small, especially on multiclass tabular tasks.

Geifman and El-Yaniv (2017) framed selective classification as a confidence-based abstention problem. More recent theory by Zhou et al. (2024) characterizes population AURC as a weighted risk functional, and Zhou et al. (2025) sharpens the link between calibration and selective classification while keeping them distinct objectives. Together, these works justify evaluating both NLL and AURC: good probability calibration is not the same as good abstention ranking.

Tomani et al. (2021) showed that post-hoc calibration can fail under domain drift, reinforcing the broader point that calibration is not universally beneficial outside ideal in-domain, data-rich settings. The proposed work builds on this by studying a simpler and more common failure mode: limited labeled calibration data on standard OpenML tabular tasks.

Relative to this literature, the proposal’s novelty is operational rather than purely descriptive. Instead of only plotting when calibration helps or hurts, it learns a simple policy that chooses among `raw` and `calibrated` predictions using only signals available from the calibration split.

## 3. Research Question & Hypothesis
**Research question:**
Can a simple, data-dependent decision rule determine when post-hoc calibration should be skipped on OpenML tabular classification tasks, yielding a better NLL-AURC trade-off than always calibrating or never calibrating?

**Hypothesis:**
A lightweight skip rule based on calibration-set size, class count, and uncertainty in estimated calibration gain will outperform both `always calibrate` and `always use raw confidence` baselines in expected downstream performance. Specifically, when calibration data are scarce or class count is high relative to calibration size, the rule will prefer raw confidence often enough to reduce regret relative to an oracle that picks the better option per task and split size.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
Use the OpenML benchmark ecosystem, prioritizing a compact subset of OpenML-CC18 style tabular classification tasks. To keep compute limited while preserving diversity, select roughly 20 to 30 tasks spanning:

- binary and multiclass classification
- low, medium, and high sample sizes
- varying class counts
- varying imbalance levels

For each task, use official train/test splits when available. Within each training fold, reserve a calibration subset with fractions such as 1%, 2%, 5%, 10%, and 20%. The remaining training data are used for model fitting.

Task meta-features to record:

- number of training examples
- number of classes
- effective calibration samples per class
- class imbalance ratio
- feature dimensionality
- base model confidence dispersion or margin statistics

These are easy to extract and do not require extra data collection.

### Method: specific algorithms/approaches
Train a compact but representative set of base tabular classifiers:

- logistic regression
- random forest
- gradient boosting model such as LightGBM or XGBoost
- shallow MLP if compute permits

Use a small calibrator set chosen for coverage and practicality:

- temperature scaling
- isotonic regression
- beta scaling or Platt scaling for binary tasks
- Dirichlet calibration for multiclass tasks

For each model-task-split combination:

1. Train the base classifier on the proper training subset.
2. Compute raw confidence scores and predicted probabilities on the calibration and test sets.
3. Fit each post-hoc calibrator on the calibration set.
4. Evaluate calibrated and raw outputs on the test set.

The core contribution is the **skip policy**. The simplest version is a transparent rule; a slightly stronger version is a lightweight meta-model.

Candidate policy inputs:

- calibration fraction
- number of classes
- calibration samples per class
- bootstrap confidence interval for

## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Recompute probe-fit diagnostics using cross-fitting, nested validation, or an out-of-bag bootstrap that refits the calibrator, and compare them with the current in-sample diagnostics.
   rationale: Diagnostics evaluated on the calibrator's fitting observations are optimistic, while a fixed-prediction bootstrap does not measure calibrator-estimation uncertainty. This issue directly affects the policy's main inputs.
2. [high] new_analysis: Recover the 23 missing MNIST cases or provide analyses excluding MNIST, restricting every task to the common complete fraction-model-resample grid, and bounding conclusions under adverse missing outcomes.
   rationale: The missingness is concentrated in a specific large-data and later-fraction regime, so complete-case averages may be systematically biased.
3. [high] new_analysis: Report per-dataset policy effects, equal-weight dataset-macro means, fold-level distributions, and paired cluster-aware confidence intervals for the differences between the logistic policy, tree, raw, and unconditional calibrators.
   rationale: The effective generalization units are datasets, not transition rows. Without cluster-aware uncertainty, the apparent advantages may be driven by a few tasks and the claimed ordering of policies is unsupported.
4. [high] new_analysis: Report raw and calibrated top-1 error, excess AURC or an equivalent error-adjusted ranking measure, representative fixed-coverage risks, tie-handling sensitivity, and quantiles of harm magnitude.
   rationale: For a calibrator that can alter predictions, raw AURC conflates accuracy and ranking. The very small observed changes could also depend on ties or numerical noise and cannot be interpreted from sign frequencies alone.
5. [medium] new_analysis: Replace the pooled mechanism correlations with within-dataset or multilevel estimates, report uncertainty and LODO stability, and add feature-group ablations that remove resample identifiers and post-fit diagnostics.
   rationale: The current correlations and coefficients are confounded, dependent, and unstable under collinearity, so they do not yet support the proposed explanation of AURC harm.
6. [high] missing_baseline: Add a simple calibration-split action selector, a cross-fitted validation selector, and a direct three-action or regret-regression policy baseline with all thresholds selected inside each training fold.
   rationale: The current binary-gate reduction does not optimize the deployed three-action decision, and the rule baseline does not establish that the 48-feature meta-policy improves over ordinary validation-based model selection.
7. [high] new_experiment: Repeat the experiment over multiple outer train/test splits and evaluate leave-one-dataset-family-out folds that hold all mfeat views out together.
   rationale: A single shared test split does not quantify sampling variability, and training on sibling views of the held-out Multiple Features data weakens the intended out-of-task evaluation.
8. [high] method_clarification: Provide executable preprocessing and base-model training specifications, software versions, probability-clipping rules, seeds, and optimization/convergence records for both calibrators.
   rationale: The downstream artifact analysis may be repeatable, but the scientific experiment is not independently reproducible without the upstream prediction-generation pipeline and evidence that the custom diagonal optimizer reached adequate solutions.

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
  "clarity": 7,
  "soundness": 4,
  "significance": 4,
  "novelty": 4,
  "overall": 4
}
Blocking reason: The central selector comparison lacks independent task-level uncertainty and robust outer validation, and it is not yet supported against deployment-matched baselines or reproducible calibration and base-model pipelines.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 7,
    "soundness": 4,
    "significance": 4,
    "novelty": 4,
    "overall": 4
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "weak_reject",
        "label": "Weak Reject",
        "confidence": "high",
        "rationale": "The empirical question is worthwhile, the manuscript is clear, and the cautious framing is appreciated. However, the main policy advantage is currently supported only by dependent point estimates from one outer split, with potentially related datasets crossing LODO folds, in-sample probe diagnostics, an objective-mismatched deployment reduction, missing strong baselines, concentrated missing outcomes, and incomplete reproducibility. These are central scientific issues rather than presentation defects, while the scope and novelty are modest for a selective top-tier venue.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "major_revision",
      "label": "Major Revision",
      "confidence": "high",
      "rationale": "The paper could become a useful benchmark study if the authors add cluster-aware inference, repeated and family-grouped validation, deployment-matched baselines, optimism-corrected probe diagnostics, AURC decomposition, missingness sensitivity, and reproducible model provenance. These repairs are substantial but remain aligned with the existing research question and do not require replacing the core premise.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
