# Reproducibility Checklist

- Archive scanned: `/home/biostar/work/projects/auto-research-agent/reports/root_artifacts_archive`
- Project roots scanned: `/home/biostar/work/projects/auto-research-agent/projects/entropy-threshold-calibration-20260414` and `/home/biostar/work/projects/auto-research-agent/projects/entropy-threshold-calibration-20260414`
- Result files found: 110
- Seed-related files found: 2
- Split/manifest files found: 200

## Minimal citation checklist
- Save the exact `results.json` for each experiment stage.
- Save the seed file or seed field for every stochastic run.
- Save split manifests for every repeated-resampling or without-replacement protocol.
- Record calibration/training configs, data version, and any fixed test-set declaration.
- For resampling-without-replacement, report the validation fraction and note finite-population correction when sampling fraction is non-trivial.

## Audit status
- Missing seed artifacts for 108 result files.
- Missing split manifests for 106 result files.
- Fully reproducible candidates: 0.

