# Erdős #866: a logarithmic lower bound for every fixed `k>=7`

Date: 2026-07-17

## 0. The theorem

For every fixed integer `k>=7`, there is a constant `c_k>0` such that, for
all sufficiently large `N`,

\[
 \boxed{
 g_k(N)\ge c_k
 N^{\frac{(k-2)(k-5)}{(k-1)(k-4)}}
 (\log N)^{\frac{2}{(k-1)(k-4)}}.}                \tag{1}
\]

The first three instances are

\[
 g_7(N)\gg N^{5/9}(\log N)^{1/9},\qquad
 g_8(N)\gg N^{9/14}(\log N)^{1/14},\qquad
 g_9(N)\gg N^{7/10}(\log N)^{1/20}.               \tag{1a}
\]

The only non-elementary inputs are Freiman's dimension lemma for finite
subsets of a rational vector space and the Cooper--Mubayi sparse-hypergraph
colouring theorem.  The proof below uses random sparsification before
colouring.  No finite collision-flat classification and no
Bennett--Bohman random-greedy theorem are needed.

### Algebraic update from the same round

The theorem above remains valid, but it is no longer the best recorded lower
bound for `k=7,8`.  The independently audited anisotropic-paraboloid
construction proves

\[
 g_k(N)\gg N^{2/3}\qquad(k\ge7),                    \tag{1b}
\]

using witness-number monotonicity after the `k=7` construction.  If

\[
 \beta_k=\frac{(k-2)(k-5)}{(k-1)(k-4)},\qquad
 \gamma_k=\frac{2}{(k-1)(k-4)},
\]

then the combined statement is

\[
 g_k(N)\gg_k
 \max\{N^{2/3},N^{\beta_k}(\log N)^{\gamma_k}\}.     \tag{1c}
\]

Indeed,

\[
 \beta_k-\frac23=
 \frac{k^2-11k+22}{3(k-1)(k-4)}.
\]

Thus (1b) is stronger for `k=7,8`, whereas the logarithmic theorem in (1) is
stronger for every integer `k>=9`.  The full proof of (1b) is in
`k7_anisotropic_paraboloid_lower_bound_20260717.md`.

Put

\[
 m=k-2\ge5,\qquad r=\binom m2,
 \qquad
 a_0=\frac{m-2}{r-2},
 \qquad
 a_* =\frac{m-1}{r-1}.                            \tag{2}
\]

Since `r>m`,

\[
 a_*-a_0
 =\frac{r-m}{(r-1)(r-2)}>0.                      \tag{3}
\]

Fix once and for all an exponent `a` strictly between `a_0` and `a_*`, and
write `p=N^(-a)`.

## 1. Parity reduction and the pair-sum layers

Let

\[
 V_N=\{v\in[1,2N]:v\equiv2\pmod4\}.
\]

For `m` distinct integer witnesses `x_1,...,x_m` whose pair sums lie in
`V_N`, put

\[
 \Sigma(x)=\{x_i+x_j:1\le i<j\le m\}.
\]

The generic layer `H_r` is the `r`-uniform hypergraph on `V_N` consisting of
the sets `Sigma(x)` of size `r`.  All configurations with fewer than `r`
distinct sums form the proper collision layers.

Every relevant witness lies in an interval of `O(N)` integers.  For any
index `i`, choose two other indices `j,l`.  Then

\[
 2x_i=(x_i+x_j)+(x_i+x_l)-(x_j+x_l).
\]

All three sums lie in `[1,2N]`, so `1-N<=x_i<=2N-1`.  Consequently a
`d`-dimensional rational family of witnesses contains only `O_k(N^d)`
integer tuples in the relevant range.

## 2. All proper collision layers at once

For each pair `ij`, let

\[
 b_{ij}=e_i+e_j\in\mathbb Q^m.
\]

A collision has the equation

\[
 (b_{ij}-b_{uv})\mathbin\cdot x=0.                \tag{4}
\]

Equal pairs sharing one index would force two witnesses to coincide, so a
configuration of distinct witnesses only uses genuine four-witness
collisions.

Given a witness tuple, intersect all collision hyperplanes (4) that contain
it, and call the resulting rational flat `L`.  Let

\[
 d=\dim L.
\]

This assigns the tuple to its exact collision stratum.  Every equality of
pair-sum forms holding identically on `L` already holds at the tuple and was
included in the intersection, so the generic support on `L` is exactly the
tuple's support.

Every collision row has coordinate sum zero, hence the all-one vector lies
in `L`.  If `L` were contained in a diagonal `x_i=x_j`, it could not contain
the original distinct witness tuple, so the coordinate restrictions

\[
 \ell_i:x\longmapsto x_i\quad(1\le i\le m)
\]

are `m` distinct points of `L^*`.

Set `A={ell_1,...,ell_m}`.  Its affine dimension is exactly

\[
 D=d-1.                                            \tag{5}
\]

