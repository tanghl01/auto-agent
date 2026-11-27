# Research Proposal: Quantifying the Incremental Evidentiary Value of Archive-Backed DeFi Exploit Replay

## 1. Motivation
DeFi security papers often mix three different kinds of evidence: incident narratives, protocol-level reasoning, and executable replay. That collapse creates a scientific problem: a case can look well-supported at the metadata level while still failing to reproduce mechanically under historical chain state.

The local corpus already exposes this gap clearly. In `reports/27_replay_verification_results.md`, 12 incidents are tracked, 3 have implemented replay harnesses, all 3 pass metadata checks, but only 1 case, Euler Finance, is replay-verified. BonqDAO fails because required historical Polygon state is unavailable on the configured RPC, while Lendf.Me reaches historical Ethereum state but diverges during execution with a `SafeMath: subtraction overflow`. This makes the strongest feasible project not “improve replay success,” but instead measure what replay verification adds beyond weaker evidence layers. That fills the most immediate gap identified in the local self-review: the paper currently lacks a convincing baseline showing why archive-backed replay is scientifically stronger than narrative or metadata-only validation.

## 2. Related Work
This project builds on four strands of prior work already cited in the local paper draft.

First, DeFi attack studies established that exploitability depends on composability, transaction ordering, and capital access rather than isolated contract bugs. Qin et al., “Attacking the DeFi Ecosystem with Flash Loans for Fun and Profit” (2021), is directly relevant because it frames exploit success as a system-level phenomenon rather than a local code smell. Daian et al., “Flash Boys 2.0” (IEEE S&P 2020), similarly shows that transaction sequencing and execution environment matter materially for adversarial outcomes.

Second, ecosystem surveys clarified that DeFi incidents are heterogeneous and difficult to attribute cleanly. Werner et al., “SoK: Decentralized Finance (DeFi)” (2021), and Zhou et al., “SoK: Decentralized Finance Security” (2023), are useful here because they explain why raw incident counts and broad taxonomies are not equivalent to reproducible exploit evidence.

Third, post-mortems and incident archives provide historical coverage but not uniform evidentiary quality. In the local bibliography and repository, the relevant examples are the SlowMist hacked archive, the Euler post-mortem, and incident cards for BonqDAO and Lendf.Me. These artifacts are valuable for reconstruction, but they do not by themselves prove that a purported exploit path still reproduces under historical state.

This proposal extends that literature by formalizing a missing middle layer: not detection, not post-mortem description, but measurement of the incremental evidentiary gain obtained when a case advances from metadata-complete to executable harness to archive-backed replay verification.

## 3. Research Question & Hypothesis
**Research question:** What additional scientific evidence does archive-backed replay provide beyond metadata-only validation and harness-only executability in DeFi exploit studies?

**Hypothesis:** Archive-backed replay provides strictly stronger evidence than metadata-only or harness-only validation because it can distinguish historically faithful exploit reproduction from superficially plausible but mechanically incorrect implementations. In the local corpus, this should appear as a three-case contrast: all implemented cases satisfy metadata checks, but only Euler satisfies end-to-end replay verification, while BonqDAO fails due to missing historical state and Lendf.Me fails despite reachable historical state because the replay logic diverges.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
The project uses only local artifacts already present in the workspace.

Required inputs:
- `projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv`
- `projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv`
- `../blockchain-security/reports/27_replay_verification_results.md`
- `../blockchain-security/reports/replay_runs/20260513_152704/euler-finance.replay.log`
- `../blockchain-security/reports/replay_runs/20260513_152704/bonqdao-allianceblock.replay.log`
- `../blockchain-security/reports/replay_runs/20260513_152704/lendf-me.replay.log`
- `projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv`
- relevant ARA blocker tables already generated locally

No external datasets, no model training, no RPC calls, and no new replay executions are required.

### Method: specific algorithms/approaches
The study is a deterministic Python analysis with no stochastic components.

1. Define three evidence levels per case:
   - `L1: metadata_complete`
   - `L2: harness_executable_or_implemented`
   - `L3: archive_backed_replay_verified`

2. Derive these levels from local fields:
   - `metadata_status`
   - `has_replay_test`
   - `status`
   - `verified`
   - `blocker`

3. Build a per-case evidence table for the 12-case tracked corpus with columns:
   - incident
   - chain
   - attack family
   - metadata evidence present
   - replay harness present
   - archive-backed verification outcome
   - first failure locus
   - inferred evidentiary ceiling

