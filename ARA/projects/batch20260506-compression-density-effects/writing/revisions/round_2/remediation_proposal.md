# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
{"proposal_markdown":"# Research Proposal: Realized Token Retention as a Predictive Control Variable for Prompt Compression Regressions in Retrieval-Augmented QA\n\n## 1. Motivation\nPrompt compression for retrieval-augmented QA is increasingly evaluated by nominal compression ratio, latency, and end-task accuracy, but those comparisons are often not controlled at the level that actually reaches the reader model: realized retained tokens after compression and tokenization. This matters because two compressors with the same requested ratio can expose materially different effective evidence budgets to the QA model. The problem is especially acute when comparing extractive compressors, which preserve original wording, against abstractive or rewriting-based compressors, which may alter lexical evidence while keeping similar semantic content.\n\nThe most promising project under limited compute is therefore the hypothesis that exact realized token retention predicts QA regressions better than nominal compression ratio and at least as well as compressor-native saliency scores. It fills a concrete methodological gap rather than requiring invention of a new large model or retriever. If supported, the result would improve how prompt-compression papers are evaluated, make prior claims more interpretable, and give future work a stronger control variable for cross-method comparison.\n\n## 2. Related Work\nLLMLingua (Jiang et al., 2023) established prompt compression as a practical inference optimization problem and showed that aggressive compression can preserve downstream performance. Its budgeted token-level pruning framework is a strong baseline, but its evaluation is primarily ratio-centric rather than designed to isolate realized retention as the explanatory variable.\n\nSelective Context (Li et al., 2023) showed that simple pruning of less informative context can reduce memory and latency with limited quality loss. This is important because it suggests that sophisticated methods do not automatically dominate simpler score-based baselines, making a careful control study worthwhile.\n\nLongLLMLingua (2024) moved the discussion closer to the present proposal by arguing that long-context performance depends on the density and position of relevant information, not only the total prompt length. That evidence supports the idea that the effective retained information budget matters, but it stops short of testing whether tokenizer-level realized retention itself is the most predictive cross-method variable.\n\nEXIT (2024) is particularly relevant because it frames compression for RAG as context-aware extractive selection and evaluates under realistic QA settings, including noisy retrieval. It strengthens the case that compression quality depends on what evidence survives, but it does not directly test a matched cross-family predictor analysis using realized retention as the common variable.\n\nAttnComp (2025) argues that independent token scoring is insufficient and that contextual dependency structure matters for compression. This makes it a strong score-based baseline for the proposed study: if realized retention remains predictive even against stronger structural scoring methods, the result is more meaningful.\n\nPCToolkit (2025) and the accompanying empirical benchmarking work make the project more feasible by providing reusable implementations, datasets, and standardized evaluation pipelines. They reduce engineering overhead and allow the study to focus on the methodological question rather than toolkit construction.\n\nThis proposal builds on all of the above by asking a narrower, cleaner question than most prior work: across compressor families and under a shared tokenizer and reader, is exact realized token retention the best simple predictor of downstream regression?\n\n## 3. Research Question & Hypothesis\nResearch question: In retrieval-augmented QA, does exact realized token retention explain downstream performance regression more reliably than nominal compression ratio, and does it remain competitive with or stronger than compressor-native saliency scores across extractive and abstractive compression methods?\n\nHypothesis: Exact realized token retention will predict downstream score regression more strongly than nominal compression ratio and at least as strongly as compressor-native saliency scores. This effect will be visible across both extractive and abstractive compressors when evaluated under a shared tokenizer, reader model, and retrieval pipeline.\n\nA secondary expectation is that the relationship will be strongest on extractive QA metrics, where lexical evidence preservation matters more directly.\n\n## 4. Proposed Methodology\n- Data: Use a compact but diverse benchmark suite emphasizing RAG QA under limited compute. A practical core set is Natural Questions or TriviaQA for single-hop extractive QA, and HotpotQA or 2WikiMultihopQA for multi-hop QA. Retrieved contexts can be built from existing corpora and standard BM25 or dense retrieval pipelines, but to control cost, retrieval should be run once and cached. If available through PCToolkit or released benchmark artifacts, reuse their preprocessing and compression wrappers.\n- Data: For each question, store the uncompressed retrieved context, answer annotations, and the reader tokenizer outputs. To keep compute bounded, begin with a stratified subset, for example 1k to 3k examples total across datasets, with balanced single-hop and multi-hop instances.\n- Method: Compare a small, representative compressor set rather than a broad survey. A feasible set is one simple score-based baseline such as Selective Context, one stronger score-based baseline such as LLMLingua or AttnComp, one extractive RAG-oriented compressor such as EXIT, and one abstractive compressor implemented as constrained summarization or query-focused compression. The abstractive system should be small enough to run economically, for example with a compact open model

## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Make the latest fixed-hash comparison a primary result and reconcile it with earlier artifacts that reported the opposite AUROC ordering.
   rationale: The evidence packet already shows a statistically clear negative result, while earlier runs disagree. Version, truncation, feature, and adjustment differences must be resolved before any scientific conclusion is credible.
2. [high] new_analysis: Repeat the analysis for continuous EM and F1 deltas, several practically meaningful regression thresholds, and the subset on which the uncompressed reader is correct.
   rationale: The current any-decrease event discards magnitude, is sensitive to negligible score changes, and is structurally affected by baseline answerability.
3. [high] new_analysis: Use paired cluster bootstrapping over benchmark identifiers, or another justified cluster-aware method, for all predictor differences; report AUROC, AUPRC, log loss, Brier score, calibration intercept and slope, confidence intervals, prevalence, and effective sample sizes.
   rationale: Multiple configurations per question violate independent-row assumptions, and likely low event prevalence makes AUROC alone inadequate.
4. [high] missing_baseline: Evaluate nominal retention, final-visible retention, and native saliency against matched no-compression, head-truncation, random-retention, and BM25 conditions on common examples.
   rationale: Available artifacts contain nonempty controls, and these baselines are needed to distinguish token-budget effects from evidence selection and retrieval quality.
5. [medium] new_data_or_model: After correcting the pipeline, replicate the comparison with at least one additional reader/tokenizer and clearly separate textual compressors from latent compression methods.
   rationale: Reader-visible retention is tokenizer- and context-cap-dependent, so results from one reader cannot support the manuscript's broad claims across compression paradigms.
6. [high] new_experiment: Reserve model-input space for the instruction, question, and complete Answer cue; verify template survival at 100%; then rerun every affected QA evaluation and downstream risk model.
   rationale: With only 11.7% Answer-cue survival, the current outcome can reflect malformed prompts rather than compression-induced evidence loss.
7. [medium] new_figure: Add quantitative figures showing nominal versus final-visible retention, cap-induced saturation, predictor distributions by dataset and compressor, paired metric differences with clustered intervals, and calibration curves.
   rationale: The existing pipeline diagrams and audit-count table do not reveal budget variation, failure mechanisms, discrimination, or calibration.
8. [high] method_clarification: Provide an authoritative data and model specification, the complete identifier-level split manifest, executable hash parameters, artifact checksums, and an explicit table enumerating all 54 model specifications.
   rationale: The current symbolic split rule and aggregate counts are insufficient to reconstruct the cohort, models, or analysis, especially given conflicting artifact versions and blocked tasks.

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
  "soundness": 2,
  "significance": 4,
  "novelty": 3,
  "overall": 2
}
Blocking reason: The reader evaluation is confounded by malformed truncated prompts, while the manuscript omits and contradicts the available matched performance evidence.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 6,
    "soundness": 2,
    "significance": 4,
    "novelty": 3,
    "overall": 2
  },
  "recommendations": {
    "schema_version": "ara.review_recommendations.v1",
    "conference": {
      "seven_point": {
        "decision": "strong_reject",
        "label": "Strong Reject",
        "confidence": "high",
        "rationale": "The paper does not present the numerical evidence needed to answer its central question, omits directly available contradictory results, and relies on reader evaluations affected by a severe prompt-truncation failure. Resolving these problems requires a corrected experimental run, new analysis, and substantial reframing rather than ordinary rebuttal-stage clarification.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "reject_and_resubmit",
      "label": "Reject and Resubmit",
      "confidence": "high",
      "rationale": "The audit question could support a useful negative-result paper, but the current submission needs a complete prompt-corrected evaluation, version reconciliation, clustered statistical analysis, integrated controls, and rewritten claims. Those changes constitute a fundamentally new review cycle.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
