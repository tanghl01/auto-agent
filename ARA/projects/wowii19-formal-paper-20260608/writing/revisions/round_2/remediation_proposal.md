# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context


## 2. Reviewer-Identified Scientific Gaps
1. [high] formalization_artifact: Run AxiomAudit.lean in the pinned environment and include its complete output and exit status for both wowii19_formal_conjectures_original_shape and SimpleGraph.conjecture13.
   rationale: The target-module build verifies a proof relative to imports, but the presently unreported audit leaves the transitive use of sorryAx or additional axioms unknown. This matters because formal verification is foregrounded in the title.
2. [medium] related_work: Add the precise location of the diameter–local-independence theorem in the 2004 paper and explain whether its published witness already contains the fixed-vertex or self-centered construction used here.
   rationale: The paper's novelty is exactly the one-vertex improvement in the equality case, so a direct comparison with the closest prior proof is important for evaluating that contribution.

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
- implementation_ambiguity
- overclaim

Priority ladder:
- Make the protocol auditable: Spell out the exact split protocol, fitting objective, tie handling, and dataset/accounting details so the repaired evidence is actually credible.
- Downgrade unsupported positives instead of defending them: When a positive effect is weak or non-confirmatory, mark it descriptive and move the main claim to the more defensible benchmark-conditional guidance.

Claim discipline:
- Do not turn borderline or post-hoc positive effects into headline claims.
- When a result survives only descriptively, label it descriptive and move the main claim to the stronger, narrower finding.
- Prefer benchmark-conditional practical guidance over broad deployment claims when scope remains limited.

Preferred task blueprint:
- Task 1: produce inferential evidence tied directly to the blocker, usually repeated-split robustness, approximation error, or uncertainty summaries.
- Task 2: if budget remains, add one compact scope extension or mitigation procedure rather than many small variants.
- Task 3: aggregate the repaired evidence into one table/figure set and rewrite the claims to make confirmatory versus descriptive findings explicit.

## 5. Current Review Summary
Scores: {
  "clarity": 8,
  "soundness": 9,
  "significance": 6,
  "novelty": 6,
  "overall": 7
}
Blocking reason: No mathematical blocker was identified; the outstanding issues concern novelty positioning, formal-artifact evidence, and claim calibration.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 8,
    "soundness": 9,
    "significance": 6,
    "novelty": 6,
    "overall": 7
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "weak_accept",
        "label": "Weak Accept",
        "confidence": "medium",
        "rationale": "The natural-language proof appears complete and correct, and it resolves a specifically recorded conjecture with a clean new equality-case witness. The main reservations are the modest size of the mathematical increment, incomplete global novelty evidence, and the unreported formal audit rather than a defect in the theorem.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "minor_revision",
      "label": "Minor Revision",
      "confidence": "medium",
      "rationale": "The scientific contribution is already mathematically sound and does not require a new central proof. Revision should strengthen comparison with the closest prior result, align the title with the precise formal trust boundary, improve artifact evidence, and streamline the presentation. Ultimate suitability will depend on the journal's novelty threshold.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