4. Construct a focused three-case contrast set for Euler, BonqDAO, and Lendf.Me:
   - Euler: metadata pass -> harness implemented -> verified
   - BonqDAO: metadata pass -> harness implemented -> blocked at historical state access
   - Lendf.Me: metadata pass -> harness implemented -> blocked at execution divergence after fork creation

5. Parse logs with deterministic rule-based signature extraction:
   - archive-state blocker signature: historical state unavailable / database error
   - execution-divergence signature: fork creation succeeds, then revert/assertion failure
   - success signature: clean replay completion

6. Produce archive-ready tables and figures:
   - Table 1: evidence ladder definition
   - Table 2: 12-case case-by-case evidence states
   - Table 3: three-case implemented contrast set with failure semantics
   - Figure 1: counts by evidence level (`tracked`, `implemented`, `metadata-pass`, `verified`)
   - Figure 2: implemented-case Sankey or step chart from metadata pass to replay outcome
   - Figure 3: blocker-type comparison showing why non-verification is not a single class

### Evaluation: metrics and baselines
This is a descriptive methodology paper, so the evaluation is not predictive accuracy. The right metrics are evidentiary separation metrics.

Primary metrics:
- metadata-pass rate among implemented cases
- replay-verified rate among implemented cases
- evidentiary drop from `L1` to `L3`
- count of cases whose interpretation changes when replay evidence is required
- blocker-class frequencies among implemented cases

Primary baseline:
- metadata-only validation

Secondary baseline:
- harness-present but replay-unverified validation

Key comparison:
- If metadata-only and harness-only baselines treat all 3 implemented cases as equally credible, but archive-backed replay separates them into 1 verified, 1 infrastructure-blocked, and 1 logic-blocked, then replay demonstrates incremental evidentiary value.

## 5. Expected Results
Results supporting the hypothesis would show:
- all 3 implemented cases pass metadata checks, so metadata alone cannot discriminate historical fidelity;
- only 1 of 3 implemented cases is replay-verified, so executability is not sufficient either;
- BonqDAO’s failure is attributable to unavailable historical Polygon state, not to absent harness logic;
- Lendf.Me’s failure occurs after successful fork creation, showing that mechanically incorrect replay logic can survive metadata validation;
- therefore, archive-backed replay contributes unique causal information that weaker evidence layers do not provide.

Results rejecting the hypothesis would show either:
- metadata-only evidence already distinguishes the successful and unsuccessful implemented cases just as well as replay does; or
- the log evidence is too ambiguous to separate infrastructure failure from replay-logic divergence.

Given the current local artifacts, rejection looks unlikely. The BonqDAO and Lendf.Me logs already exhibit different failure signatures.

## 6. Feasibility Assessment

### Compute requirements
Very low. The project is a local deterministic Python analysis over CSV, Markdown, and replay-log files. No training, no external APIs, no archive node access, and no GPU are needed.

### Data availability
High. The necessary inputs already exist locally, and the evidence chain is compact:
- `replay_results.csv` provides case status and metadata fields,
- `replay_blocker_matrix.csv` provides structured blocker annotations,
- Report 27 provides paper-ready summary counts,
- BonqDAO and Lendf.Me logs provide failure semantics,
- the counterfactual blocker table supports discussion of why replay evidence is stricter than pipeline completeness alone.

### Timeline estimate (in experiment steps, not calendar time)
1. Normalize the local replay CSVs and blocker tables into one analysis dataframe.
2. Implement deterministic parsers for replay-log failure signatures.
3. Generate the evidence-ladder labels for all 12 tracked cases.
4. Build the three-case contrast table for Euler, BonqDAO, and Lendf.Me.
5. Produce the archive-ready tables and figures.
6. Write the methods and results text linking each claim to a local artifact.
7. Add a short threats-to-validity section on small sample size and selection bias.

### Key risks
- The implemented-case sample is only 3, so the project supports a strong methodological claim but not a broad statistical claim.
- The related-work positioning is narrower than ideal because the local bibliography is stronger on DeFi security broadly than on exploit replay specifically.
- Euler success evidence may need careful presentation if its replay log is less detailed than the two failure logs.
- Reviewers may still ask whether the result is “only” a case study. The mitigation is to state that explicitly and frame the contribution as an evidentiary-methods paper, not a benchmark paper.

This is the best single project to pursue because it is the most feasible with current artifacts, directly addresses the paper’s clearest scientific weakness, and yields a claim that is modest but publishable: archive-backed replay is not just another implementation detail, but a stricter evidentiary standard that changes how DeFi exploit claims should be interpreted.