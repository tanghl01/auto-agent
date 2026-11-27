# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context


## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Develop a broader theorem for a natural class of reciprocal weights or related Apéry kernels, or explicitly retarget the manuscript as a narrowly focused short note.
   rationale: The exact classification is correct, but resolution of a single OEIS conjecture by an elementary specialization is unlikely by itself to meet a selective venue's significance threshold.
2. [medium] formalization_artifact: Either add no-sorry and axiom-dependency reports for the named Lean declarations or shorten the artifact discussion and present it solely as an unaudited compilation record.
   rationale: A compiled Lean file may still depend on placeholders or extra axioms, and the existing artifact does not formalize the central classification. The manuscript already recognizes this, so demotion is an acceptable text-only resolution.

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
Current mode: general scientific repair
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
  "clarity": 8,
  "soundness": 9,
  "significance": 5,
  "novelty": 6,
  "overall": 6
}
Blocking reason: No mathematical correctness blocker; the principal selective-venue obstacle is the narrow scope and limited significance of the contribution.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 8,
    "soundness": 9,
    "significance": 5,
    "novelty": 6,
    "overall": 6
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "weak_reject",
        "label": "Weak Reject",
        "confidence": "medium",
        "rationale": "The classification and proof appear correct and are presented clearly, but the contribution is too specialized and methodologically limited for a selective mathematics track. Novelty relative to the most directly relevant weighted-binomial literature also remains only moderately established.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "reject",
      "label": "Reject",
      "confidence": "medium",
      "rationale": "There is no central correctness defect requiring repair, but the present scope is below the likely significance threshold of a selective journal. Meeting that threshold would require a substantive generalization or reusable principle, which would amount to a new review cycle rather than an ordinary revision. As a short note for a more specialized venue, the paper could be viable after textual and bibliographic revisions.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
