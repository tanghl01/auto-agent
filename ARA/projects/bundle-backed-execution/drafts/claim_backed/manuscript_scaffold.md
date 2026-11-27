# Claim-Backed Manuscript Draft Scaffold: AIRA fixture smoke execution

Status: public draft-only scaffold for human authors. This is not a final manuscript.
Completion estimate: 60-70%. Human authors must verify framing, citations, venue fit, and final prose.

## Draft Status And Usage Note

- AUTHOR DECISION: Confirm whether this bundle supports the central manuscript framing.
- TODO: Verify every numeric or domain-specific statement against the cited bundle artifacts before reuse.
- OPTION A: Use this scaffold as a manuscript outline.
- OPTION B: Use this package as an appendix-first evidence ledger.

## Candidate Title Set

- OPTION A: Claim-Backed Evaluation Notes for AIRA fixture smoke execution
- OPTION B: Reproducible Result Bundle Scaffold for AIRA fixture smoke execution
- AUTHOR DECISION: Select a title only after deciding the target venue and central claim.

## Contribution And Claim Ledger

### aira-production-runner-c1

Candidate claim: The AIRA production-local runner executed a policy-checked local experiment plan with explicit profile gating, resource bounds, failure isolation, and materialized artifacts.
Allowed reason: confirmed-with-reproduction.
Evidence status: confirmed; reproduction status: reproduced.

Evidence artifacts:
- `reproduction_status` (`reproduction_status`): `artifacts/reproduction_status.json` - Local reproduction status for the production-local run.
- `policy_report` (`policy_report`): `artifacts/policy_report.json` - Production-local profile, package, script, and resource policy checks.
- `execution_trace` (`execution_trace`): `artifacts/execution_trace.json` - Bounded subprocess execution trace and failure isolation state.
- `task_summary` (`task_summary`): `artifacts/task_summary.json` - Machine-readable task pass/fail/skip summary.
- `provenance` (`provenance`): `artifacts/provenance.json` - Input, profile, runner, and reproducibility provenance.
- `run_ledger_entry` (`run_ledger_entry`): `artifacts/run_ledger_entry.json` - Machine-readable production-local runner ledger row.
Limitations:
- The production-local profile executes only explicitly declared local Python tasks.
- No package installation, network access, GPU execution, external datasets, or live model APIs are enabled.
- The runner provides local subprocess isolation and timeout bounds, not a container sandbox.
- AUTHOR DECISION: Decide whether this claim belongs in the abstract, results, or appendix only.
- TODO: Rewrite as venue-appropriate prose after checking the source artifact.
- OPTION A: Present as a main result claim.
- OPTION B: Present as a narrower supporting observation.

### aira-production-evaluation-c1

Candidate claim: The AIRA production evaluation pass emitted deterministic metrics, ablation matrix, error taxonomy, statistical tests, and machine-readable report summaries for the production-local bundle.
Allowed reason: confirmed-with-reproduction.
Evidence status: confirmed; reproduction status: reproduced.

Evidence artifacts:
- `reproduction_status` (`reproduction_status`): `artifacts/reproduction_status.json` - Local reproduction status for the production-local run.
- `production_evaluation_metrics` (`production_evaluation_metrics`): `artifacts/production_evaluation/metrics.json` - Deterministic production-local classification metrics and baseline comparison.
- `production_ablation_matrix` (`production_ablation_matrix`): `artifacts/production_evaluation/ablation_matrix.json` - Machine-readable ablation matrix for production-local prediction behavior.
- `production_error_taxonomy` (`production_error_taxonomy`): `artifacts/production_evaluation/error_taxonomy.json` - Primary and ablation error taxonomy for production-local predictions.
- `production_statistical_tests` (`production_statistical_tests`): `artifacts/production_evaluation/statistical_tests.json` - Exact paired statistical tests for production-local experiment comparison.
- `production_report_summary` (`production_report_summary`): `artifacts/production_evaluation/report_summary.json` - Machine-readable production evaluation report summary.
Limitations:
- The production-local evaluator compares materialized local prediction artifacts only.
- The bundled ablation disables deterministic failure-keyword behavior; it is not a retrained model.
- Statistical tests are exact paired tests over the available bundle rows and may have low power on tiny fixtures.
- AUTHOR DECISION: Decide whether this claim belongs in the abstract, results, or appendix only.
- TODO: Rewrite as venue-appropriate prose after checking the source artifact.
- OPTION A: Present as a main result claim.
- OPTION B: Present as a narrower supporting observation.

### aira-production-ara-handoff-c1

Candidate claim: The AIRA production-local output exposes ARA dispatch and validation through research_lab.yaml metadata and the aira_result_bundle contract only.
Allowed reason: confirmed-with-reproduction.
Evidence status: confirmed; reproduction status: reproduced.

Evidence artifacts:
- `reproduction_status` (`reproduction_status`): `artifacts/reproduction_status.json` - Local reproduction status for the production-local run.
- `ara_handoff` (`ara_handoff`): `artifacts/ara_handoff.json` - ARA production-local handoff dispatch and gate metadata.
- `reproducibility_notes` (`reproducibility_notes`): `artifacts/reproducibility_notes.md` - Production-local ARA reproducibility and validation notes.
- `production_memory_index` (`production_memory_index`): `memory/production_index/memory_index.json` - Local cross-run memory index for the production handoff run.
- `production_evaluation_metrics` (`production_evaluation_metrics`): `artifacts/production_evaluation/metrics.json` - Deterministic production-local classification metrics and baseline comparison.
- `production_report_summary` (`production_report_summary`): `artifacts/production_evaluation/report_summary.json` - Machine-readable production evaluation report summary.
Limitations:
- The profile is production-local and does not enable network, GPU, external datasets, package installation, or live model calls.
- The smoke plan is deterministic and local; broader production plans must supply their own bundle artifacts.
- ARA consumes the manifest and bundle contract, not AIRA-internal Python modules.
- AUTHOR DECISION: Decide whether this claim belongs in the abstract, results, or appendix only.
- TODO: Rewrite as venue-appropriate prose after checking the source artifact.
- OPTION A: Present as a main result claim.
- OPTION B: Present as a narrower supporting observation.

## Section-By-Section Manuscript Scaffold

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

- The production-local profile executes only explicitly declared local Python tasks.
- No package installation, network access, GPU execution, external datasets, or live model APIs are enabled.
- The runner provides local subprocess isolation and timeout bounds, not a container sandbox.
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
- TODO: Convert this scaffold into final prose only after human review.
