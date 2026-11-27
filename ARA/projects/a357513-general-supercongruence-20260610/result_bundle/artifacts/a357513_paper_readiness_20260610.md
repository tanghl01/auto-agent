# A357513 paper readiness note

Generated: 2026-06-10

## Verdict

The Lean theorem is strong enough to start paper drafting, but the result should
not be submitted as a bare formalization artifact.  Before a serious SCI/SCIE
submission, prepare a natural-language proof package and use it as the source
for the paper.

## Closed formal statement

Formal file:

`amra_library/formal/AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean`

Final source-facing theorem:

```lean
theorem general_supercongruence_source_statement
    (m : Nat) : exists exceptions : Finset Nat, forall p, p.Prime ->
      p notin exceptions -> OeisA357513.u m (p - 1) = (0 : ZMod (p ^ 4))
```

Stronger theorem actually proved:

```lean
theorem general_supercongruence_eventual
    (m : Nat) :
    exists exceptions : Finset Nat, forall p, p.Prime ->
      p notin exceptions ->
      ((OeisA357513.u m (p - 1) : Nat) : ZMod (p ^ 4)) = 0
```

The proof gives the explicit finite exception set
`Finset.Icc 0 (2 * m + 6)`, so it proves the congruence for every prime
`p > 2*m + 6`.

## Source alignment

Primary source: OEIS A357513.

Formal convention:

```lean
u m n =
  numerator of sum_{k=1..n}
    binom(n,k)^2 * binom(n+k,k)^2 / k^(2*m+1)
```

The OEIS comment for the generalized statement has a `k = 0..n` wording, but
the term `1/k^(2*m+1)` is undefined at `k = 0`.  The raw FormalConjectures file
records this as a typo and starts at `k = 1`.  The paper must state this
explicitly.

## Natural-language proof package still needed

Minimum package before journal submission:

1. Exact theorem statement with the explicit bound `p > 2*m + 6`.
2. A short source note explaining the OEIS `k = 0` typo and why `k = 1` is the
   mathematically meaningful convention.
3. Definitions of the rational sum, numerator convention, and congruence
   interpretation.
4. Lemma group A: denominator/unit lemmas showing every `k` in `1..p-1` is a
   unit modulo `p^4`.
5. Lemma group B: binomial/hypergeometric reduction modulo `p^4`.
6. Lemma group C: vanishing of the reduced hypergeometric sum for
   `p > 2*m + 6`.
7. Lemma group D: common-denominator transfer from the rational sum to the
   numerator.
8. Final proof assembling the explicit finite exception set.
9. Independent sanity checks for small `m,p`, including examples around the
   boundary `p <= 2*m + 6`.
10. Bibliographic context: OEIS A357513, related Apery/supercongruence
    literature, and the previous `m = 1` AlphaProof result.

## Paper readiness

Ready now:

- Start a draft.
- Write the abstract, theorem statement, introduction, and formal-verification
  appendix.
- Extract a proof skeleton from the Lean file.

Not ready yet:

- Direct SCI submission.
- Claims such as "first proof" without a careful literature search paragraph.
- A final journal version without a readable proof of the key hypergeometric
  reduction and numerator-transfer steps.

Recommended next action:

Create a natural-language proof package first, then pass that package to the
ARA writing pipeline for a first paper draft.
