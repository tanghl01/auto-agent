# Final Replay-Readiness Synthesis

Verdict: **SUPPORTED**

Replay-readiness explains replay outcomes better than attack family alone on deterministic evidence: its best bucketed partition purity is 0.9167 versus 0.8333 for family, and its strict ordinal monotonicity is 1.0000. The remaining contradiction is not family-driven but concentrated in high-readiness cases blocked by archive-state or replay-logic failures.

## Comparison Summary

| Method | Partition purity | Macro purity | Mixed groups | Ordinal monotonicity | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| Attack family baseline | 0.8333 | 0.8333 | 2 |  | Family partitions capture broad clusters but still mix replay outcomes within several exploit families. |
| Replay-readiness equal_score | 0.9167 | 0.8333 | 1 | 1.0000 | Bucketed readiness isolates no-test cases and keeps executed cases above them on score ordering. |
| Replay-readiness necessity_score | 0.9167 | 0.8333 | 1 | 1.0000 | Necessity-weighted readiness preserves the same bucket separation while emphasizing blocker-critical artifacts. |

## Notable Findings

- Replay-readiness improves partition purity by 0.0833 over attack family when using `equal_score`.
- The best readiness score preserves strict ordinal monotonicity of 1.0000 once score ties are excluded.
- No-test cases collapse cleanly into the low-readiness bucket, while verified and failed executed cases cluster in the high-readiness bucket.
- Counterfactual staging shows scaffold and logic artifacts raise threshold coverage, but archive-state remains the final bottleneck.

## Disagreement Cases

7 cases show either family-based explanatory mismatch or readiness-versus-outcome disagreement. Missing artifacts concentrate in archive-state access, replay logic, and scaffolding/context prerequisites.
