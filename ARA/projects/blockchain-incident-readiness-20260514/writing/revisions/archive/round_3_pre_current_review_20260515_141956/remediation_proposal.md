# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
# Research Proposal: Two-Axis Replay-Readiness for DeFi Incident Corpora

## 1. Motivation
Current local evidence suggests that the strongest project is the two-axis replay-readiness hypothesis: replay outcome is driven by at least two separable factors, not one scalar score. In the local corpus, the current readiness formulation has useful signal, but it mixes implementation completeness with environment executability. That creates a validity problem. BonqDAO and Lendf.Me both have replay harnesses, yet neither reaches verified replay; Euler does. The key difference is not just “more readiness,” but whether the environment supports deterministic archive-backed execution.

This gap matters because a scalar score can overstate how close an incident is to reproducible replay. The local pilot already shows this tension clearly: replay-readiness buckets outperform attack-family baselines in partition purity (`0.8333` vs. `0.7500`), and the scalar score reaches AUC about `0.9545` on the 12-case benchmark, yet the leave-one-out analysis collapses when Euler is removed, with precision falling to `0.0` for that split. That is exactly the pattern expected from a measure that contains real structure but conflates two bottlenecks. A two-axis formulation fills that gap by distinguishing “we built enough of the replay artifact” from “the execution environment can actually validate it.”

## 2. Related Work
Prior DeFi security literature has mapped the ecosystem and its attack surface, but it generally stops before artifact-level replay measurement. Qin et al., *Attacking the DeFi Ecosystem with Flash Loans for Fun and Profit* (2021), show how flash loans and composability convert latent design flaws into practical exploits. Daian et al., *Flash Boys 2.0* (2020), establish that adversarial behavior in DeFi must be analyzed at the transaction-sequencing and system level, not only at isolated contracts.

At the ecosystem level, Werner et al., *SoK: Decentralized Finance (DeFi)* (2021), and Zhou et al., *SoK: Decentralized Finance Security* (2023), provide broad surveys of DeFi architecture, incentives, and security failures. These papers are strong on taxonomy and threat models, but they do not define a measurement framework for how incident archives become replay-ready experimental artifacts.

This proposal builds most directly on that missing layer. It also differs from protocol audits and post-mortems. Audits identify code-level weaknesses, but they do not tell us whether an incident is replayable under realistic historical-state constraints. Incident post-mortems such as the Euler Finance exploit analysis provide causal reconstruction, but they do not yield a general replay-readiness measurement model. The proposed work therefore sits between survey literature and single-case incident analysis: it studies how local incident metadata, harness artifacts, and archive-state constraints jointly determine whether a corpus supports deterministic replay.

## 3. Research Question & Hypothesis
**Research question:**  
Can replay-readiness for DeFi incidents be modeled more faithfully as a two-axis construct, separating implementation completeness from environment executability, rather than as a single scalar score?

**Hypothesis:**  
A two-axis replay-readiness representation will explain replay outcomes more faithfully and more robustly than the current scalar readiness score, because it separates artifact construction progress from archive-backed execution feasibility.

More concretely, I expect:

1. Cases with replay harnesses but failed verification will cluster at high implementation completeness and low executability.
2. The two-axis representation will reduce false optimism relative to scalar readiness by isolating archive-state blockers as a distinct bottleneck.
3. The two-axis formulation will preserve or improve partition quality while producing more interpretable failure modes than attack-family or scalar baselines.

## 4. Proposed Methodology

### Data: what data we need and how to obtain it
The project can be executed entirely from existing local artifacts.

Core incident and replay artifacts:
- `results_summary.json`
- `replay_cases.csv`
- `core_metrics.csv`
- `27_replay_verification_results.md`
- `28_deeper_replay_experiment_plan.md`

Readiness pilot artifacts:
- `final_comparison_table.csv`
- `robustness_summary.csv`
- `counterfactual_threshold_coverage_summary.csv`
- `linkage_audit.json`

