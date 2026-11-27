# Research Proposal: Deterministic Evidence-Aware Grouping and False-Positive Boundaries for Local Smart-Contract Static-Analysis Alerts

## 1. Motivation
Static analyzers for smart contracts are effective at surfacing potential vulnerabilities, but their raw outputs are too noisy and duplicate-heavy to serve directly as paper-grade evidence. In the local DeFi audit corpus, 651 scanner findings were triaged down to roughly 65 unique findings in the summary and 87 distinct audit issues overall. The noise is concentrated in the categories most important for practical auditing: reentrancy contributes 366 raw alerts at about 33% precision, while arithmetic contributes 237 alerts at about 40% precision. The audit reports also document recurring false-positive mechanisms: intentionally public ERC-20 entry points, role-gated functions misread as unprotected, callback-path duplication, interface-only warnings, and constant-denominator arithmetic patterns.

The strongest hypothesis to pursue is the joint framework hypothesis: a deterministic, local-only pipeline that both groups duplicate alerts and applies explicit false-positive boundary rules derived from audit rationales. This is the best choice under the stated priorities. It is feasible because it uses only existing local artifacts and deterministic Python analyses. It is novel because prior smart-contract work focuses on detection, verification, fuzzing, or exploit generation, not on a reproducible post-detection consolidation layer grounded in audit evidence. It is impactful because it addresses the main bottleneck between scanner output and credible empirical claims.

A second reason this direction is preferable is robustness. The recent local ARA run shows that upstream provenance loss can collapse the normalized inventory to zero, making apparent gains uninterpretable. A publishable method in this setting therefore needs not just grouping quality, but provenance-preserving normalization, explicit false-positive boundaries, and bounded retention evaluation against locally plausible anchors.

## 2. Related Work
The detector side of smart-contract security is already mature. Symbolic-execution and static-analysis tools such as Oyente (Luu et al., 2016), Securify (Tsankov et al., 2018), ZEUS (Kalra et al., 2018), Slither (Feist et al., 2019), MAIAN (Nikolić et al., 2018), and VerX (Permenev et al., 2020) established that vulnerability discovery for Ethereum contracts can be automated across important bug classes. Arithmetic- and exploit-oriented systems such as Osiris (Torres et al., 2018), ContractFuzzer (Jiang et al., 2018), Harvey (Wüstholz and Christakis, 2020), SMARTIAN (Choi et al., 2021), SmarTest (So et al., 2021), and teEther (Krupp and Rossow, 2018) pushed further toward exploitability, path prioritization, and transaction-sequence reasoning.

What remains underdeveloped is the post-detection stage: how to turn many overlapping, partially spurious static alerts into a smaller set of defensible findings. Empirical evaluations such as Durieux et al. (2020) show that tool outputs vary substantially across datasets and vulnerability classes, but they largely stop at comparing detector behavior rather than defining a reproducible triage layer. Survey work such as Atzei et al. (2017), Chen et al. (2020), and Bao et al. (2024) likewise emphasizes vulnerability taxonomies, detection methods, and validation limits, but not evidence-aware grouping and false-positive boundary calibration using audit rationales.

This project builds on that gap directly. It does not propose a new detector. Instead, it proposes a deterministic methodology for consolidating local scanner outputs by combining two evidence channels that prior work usually leaves separate: duplicate-grouping signals from alert structure and explicit false-positive rationales from audit reports. The local pilot evidence already suggests that evidence-aware grouping can outperform structural baselines on a small artifact corpus, but the end-to-end pipeline is not yet robust. That combination of promising local evidence and unresolved methodological failure makes this a credible research contribution.

## 3. Research Question & Hypothesis
**Research question:** Can a deterministic, evidence-aware post-detection pipeline group duplicate smart-contract static-analysis alerts and apply explicit false-positive boundaries in a way that substantially reduces alert volume while preserving locally plausible findings?

