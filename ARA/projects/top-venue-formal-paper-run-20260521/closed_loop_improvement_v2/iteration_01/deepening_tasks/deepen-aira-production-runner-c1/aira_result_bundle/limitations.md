# Limitations

- The production-open profile intentionally permits package installation, network downloads, external datasets, GPU execution, and live model/API calls when requested by the plan.
- Reproducibility depends on recorded package versions, external data/model fingerprints, API/model versions, and operator-provided license or credential attestations.
- AIRA still records policy, execution trace, provenance, materialized artifacts, and run ledger entries, but open-profile runs are not deterministic by default.
