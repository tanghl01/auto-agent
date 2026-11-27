# A357513 Source and Status Audit

Generated: 2026-06-10

## Primary Source

Primary source: OEIS A357513, "a(n) = numerator of Sum_{k = 1..n}
(1/k^3) * binomial(n,k)^2 * binomial(n+k,k)^2 for n >= 1 with a(0) = 0."

Source URL:

`https://oeis.org/A357513`

The OEIS page records the general comment:

```text
Let m be a nonnegative integer and set u(n) = the numerator of
Sum_{k = 0..n} 1/k^(2*m+1) * binomial(n,k)^2 * binomial(n+k,k)^2.
We conjecture that u(p-1) == 0 (mod p^4) for all primes p, with a finite
number of exceptions that depend on m.
```

The same OEIS page also states that the special `m = 1` conjecture for
A357513 is now true and links to the AlphaProof/FormalConjectures proof.

## Source Convention

The general OEIS comment writes `k = 0..n`, but the term
`1/k^(2*m+1)` is undefined at `k = 0`.  The raw FormalConjectures source
records this as an apparent typo and uses the mathematically meaningful
range `k = 1..n`.

AMRA's formal theorem uses the same `k = 1..n` convention as the raw
FormalConjectures file:

`data/research_open/raw/formal_conjectures/FormalConjectures/OEIS/357513.lean`

## Formal Target Match

AMRA target file:

`amra_library/formal/AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean`

Source-facing theorem:

```lean
theorem general_supercongruence_source_statement
    (m : Nat) : exists exceptions : Finset Nat, forall p, p.Prime ->
      p notin exceptions -> OeisA357513.u m (p - 1) = (0 : ZMod (p ^ 4))
```

Stronger effective theorem:

```lean
theorem general_supercongruence_eventual
    (m : Nat) :
    exists exceptions : Finset Nat, forall p, p.Prime ->
      p notin exceptions ->
      ((OeisA357513.u m (p - 1) : Nat) : ZMod (p ^ 4)) = 0
```

The proof gives the explicit finite exception set
`Finset.Icc 0 (2 * m + 6)`.  Equivalently, for every nonnegative integer
`m` and every prime `p > 2*m + 6`,

```text
u_m(p - 1) == 0 (mod p^4).
```

## Public-Prior-Proof Status

Evidence checked for this manuscript bundle:

- OEIS A357513 still states the general finite-exception statement as a
  conjecture.
- OEIS A357513 separately marks only the `m = 1` special case as true/proved
  by the linked AlphaProof/FormalConjectures work.
- Exact web searches for the general `m` finite-exception theorem did not
  locate a public proof.
- Straub's Apéry/supercongruence paper is relevant background for Apéry-like
  supercongruences, but it does not appear to contain this exact numerator
  theorem for all `m`.

Drafting language should therefore be cautious:

- Safe: "The OEIS source records the general statement as a conjecture; AMRA
  proves it with the explicit bound `p > 2*m + 6`."
- Safe: "We did not locate a public proof of the general theorem in indexed
  sources checked for this audit."
- Avoid before final submission: "This is unquestionably the first proof",
  unless a final independent literature/provenance check is performed.
