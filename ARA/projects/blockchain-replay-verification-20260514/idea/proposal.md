# Research Proposal: A Deterministic Failure Taxonomy for Local-Only Replay Verification of DeFi Exploits

## 1. Motivation
Current DeFi security research is strong at describing exploit families, attack mechanics, and ecosystem-level risk, but weak at explaining why historical exploit replays do or do not become reproducible evidence. In the local artifact pipeline, this gap is visible: the repository already separates incident collection, protocol screening, and replay validation, yet replay outcomes remain sparse and heterogeneous. As of the current local results, 12 incidents are shortlisted, 3 have implemented replay tests, 1 is verified (`Euler Finance`), 1 fails due to missing historical state (`BonqDAO & AllianceBlock`), and 1 fails after fork creation due to execution/assertion mismatch (`Lendf.Me`).

That asymmetry matters methodologically. A failed replay is not a single kind of failure. It can indicate missing archive state, bad exploit anchoring, incomplete harness logic, or simply an out-of-scope target. If those distinct causes are collapsed into a generic “failed” label, replay-based evidence becomes hard to interpret and hard to compare across papers. This project fills that gap by treating replay failures themselves as analyzable scientific evidence. The core contribution is a deterministic, local-only taxonomy that maps replay outcomes and logs into repair-oriented blocker classes, making it possible to distinguish infrastructure failures from exploit-logic failures and from scope limitations.

## 2. Related Work
Prior work establishes the attack landscape but generally stops before artifact-level replay diagnosis. Qin et al. (2021) show how flash loans amplify latent protocol weaknesses into practical attacks, making exploitability a function of composability and capital efficiency rather than isolated contract bugs alone. Daian et al. (2020) similarly argue that adversarial behavior in DeFi must be analyzed at the level of transaction ordering and system interaction, not just single-contract correctness. Werner et al. (2021) and Zhou et al. (2023) provide broader system and security surveys, showing that DeFi risk arises from layered dependencies, incentives, and integration assumptions.

This project builds on that literature in a narrower and more operational way. Instead of proposing a new exploit taxonomy, it studies the reproducibility bottleneck between incident archives and replay-grade evidence. That is closer in spirit to protocol postmortems such as the local Euler, BonqDAO, and Lendf.Me references, but it departs from those sources by systematizing failure modes across cases rather than narrating one incident at a time. The key claim is not that replayed exploits are valuable, which is already widely understood, but that replay failures have structure and that this structure can be extracted deterministically from local logs and metadata.

Within the local paper draft, this proposal directly extends the framing already present in `related_work.tex` and the limitations discussion in `discussion.tex`: existing work covers mechanism families well, but not the artifact-level bridge from heterogeneous incident archives to replay validation. The proposed taxonomy is the missing bridge.

## 3. Research Question & Hypothesis
**Research question:**  
Can local replay failures for historical DeFi exploits be partitioned into a deterministic taxonomy that better explains reproducibility outcomes and predicts the correct next research action than a coarse success/failure status alone?

**Hypothesis:**  
A deterministic log-derived blocker taxonomy will explain replay outcomes more usefully than current coarse labels by separating at least three substantively different classes: infrastructure-bound failures, exploit-logic or anchoring failures, and out-of-scope or harness-mismatch cases. This taxonomy will better predict remediation path, such as archive-provider acquisition versus replay-step repair, than a binary `verified/failed/no_test` scheme.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
The project uses only existing local artifacts under `/home/biostar/work/projects/blockchain-security`. No network access, RPC calls, or new training are required.

Primary data sources:
- `data/processed/replay_results.csv`
- `data/processed/replay_blocker_matrix.csv`
- `reports/27_replay_verification_results.md`
- `reports/26_archive_rpc_validation_attempts.md`
- `reports/28_deeper_replay_experiment_plan.md`
- `reports/replay_runs/20260513_152704/*.replay.log`
- Current paper sections in `writing/paper/sections/related_work.tex`, `experiments.tex`, and `discussion.tex`
- Revision notes in `revision/round_1/review.md` and `revision/revision_plan.md`

These artifacts already contain the minimum evidence needed:
- Structured status labels for all 12 shortlisted incidents
- Per-case metadata including chain, attack family, fork block, implementation status, and blocker
- Raw replay logs showing concrete error signatures
- Draft-paper claims that can be tightened using the new taxonomy

### Method: specific algorithms/approaches
The project has three method components.

**1. Deterministic blocker taxonomy construction**  
Define a small, explicit taxonomy by mapping local status fields and log signatures into mutually interpretable blocker classes. A first version should include:
- `verified_replay`
- `archive_state_unavailable`
- `fork_creation_or_backend_failure`
- `execution_revert_after_successful_fork`
- `assertion_mismatch_or_harness_gap`
- `replay_not_implemented`
- `non_evm_or_harness_out_of_scope`

