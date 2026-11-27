# Research Proposal: Deterministic False-Positive Boundaries for Static Smart-Contract Alerts in a Local DeFi Audit Corpus

## 1. Motivation
The best hypothesis to pursue is the false-positive-boundary project.

It is the strongest choice under the stated priorities. It is highly feasible because it only requires deterministic analysis over existing local artifacts; it is novel because the current local corpus contains narrative false-positive rationales but not an operationalized, reproducible boundary system; and it has direct impact because the noisiest analyzers in the corpus are also the ones most likely to distort paper-level claims.

The local evidence chain is unusually clear. In `../blockchain-security/findings/summary.md`, reentrancy accounts for 366 raw alerts with only about 33% precision, and arithmetic accounts for 237 raw alerts with about 40% precision, while oracle-dependency alerts are few and relatively precise. The audit reports explain why many of those alerts are not actionable: Lido explicitly reclassifies public ERC-20 `transfer` and `transferFrom` access-control findings as false positives and notes heavy duplicate reentrancy over-reporting; Aave shows that several access-control warnings are artifacts of the analyzer missing the `onlyPool` modifier and that many direct reentrancy findings are neutralized by `nonReentrant`; Uniswap documents several arithmetic and reentrancy false positives caused by fee-denominator constants, zero guards, pure functions, interface declarations, and callback-heavy duplicate reporting; Compound explains that architectural trust in listed `CToken` contracts and constant denominators create systematic false positives. That gap between raw alert counts and manually defensible findings is exactly the paper opportunity.

## 2. Related Work
Smart-contract security research has produced strong systems for vulnerability discovery, but most prior work optimizes for finding potential bugs rather than defining reproducible false-positive boundaries for audit evidence. Static-analysis and verification systems such as Oyente-style lineage, Securify, ZEUS, Slither, MAIAN, and VerX show that broad vulnerability detection is feasible at scale (Luu et al., 2016; Tsankov et al., 2018; Kalra et al., 2018; Feist et al., 2019; Nikolić et al., 2018; Permenev et al., 2020). Arithmetic-focused and execution-guided systems such as Osiris, ContractFuzzer, Harvey, SMARTIAN, SmarTest, and teEther push closer to executable evidence or exploit synthesis (Torres et al., 2018; Jiang et al., 2018; Wüstholz and Christakis, 2020; Choi et al., 2021; So et al., 2021; Krupp and Rossow, 2018). Empirical overviews such as Durieux et al. (2020) and survey papers such as Atzei et al. (2017), Chen et al. (2020), and Bao et al. (2024) make clear that tool outputs vary substantially with benchmark design, vulnerability class, and evaluation setup.

This project builds most directly on two strands of prior work. First, it extends the empirical-tool-evaluation perspective of Durieux et al. (2020) from “which tools report what” to “which deterministic boundary rules remove predictable non-actionable alerts.” Second, it complements audit-oriented frameworks like Slither (Feist et al., 2019) by focusing not on new detectors, but on post-detection triage rules that can be justified from audit evidence and measured quantitatively. In that sense, the contribution is methodological rather than detector-inventive: it asks how to convert noisy static warnings into a smaller, defensible set of paper-grade findings using explicit local rules.

## 3. Research Question & Hypothesis
**Research question:** Can a small, deterministic library of false-positive boundary rules derived from local audit rationales substantially reduce noisy static alerts in DeFi protocol audits without removing nearly all locally plausible findings?

**Hypothesis:** A compact rule set based on locally documented rationales will reduce false positives for reentrancy, access-control, and arithmetic analyzers by a practically meaningful margin, while retaining nearly all findings that the local corpus treats as plausible or manually retained.

The expected mechanism is that a large fraction of local scanner noise is not random. It arises from repeated, structurally recognizable cases: intentionally public ERC-20 entry points, implementation-level modifiers missed at interface level, duplicate callback-path expansion, pure/view-function reentrancy warnings, constant or explicitly guarded denominators, and architecture-level trust assumptions. If these cases are made explicit as deterministic rules, alert quality should improve materially without requiring model training or external data.

## 4. Proposed Methodology

### Data
Use only the local artifacts already identified:

- `../blockchain-security/findings/summary.md`
- `../blockchain-security/data/processed/scanner_findings_latest.json`
- `../blockchain-security/reports/01_lido_audit.md`
- `../blockchain-security/reports/02_aave_audit.md`
- `../blockchain-security/reports/03_uniswap_audit.md`
- `../blockchain-security/reports/05_compound_audit.md`
- `projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_grouping_baselines.csv`
- `projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_pair_metrics.csv`
- `projects/blockchain-security-pilot/exp/revrun_20260513_115409_r01_task_03/claim_summary.json`
- `projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/claim_summary.json`

The core experimental corpus is `scanner_findings_latest.json` plus the four audit reports, because that is where raw alerts and manual false-positive rationales are both visible.

### Method
Build a deterministic Python pipeline with four stages.

