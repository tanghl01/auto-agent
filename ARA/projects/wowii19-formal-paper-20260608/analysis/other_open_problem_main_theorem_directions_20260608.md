# Main-Theorem Attack Directions For The Two Remaining Problems

Generated: 2026-06-08

## General Supercongruence

Original target:

```lean
theorem general_supercongruence (m : Nat) :
  exists exceptions : Finset Nat, forall p, p.Prime ->
    p notin exceptions -> u m (p - 1) = (0 : ZMod (p ^ 4))
```

Current verified progress is useful but still preparatory. The file now contains the lower-binomial product expansion for `(p - 1).choose k`, the upper-binomial product expansion for `(p + t).choose (t + 1)`, and a mod-square pair-factor collapse. This is exactly the right local algebra for the main theorem, but the current targets do not yet prove the original `u m (p - 1)` congruence.

The next main-theorem route should be:

1. Prove a normalized ZMod summand theorem for the actual `n = p - 1` summand. Substitute `t = k - 1` in the upper-binomial expansion so that `(p - 1 + k).choose k = (p + (k - 1)).choose ((k - 1) + 1)`.
2. Combine the two binomial expansions before expanding every product. Because the upper binomial contributes a factor `p / k`, its square contributes `p^2 / k^2`; modulo `p^4`, only the remaining product modulo `p^2` matters.
3. Reduce each summand modulo `p^4` to the harmonic-sum shape
   `p^2 / k^(2m+3) - 2*p^3 / k^(2m+4)`.
4. Prove the two finite-field/harmonic-sum vanishing facts needed for all sufficiently large primes:
   `sum k^-(2m+3) = 0 mod p^2` for the odd exponent, and
   `sum k^-(2m+4) = 0 mod p` for the even exponent, outside a finite set depending on `m`.
5. Only after the normalized ZMod theorem is closed, bridge back to the FormalConjectures `u` definition and its `num.natAbs`/rational-denominator convention.

The main risk is not the already-solved product expansion. The main risk is the bridge from the rational numerator definition of `u` to the normalized ZMod summand, plus formalizing the harmonic-sum vanishing lemmas with an explicit finite exception set. The next proof loop should therefore target the normalized summand theorem or the harmonic-sum theorem, not another isolated binomial recurrence.

## Chvatal Exists Maximal Star

Original target:

```lean
theorem exists_maximal_star :
  forall F : Finset (Finset alpha), Decreasing F ->
    exists x : alpha, forall G, G subset F -> Intersecting G ->
      G.card <= {A in F | x in A}.card
```

The rank-two theorem is complete in the current Lean file. The recently verified theorem `rank_three_tau_three_trace_graph_degree_le_two` is a genuine structural step toward the next bounded-rank case, but it is not a proof of the original Chvatal conjecture.

The next realistic main theorem should be rank three:

```lean
theorem exists_maximal_star_rank_three
    (F : Finset (Finset alpha)) (hdec : Decreasing F)
    (hrank : forall A in F, A.card <= 3) :
    exists x : alpha, forall G, G subset F -> Intersecting G ->
      G.card <= {A in F | x in A}.card
```

The proof direction should organize a maximum intersecting subfamily `G` by transversal number:

1. `tau(G) = 1`: immediate, since all sets share a common vertex and `G` injects into that star.
2. `tau(G) = 2`: reduce to a rank-two trace/star comparison using decreasing closure.
3. `tau(G) = 3`: use the existing trace-graph setup. The verified degree bound says the relevant trace graphs have degree at most two. The next missing global step is a counting/injection lemma that converts these degree-two trace graphs into a star bound.

The next target should therefore be a rank-three counting lemma, not the full unbounded-rank Chvatal statement. A suitable target name would be:

```lean
rank_three_tau_three_trace_graph_count_le_star
```

or, if the surrounding formal definitions are ready:

```lean
exists_maximal_star_rank_three
```

Directly attacking `Chvatal.exists_maximal_star` remains mathematically too broad: the original conjecture is the full open problem over arbitrary rank. Unless a new reduction from arbitrary rank to rank three is discovered, AMRA should not spend heavy Lean cycles on the raw original theorem. The correct main-theorem-aligned path is to close rank three as a serious bounded-rank theorem, then reassess whether the trace/excess framework suggests a real induction to general rank.
