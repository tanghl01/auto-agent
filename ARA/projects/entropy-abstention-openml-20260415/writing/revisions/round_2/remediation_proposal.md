# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
{
  "selected_hypothesis": {
    "section_header": "Hypothesis 3",
    "title": "Calibration-Aware Entropy Abstention for Multiclass Tabular Classification",
    "rationale": "This is the best choice under the stated priorities. It is the most feasible with limited compute because it relies mainly on post-hoc calibration and threshold analysis rather than large-scale model development or shift-heavy benchmark construction. It is still novel because the tabular selective-classification literature has not cleanly separated miscalibration from uncertainty-ranking failure for multiclass abstention. Its impact is strong because a positive result would immediately yield a cheap, practical recipe for improving abstention in many existing tabular systems without retraining base models."
  },
  "proposal_markdown": "# Research Proposal: Calibration-Aware Entropy Abstention for Multiclass Tabular Classification on Public OpenML Benchmarks\n\n## 1. Motivation\nSelective classification is attractive for tabular decision systems because many real applications would prefer to abstain on uncertain cases rather than force a low-confidence prediction. In multiclass tabular classification, predictive entropy is a natural abstention score because it summarizes uncertainty over all classes. However, entropy is only useful if predicted class probabilities are trustworthy enough to identify likely errors.\n\nThe central gap is that current tabular benchmarking work emphasizes accuracy, not abstention quality, and existing abstention work does not isolate why entropy succeeds or fails in multiclass tabular settings. In particular, poor abstention performance may come from two different sources: the model may rank hard examples poorly, or it may rank them reasonably well but produce miscalibrated probabilities that make entropy thresholds unstable. This project fills that gap by testing whether calibration is the main missing ingredient that makes entropy-based abstention viable on public multiclass tabular benchmarks.\n\nThis matters because if the problem is mostly calibration rather than representation learning, then a low-cost post-hoc fix could substantially improve reliability without requiring larger models, ensembling, or expensive retraining.\n\n## 2. Related Work\nOpenML Benchmarking Suites (2017) established reproducible benchmark collections and evaluation protocols for public machine learning tasks. That work makes this project experimentally realistic because it provides a foundation for selecting diverse public multiclass tabular datasets under a standardized pipeline.\n\nRecent tabular modeling papers such as DANets: Deep Abstract Networks for Tabular Data Classification and Regression (2021) and TabR: Tabular Deep Learning Meets Nearest Neighbors (2023) show that modern deep tabular models can be competitive, but they primarily study predictive performance rather than abstention behavior. They motivate including both neural and non-neural model families, since any conclusion about entropy-based abstention should hold across heterogeneous tabular learners.\n\nBenchmarking Distribution Shift in Tabular Data with TableShift (2023) reinforces that tabular evaluation should take robustness seriously, though the present project targets the simpler and more feasible in-distribution setting first. Its broader lesson is that thresholding rules should not be assumed reliable merely because they work on one validation split.\n\nOn the uncertainty side, Convergence rates of deep ReLU networks for multiclass classification (2021) provides theoretical motivation for studying estimated class probabilities in multiclass settings. The paper does not study abstention directly, but it underscores that selective prediction based on entropy depends on the quality of probability estimation.\n\nMore recent abstention-oriented work, including Explicit Abstention Knobs for Predictable Reliability in Video Question Answering (2025), reflects growing interest in risk-coverage control, but in a different modality. Likewise, Multiclass threshold-based classification (2025) suggests that multiclass decision rules can go beyond argmax, but it does not resolve whether simple entropy thresholding is already sufficient in tabular domains once calibration is addressed.\n\nThis proposal builds on those lines of work by contributing a targeted empirical study: not merely whether entropy can support abstention, but whether miscalibration is the dominant reason it often fails in multiclass tabular classification.\n\n## 3. Research Question & Hypothesis\n**Research question:** In multiclass tabular classification on public OpenML benchmarks, is the main limitation of entropy-based abstention poor probability calibration rather than poor ranking of ambiguous examples?\n\n**Hypothesis:** Most failures of entropy-based abstention in multiclass tabular classification are driven more by miscalibration than by poor uncertainty ordering. Therefore, post-hoc calibration applied to fixed trained models will significantly improve selective risk at matched coverage, and calibrated entropy will outperform raw entropy more consistently than alternative confidence scores improve over their uncalibrated versions.\n\nA stronger operational version of the hypothesis is:\n1. Raw predictive entropy will often have reasonable error-detection ranking quality but unstable threshold behavior.\n2. Post-hoc calibration will improve risk-coverage performance without changing model weights.\n3. The gains from calibration will be especially visible for models with strong classification accuracy but poorly calibrated probabilities, such as some tree-based and neural tabular models.\n\n## 4. Proposed Methodology\n### Data: what data do we need and how to obtain it\nWe will construct a benchmark from public OpenML multiclass tabular classification tasks.\n\nDataset selection criteria:\n1. Multiclass target with at least 3 classes.\n2. Tabular features only, allowi

## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Choose and document one primary tie convention and one primary paired test, then regenerate all estimates, intervals, p-values, and tie-sensitivity counts consistently. Expected within-tie ordering should be favored over stable input order because it is invariant to row order.
   rationale: The manuscript currently gives opposite descriptions of both the tie policy and inferential test, and tie effects are of the same order as the reported calibration effects.
2. [high] new_analysis: Report a prespecified practical equivalence margin or minimum effect of interest, power or interval-width assessment, source-level effects, leave-one-source-out estimates, and learner-by-source heterogeneity.
   rationale: The central contribution is a negative and heterogeneous result; its interpretation depends on distinguishable effect size and sensitivity to a few sources.
3. [high] new_analysis: Run an invariant audit showing that every ordinary and fixed-correctness E-AURC is nonnegative under its corresponding oracle, and publish an artifact manifest explaining which 60-run and 300-run files are authoritative, legacy, or sensitivity analyses.
   rationale: Negative E-AURC values in the supplied evidence conflict with the formal definition, while multiple incompatible run counts make provenance ambiguous.
4. [high] new_experiment: Refit Dirichlet ODIR using verified convergence, documented optimizer tolerances, multiple initializations, and a defensible inner calibration-partition tuning procedure; report results separately by convergence status.
   rationale: Iteration-limited solutions in 46 of 60 runs cannot support conclusions about the method's accuracy or selective-ranking behavior.
5. [high] new_experiment: Repeat the benchmark across multiple stratified train/calibration/test splits and stochastic learner seeds, preserving pairing within each source-split-learner combination and accounting for the nested dependence in uncertainty estimates.
   rationale: A single split can dominate small E-AURC differences, especially for flexible calibrators and calibration partitions as small as 297 observations.
6. [medium] new_figure: Replace or supplement the normalized task-quality plot with a source-level forest plot for all four primary effects and representative risk-coverage curves with uncertainty across splits; identify influential sources and learner families.
   rationale: Aggregate normalized bars conceal the heterogeneity that determines the main conclusion.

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
- scope_external_validity
- implementation_ambiguity
- overclaim

Priority ladder:
- Lock down the inferential unit before adding breadth: First repair repeated-split or multi-seed stability, confidence intervals, multiplicity control, and any theory-to-protocol mismatch. A 5-point paper usually does not move to 6 if the statistical unit of inference is still ambiguous.
- Use one compact scope extension when narrowness remains the blocker: If the paper is bottlenecked by narrow benchmark scope, add one high-leverage extension such as multiple operating targets, one extra modern model family, or a cleaner multi-dataset audit instead of a broad rerun.
- Make the protocol auditable: Spell out the exact split protocol, fitting objective, tie handling, and dataset/accounting details so the repaired evidence is actually credible.
- Downgrade unsupported positives instead of defending them: When a positive effect is weak or non-confirmatory, mark it descriptive and move the main claim to the more defensible benchmark-conditional guidance.

Claim discipline:
- Do not turn borderline or post-hoc positive effects into headline claims.
- When a result survives only descriptively, label it descriptive and move the main claim to the stronger, narrower finding.
- Prefer benchmark-conditional practical guidance over broad deployment claims when scope remains limited.
- If only one compact scope extension fits the budget, make the paper explicitly conditional on that repaired benchmark rather than pretending breadth.

Preferred task blueprint:
- Task 1: produce inferential evidence tied directly to the blocker, usually repeated-split robustness, approximation error, or uncertainty summaries.
- Task 2: add one compact scope extension, such as extra operating targets, one extra model family, or a cleaner multi-dataset audit.
- Task 3: aggregate the repaired evidence into one table/figure set and rewrite the claims to make confirmatory versus descriptive findings explicit.

## 5. Current Review Summary
Scores: {
  "clarity": 7,
  "soundness": 4,
  "significance": 5,
  "novelty": 4,
  "overall": 4
}
Blocking reason: The primary E-AURC analysis is not uniquely reproducible because the tie rule and statistical test conflict across sections, while most ODIR fits did not converge.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 7,
    "soundness": 4,
    "significance": 5,
    "novelty": 4,
    "overall": 4
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "reject",
        "label": "Reject",
        "confidence": "high",
        "rationale": "The question and diagnostic framing are useful, but a fixed-decision top-tier venue cannot rely on primary results whose tie convention and statistical test are contradictory, whose most flexible calibrator usually failed to converge, and whose general conclusion rests on one split of 13 selected sources. These are scientific rather than cosmetic issues and require recomputation or new experiments.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "major_revision",
      "label": "Major Revision",
      "confidence": "high",
      "rationale": "The study could become a useful negative benchmark without changing its central topic, but it requires substantial repair: an authoritative and tie-invariant analysis, converged calibrator fits, repeated splits or integration of the existing multi-seed results, provenance cleanup, fuller reproducibility details, and narrower or equivalence-supported claims.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