1. **Rationale extraction**
   Parse audit reports for explicit false-positive rationales and normalize them into a rule taxonomy. Initial rule families are likely to include:
   - `public_erc20_entrypoint`
   - `implementation_has_onlyPool_or_equivalent`
   - `duplicate_callback_or_cross_function_expansion`
   - `interface_or_declaration_only_source`
   - `pure_or_view_reentrancy_non_stateful`
   - `constant_denominator`
   - `explicit_zero_guard_before_division`
   - `fee_basis_point_denominator_pattern`
   - `trusted_architecture_assumption`

2. **Rule materialization**
   Encode each rationale as a deterministic predicate over scanner fields and local text evidence. Matching signals can include protocol, analyzer, title substrings, file names, line ranges, function names, severity, and audit-report references. No learning or probabilistic inference is needed.

3. **Alert filtering and ablation**
   Apply rules to raw alerts in `scanner_findings_latest.json`. Run:
   - baseline raw alerts
   - per-rule ablations
   - cumulative filtered result
   - analyzer-specific filtered result

4. **Boundary ledger construction**
   For every removed alert, emit a traceable record with:
   - alert identifier
   - matched rule
   - local audit evidence reference
   - analyzer
   - protocol
   - reason category

This makes the method auditable and paper-friendly.

### Evaluation
Use metrics that are supportable from the local corpus.

**Primary metrics**
- Alert reduction rate by analyzer and protocol
- Precision proxy: retained alerts divided by manually retained or plausible findings, where mapping is possible
- Plausible-finding retention rate using the locally validated or manually retained set as the anchor
- Rule coverage: fraction of removed alerts explained by each boundary family

**Secondary metrics**
- Boundary sharpness: reduction in noisy analyzers relative to already precise analyzers
- Duplicate-collapse contribution for reentrancy-heavy reports
- Stability across protocols: whether the same rule family helps in more than one audit

**Baselines**
- No filtering
- Category-only filtering
- File-line grouping only
- Existing grouping baselines as reference context, not direct competitors: `file_line`, `file_function`, `detector_label`, and `scanner_native` from the local benchmark

**Tables and figures**
- Table 1: raw vs filtered alerts by protocol and analyzer
- Table 2: rule library with rationale, deterministic predicate, and number of matched alerts
- Table 3: retained plausible/manual findings before and after filtering
- Figure 1: analyzer-specific alert reduction bars
- Figure 2: false-positive-boundary waterfall showing how each rule reduces alert volume
- Figure 3: protocol-by-rule heatmap

## 5. Expected Results
The hypothesis is supported if:

- Reentrancy and access-control alert volume drops substantially after rule application.
- Arithmetic alerts also decline meaningfully due to constant-denominator and explicit-guard rules.
- Most locally plausible or manually retained findings remain after filtering.
- The largest reductions come from a small number of interpretable rule families rather than many brittle special cases.
- Similar rule families recur across multiple protocols, showing that the boundaries capture cross-protocol scanner behavior rather than one-off report quirks.

The hypothesis is weakened or rejected if:

- The rules remove many alerts but also remove a large fraction of plausible/manual findings.
- Most reductions depend on protocol-specific exceptions rather than reusable boundary families.
- Alert noise turns out to be dominated by idiosyncratic text or schema mismatches that cannot be handled cleanly with deterministic predicates.
- The resulting gains are marginal relative to raw counts, making the contribution too small for a paper centered on false-positive boundaries.

## 6. Feasibility Assessment

### Compute requirements
Low. The project is a deterministic Python analysis over local JSON, Markdown, and CSV files. It needs text parsing, joins, counting, and figure generation only. No GPU, no model training, and no external infrastructure are required.

### Data availability
High. The necessary ingredients already exist locally:
- raw scanner output
- cross-protocol summary counts
- detailed audit narratives with explicit false-positive explanations
- benchmark CSVs for grouping context
- claim summaries that already emphasize benchmark-conditioned reporting

This is stronger than the other candidate hypotheses because the explanatory evidence and the measurable target are both already present.

### Timeline estimate
1. Normalize scanner schema and protocol/analyzer labels.
2. Extract and code the first boundary-rule taxonomy from the four audit reports.
3. Implement deterministic matchers and emit a boundary ledger.
4. Run baseline and ablation analyses.
5. Measure retained plausible/manual findings against local anchors.
6. Generate tables and figures.
7. Write the claim-bounded interpretation and threats-to-validity section.

### Key risks
- The mapping from raw scanner alerts to manually retained findings may be imperfect, which can limit exact precision estimates.
- Some audit rationales may be written narratively rather than in a form that cleanly maps back to scanner rows.
- A few useful rules may depend on fields absent or inconsistent in `scanner_findings_latest.json`.
- The local corpus spans only a small number of protocols, so the paper must avoid claiming universal boundaries for all smart-contract scanners.

Even with those risks, this is still the best project. It has the shortest path from local evidence to a publishable contribution: a deterministic, reproducible methodology for turning noisy static smart-contract alerts into a narrower, defensible evidence layer for DeFi security studies.