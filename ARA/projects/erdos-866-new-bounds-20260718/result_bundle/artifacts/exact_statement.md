# Exact statement and completion criterion for Erdős problem #866

For integers `k ≥ 3` and `N ≥ 1`, let `g_k(N)` be the least nonnegative
integer `m` such that every

\[
A\subseteq\{1,2,\ldots,2N\},\qquad |A|\ge N+m,
\]

contains all pairwise sums of `k` distinct integers `b₁,…,b_k`.  The witnesses
need not belong to `A`, need not be positive, and may include at most one
nonpositive integer.  The problem asks: **estimate `g_k(N)`**.

Authoritative sources:

- https://www.erdosproblems.com/866 (still marked open on 2026-07-17)
- S. L. G. Choi, P. Erdős, E. Szemerédi, *Some additive and multiplicative
  problems in number theory*, Acta Arith. 27 (1975), 37–50:
  https://users.renyi.hu/~p_erdos/1975-39.pdf
- W. van Doorn, *The cardinality of a set containing the pairwise sums of a
  fixed number of integers*, arXiv:2605.00040:
  https://arxiv.org/abs/2605.00040

The auxiliary function `h_k(N)` has the same definition but requires every
`b_i` to be positive.  It is not the same function.  The elementary bridge is

\[
g_k(N)\le h_k(N)\le g_{k+1}(N).
\]

## Operational meaning of a complete solution

The source says “estimate”, rather than asserting a single yes/no formula.  In
this project, a complete solution means determining the order of growth for
every fixed `k`: exhibit an explicit comparison function `F_k(N)` and positive
constants `c_k,C_k,N_k` such that

\[
c_kF_k(N)\le g_k(N)\le C_kF_k(N)\quad(N\ge N_k),
\]

with exact values where they are known.  A theorem for one value of `k`, or a
nonmatching pair of exponents, is recorded as a partial result only.

## Audited status on 2026-07-17

- `g_3(N)=1` eventually (indeed for `N≥3`).
- `g_4(N)=3` for `N≥2`.
- `g_5(N)=Θ(1)`; explicit constants are known.
- `g_6(N)=Θ(√N)`; this project has a marker-free Lean proof of explicit
  two-sided bounds.
- The first unknown case is `k=7`.  Before this attack the active Lean files
  gave `N^(3/7)/72 < g_7(N) < 4N^(31/32)`.  The lower endpoint has now been
  corrected first to `(1/8)√N`, then improved by a fully checked Lean
  alteration argument to
  `N^(5/9) < 288 g_7(N)` for every `N≥1`.
- A separately audited central-core/short-tail argument gives the new upper
  bound `g_7(N)=O(N^(7/8))`.  Lean now checks the complete chain: central
  extension, both tail regimes, uniform missing-odd estimates, reduction from
  arbitrary cardinality, and the final `gFun`/Big-O certificate.
- The `5/9` and `7/8` exponents do not match.  Consequently the original
  problem remains open, as do the growth orders for fixed `k≥7`.
