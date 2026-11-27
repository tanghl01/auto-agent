# Mechanism Insight

The mechanism under test is not that more inference compute is always better. The useful behavior is
conditional: low-cost direct answers should be accepted only when their empirical calibration supports
the risk target; otherwise the policy may buy a more expensive action or abstain. The second-stage
experiment shows whether this boundary can be learned from real response traces and whether the boundary
remains stable on a held-out split.

The main next-step mechanism question is calibration efficiency. If the policy needs too many examples
per domain-action group before certifying useful thresholds, the method will be hard to sell as a general
top-venue contribution without either a stronger theory or a larger benchmark matrix.