To see this, the differences `ell_i-ell_1` all annihilate the all-one
direction.  Conversely, the common kernel in `L` of these differences
consists of vectors with all coordinates equal, hence is precisely the
one-dimensional all-one direction.  The differences therefore have rank
`d-1`.

The number `s` of distinct pair sums on this flat is the restricted sumset
cardinality

\[
 s=|A\mathbin{\dot+}A|,
 \qquad
 A\mathbin{\dot+}A=\{u+v:u,v\in A,\ u\ne v\}.     \tag{6}
\]

Freiman's dimension lemma gives

\[
 |A+A|\ge(D+1)m-\binom{D+1}{2}.                   \tag{7}
\]

Since `A+A` is contained in the union of the restricted sumset and the `m`
doubles `2A`, (6)--(7) imply

\[
 s\ge |A+A|-m
 \ge Dm-\binom{D+1}{2}
 =\frac{D(2m-D-1)}2.                              \tag{8}
\]

For a proper collision flat, `1<=D<=m-2`.  A direct calculation gives

\[
 \begin{aligned}
 &(m-2)\left(\frac{D(2m-D-1)}2-1\right)
       -D(r-2)\\
 &\hspace{35mm}=
 \frac{(m-2-D)(D(m-2)-2)}2\ge0.
 \end{aligned}                                    \tag{9}
\]

It follows that every proper collision type satisfies the uniform ratio

\[
 \boxed{\frac{d-1}{s-1}=\frac D{s-1}\le a_0.}     \tag{10}
\]

There are only finitely many collision flats for fixed `m`.  If the vertices
of `V_N` are retained independently with probability `p=N^(-a)`, a flat of
dimension `d` and support `s` contributes in expectation at most

\[
 O_k(N^d p^s)=o(Np),                              \tag{11}
\]

because `a>a_0` and (10).  Summing over all proper flats preserves the
`o(Np)` bound.  Thus all non-generic support layers can be destroyed by
deleting `o(Np)` sampled vertices.

## 3. Codegrees of the generic layer

Fix `j` distinct target values in a generic edge and assign them to `j`
edges of `K_m`.  There are only `O_k(1)` assignments.  If the chosen graph
has unsigned-incidence rank `rho`, the corresponding linear system for the
`m` witnesses has at most

\[
 O_k(N^{m-\rho})                                   \tag{12}
\]

solutions.  Hence the `j`-codegree of `H_r` is bounded by the maximum of
(12) over the `j`-edge subgraphs of `K_m`.

We need one elementary graph-rank estimate.

**Graph-rank lemma.**  If a simple graph has `j` edges and unsigned-incidence
rank `rho` over the rationals, then

\[
 j\le\binom\rho2+1.                                \tag{13}
\]

For a connected component on `v` vertices, the rank is `v-1` when the
component is bipartite and `v` otherwise.  A non-bipartite component of rank
`t` has at most `binom(t,2)` edges.  A bipartite component of rank `t` has
`t+1` vertices and at most `floor((t+1)^2/4)<=binom(t,2)+1` edges.  On
summing over components, the cross terms `t_i t_j` absorb all but one of the
componentwise `+1` terms, proving (13).

If `rho=m`, the exponent in (12) is zero.  Otherwise `2<=rho<=m-1` for
`j>=2`, and (13) gives

\[
 \frac{m-\rho}{r-j}\le a_0.                       \tag{14}
\]

Indeed, after replacing `j` by its upper bound in (13), the required
cross-multiplied difference factors as

\[
 \begin{aligned}
 &(m-2)\left(r-\binom\rho2-1\right)
       -(m-\rho)(r-2)\\
 &\hspace{32mm}=
 \frac{(\rho-2)((m-2)(m-\rho)-2)}2\ge0.           \tag{15}
 \end{aligned}
\]

Combining (12), (14), and `a>a_0`, for every fixed `2<=j<r` there is an
`eta_j>0` such that

\[
 \Delta_j(H_r)p^{r-j}=O_k(N^{-\eta_j}).            \tag{16}
\]

## 4. Sparse induced codegrees

Let `R` be the binomial sample of `V_N` with retention probability `p`.
Chernoff's inequality gives

\[
 |R|=\Theta(Np)                                    \tag{17}
\]

with high probability.  We also need all codegrees of the induced generic
layer to be bounded constants.

Use the elementary matching-or-star proposition: an `h`-uniform hypergraph
with more than `(hM)^h` edges has a set `B` of size less than `h` whose link
contains a matching of size `M`.  Apply it to the sampled link of every
`ell`-set, with `h=r-ell`.  Thus "too large" here means more than
`((r-ell)M)^(r-ell)` edges.  If this occurs, then for some enlarged core of
size `j`, its original link contains an `M`-matching all of whose
`M(r-j)` petal vertices were sampled.  A union bound is at most

\[
 \sum_{j=\ell}^{r-1}
 O_k(N^j)\left(\Delta_j(H_r)p^{r-j}\right)^M.      \tag{18}
\]

