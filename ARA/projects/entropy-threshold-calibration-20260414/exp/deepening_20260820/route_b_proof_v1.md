# Exact selective-risk certification for a labelled sample from a finite deployment pool

Date: 2026-08-20. Status: proof candidate, separate from the manuscript.

## Setup

Condition on a finite deployment pool of `N` items, the frozen classifier,
all pool scores, and all (partly unobserved) error indicators. Thus only the
label-audit design is random. Let `S` be a uniformly random `n`-subset of the
pool. A threshold `t` accepts the score-defined set `H_t`, with known size
`K_t`. Write

- `A_t = |S intersect H_t|` for audited accepted items;
- `E_t` for their observed errors; and
- `M_t` for all errors among the `K_t` accepted pool items.

The threshold family may contain every distinct pool score. Consequently all
items tied at the boundary are included together. The family may depend on the
unlabelled scores, but not on the sampled labels.

## Lemma 1: conditional simple random sampling

Conditional on `A_t=a`, the intersection `S intersect H_t` is uniform over the
`a`-subsets of `H_t`. Hence, for fixed `M_t=m`,

`E_t | A_t=a, M_t=m ~ Hypergeometric(K_t, m, a)`.

**Proof.** Every `n`-subset of the `N`-item pool has the same probability. For
any fixed `a`-subset `B` of `H_t`, exactly
`choose(N-K_t, n-a)` audit samples have intersection `B` with `H_t`. This count
does not depend on `B`. Among the `K_t` accepted items exactly `m` are errors,
so the usual hypergeometric count follows. QED.

## Lemma 2: exact nonrandomized upper error bound

For feasible `(e,a,K)`, define

`F_m(e) = P(Hypergeometric(K,m,a) <= e)`

and

`U_alpha(e,a,K) = max {m: e <= m <= K-(a-e), F_m(e) >= alpha}`.

Then, for every fixed `m`,

`P_m(U_alpha(E,a,K) < m) <= alpha`.

**Proof.** The hypergeometric family is stochastically increasing in its error
count `m`, so `F_m(e)` is nonincreasing in `m`. The event `U_alpha(E,a,K)<m`
is exactly `F_m(E)<alpha`. For any discrete random variable, the probability
that its own CDF is strictly below `alpha` is at most `alpha`. QED.

The statement includes `a=0`: then `E=0`, `F_m(0)=1`, and `U=K`, so the bound is
valid but vacuous. A threshold with `K=0` has zero coverage and no defined
conditional selective risk; it is excluded from optimization.

## Theorem 1: simultaneous finite-pool certification and selection

Let `T` be any finite score-measurable threshold family, and choose nonnegative
levels `alpha_t` with sum at most `delta`. With probability at least `1-delta`
over the uniform audit sample, simultaneously for every threshold,

`M_t <= U_{alpha_t}(E_t,A_t,K_t)`.

Therefore, after observing the audited labels, one may choose any threshold
whose upper risk bound `U_t/K_t` is at most a target `r`; in particular, choosing
the certified threshold with largest known pool coverage `K_t/N` satisfies

`P(M_selected/K_selected > r and a threshold is selected) <= delta`.

**Proof.** Lemma 2 holds conditional on every realized `A_t`, and hence also
unconditionally. A union bound gives the simultaneous event. On that event,
every certified threshold has true finite-pool risk at most its upper bound,
including a data-dependent member of the family. QED.

Bonferroni sets `alpha_t=delta/|T|`. No independence or monotonicity of true
selective risk across thresholds is assumed.

## Theorem 2: exact Holm improvement

For positive `K_t`, let `q_t=floor(r K_t)` and test

`H_t: M_t >= q_t+1`.

For observed `(E_t=e,A_t=a)`, an exact lower-tail p-value is

`p_t = sup_{m >= q_t+1, m feasible} F_m(e)`.

Because `F_m(e)` decreases in `m`, the supremum occurs at the smallest feasible
null value. If no null value is feasible, set `p_t=0`. Each `p_t` is
super-uniform under its null, conditional on `A_t` and therefore unconditionally.
Applying Holm's step-down procedure controls familywise error under arbitrary
dependence. Selecting the largest-coverage rejected threshold consequently has
finite-pool selective risk at most `r` with probability at least `1-delta`.

This is a finite-population instantiation of multiple-testing risk control, not
a claim that Holm testing or hypergeometric inversion is new.

## Scope and non-scope

- The guarantee is transductive: it certifies the current finite pool. It does
  not imply risk control for future items from an unknown distribution.
- The labels must be a genuine simple random sample without replacement from
  the declared pool. Convenience samples, label-dependent acquisition, and
  clustered audit designs need different inference.
- Scores/classifier/threshold family must be fixed without using audited labels,
  or the family must include all label-independent candidates before auditing.
- Pool membership itself must be fixed. Adding items after certification creates
  a new finite population and requires a new audit.
- The guarantee concerns the realised fraction of errors in an accepted finite
  set, not merely an expectation over hypothetical future observations.

## Verification obligation

`src/finite_pool_selective.py` performs three checks:

1. cross-checks binary-search inversion against exhaustive inversion;
2. enumerates every binary error arrangement and every simple-random sample for
   all nested-prefix threshold families through the requested small population,
   verifying both Bonferroni and Holm selection; and
3. reports realistic nonvacuity values against the i.i.d. Clopper--Pearson
   reference.

Passing enumeration is supporting evidence for the implementation and boundary
handling; it is not a substitute for the proof above.
