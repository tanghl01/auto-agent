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
1. [high] new_analysis: Create a single frozen results manifest mapping every manuscript number and figure to one run-level artifact, rerun report generation, remove the duplicated abstract, and reconcile the two incompatible temperature/vector AURC summaries.
   rationale: The current manuscript presents incompatible headline results, so readers cannot determine which empirical conclusion was actually obtained.
2. [high] new_analysis: For each calibrator, report argmax-switch rates and changes in test accuracy, and make E-AURC or a fixed-correctness-label ranking analysis a primary companion to raw AURC.
   rationale: Otherwise the claimed entropy-ranking effect is confounded with calibration-induced changes to which examples are classified correctly.
3. [high] new_analysis: Publish the exact finite-sample AURC and oracle-AURC formulas, add synthetic unit tests, investigate the negative E-AURC and AURC/risk-at-coverage inconsistency, and recompute all selective metrics from audited code.
   rationale: A negative excess over a true oracle and disagreement between AURC and reported curve values suggest that the central metric may be mislabeled or incorrectly computed.
4. [high] new_analysis: Recompute AURC using tie groups or expected AURC under randomized within-tie order, and report how often conclusions change relative to stable mergesort.
   rationale: Arbitrary input-order tie-breaking can materially affect methods that produce discrete or piecewise-constant scores.
5. [high] new_analysis: Repeat inference after grouping the three mfeat views as one source cluster; specify the dataset-level estimand, Wilcoxon alternative and zero handling, bootstrap construction, and multiplicity policy.
   rationale: The current dataset-level tests assume independence that is implausible for multiple feature views of the same examples.
6. [medium] missing_baseline: Evaluate canonical Dirichlet calibration with its established structured regularization and a calibration-only hyperparameter-selection protocol, or remove language presenting the current logistic map as a stronger Dirichlet-family baseline.
   rationale: Poor performance of the present standardized log-probability logistic regression cannot establish that expressive Dirichlet calibration is harmful.
7. [medium] new_data_or_model: Evaluate the claim on a reproducibly defined OpenML benchmark containing mixed numeric/categorical tasks, meaningful imbalance variation, and multiple calibration-set sizes, with moderator analyses for class count and calibration sample size.
   rationale: The current selected suite is adequate for a scoped diagnostic but too narrow to support the significance expected at a broad top-tier venue.
8. [high] new_experiment: Train the learned rejector using out-of-fold calibrated probabilities or a calibration/rejector split, then compare it with the current same-split procedure and all fixed scores using paired uncertainty.
   rationale: A meta-model trained on in-sample calibrator outputs can experience an avoidable feature-distribution shift and does not provide the cleanest supervised baseline.
9. [high] method_clarification: Add a reproducibility table with OpenML data IDs and versions, retrieval date, target column, rows, features, class count, minimum class frequency, missingness, calibration-set size, and the documented reason each candidate was included or excluded.
   rationale: Task names and an active-version query are insufficient to reproduce a curated benchmark or assess selection bias.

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
  "clarity": 5,
  "soundness": 4,
  "significance": 4,
  "novelty": 3,
  "overall": 4
}
Blocking reason: Conflicting result versions and an unresolved AURC/E-AURC validity anomaly prevent the central empirical evidence from being trusted.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 5,
    "soundness": 4,
    "significance": 4,
    "novelty": 3,
    "overall": 4
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "reject",
        "label": "Reject",
        "confidence": "high",
        "rationale": "The calibration-versus-ranking question is worthwhile and the paper is commendably cautious, but the submitted version has incompatible headline results, an unresolved selective-metric anomaly, dependency and tie-handling concerns, and incomplete analysis provenance. Even if those issues are repaired, the contribution remains a modest empirical observation on a small selected benchmark rather than a sufficiently novel or broadly evidenced top-tier contribution.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "major_revision",
      "label": "Major Revision",
      "confidence": "medium",
      "rationale": "The paper could become a useful scoped empirical study if the analysis is frozen and audited, AURC validity is demonstrated, dependency and stacking issues are addressed, reproducibility is substantially improved, and claims are aligned with paired uncertainty. Broader benchmark evidence and a faithful multiclass calibration baseline would be needed for a selective general-purpose journal.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
