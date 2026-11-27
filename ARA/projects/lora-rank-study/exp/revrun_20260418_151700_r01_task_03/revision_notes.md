# Revision notes

Insert the benchmark accounting table in the methods or audit section as the primary protocol-status summary.
- Source file: table_benchmark_accounting.csv

Insert the provenance tiers table adjacent to the SST-2 control discussion to separate confirmatory evidence from diagnostic-only rows.
- Source file: table_provenance_tiers.csv

Use the audit-status figure as the main benchmark evidence figure.
- Figure file: figure_audit_status_breakdown.png

Use the SST-2 uncertainty figure only as a guardrail panel for the comparative slice.
- Figure file: figure_sst2_control_uncertainty.png
- Current output explicitly reports that no gold-tier seed metrics are available; keep that wording in the caption.

Rewrite the claims section against the claims ledger and remove unsupported comparative statements.
- Ledger file: claims_ledger.json

Apply caption and labeling fixes from the caption package before final manuscript export.
- Caption package: figure_caption_package.json
- Backbone labeling should be DistilBERT for canonical evidence; relabel or remove RoBERTa references unless they are clearly marked non-canonical.
- Non-canonical mechanistic or task-wise figures should be removed from the main paper or relabeled as diagnostics.
