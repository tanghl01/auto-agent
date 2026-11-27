# Research-triage route: prospective-evidence and priority audit

Date: 2026-08-20

Decision: stop this route as an independent Q2/Q1 paper under the current project

Evidence boundary: historical retrospective models remain read-only; no prospective or manuscript claim is unlocked.

## Evidence required by the claim

The proposed claim is causal and operational: a frozen stop/continue rule should save resources without prematurely stopping projects that would ultimately succeed. Validating it requires decisions made before outcomes are known, timestamped resource use after each decision, and enough completed projects to estimate a low false-stop rate.

The frozen protocol therefore correctly requires 100 qualifying prospective project traces and a separately reserved set of 30 fresh projects. Retrospective narrative labels are explicitly excluded as primary evidence.

## Actual evidence state

There are zero schema-valid prospective traces and zero fresh confirmatory projects. The deepening worktree contains only the protocol and trace-event schema.

The historical project cannot substitute for that panel:

- one audit scanned 15 local projects and inferred decision times from available timestamps and file modification times rather than recording decisions prospectively;
- its feature map classified 27 features as leaky and only 15 as safe;
- the final quantitative audit used 10 projects and 1,200 artifact rows, so repeated rows do not create 1,200 independent project outcomes;
- the best reported three-class macro-F1 was `0.32857142857142857`;
- the utility analysis did not obtain a positive confidence interval;
- labels depended on later review scores, revision histories, and outcome knowledge, which cannot estimate the false-stop risk of a deployed prospective policy.

This is useful as a leakage case study, but it is not evidence that any triage policy safely saves research resources.

## Feasibility horizon

Collecting 100 complete project trajectories plus 30 fresh confirmatory outcomes is a longitudinal organizational study. It cannot be manufactured by replaying the existing repository or by generating synthetic projects, because the endpoint is what genuinely happened after a resource decision. Backfilling timestamps or outcomes would violate the protocol and introduce the exact leakage the paper seeks to prevent.

Even if one new project completed every day without dependence, the minimum 130-project panel would require months; real research outcomes are slower and correlated by team, domain, and tooling. The current single-repository history is therefore not a bounded experimental upgrade.

## Current priority landscape

Recent work already studies the closest measurable components on substantially stronger controlled panels:

- TRIAGE formalizes prospective task selection, sequencing, and per-task budget allocation under a shared resource constraint and evaluates 20 model configurations across mathematics, science, code, and multidisciplinary knowledge: <https://arxiv.org/abs/2605.13414>.
- BAGEN evaluates stepwise budget forecasting in four agent environments and five frontier agents; its early-stop policy saves 28--64% of tokens on failed trajectories while measuring the associated task-success loss: <https://arxiv.org/abs/2606.00198>.
- A July 2026 shadow evaluation spends six days and thousands of dollars on each of two open-ended research tasks and documents poor resource awareness and ineffective backtracking, illustrating both the relevance and the cost of obtaining genuine research outcomes: <https://arxiv.org/abs/2607.27191>.

The local project-level horizon is distinct from benchmark-task budgeting, but the only way to establish that distinction scientifically is the missing longitudinal panel. A ten-project retrospective classifier with post-outcome features is not competitive with these prospective designs.

## Decision

Do not fit another retrospective model, synthesize pseudo-trajectories, backfill events, or revise the manuscript into a positive triage claim. The preregistered no-go condition is met: 0/100 development traces and 0/30 fresh projects exist, while the existing utility and classification results are weak and leakage-prone.

A future study can restart only as a genuinely prospective multi-team deployment registered before project outcomes occur. Until then, the existing material is at most a protocol and leakage audit, not an independent Q2/Q1 empirical result.