The mapping rule is deterministic:
- Use `replay_results.csv` and `replay_blocker_matrix.csv` as the primary label source.
- Refine with log-derived signatures from `.replay.log` files.
- For example, BonqDAO’s log contains `historical state ... is not available`, so it maps cleanly to `archive_state_unavailable`.
- Lendf.Me successfully creates a fork and then reverts with `SafeMath: subtraction overflow`, so it maps to an execution/anchoring failure, not an archive-state failure.
- Euler maps to `verified_replay`.

**2. Repair-oriented abstraction**  
Map each blocker class to a “next action” label:
- `archive acquisition`
- `fork anchor repair`
- `exploit-step repair`
- `assertion repair`
- `harness migration`
- `defer as out-of-scope`

This converts passive diagnosis into a methodological artifact: a replay case is no longer just blocked, but blocked for a reason with an implied remediation path.

**3. Evidence products for the paper**  
Generate deterministic analysis outputs:
- A replay-evidence table for all 12 cases
- A blocker-summary table stratified by chain and implementation status
- A figure showing flow from shortlist to implemented tests to verified replay or blocker class
- A compact case-study comparison of Euler, BonqDAO, and Lendf.Me as exemplars of three distinct evidence states

### Evaluation: metrics and baselines
Because this is a local-only analysis project rather than a new live replay campaign, evaluation focuses on explanatory power and methodological usefulness.

**Metrics**
- **Coverage:** fraction of shortlisted incidents assigned a blocker class
- **Specificity:** fraction of non-verified incidents assigned to a class more informative than generic `failed` or `no_test`
- **Actionability:** fraction of cases for which the taxonomy yields a unique next-step label
- **Consistency:** whether labels derived from logs match labels already suggested in reports and tables
- **Paper utility:** number of claims in the experiments/discussion sections that can be rewritten from coarse status language to evidence-specific language

**Baselines**
- Baseline 1: the current coarse outcome scheme in `replay_results.csv` (`verified`, `failed`, `no_test`)
- Baseline 2: the current coarse blocker field alone (`archive_state_unavailable`, `replay_assertion_or_execution_failure`, `replay_test_not_implemented`)

The proposed taxonomy is successful if it improves interpretability and remediation specificity over both baselines without introducing ambiguity or requiring new experiments.

## 5. Expected Results
Results supporting the hypothesis would look like the following.

First, the taxonomy should cleanly separate the currently implemented cases:
- `Euler Finance` as verified replay evidence
- `BonqDAO & AllianceBlock` as infrastructure-bound failure due to missing historical Polygon state
- `Lendf.Me` as successful fork creation followed by exploit-execution or anchoring failure

Second, the taxonomy should reveal that the current replay bottleneck is not singular. At minimum, it should show that the local pipeline is constrained by both infrastructure availability and replay-engineering correctness, which are methodologically different problems. This would strengthen the paper’s central claim that incident archives overstate direct replayability.

Third, the repair-oriented mapping should produce a credible prioritization rule. For example:
- Archive-blocked cases should not be interpreted as negative exploit evidence.
- Post-fork execution failures should be treated as promising candidates for harness or exploit-step repair.
- Non-EVM cases should be explicitly separated from EVM replay failure statistics.

Outcomes that would weaken or reject the hypothesis include:
- Most cases remain unclassifiable beyond the current status fields
- Log evidence is too sparse or inconsistent to distinguish blocker types
- The taxonomy does not improve actionability relative to the current blocker matrix
- Multiple distinct classes collapse back into one generic explanation in practice

## 6. Feasibility Assessment

### Compute requirements
Very low. This project only requires deterministic parsing, tabulation, and figure generation from local CSV/Markdown/log artifacts. No model training, chain replay, RPC access, or heavy computation is needed.

### Data availability
High. The core data already exists locally:
- Structured replay tables for all shortlisted incidents
- Raw replay logs for implemented cases
- Existing draft-paper sections and revision notes
- Prior reports documenting archive-state failures and replay outcomes

The main limitation is sample size, especially for implemented replays, but that is acceptable because the project’s goal is methodological characterization of replay blockers, not statistical generalization across the full DeFi ecosystem.

### Timeline estimate (in experiment steps, not calendar time)
1. Normalize and inspect replay-status artifacts and log signatures.
2. Define the blocker taxonomy and explicit decision rules.
3. Label all 12 shortlisted incidents using existing metadata and logs.
4. Derive repair-oriented next-step labels for each blocker class.
5. Generate summary tables and one figure specification.
6. Rewrite the relevant experiments/discussion text around the taxonomy.
7. Perform internal consistency review against the local reports and revision notes.

### Key risks
- The implemented-case set is small, so the strongest claims must stay methodological rather than population-level.
- Some unimplemented cases may only support coarse labels, limiting granularity for the full 12-case shortlist.
- The distinction between “execution failure” and “assertion/harness failure” may require careful wording if logs are not always detailed enough to separate them decisively.
- Novelty is moderate rather than maximal; the contribution is strongest as a reproducibility-methods paper contribution, not as a new exploit-discovery result.

Overall, this is the best single project under the stated constraints because it is immediately executable from local artifacts, methodologically distinct from standard DeFi surveys and postmortems, and capable of producing a stronger paper claim without requiring any new online replay infrastructure.