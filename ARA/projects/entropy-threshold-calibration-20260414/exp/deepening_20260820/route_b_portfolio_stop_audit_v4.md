# Exact finite-pool threshold certification: final portfolio audit

Date: 2026-08-20

Decision: retain as a correctness note and reusable implementation; stop as an independent Q2/Q1 paper

Evidence boundary: the proof, exhaustive checks, development result, and frozen public-pool no-go remain unchanged. No confirmatory or manuscript claim is unlocked.

## Result that survives

Conditioned on a fixed finite deployment pool, frozen scores, and a simple random label audit without replacement, the audited accepted items at each fixed threshold form a simple random sample of that threshold's accepted set. Exact hypergeometric inversion therefore gives a finite-pool upper error-count bound. Bonferroni or Holm makes the bounds simultaneous over a label-independent threshold family, so selecting the largest certified accepted set preserves familywise selective-risk control for the current pool.

The implementation evidence is strong for its intended role:

- 17,295 inversion cross-checks through population size 45 passed;
- exhaustive enumeration covered 9,216 small-population selection configurations and 349,524 audit samples;
- the worst enumerated Holm unsafe-selection probability was `0.06666666666666667` at the deliberately loose `alpha=0.1`, below the target;
- ties, zero audited accepted items, and no-selection behavior are explicit.

This supports correctness of the implementation and boundary handling. It does not establish a new statistical primitive.

## Development and public-pool evidence

The frozen synthetic development grid passed: for audit fractions at least 0.25, finite Holm reduced mean coverage regret by `0.11191840277777777` versus i.i.d. binomial Holm, and 85.185% of cells improved.

The separately frozen public prediction pools were the decisive test. Across 61 pools, 732 cells, and 366,000 audit runs per method:

- 480 cells were eligible for the primary estimand;
- macro coverage-regret reduction was `0.021903807932795415`, above the 0.02 magnitude threshold;
- all three datasets had positive mean reduction;
- unsafe selection probability was `0.001128415300546448` and selection rate was `0.8025956284153005`;
- only `0.59375` of eligible cells improved, below the frozen `0.70` stability threshold.

The positive mean is concentrated unevenly: Adult improves by only `0.007622688532651266` on average and 52.96% of its cells; Default Credit improves by `0.03864670190130526` and 66.67%; Rotten Tomatoes has only 9 eligible cells. The result correctly establishes a finite-sampling-fraction effect, but not a sufficiently stable operational advantage.

## Novelty assessment

The proof combines established components:

- exact confidence bounds for a binary finite-population total under sampling without replacement;
- simultaneous or step-down familywise testing;
- data-dependent selection among hypotheses rejected by a valid multiple-testing procedure;
- selective prediction and learn-then-test risk control.

The finite-pool deployment interpretation is useful, but the mathematical lift from these components is short. Modern work on exact and improved hypergeometric upper limits already treats the core finite-population inference problem, including optimal and randomized refinements: <https://doi.org/10.1017/apr.2025.10029>.

More importantly, *A Joint Finite-Sample Certificate for Adaptive Selective Conformal Risk Control* already gives an adaptive finite-grid certificate jointly controlling selective risk, an acceptance floor, and deployment utility, with variance-adaptive theory and ImageNet, COCO, and ADE20K experiments: <https://arxiv.org/abs/2606.08517>. The local finite-population target differs from its i.i.d. deployment target, but the local paper would need a robust empirical advantage to compensate for its narrower and more classical theory. The frozen public panel did not meet that requirement.

## Decision

Honor the preregistered no-go consequence. Do not run another public panel after seeing outcomes, lower the 70% threshold, relabel the development simulation as confirmation, or revise the manuscript to claim a generally superior finite-pool method.

The proof and code remain valuable as:

1. a correctness repair for any workflow that currently applies binomial intervals to a large sampling fraction without replacement;
2. a documented implementation option in the research platform; and
3. a possible appendix or technical note whose claims are explicitly modest.

They do not, on the current evidence and priority landscape, constitute a standalone Q2/Q1 contribution.
