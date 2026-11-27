# Finite-sample thresholding: theory-route gate

Date: 2026-08-20
Status: route comparison open; no theorem is claimed yet.

## Scope that must be preserved

The current manuscript studies a frozen binary predictor, a scalar score, and a threshold-selection sample. Its strongest clean evidence concerns target coverage. Any deepening must not relabel the existing heuristic Wilson, Exact/Beta, or DKW comparisons as formal guarantees under the actual without-replacement protocol.

The intended extension is a separately proved and separately evaluated result. Old experiments are read-only development evidence.

## Route A: i.i.d. order-statistic/tolerance-bound route

- Assumptions: continuous scores; calibration observations and the future item are exchangeable; a single rank is selected independently of the data used to certify it.
- Mathematical object: the beta law for the population CDF evaluated at a sample order statistic.
- Advantage: short, exact, and directly connected to the current paper.
- Blocking weakness: this is classical nonparametric tolerance-bound theory and is already essentially the manuscript's reference model. By itself it is not a Q2-level novelty claim.
- Decision: retain as a theorem and implementation baseline, not as the new headline contribution.

## Route B: exact finite-pool selective deployment

- Assumptions: a finite deployment pool of known size; scores and a fixed threshold grid are available for the pool; labels are revealed for a simple random sample without replacement; accepted items within each fixed threshold form a finite subpopulation.
- Candidate lemma: conditional on the number of sampled accepted items, those items are a simple random sample from the full accepted subpopulation. Inverting the hypergeometric lower tail therefore gives an exact one-sided upper bound on the number of accepted errors for each fixed threshold.
- Selection correction: construct simultaneous per-threshold bounds (initially Bonferroni, then compare sharper fixed-sequence or closed-testing choices). A threshold chosen using only these simultaneous bounds inherits finite-pool risk control.
- Coverage: pool coverage is known exactly from scores. The optimization target is maximal finite-pool coverage subject to the simultaneous upper risk bound.
- Required extensions: explicit treatment of ties, zero accepted labels, group-held-out constraints, and the distinction between risk over the current pool and risk for future draws.
- Prior-art pressure: finite-population order-statistic distributions and hypergeometric tolerance intervals are established. Relevant starting points are O'Neill (2025), *The Distribution of Order Statistics Under Sampling Without Replacement*, and Young (2015), *Tolerance Intervals for Hypergeometric and Negative Hypergeometric Variables*. The novelty cannot be claimed as “the hypergeometric distribution applies.”
- Potential contribution: the exact conditional reduction for selective deployment, valid data-dependent threshold selection over a grid, and coverage-regret comparisons against i.i.d. and concentration-bound procedures.
- Decision: primary route for the first proof attempt, subject to a focused novelty search.

## Route C: LTT/RCPS/e-process threshold-family route

- Assumptions: exchangeable or otherwise martingale-valid calibration observations; a declared threshold family; bounded loss.
- Advantage: handles data-dependent threshold choice and can be anytime-valid.
- Blocking weakness: the general risk-control problem is already covered by Risk-Controlling Prediction Sets and Learn-Then-Test, with active later work on betting bounds and adaptive risk control. Reimplementing these methods is not a new theory contribution.
- Decision: comparator route. It becomes primary only if a genuinely distinct finite-pool or shift-robust theorem is found.

## First proof obligation for Route B

Let the deployment pool contain `N` items and let a fixed threshold accept a set of size `K`. Draw `n` pool items uniformly without replacement and observe `A` accepted sampled items, of which `E` are errors. Conditional on `A=a`, the accepted sampled items are uniformly distributed among the `K` accepted items. If the accepted set contains `M` errors, then

`E | A=a, M ~ Hypergeometric(K, M, a)`.

For a one-sided level `alpha`, define `U(e,a,K,alpha)` as the largest `M` whose lower-tail probability `P_M(E <= e)` is at least `alpha`. The immediate obligations are:

1. prove `P_M(U(E,a,K,alpha) < M | A=a) <= alpha` for every `M` and feasible `a`;
2. lift the conditional statement over random `A`, including `A=0`;
3. make the bound simultaneous over the frozen threshold grid;
4. verify that choosing the maximum-coverage threshold with `U/K <= risk_target` preserves the stated finite-pool guarantee;
5. characterize conservatism and coverage regret relative to i.i.d. Clopper--Pearson, Hoeffding, and an LTT comparator.

## Gate decision due 2026-09-10

Continue to the full benchmark only if Route B has a complete proof, passes exhaustive small-state enumeration, is non-vacuous on realistic pool/sample sizes, and survives the novelty search. Otherwise stop the theory expansion; Route A and Route C remain baselines rather than fallback novelty claims.
