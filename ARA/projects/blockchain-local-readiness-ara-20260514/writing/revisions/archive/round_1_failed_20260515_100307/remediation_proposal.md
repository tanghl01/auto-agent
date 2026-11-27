# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
{"title":"Replay-Readiness Metric","selected_hypothesis":{"gap_id":"G1","title":"Replay-readiness metric","rationale":"This is the best single project under the stated priorities because it is the most feasible with the existing local artifacts, still novel relative to the cited literature, and has strong practical impact. It can be executed entirely as deterministic analysis over the current CSV/Markdown files, without external data, model training, or RPC access. It also creates a reusable benchmark layer that can later support the other hypotheses."},"proposal":"# Research Proposal: From Incident Catalogs to Executable Evidence: A Deterministic Replay-Readiness Metric for DeFi Incidents\n\n## 1. Motivation\nDeFi security research has many incident catalogs, exploit taxonomies, and protocol-level defenses, but it lacks a compact, reproducible way to measure whether a real-world incident is actually replayable from available evidence. That gap matters because incident science is only weakly cumulative if cases cannot be reconstructed, checked, and compared under a common standard.\n\nThe local artifacts already show that this is a concrete bottleneck rather than an abstract concern. The normalized incident corpus is large enough for benchmark construction, with 2,036 incident rows and 1,378 DeFi-labeled incidents. But the replay pilot shows a severe execution gap: among 12 sampled incidents, only 1 is verified, 2 fail despite tests, and 9 have no replay test at all. The counterfactual blocker table further shows that replayability depends on a layered set of requirements, not just on having an incident description. RPC configuration, historical state, block number, transaction hash, and contract-address context are necessary in all 20 benchmark groups, while test scaffold and replay logic are necessary in 17 of 20.\n\nThis project fills that gap by defining and validating a deterministic replay-readiness metric: a score that measures how close an incident record is to executable replay using only locally available artifacts. The contribution is not another exploit taxonomy, but a benchmark-oriented abstraction that turns incident metadata into an operational notion of reproducibility.\n\n## 2. Related Work\nThe most relevant prior work is *Rethinking Blockchain Security: Position Paper* (2018). Its main importance here is conceptual: it argues that blockchain security should be grounded in structured incident understanding rather than only narrow smart-contract bug categories. That paper motivates incident databases and broader empirical security framing, but it does not define a reproducibility metric or an executable incident record. This proposal directly extends that line of thought from descriptive incident representation to replay-oriented representation.\n\n*Permissionless Blockchains and Secure Logging* (2019) is relevant because it emphasizes evidentiary integrity and auditability. However, secure logging is not the same as replay-readiness. A system can preserve evidence without making incidents reconstructible in a deterministic local workflow. This proposal builds on the evidentiary spirit of that work, but shifts the target from trustworthy records to executable records.\n\nOther cited papers are more peripheral. *Ostraka: Secure Blockchain Scaling by Node Sharding* (2019) and *Private and Secure Post-Quantum Verifiable Random Function with NIZK Proof and Ring-LWE Encryption in Blockchain* (2023) address protocol design and cryptographic mechanisms, not empirical incident reproducibility. *Identity Management on Blockchain -- Privacy and Security Aspects* (2020), *Advanced Drone Swarm Security by Using Blockchain Governance Game* (2021), and *Blockchain-based Security Services for Fog Computing* (2021) are security-adjacent but do not speak directly to DeFi incident replay.\n\nThe main literature gap, therefore, is specific: prior work discusses blockchain security properties, architectures, and incident prevalence, but does not define a measurable notion of replay-readiness or test whether such a metric aligns with realized replay outcomes. This proposal is novel because it operationalizes that missing layer using a compact and credible local evidence chain.\n\n## 3. Research Question & Hypothesis\n**Research question:** Can a deterministic, artifact-level replay-readiness score explain observed DeFi incident replay outcomes better than attack-family labels alone?\n\n**Hypothesis:** A replay-readiness metric built from local evidence completeness and harness availability will separate verified, failed, and no-test incidents more effectively than exploit family labels. In particular, incidents with higher scores should be substantially more likely to reach verified replay status, while low-scoring incidents should cluster in no-test or blocker-heavy categories.\n\nThe deeper claim is that replayability is primarily a property of executable evidence and engineering support, not just of exploit type. If true, this would justify a new benchmarking layer for DeFi security datasets.\n\n## 4. Proposed Methodology\n### Data: what data do we need and how to obtain it\nAll data will come from the already available local artifacts:\n\n- `../blockchain-security/reports/17_phase1_data_quality.md`\n- `../blockchain-security/data/processed/incidents_normalized_latest.csv`\n- `../blockchain-security/data/processed/protocols_normalized_latest.csv`\n- `projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv`\n- `projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv`\n- `projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv`\n\nNo additional datasets will be fetched. No RPC calls will be made. No model training will be performed.\n\nThe incident and protocol tables provide the descriptive substrate. The replay results table provides realized outcome 

## 2. Reviewer-Identified Scientific Gaps
1. [high] new_analysis: Provide an explicit sensitivity/ablation study for the ten feature weights and for the 0.80 threshold, including whether the main ordering and bucket separation survive alternative reasonable settings.
   rationale: Without sensitivity analysis, it is unclear whether the reported gains reflect a robust measurement principle or a hand-tuned scoring rule.
2. [high] new_analysis: Redesign the main analysis so that 'verified', 'attempted but unreplayable', and 'not implemented' are treated as distinct outcomes, and report robustness analyses such as leave-one-out, bootstrap or permutation uncertainty, and sensitivity to dropping the lone verified case.
   rationale: The current binary endpoint collapses scientifically different states and yields unstable metrics that are dominated by a single positive case.
3. [medium] missing_baseline: Resolve the baseline inconsistency and add stronger comparators on the same task, clearly separating artifact-count baselines, attack-family baselines, and any ordinal or heuristic alternatives.
   rationale: The abstract/introduction and experiment table currently describe different baselines, which makes the main comparative claim hard to interpret.
4. [high] new_data_or_model: Add a reproducibility/provenance subsection that explains exactly how the 12 replay-scored incidents were linked to the 2,036-row corpus, whether canonical IDs were missing in the release artifact, what heuristic matching steps were used, and how linkage errors were audited.
   rationale: Deterministic replay-readiness claims are undermined if the core case linkage depends on undocumented heuristic recovery rather than preserved stable keys.
5. [high] new_experiment: Clarify that the 20-group blocker benchmark is synthetic or counterfactual if that is the case, and either demote it to mechanism illustration or validate the same claims on additional real incidents with observed blockers.
   rationale: Using a benchmark that is partly constructed from the paper's own feature assumptions risks circular validation and overstates empirical support.

## 3. Revision Objective
Design only the minimal set of additional experiments, analyses, baselines, or data/model extensions needed to address the scientific blockers above. Prioritize high-leverage tasks that materially improve publishability. Do not restate completed work unless it is necessary for dependency tracking.
- The concrete target for this remediation loop is to reach a local self-review overall score of at least 5.0.

## 4. Constraints
- This is a remediation plan for an existing paper, not a fresh project.
- Prefer 1-3 tasks total unless the reviewer explicitly requires more.
- Hard task budget: do not exceed 3 tasks.
- Hard runtime budget: estimated total runtime must stay within 90 minutes.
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
  "soundness": 3,
  "significance": 4,
  "novelty": 6,
  "overall": 4
}
Blocking reason: The empirical claims rest on 12 cases with only one verified positive, the main endpoint conflates unimplemented and unreplayable incidents, and the corpus linkage/provenance story is not yet reproducible enough for a top-tier conference paper.
Target self-review summary: {
  "enabled": true,
  "target_score": 5.0,
  "scores": {
    "clarity": 7,
    "soundness": 3,
    "significance": 4,
    "novelty": 6,
    "overall": 4
  }
}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
