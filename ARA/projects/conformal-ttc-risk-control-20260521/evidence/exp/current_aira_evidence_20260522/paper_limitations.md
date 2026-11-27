# Limitations

- This run uses live hosted model and verifier calls; response behavior may vary across provider versions.
- The primary claim gate remains the strong tune-calibrated verifier-threshold baseline under matched coverage; additional top-k and cost-aware top-k baselines are reported as stronger stress tests.
- Cross-model evaluation applies the policy scorer trained on the original evidence ledger to additional subject models; this tests transfer but does not retrain per model.
- The run records mixed results rather than forcing a positive claim if stronger-baseline or cross-model evidence is not uniformly favorable.
- The production-open profile intentionally permits package installation, network downloads, external datasets, GPU execution, and live model/API calls when requested by the plan.
- Reproducibility depends on recorded package versions, external data/model fingerprints, API/model versions, and operator-provided license or credential attestations.
- AIRA still records policy, execution trace, provenance, materialized artifacts, and run ledger entries, but open-profile runs are not deterministic by default.
