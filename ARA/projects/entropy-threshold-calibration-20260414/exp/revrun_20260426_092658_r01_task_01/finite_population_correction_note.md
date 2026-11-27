# Finite-Population Correction Note

Sampling without replacement reduces variance relative to an infinite-population approximation.
- Observed coverage range in repeated-resampling outputs: 0.0000 to 1.0000.
- Approximate finite-population correction range: 0.2046 to 0.9947.
- Deviations matter most when the validation/sample fraction is large, the pool is small, or repeated resamples reuse a substantial fraction of the population.
- When the sample fraction is small, the correction is near 1 and the infinite-population approximation is usually adequate.
- For this protocol, treat any result derived from `all_runs.jsonl` as conditional on the exact split IDs and validation sizes; changing those invalidates exact regeneration.