**Hypothesis:** A compact rule library derived only from local audit rationales and scanner metadata, combined with evidence-aware grouping keys, will reduce raw alert volume by a practically meaningful margin while retaining most locally plausible findings, and it will outperform structural-only grouping baselines such as `file_line`, `file_function`, `detector_label`, and `scanner_native`.

The expected mechanism is that much of the observed noise is systematic rather than random. Duplicate alerts recur across callback paths, function variants, and analyzer-specific titles, while many false positives arise from recurring architectural or semantic patterns documented in the audits. If those regularities are encoded deterministically, then reduction can be large without sacrificing most plausible findings.

## 4. Proposed Methodology

### Data: what data we need and how to obtain it
Use only the local artifacts already available in the workspace:

- Scanner and summary artifacts from `/home/biostar/work/projects/blockchain-security`, especially the cross-protocol findings summary and the protocol audit reports for Lido, Aave, Uniswap, and Compound.
- Local ARA outputs from `/home/biostar/work/projects/auto-research-agent/projects/blockchain-local-alerts-ara-20260514`, especially `results_summary.json`, `plausible_retention.json`, `final_metrics.json`, and related intermediate files.
- Pilot benchmark artifacts from `/home/biostar/work/projects/auto-research-agent/projects/blockchain-security-pilot`, especially `artifact_level_grouping_baselines.csv` and `artifact_level_pair_metrics.csv`.

No external datasets, no network access, no model downloads, and no training are required. All experiments will be deterministic Python scripts over local JSON, CSV, and Markdown inputs.

### Method: specific algorithms and approaches
The project will implement a deterministic pipeline with five stages.

**1. Provenance-preserving normalization**
Normalize scanner findings into a stable schema with explicit fields for protocol, contract/file, line or line span, function, analyzer category, severity, title, local evidence pointers, and stable artifact identifiers. Add schema-contract checks so a run cannot silently proceed with empty normalized inventories. If primary normalized inputs are missing, reconstruct a fallback inventory from artifact-level local outputs while preserving source provenance.

**2. Evidence-aware grouping**
Group alerts into candidate finding clusters using a rule-based key hierarchy. The grouping evidence will prioritize:
- stable report-backed IDs where available,
- protocol plus file plus line anchors,
- function-level anchors,
- analyzer category and title normalization,
- callback-collapse rules for repeated reentrancy paths,
- local audit/report provenance.

This grouping stage will be compared against structural baselines: `file_line`, `file_function`, `detector_label`, and `scanner_native`.

**3. False-positive boundary rules**
Encode explicit local rationales as deterministic predicates. Initial rule families are expected to include:
- `public_erc20_entrypoint`
- `onlyPool_or_role_gate`
- `callback_duplicate`
- `interface_or_declaration_only`
- `pure_or_view_non_stateful`
- `constant_denominator`
- `explicit_zero_guard`
- `trusted_architecture_assumption`

Each rule must be justified by a local audit rationale and mapped to scanner metadata or normalized alert context. The output of this stage is not just a filtered inventory, but a boundary ledger documenting which alerts were removed, by which rule, and based on which local evidence.

**4. Ablation framework**
Run deterministic ablations to isolate where gains come from. The main ablations are:
- grouping only,
- filtering only,
- grouping plus filtering,
- leave-one-rule-out filtering,
- leave-one-evidence-channel-out grouping.

This is critical because a publishable claim needs to show whether the method’s benefit comes from a small number of defensible evidence dimensions or from brittle ad hoc matching.

**5. Claim-bounded output generation**
Produce final artifacts suitable for writing:
- grouped-alert JSON
- false-positive boundary ledger
- anchor-retention table
- grouping and rule ablation tables
- provenance diagnostics
- two to three deterministic figures

### Evaluation: metrics and baselines
The evaluation will center on reduction, retention, grouping fidelity, and robustness.

