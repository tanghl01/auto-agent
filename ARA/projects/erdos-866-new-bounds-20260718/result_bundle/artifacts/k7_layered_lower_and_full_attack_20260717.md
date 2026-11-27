# Erdős #866: audited `k=7` route and full-problem attack plan

Date: 2026-07-17

> **Historical-stage warning.**  The power lower bound proved here was first
> strengthened to `g_7(N) >> N^(5/9)(log N)^(1/9)` and has now been
> superseded by the anisotropic-paraboloid theorem
> `g_7(N) > N^(2/3)/16` eventually; see
> `k7_anisotropic_paraboloid_lower_bound_20260717.md`.  That construction
> also disproves the proposed `X^(5/9)` correlated-`K_4` forcing lemma later
> discussed in this file.  The Lean theorem below remains a valid earlier
> certificate, but its attack plan is no longer current.

## 1. Exact gap

The original problem asks for the growth of `g_k(N)` for every fixed `k`.
The orders for `k≤6` are known.  The first unknown case is `k=7`.

The active Lean development previously ended at

\[
N^{3/7}<72g_7(N),\qquad g_7(N)<4N^{31/32}.
\]

The first inequality was not the best consequence of the existing project:
`g_6(N)≤g_7(N)` and the verified Sidon construction give

\[
\frac18\sqrt N\le g_7(N)\quad(N\ge16).
\]

The standard relation has now been restored in Lean.  More importantly, the
same special-family construction admits the stronger exponent `5/9` after a
proper hyperedge-cardinality stratification.

## 2. Complete natural-language proof of `g_7(N)=Ω(N^(5/9))`

Only fixed absolute constants are suppressed below.  Every counting set is
finite, so the probabilistic argument is an ordinary averaging argument.

### Step A: reduce a seven-witness configuration to five pair-sum witnesses

Let `O_N` be all odd numbers in `[1,2N]`, and let

\[
E\subseteq\{e\in[1,2N]:e\equiv2\pmod4\}.
\]

Suppose `O_N∪E` contains all pairwise sums of seven distinct integers
`b_1,…,b_7`.  At most two `b_i` are even: among three even integers, two have
the same residue modulo four, and their sum is `0 mod 4`, hence belongs to
neither `O_N` nor `E`.  Thus at least five witnesses are odd.  Every sum of two
of these five is even, so it cannot lie in `O_N`; it must lie in `E`.

Consequently it suffices to choose `E` containing no complete restricted
pair-sum set of five distinct bounded integers.  This is precisely the existing
Lean predicate `SumK5Free N E`.

### Step B: stratify the forbidden hyperedges

Let

\[
W_N=[1-N,2N-1]\cap\mathbb Z,
\]

so `|W_N|≤3N`.  For a five-element set `C⊂W_N`, write

\[
S(C)=\{x+y:x,y\in C,\ x\ne y\}.
\]

There are ten unordered pairs.  The existing finite theorem proves
`|S(C)|≥7`, and equality forces `C` to be a five-term arithmetic progression.
Let `H_r` be the distinct hyperedges `S(C)` of cardinality `r`, for
`r=7,8,9,10`.

The bounds actually needed, and now checked in Lean, are

\[
|H_7|=O(N^2),\quad |H_8\cup H_9|=O(N^4),\quad
|H_{10}|=O(N^5).                                  \tag{1}
\]

The first estimate follows because a five-term arithmetic progression is
determined by its first two terms.  The last is the crude count of five-element
subsets of `W_N`.

For the middle layers, `|S(C)|<10` implies a genuine collision equation

\[
c_i+c_j=c_l+c_m                                      \tag{2}
\]

on four distinct witnesses: equal pair sums cannot share one witness.  There
are only finitely many collision types.  For a fixed type, four coordinates
determine the fifth (`c_m=c_i+c_j-c_l`), so there are `O(N^4)` generating
five-sets.  A union bound proves the combined middle estimate in (1).
Counting generating `C` rather than deduplicated `S(C)` only enlarges the
bound.

### Step C: Bernoulli selection and deletion

The candidate vertex set

\[
V_N=\{e\in[1,2N]:e\equiv2\pmod4\}
\]

has at least `N/2` elements.  Select every vertex independently with

\[
p=\delta N^{-4/9},
\]

where `δ>0` is a sufficiently small absolute constant.  For the random set
`R`, linearity of expectation gives

