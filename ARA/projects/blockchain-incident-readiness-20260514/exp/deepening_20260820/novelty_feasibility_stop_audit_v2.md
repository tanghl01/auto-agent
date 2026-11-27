# DeFi provenance/readiness route: feasibility and priority audit

Date: 2026-08-20

Decision: stop this route as an independent Q2/Q1 paper

Evidence boundary: historical outputs remain read-only; no confirmatory claim or manuscript revision is unlocked.

## Correction to the starting diagnosis

The initial portfolio note said that all 12 incident identities were unresolved. That description is stale. The latest local normalization audit joined all 12 cases and reported zero unresolved joins, one raw identifier normalization mismatch (`multi-evm` versus `multi_evm`), and no material label contradiction.

This does **not** make the corpus confirmatory. The same frozen audit reports:

- 12 total cases, with 10 cases missing at least one staged input;
- 1 verified replay (Euler Finance);
- 1 replay blocked by unavailable historical state (BonqDAO/AllianceBlock);
- 1 replay that failed because of replay logic (Lendf.Me);
- 9 cases with no implemented replay test;
- 9/12 cases missing each of the replay scaffold, RPC binding, metadata, contract context, and no-logic-gap fields;
- no case-level counterfactual input, no reportable discriminative baseline, and no confirmatory claims allowed.

The repaired corpus is therefore a descriptive audit of evidence collapse, not a validation panel for a readiness score.

## Frozen gate shortfall

The preregistered gate requires at least 100 reconciled incidents and 20 meaningful independent replay attempts with immutable receipts before any readiness scoring. The current panel has 12 normalized joins and only 3 attempted replays, one of which succeeds. It is short by 88 incidents and 17 attempts; relative to successful replay evidence it has only 1 receipt.

Collecting enough cases would be substantial new benchmark construction rather than a bounded repair. That cost would only be justified if the proposed corpus and task remained scientifically distinct.

## Current priority landscape

The planned 100-incident/20-replay scope is now directly overtaken:

- CyberChainBench reports 541 real-world DeFiHackLabs incidents across nine EVM chains, historical-mainnet-fork execution, structured ground truth, and end-to-end detection, exploitation, and patch evaluation. Its exploit subset contains 200 cases: <https://arxiv.org/abs/2606.26216>.
- TracExp evaluates automated, verifiable PoC synthesis on 321 real-world attacks and reports 93% synthesis success and 58.78% directly verifiable outputs: <https://arxiv.org/abs/2601.16681>.
- ReSect releases reproducibility data for 73 reentrancy attacks, 1,122 exploit transactions, and more than one million comparison transactions: <https://doi.org/10.5281/zenodo.19208343>.

These works are not identical to the local readiness score, but they already supply much larger identity-anchored, transaction-level, and executable evaluation resources. A 100/20 corpus plus a completeness-derived score would be weaker in scale and validation, while the present 12-case data are too degenerate to demonstrate that the score adds predictive value.

## Decision

Do not collect additional incidents, implement the remaining historical replays, compute the readiness score, or update the manuscript on this route. The no-go condition is met on both feasibility and priority:

1. the frozen minimum panel is absent;
2. the local outcome class is degenerate and cannot validate discrimination;
3. recent public benchmarks dominate the proposed scale and executable coverage.

A restart would require a demonstrable systematic defect in the current 300--500+ case benchmarks and a new gold-standard identity/provenance method that repairs that defect. No such defect or new method has been established here. The existing 12-case audit may remain an internal diagnostic, but it is not an independent Q2/Q1 paper contribution.
