# Claim-Backed Manuscript First Draft: Benchmark artifact boundaries for open-resource AI experiment migration

Status: public draft-only first manuscript for human authors. This is not a final manuscript.
Draft type: paper draft. Human authors must verify framing, citations, venue fit, figures, and final prose.

## Draft Status And Usage Note

- AUTHOR DECISION: Confirm whether this bundle supports the central manuscript framing.
- TODO: Verify every numeric or domain-specific statement against the cited bundle artifacts before reuse.
- OPTION A: Use this scaffold as a manuscript outline.
- OPTION B: Use this package as an appendix-first evidence ledger.

## Candidate Title Set

- OPTION A: Claim-Backed Evaluation Notes for Benchmark artifact boundaries for open-resource AI experiment migration
- OPTION B: Reproducible Result Bundle Scaffold for Benchmark artifact boundaries for open-resource AI experiment migration
- AUTHOR DECISION: Select a title only after deciding the target venue and central claim.

## Contribution And Claim Ledger

### aira-production-runner-c1

Candidate claim: The AIRA production-open runner executed a policy-checked experiment plan with explicit profile gating, resource accounting, failure isolation, and materialized artifacts.
Allowed reason: confirmed-with-reproduction.
Evidence status: confirmed; reproduction status: reproduced.

Evidence artifacts:
- `reproduction_status` (`reproduction_status`): `artifacts/reproduction_status.json` - Local reproduction status for the production-open run.
- `policy_report` (`policy_report`): `artifacts/policy_report.json` - production-open profile, package, command, and resource policy checks.
- `execution_trace` (`execution_trace`): `artifacts/execution_trace.json` - Bounded subprocess execution trace and failure isolation state.
- `task_summary` (`task_summary`): `artifacts/task_summary.json` - Machine-readable task pass/fail/skip summary.
- `provenance` (`provenance`): `artifacts/provenance.json` - Input, profile, runner, and reproducibility provenance.
- `run_ledger_entry` (`run_ledger_entry`): `artifacts/run_ledger_entry.json` - Machine-readable production-open runner ledger row.
Limitations:
- The production-open profile intentionally permits package installation, network downloads, external datasets, GPU execution, and live model/API calls when requested by the plan.
- Reproducibility depends on recorded package versions, external data/model fingerprints, API/model versions, and operator-provided license or credential attestations.
- AIRA still records policy, execution trace, provenance, materialized artifacts, and run ledger entries, but open-profile runs are not deterministic by default.
- AUTHOR DECISION: Decide whether this claim belongs in the abstract, results, or appendix only.
- TODO: Rewrite as venue-appropriate prose after checking the source artifact.
- OPTION A: Present as a main result claim.
- OPTION B: Present as a narrower supporting observation.

## Section-By-Section Manuscript First Draft

### Introduction

Candidate direction: introduce the problem and state that all claims in this draft are constrained to the supplied result bundle.
- AUTHOR DECISION: Choose the audience and problem framing.
- TODO: Add related work citations and remove any unsupported motivation.
- OPTION A: Lead with the practical reproducibility need.
- OPTION B: Lead with the method or benchmark gap.

### Method

Candidate direction: describe the result bundle, artifact manifest, claim policy, and reproduction status without overstating generality.
- AUTHOR DECISION: Decide how much bundle-contract detail belongs in the main paper.
- TODO: Verify dataset, benchmark, seed, and metric names against artifact files.
- OPTION A: Put bundle validation in the main method.
- OPTION B: Move bundle validation details to an appendix.

### Results

Candidate direction: present only the allowed claims listed above, each with direct evidence artifacts.
- AUTHOR DECISION: Choose the first figure or table from `figure_options.md`.
- TODO: Replace placeholder wording with exact checked values from artifacts.
- OPTION A: Use one compact result table.
- OPTION B: Use one headline figure plus an evidence ledger.

### Limitations And Ethics

Candidate direction: make bundle scope, reproduction limits, and blocked claims visible.
Bundle limitation notes: # Limitations

- The production-open profile intentionally permits package installation, network downloads, external datasets, GPU execution, and live model/API calls when requested by the plan.
- Reproducibility depends on recorded package versions, external data/model fingerprints, API/model versions, and operator-provided license or credential attestations.
- AIRA still records policy, execution trace, provenance, materialized artifacts, and run ledger entries, but open-profile runs are not deterministic by default.
- AUTHOR DECISION: Decide which limitations must appear in the abstract or introduction.
- TODO: Check whether any claims require disclosure, safety, or data-use caveats.
- OPTION A: Keep limitations as a standalone section.
- OPTION B: Pair limitations with artifact availability notes.

## Citation And Related-Work Gaps

- TODO: Add peer-reviewed citations for background, baselines, datasets, metrics, and target domain assumptions.
- AUTHOR DECISION: Choose whether bundle artifacts are cited as supplementary material or archived artifacts.
- OPTION A: Use artifact citations in footnotes.
- OPTION B: Use an artifact availability table.

## Author Decision Checklist

- AUTHOR DECISION: Confirm the central claim.
- AUTHOR DECISION: Select the target venue and scope.
- AUTHOR DECISION: Approve final figures and tables.
- TODO: Independently verify all claims against the bundle.
- TODO: Convert this first draft into final prose only after human review.
