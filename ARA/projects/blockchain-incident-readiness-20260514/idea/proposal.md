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
3. Proposed two-axis replay-readiness representation

The main analysis will be descriptive and deterministic:
- place each case in a 2D readiness plane
- identify quadrant structure
- compare outcome separation across verified, attempted-but-unreplayable, and not-implemented cases
- trace whether counterfactual staging moves cases mainly along the implementation axis while archive blockers cap executability

A compact extension is to map the 2D plane to the local evidence ladder:
- low implementation, low executability -> below L1 support
- high implementation, low executability -> L2 harness-present but unreplayable
- high implementation, high executability -> L3 archive-backed replay verified

That gives the project a direct bridge to the existing evidence-ladder framing without changing the core hypothesis.

### Evaluation: metrics and baselines
Because the corpus is small, the evaluation should favor robustness and interpretability over complex modeling.

**Baselines**
- Attack-family grouping from `final_comparison_table.csv`
- Existing scalar readiness score
- Existing artifact-completeness variants already reported in the pilot

**Primary metrics**
- Partition purity
- Macro purity
- Mixed-group count
- Ordinal monotonicity with respect to local evidence levels
- Leave-one-out robustness on case-level separability
- Confusion-pattern analysis by blocker class

**Secondary analyses**
- Counterfactual stage movement using `counterfactual_threshold_coverage_summary.csv`
- Transition consistency using `evidence_ladder_transition_table.csv`

The key comparison is whether the two-axis representation explains the BonqDAO/Lendf.Me/Euler split more naturally than the scalar score.

## 5. Expected Results
Results that would support the hypothesis:

1. The two-axis representation cleanly separates:
   - Euler as high implementation and high executability
   - BonqDAO as high implementation but low executability due to archive-state blocking
   - Lendf.Me as high implementation but lower executability due to execution divergence
   - the remaining nine cases as low implementation regardless of family label

2. Counterfactual staging primarily increases implementation completeness while leaving executability unchanged unless archive-state support is explicitly present. This would align with the local result that metadata plus scaffold plus logic can reach score `90`, yet high-threshold claims remain fragile without environment support.

3. The two-axis analysis preserves the useful structure of the scalar readiness result while producing more stable and interpretable explanations under leave-one-out perturbation.

Results that would weaken or reject the hypothesis:

1. If most of the explanatory value comes from a single dimension and the executability axis adds little beyond noise.
2. If the 2D representation fails to improve qualitative separation relative to the scalar score.
3. If archive-state and execution blockers do not form a coherent axis across the local cases.

## 6. Feasibility Assessment

### Compute requirements
Very low. The full project is deterministic Python analysis over local CSV, JSON, and Markdown files. No GPUs, no training, and no chain interaction are needed. A laptop-scale CPU workflow is sufficient.

### Data availability
High. The local workspace already contains:
- a 12-case replay shortlist
- per-case blocker labels
- final evidence-ladder tables
- scalar readiness baselines
- counterfactual stage summaries
- robustness outputs
- linkage audit records

That is enough to execute the proposal without adding new sources.

### Timeline estimate (in experiment steps, not calendar time)
1. Normalize the local case tables and align identifiers across readiness and replay artifacts.
2. Define the two axes and document the scoring rules.
3. Re-score the 12 cases and stage scenarios deterministically.
4. Generate comparison tables against attack-family and scalar baselines.
5. Produce figures: 2D readiness plane, blocker-stratified confusion table, and evidence-ladder transition plot.
6. Write the paper section on method and results.
7. Run self-review focused on measurement validity, small-sample claims, and threat framing.
8. Revise to tighten claims and ensure the contribution is framed as methodological rather than predictive.

### Key risks
- The corpus is small, so claims about predictive superiority must stay modest.
- The local linkage audit shows that identifier stability is imperfect; the paper must treat linkage reproducibility as a threat to validity.
- The present evidence still contains only one L3 verified case, so the strongest claim is about measurement structure and artifact semantics, not broad external generalization.

Overall, this is the best single hypothesis to pursue because it is the most feasible under strict local-only constraints, it is novel at the measurement-framework level, and it has the highest impact on paper quality: it turns the current pilot from a fragile scalar benchmark into a clearer explanation of what replay-readiness actually means.