**Primary metrics**
- Alert reduction rate from raw alerts to grouped alerts and to grouped-plus-filtered alerts.
- Plausible-finding retention rate against the local anchor set derived from manual or plausible findings.
- Pairwise precision, recall, and F1 for grouping on the local artifact benchmark.
- Exact group recovery and split/overmerge rates on the same benchmark.
- Provenance stability indicators: normalized alert count, boundary ledger coverage, and fraction of anchors mappable to normalized findings.

**Secondary metrics**
- Reduction by analyzer and protocol.
- Contribution of each boundary rule family.
- Incremental gain over category-only reduction and over `file_line` grouping.
- Adjusted Rand index or similar cluster agreement metric where the benchmark supports it.

**Baselines**
- No grouping, no filtering.
- Structural grouping baselines: `file_line`, `file_function`, `detector_label`, `scanner_native`.
- Category-only filtering.
- Grouping-only and filtering-only controls.

The main comparison is not against external SOTA triage systems, since the project is intentionally local-only and post-detection. The meaningful test is whether the combined evidence-aware method consistently improves on structural heuristics and reduction-only controls while preserving plausible findings.

## 5. Expected Results
The hypothesis is supported if the combined pipeline produces four outcomes.

First, grouped-plus-filtered alert counts should drop substantially relative to raw inventories, especially for reentrancy and arithmetic, which are the noisiest analyzers in the local corpus. Second, retention of plausible or manually anchored findings should remain high enough to support the claim that reduction is not simply deletion. Third, the evidence-aware grouping stage should outperform structural-only baselines on the local artifact benchmark in pairwise and cluster-level metrics. Fourth, provenance diagnostics should show that the pipeline avoids degenerate zero-inventory outcomes or at least flags them explicitly rather than allowing misleading conclusions.

The hypothesis is weakened if reduction is only achieved by sacrificing many plausible findings, if gains disappear outside a tiny fallback corpus, or if improvements depend on narrowly protocol-specific exceptions that do not transfer across the local DeFi audits. It is rejected if the joint method fails to beat structural baselines, or if upstream schema drift and missing provenance dominate results so strongly that alert-grouping quality cannot be interpreted.

## 6. Feasibility Assessment

### Compute requirements
Compute cost is low. The project requires only deterministic Python processing of local Markdown, JSON, and CSV files plus standard plotting. No GPUs, model training, or large-scale search are needed.

### Data availability
Data availability is high. The required components already exist locally: scanner findings, audit narratives, normalized and fallback ARA outputs, anchor mappings, and benchmark grouping artifacts. The main challenge is not acquiring data, but preserving provenance across heterogeneous local artifacts.

### Timeline estimate (in experiment steps)
1. Normalize all local alert artifacts into a single stable schema with required-field checks.
2. Construct the local anchor set from manually retained and plausible findings.
3. Implement structural grouping baselines and confirm benchmark reproduction.
4. Implement evidence-aware grouping with deterministic key hierarchy.
5. Extract and encode false-positive boundary rules from audit rationales.
6. Run grouping-only, filtering-only, and combined experiments.
7. Run leave-one-out ablations over grouping evidence and boundary rules.
8. Generate reduction, retention, grouping, and provenance tables and figures.
9. Write the paper with claim-bounded framing and explicit threats to validity.
10. Perform local review and revise claims where evidence is weaker than expected.

### Key risks
The main risk is provenance loss or schema drift across local artifacts, which can make downstream metrics uninterpretable. That is also why this project is stronger than a pure grouping paper: robustness must be part of the method. A second risk is that anchor mapping between raw alerts and manually retained findings may be incomplete, limiting exact retention estimates. A third risk is limited external generalizability because the corpus is intentionally local and small. That should be handled by making the contribution explicitly methodological and bounded: a deterministic evidence-aware triage pipeline for local DeFi audit corpora, not a universal claim about all smart-contract analyzers.

Overall, this is the best single project to pursue because it best balances feasibility, novelty, and impact. It can be executed entirely with local deterministic analyses, it addresses a real gap between detector outputs and publishable evidence, and it is directly supported by the strongest evidence chain already present in the workspace.