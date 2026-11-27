# Figure And Table Options

This file is a public draft choice set, not a final figure plan.

## Generated Paper Draft Figures

- OPTION: `drafts/claim_backed/figures/system_architecture_paperbanana.png` (architecture_candidate, backend `paperbanana`) - Architecture candidate A: PaperBanana-generated system view of the AIRA result-bundle boundary consumed by ARA drafting.
- OPTION: `drafts/claim_backed/figures/experiment_setup_paperbanana.png` (experiment_setup_candidate, backend `paperbanana`) - Experiment setup candidate A: PaperBanana-generated execution, validation, and drafting pipeline for the current bundle.
- OPTION: `drafts/claim_backed/figures/task_status_results.png` (result_candidate, backend `matplotlib`) - Result figure candidate B: task status counts from the result bundle.
- OPTION: `drafts/claim_backed/figures/claim_evidence_coverage.png` (result_candidate, backend `matplotlib`) - Result figure candidate C: allowed claims, blocked claims, and evidence artifact coverage.
- OPTION: `drafts/claim_backed/figures/artifact_dependency_matrix.png` (evidence_candidate, backend `matplotlib`) - Evidence figure candidate D: artifact dependency classes used by the draft claims.
- OPTION: `drafts/claim_backed/figures/reproduction_boundary.png` (mechanism_candidate, backend `matplotlib`) - Mechanism figure candidate E: reproduction and release boundary for turning draft claims into final paper claims.

## Artifact-Backed Options

### reproduction_status

- Source: `artifacts/reproduction_status.json`
- Supports: aira-production-runner-c1
- OPTION B: Summarize as a validation or reproduction status table.
- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.
- TODO: Verify the artifact can be regenerated or archived.

### policy_report

- Source: `artifacts/policy_report.json`
- Supports: aira-production-runner-c1
- OPTION B: Summarize as a validation or reproduction status table.
- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.
- TODO: Verify the artifact can be regenerated or archived.

### execution_trace

- Source: `artifacts/execution_trace.json`
- Supports: aira-production-runner-c1
- OPTION B: Summarize as a validation or reproduction status table.
- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.
- TODO: Verify the artifact can be regenerated or archived.

### task_summary

- Source: `artifacts/task_summary.json`
- Supports: aira-production-runner-c1
- OPTION B: Summarize as a validation or reproduction status table.
- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.
- TODO: Verify the artifact can be regenerated or archived.

### provenance

- Source: `artifacts/provenance.json`
- Supports: aira-production-runner-c1
- OPTION B: Summarize as a validation or reproduction status table.
- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.
- TODO: Verify the artifact can be regenerated or archived.

### run_ledger_entry

- Source: `artifacts/run_ledger_entry.json`
- Supports: aira-production-runner-c1
- OPTION B: Summarize as a validation or reproduction status table.
- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.
- TODO: Verify the artifact can be regenerated or archived.

## Global Choices

- OPTION A: one main evidence table plus appendix artifacts.
- OPTION B: one headline reproduction/status figure plus a claim ledger.
- OPTION C: appendix-only figures if the bundle is primarily a validation artifact.
