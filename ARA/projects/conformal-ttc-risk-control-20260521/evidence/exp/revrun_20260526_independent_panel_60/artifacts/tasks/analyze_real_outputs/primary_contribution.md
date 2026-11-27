# Primary Contribution

This stage tests a sharper contribution than the synthetic pilot: risk-aware test-time compute is treated
as a policy over real model outputs rather than as a toy simulator. The response matrix records direct,
deliberate, and self-consistency actions for math, factual, and code tasks, then fits conformal acceptance
thresholds on calibration data and selects among 20 policy configurations using a separate tune split.

The selected policy's holdout risk is 0.000 at coverage
0.000. The best baseline holdout risk in this pilot is
0.267. This is not yet a positive result,
not a submission-ready claim.