\[
\mathbb E\bigl(|R|-\#\{S\in H:S\subseteq R\}\bigr)
\ge p|V_N|-\sum_{r=7}^{10}|H_r|p^r.                \tag{3}
\]

Using (1), and `p^9≤p^8`, the three penalty orders in (3) are

\[
O(\delta^7N^{-10/9}),\quad
O(\delta^8N^{4/9}),\quad
O(\delta^{10}N^{5/9}),
\]

whereas the positive mass is at least
`(δ/2)N^(5/9)`.  First choose `δ` so the coefficient of the last penalty is
less than `δ/8`; then take `N` large enough that the two lower-order penalties
together are less than `(δ/8)N^(5/9)`.  Some realization therefore has score
at least `(δ/4)N^(5/9)`.

Delete one vertex from every surviving forbidden hyperedge.  The resulting
`E⊂V_N` is `SumK5Free` and retains at least that score, hence

\[
|E|\ge cN^{5/9}
\]

for an absolute `c>0` and all sufficiently large `N`.

### Step D: return to `g_7`

Set `A=O_N∪E`.  The two parts are disjoint, `A⊂[1,2N]`, and
`|A|=N+|E|`.  Step A and `SumK5Free` show that `A` has no seven-witness
configuration.  By minimality of `g_7(N)`,

\[
g_7(N)>|E|\ge cN^{5/9}.
\]

This completes the natural-language lower-bound proof.  It strictly improves
both the old `3/7` exponent and the monotonicity-only `1/2` exponent.

## 3. Lean verification of the new lower bound

The completed formal route uses `N=t^9` and `p=1/(4t^4)`, avoiding real powers
until the final extraction.

Lean now checks every one of the following steps: pair-sum fibres have size at
most two; the combined `H_8∪H_9` collision encoding has four free coordinates;
the layered Bernoulli penalty is
`w²p⁷+w⁴p⁸+w⁵p¹⁰`; deletion at `N=t^9` produces `t^5≤9|E|`; and ninth-root
ambient transfer yields the explicit theorem

\[
N^{5/9}<288g_7(N)\qquad(N\ge1).
\]

No source assumption is needed; all probabilistic content is already reduced
to finite Bernoulli identities in the active Lean file.

## 4. Complete natural-language proof of `g_7(N)=O(N^(7/8))`

This argument applies to every dense `A`, not just the special lower-bound
family.  Let `m` be a threshold of order `N^(7/8)`.  By passing to a subset, it
is enough to treat `|A|=N+m`.

Let `E` be the even elements of `A`, and let `q` be the number of odd integers
in `[1,2N]` missing from `A`.  Since the interval contains exactly `N` odd
integers,

\[
|E|=m+q.                                             \tag{4}
\]

Put `R=24(q+1)`.  For `R<N`, define the central even layer

\[
B=E\cap[R+1,2N-R].                                  \tag{5}
\]

We use the verified CES sparse-even-set bounds

\[
f_5(x)=O(x^{7/8}),\qquad f_7(x)=O(x^{31/32}).        \tag{6}
\]

### Central branch

Suppose `|B|≥|E|/2`.  For a sufficiently large absolute constant in
`m=C N^(7/8)`, (4)–(6) imply `|B|>f_5(2N)`.  The CES lemma supplies five
distinct integers

\[
x_1<x_2<x_3<x_4<x_5
\]

whose ten pairwise sums all lie in `B`.  All five have the same parity because
all those sums are even.

Set `p=x_2` and `r=x_3`.  For a positive odd integer `d≤R`, define two new
witnesses

\[
y=p+d,\qquad z=r-d.                                  \tag{7}
\]

Their mutual sum `y+z=p+r` is already one of the core sums in `B`.  The ten
cross sums with the core are

\[
p+x_i+d\quad(1≤i≤5),\qquad r+x_i-d\quad(1≤i≤5).      \tag{8}
\]

For `i≠2`, the centre `p+x_i` belongs to `B`; for `i=2`, the centre is `2p`.
The ordering gives

\[
x_1+x_2<2x_2<x_2+x_4,
\]

so `2p` also lies strictly between the smallest and largest core pair sums,
hence inside the central margin.  The same argument with the internal point
`r=x_3` puts `2r` inside that margin.  Therefore every centre in (8) lies in
`[R+1,2N-R]`, and shifting by `d≤R` keeps all cross sums in `[1,2N]`.

Every cross sum is odd.  For any fixed missing odd integer and any one of the
ten affine expressions in (8), at most one value of `d` is forbidden.  Thus at
most `10q` candidate values are spoiled by missing odds.  At most one further
value solves `y=z`.  There are `12(q+1)` positive odd integers at most `R`, so
one admissible `d` remains.  Because `d` is odd, `y,z` have parity opposite to
the five core witnesses and hence cannot equal them; excluding `y=z` makes all
seven witnesses distinct.  Equations (7)–(8) now give all 21 pair sums in `A`.

### Tail branch

If `|B|<|E|/2`, more than half of `E` lies in the two tails of (5), so one tail
contains more than `|E|/4` even elements and has span at most `R`.  The `k=7`
part of (6) gives seven witnesses directly once

\[
\frac{m+q}{4}>f_7(R).                                \tag{9}
\]

This comparison is uniform in `q`.  With `a=31/32`, split into `q+1≤m` and
`q+1>m`; in either case

\[
\frac{m+q}{(q+1)^a}\ge c\,m^{1-a}=c\,m^{1/32}.
\]

It tends to infinity with `N`, so (9) holds for all sufficiently large `N`.
If `R≥N`, apply the same estimate directly to all of `E`, whose span is at
most `2N≤2R`; this avoids overlapping tails.

The two branches prove

\[
g_7(N)=O(N^{7/8}).                                   \tag{10}
\]

The proof is Lean-ready: the central branch uses the already verified
`ceslemgeneral_pos_with_bound 5`; it does not require the stronger raw anchored
subset-sum certificate.

Lean now verifies the entire upper chain: the finite five-core extension, the
CES-five central branch, identity (4), both short-tail CES-seven branches, the
large-margin whole-even branch, the uniform estimate (9), subset reduction,
and the final `gFun`/`IsBigO` packaging.  In particular, for an explicit fixed
constant `C` it proves

\[
g_7(N)<C N^{7/8}\qquad(N\ge1).
\]

## 5. Why the two new bounds still do not solve #866

Combining Sections 2 and 4 gives the strictly improved interval

\[
\boxed{N^{5/9}\ll g_7(N)\ll N^{7/8}}.                \tag{11}
\]

The exponents remain different.

Three tempting upper-bound shortcuts fail:

1. **Seed the CES recurrence with `g_6=O(√N)`.**  The CES induction hypothesis
   is a sparse-even-set subset-sum-cube statement with a fixed anchor, strictly
   stronger than existence of six pair-sum witnesses in a half-dense set.
2. **Add zero to a positive six-witness tuple.**  This would require every
   witness `b_i` itself to lie in `A`, which `h_6` does not assert.
3. **Add a common translate to a six-witness tuple.**  A seventh witness `d`
   requires `d∈⋂(A-b_i)`.  Six subsets of density only slightly above one half
   need not have a common point without additional correlated structure.

The exact shared bottleneck can now be isolated as a finite extremal problem.
Let `F_5^even(X)` be the maximum size of
`E⊂2ℤ∩[1,X]` for which no five distinct integers have all ten restricted pair
sums in `E`.  The even-target condition is indispensable: for unrestricted
subsets of an interval, the set of all odd integers has linear size and its
sum graph is bipartite, so it has no three-clique.

If `E=2S`, any five witnesses whose sums lie in `E` have a common parity.
Writing them as `2x_i` or `2x_i+1` shows that `S` must contain, respectively,
all ten values `x_i+x_j` or all ten values `x_i+x_j+1`.  Thus the normalized
problem is simultaneous avoidance of these two affine pair-sum patterns, not
the unrestricted one-pattern problem.  Section 2 proves

\[
F_5^{\rm even}(X)\gg X^{5/9},
\]

whereas the CES sparse-core lemma used in Section 4 gives only
`F_5^even(X)≪X^(7/8)`.  Improving the upper estimate feeds immediately into
the central branch and improves (10); improving its constructions feeds the
lower bound.  A matching estimate for this corrected even-target invariant is
therefore the most focused next route toward a complete `k=7` solution.

There is a precise graph formulation of the missing upper estimate.  For each
integer `t`, define a graph on `S\{t}` by

\[
ab\in G_t(S)\quad\Longleftrightarrow\quad a+b-t\in S.
\]

A four-clique `{a_1,…,a_4}` in one fixed `G_t(S)` yields the five normalized
witnesses

\[
t/2,\quad a_1-t/2,\ldots,a_4-t/2.
\]

When `t` is even these are integers; when `t` is odd, doubling them gives the
odd original witnesses in the even target set.  Hence a sharp sufficient
lemma would be

\[
|S|\ge C X^{5/9}\quad\Longrightarrow\quad
\exists t:\ K_4\subseteq G_t(S).                  \tag{12}
\]

The useful quantitative form should lower-bound
`∑_t #K_4(G_t(S))` while subtracting repeated-witness degeneracies.  The easy
identity `∑_t e(G_t(S))≈|S|^3` is not enough: applying Turán, energy, BSG, or a
container theorem separately loses the requirement that all six edges align
at the same `t`.  Likewise, a plain four-core in `S∩(S-d)` need not have a
common fifth extension.  For example, with
`C={1,2,4,8}`, `T=C^∧2={3,5,6,9,10,12}`, and
`A_0=T∪(T+100)`, the intersection contains the complete four-core `T`, but no
translate `z+C` lies in `A_0`.  Thus (12), rather than an ordinary
uncorrelated `K_4` theorem, is the minimum new lemma exposed by this attack.

The symmetric central extension also generalizes: an anchored or suitably
internal `(k-2)`-core yields a `k`-witness configuration, giving a prospective
general upper exponent `1-2^(4-k)` for fixed `k≥7`.  Even after formalizing this
uniform improvement, the original #866 problem remains open until the lower
orders match for every fixed `k`.