Replay evidence-ladder artifacts:
- `final_case_evidence_table.csv`
- `evidence_ladder_transition_table.csv`

These local files already encode the needed outcome labels, blockers, evidence levels, counterfactual stages, and linkage assumptions. No RPC, no new data collection, no model training, and no external downloads are required.

### Method: specific algorithms/approaches
The study will construct two deterministic indices for each of the 12 shortlisted replay cases.

**Implementation completeness axis**
This axis captures whether the replay artifact exists in a meaningful form. It will be computed from local fields such as:
- `metadata_passed`
- `has_replay_test`
- replay logic presence
- scaffold or harness availability
- evidence of L1 or L2 support

A simple deterministic score can be defined on `[0,1]` using equal weights or pre-registered necessity weights derived from the existing readiness pilot.

**Environment executability axis**
This axis captures whether the local environment can actually support verification. It will be computed from fields such as:
- archive-state availability
- chain compatibility
- fork-block availability
- blocker class
- whether the case was downgraded at the L2 to L3 transition

This axis is intentionally separate from implementation, because the local corpus already shows that these are not interchangeable.

**Analytic design**
The project will compare three representations:
1. Attack-family baseline
2. Existing scalar replay-readiness score
3. Proposed two-axis replay

## 2. Reviewer-Identified Scientific Gaps
1. [medium] new_analysis: Run a sensitivity analysis over the scoring rubric, including alternative weights, removal of duplicated features across axes, and ablations of the hard gating rules.
   rationale: The current operationalization is ad hoc, and because the model is intended as a measurement framework, readers need evidence that its conclusions are not artifacts of one arbitrary weighting and gating design.
2. [high] missing_baseline: Add a meaningful baseline centered on provenance and artifact completeness, such as a provenance-integrity or manifest-completeness baseline, and remove the attack-family purity comparison if it is effectively using case-unique labels.
   rationale: The attack-family baseline is not a credible comparator for replay readiness because its singleton grouping is mechanically pure. A baseline should test whether the proposed representation adds value beyond simpler artifact-quality signals.
3. [high] new_data_or_model: Repair or expand the corpus so that at least some cases have incident-specific provenance, linkage, and replay-side artifacts, and then re-run the evaluation on that non-degenerate corpus.
   rationale: Without case-level variation, the paper cannot support claims about discriminative value, model comparison, or even basic usefulness of the proposed axes for empirical benchmarking.
4. [medium] new_figure: Add a case-level evidence table or figure listing, for each incident, chain, transaction anchor, contract/source linkage, manifest status, replay harness status, and provenance URL/hash status.
   rationale: A central claim of the paper is about evidentiary separation and provenance quality. Readers need per-case visibility into the actual evidence inventory to assess that claim.

## 3. Revision Objective
Design only the minimal set of additional experiments, analyses, baselines, or data/model extensions needed to address the scientific blockers above. Prioritize high-leverage tasks that materially improve publishability. Do not restate completed work unless it is necessary for dependency tracking.
- The concrete target for this remediation loop is to reach a local self-review overall score of at least 5.0.

## 4. Constraints
- This is a remediation plan for an existing paper, not a fresh project.
- Prefer 1-3 tasks total unless the reviewer explicitly requires more.
- Hard task budget: do not exceed 4 tasks.
- Hard runtime budget: estimated total runtime must stay within 180 minutes.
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
  "clarity": 8,
  "soundness": 4,
  "significance": 4,
  "novelty": 5,
  "overall": 4
}
Blocking reason: The core empirical evaluation is degenerate and internally inconsistent about label provenance, so the paper does not currently validate its proposed replay-readiness model.
Target self-review summary: {
  "enabled": true,
  "target_score": 5.0,
  "scores": {
    "clarity": 8,
    "soundness": 4,
    "significance": 4,
    "novelty": 5,
    "overall": 4
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