By (16), a sufficiently large fixed `M=M(k)` makes (18) tend to zero,
simultaneously for every `2<=ell<r`.  Thus

\[
 \Delta_\ell(H_r[R])=O_k(1)\qquad(2\le\ell<r)     \tag{19}
\]

with high probability.

The generic layer has `O_k(N^m)` edges.  Markov's inequality therefore also
allows the same sample to satisfy

\[
 e(H_r[R])=O_k(N^m p^r).                           \tag{20}
\]

Together with (11), (17), and (19), all required sampling events occur
simultaneously with positive probability.

Delete one vertex from every sampled proper-layer edge; by (11) this costs
`o(Np)` vertices.  Next delete every remaining vertex whose generic degree
exceeds a sufficiently large constant times

\[
 \mathcal D=N^{m-1}p^{r-1}.                        \tag{21}
\]

Equation (20) shows that the second deletion costs only a sufficiently small
constant multiple of `Np`.  We obtain a set `R_0` with

\[
 |R_0|=\Theta(Np),\qquad
 \Delta_1(H_r[R_0])=O_k(\mathcal D),
 \qquad
 \Delta_j(H_r[R_0])=O_k(1)\ (2\le j<r).           \tag{22}
\]

Since `a<a_*`,

\[
 \mathcal D=N^{m-1-a(r-1)}\longrightarrow\infty. \tag{23}
\]

## 5. Sparse colouring and the independent set

The Cooper--Mubayi theorem (whose `Delta_{r,j}` denotes the maximum
`j`-codegree) says that an `r`-uniform hypergraph with maximum degree at most
`Delta` and suitably smaller higher codegrees has

\[
 \chi=O_r\left((\Delta/\log f)^{1/(r-1)}\right)
\]

when

\[
 \Delta_j\le\Delta^{(r-j)/(r-1)}/f
 \qquad(2\le j<r).
\]

Write `delta` for the attained maximum degree on `R_0`, so
`delta=O_k(mathcal D)`; absorb the fixed implied constant into `mathcal D`.
If `delta<=mathcal D/log mathcal D`, the standard local-lemma colouring bound
`chi=O_r(delta^(1/(r-1)))` is already at least as strong as the bound needed
below.  Otherwise `log delta` is comparable to `log mathcal D`.  In this
second case apply Cooper--Mubayi with `Delta=delta` and
`f=delta^c`, where `0<c<1/(r-1)` is fixed.  The bounded codegrees (22)
satisfy every condition: even for the tightest case `j=r-1`, the right-hand
side grows as `delta^(1/(r-1)-c)`.  Consequently in both cases
`H_r[R_0]` can be coloured with
`O_k((mathcal D/log mathcal D)^(1/(r-1)))` colours, and hence has an
independent colour class `E` of size

\[
 \begin{aligned}
 |E|
 &\gg_k Np
 \left(\frac{\log\mathcal D}{\mathcal D}\right)^{1/(r-1)}\\
 &\asymp_k
 N^{1-\frac{m-1}{r-1}}(\log N)^{1/(r-1)}.         \tag{24}
 \end{aligned}
\]

The power of `p` cancels exactly.  The set `E` is independent in the generic
layer by colouring and in every proper layer by the earlier deletion.

## 6. Return to `g_k`

Let `O_N` be all `N` odd integers in `[1,2N]`, and put

\[
 B=O_N\cup E.
\]

Suppose `k` distinct integer witnesses had all pair sums in `B`.  At most two
witnesses can be even: among three even integers, two have the same residue
modulo four, and their sum is `0 mod 4`, whereas `B` contains only odd
integers and selected even integers congruent to `2 mod 4`.  Hence at least
`m=k-2` witnesses are odd.  All mutual sums among those `m` witnesses are
even, so they lie in `E`, contradicting its independence in all pair-sum
layers.

Therefore `B` is configuration-free and

\[
 g_k(N)>|E|.
\]

Finally,

\[
 r-1=\frac{(k-1)(k-4)}2,
 \qquad
 1-\frac{m-1}{r-1}
 =\frac{(k-2)(k-5)}{(k-1)(k-4)}.
\]

Substitution into (24) proves (1).

## 7. Sources and proof status

- Freiman's dimension lemma in the exact form used in (7) is recorded, for
  example, as equation (1.3) of Y. Jing and A. Mudgal, *Kemperman's
  inequality and Freiman's lemma via few translates*, arXiv:2307.03066.
- The colouring input is Theorem 5 of J. Cooper and D. Mubayi, *Coloring
  sparse hypergraphs*, arXiv:1404.2895.
- The matching-or-star proposition and its use for simultaneous sampled
  codegrees are expanded in the audited `k=7` logarithmic lower-bound note.

The earlier exact rational collision-flat scripts for `m=6,7` remain useful
cross-checks, but the uniform inequality (10) supersedes them.  This theorem
is a lower bound for every fixed `k`; it does not provide the matching upper
bounds required to determine the order of `g_k`.
