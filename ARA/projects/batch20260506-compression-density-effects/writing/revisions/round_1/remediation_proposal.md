# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
{"proposal_markdown":"# Research Proposal: Realized Token Retention as a Predictive Control Variable for Prompt Compression Regressions in Retrieval-Augmented QA\n\n## 1. Motivation\nPrompt compression for retrieval-augmented QA is increasingly evaluated by nominal compression ratio, latency, and end-task accuracy, but those comparisons are often not controlled at the level that actually reaches the reader model: realized retained tokens after compression and tokenization. This matters because two compressors with the same requested ratio can expose materially different effective evidence budgets to the QA model. The problem is especially acute when comparing extractive compressors, which preserve original wording, against abstractive or rewriting-based compressors, which may alter lexical evidence while keeping similar semantic content.\n\nThe most promising project under limited compute is therefore the hypothesis that exact realized token retention predicts QA regressions better than nominal compression ratio and at least as well as compressor-native saliency scores. It fills a concrete methodological gap rather than requiring invention of a new large model or retriever. If supported, the result would improve how prompt-compression papers are evaluated, make prior claims more interpretable, and give future work a stronger control variable for cross-method comparison.\n\n## 2. Related Work\nLLMLingua (Jiang et al., 2023) established prompt compression as a practical inference optimization problem and showed that aggressive compression can preserve downstream performance. Its budgeted token-level pruning framework is a strong baseline, but its evaluation is primarily ratio-centric rather than designed to isolate realized retention as the explanatory variable.\n\nSelective Context (Li et al., 2023) showed that simple pruning of less informative context can reduce memory and latency with limited quality loss. This is important because it suggests that sophisticated methods do not automatically dominate simpler score-based baselines, making a careful control study worthwhile.\n\nLongLLMLingua (2024) moved the discussion closer to the present proposal by arguing that long-context performance depends on the density and position of relevant information, not only the total prompt length. That evidence supports the idea that the effective retained information budget matters, but it stops short of testing whether tokenizer-level realized retention itself is the most predictive cross-method variable.\n\nEXIT (2024) is particularly relevant because it frames compression for RAG as context-aware extractive selection and evaluates under realistic QA settings, including noisy retrieval. It strengthens the case that compression quality depends on what evidence survives, but it does not directly test a matched cross-family predictor analysis using realized retention as the common variable.\n\nAttnComp (2025) argues that independent token scoring is insufficient and that contextual dependency structure matters for compression. This makes it a strong score-based baseline for the proposed study: if realized retention remains predictive even against stronger structural scoring methods, the result is more meaningful.\n\nPCToolkit (2025) and the accompanying empirical benchmarking work make the project more feasible by providing reusable implementations, datasets, and standardized evaluation pipelines. They reduce engineering overhead and allow the study to focus on the methodological question rather than toolkit construction.\n\nThis proposal builds on all of the above by asking a narrower, cleaner question than most prior work: across compressor families and under a shared tokenizer and reader, is exact realized token retention the best simple predictor of downstream regression?\n\n## 3. Research Question & Hypothesis\nResearch question: In retrieval-augmented QA, does exact realized token retention explain downstream performance regression more reliably than nominal compression ratio, and does it remain competitive with or stronger than compressor-native saliency scores across extractive and abstractive compression methods?\n\nHypothesis: Exact realized token retention will predict downstream score regression more strongly than nominal compression ratio and at least as strongly as compressor-native saliency scores. This effect will be visible across both extractive and abstractive compressors when evaluated under a shared tokenizer, reader model, and retrieval pipeline.\n\nA secondary expectation is that the relationship will be strongest on extractive QA metrics, where lexical evidence preservation matters more directly.\n\n## 4. Proposed Methodology\n- Data: Use a compact but diverse benchmark suite emphasizing RAG QA under limited compute. A practical core set is Natural Questions or TriviaQA for single-hop extractive QA, and HotpotQA or 2WikiMultihopQA for multi-hop QA. Retrieved contexts can be built from existing corpora and standard BM25 or dense retrieval pipelines, but to control cost, retrieval should be run once and cached. If available through PCToolkit or released benchmark artifacts, reuse their preprocessing and compression wrappers.\n- Data: For each question, store the uncompressed retrieved context, answer annotations, and the reader tokenizer outputs. To keep compute bounded, begin with a stratified subset, for example 1k to 3k examples total across datasets, with balanced single-hop and multi-hop instances.\n- Method: Compare a small, representative compressor set rather than a broad survey. A feasible set is one simple score-based baseline such as Selective Context, one stronger score-based baseline such as LLMLingua or AttnComp, one extractive RAG-oriented compressor such as EXIT, and one abstractive compressor implemented as constrained summarization or query-focused compression. The abstractive system should be small enough to run economically, for example with a compact open model

## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Define reader-visible context from the exact jointly tokenized and truncated model input, validate it against token offsets or explicit segment construction, and report discrepancies from the current component-wise estimate.
   rationale: The paper's central contribution depends on measuring what the reader actually receives, while separate tokenization of components is not guaranteed to reproduce the final input.
2. [high] new_analysis: For BM25, report paired BM25-minus-head and BM25-minus-random effects with confidence intervals, per-example budget-error quantiles and maxima, exact visible tokens, and overlap recall restricted to evidence that survives final truncation.
   rationale: Mean pre-wrap budget adherence masks documented tail errors and does not show that the evidence-recall statistic describes material the reader could access.
3. [high] new_analysis: Reanalyze regression risk with per-dataset held-out metrics, grouped paired bootstrap intervals, fold-local preprocessing, sensitivity to event thresholds and references, and explicit comparisons against context length, question length, visible share, and saturation indicators.
   rationale: The current pooled leave-one-dataset-out score and small condition-controlled increment do not isolate reader-visible retention or establish that the improvement exceeds sampling variation.
4. [high] new_analysis: Replace the raw class-weighted probability audit with unweighted or prior-corrected probabilities, fit calibration only on separate training or calibration folds, and compare Brier and log loss with constant-prevalence and condition-frequency baselines.
   rationale: Balanced class weights invalidate a direct population-probability interpretation, and the reported isotonic score is uninterpretable without a leakage-free fitting protocol and trivial baseline.
5. [high] missing_baseline: Add at least one established learned or rewriting-based compressor and evaluate settings where requested, pre-wrap, and final-visible budgets genuinely diverge.
   rationale: The main head-truncation control realizes its nominal budget by construction, leaving the proposed nominal-versus-realized distinction largely untested.
6. [high] new_data_or_model: Validate the accounting conclusions on held-out benchmark examples and across additional context caps or reader-tokenizer configurations.
   rationale: The current result may be a specific consequence of FLAN-T5-base, a 512-token cap, benchmark paragraph ordering, and potentially contaminated training examples.
7. [high] new_experiment: Audit survival of the instruction, question, context label, and trailing Answer cue at every budget; if right truncation removes required template fields, rerun inference with context-only truncation that reserves space for all fixed fields.
   rationale: Otherwise budget conditions may change both visible evidence and prompt structure, confounding the QA comparison.
8. [medium] new_experiment: Repeat random sentence retention across multiple independent seeds and either redo latency with warm-up, synchronization, repeated trials, dispersion, and hardware disclosure or remove latency comparisons from the substantive findings.
   rationale: A single random draw is an unstable baseline, and approximately 20 ms batch-normalized timings cannot support comparative interpretation without a controlled systems protocol.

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
  "significance": 3,
  "novelty": 3,
  "overall": 4
}
Blocking reason: The central final-input measurement is not yet exact, and the regression, calibration, and matched-budget evidence do not currently support the paper's main empirical inferences.
Target self-review summary: {
  "enabled": true,
  "target_score": 7.0,
  "scores": {
    "clarity": 7,
    "soundness": 4,
    "significance": 3,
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
        "rationale": "The manuscript is careful and well written, but the contribution is too limited for a selective NeurIPS, ICML, or ACL acceptance, and its most distinctive empirical claim relies on an estimated final-input measure and an inadequately validated regression protocol. The work could become a useful measurement or reproducibility note after exact token attribution, inferential repair, and broader validation.",
        "source": "reviewer_provided"
      }
    },
    "journal": {
      "decision": "reject_and_resubmit",
      "label": "Reject and Resubmit",
      "confidence": "high",
      "rationale": "A revision-capable venue could support this line of work, but the necessary changes involve rerunning or expanding experiments, redesigning the risk and calibration analyses, adding realistic compressors and held-out configurations, and validating the central measurement. These changes are substantial enough to warrant a new review cycle.",
      "source": "reviewer_provided"
    }
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
