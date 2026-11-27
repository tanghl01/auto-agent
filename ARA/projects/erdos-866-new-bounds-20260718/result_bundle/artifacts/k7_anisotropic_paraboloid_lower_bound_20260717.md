# Erdős #866: an anisotropic-paraboloid obstruction for `k=7`

Date: 2026-07-17

## 0. Main result

There is an absolute constant `c>0` such that, for all sufficiently large
`N`,

\[
  g_7(N)\ge cN^{2/3}.                                      \tag{1}
\]

More precisely, for every odd prime `q` and every `N` with `8q^3<=N`, one
can construct a set

\[
  A\subseteq[1,2N],\qquad |A|=N+q^2,                       \tag{2}
\]

which does not contain the pair sums of seven distinct integers.  Bertrand's
postulate then gives (1), for instance with `c=1/16` after increasing the
lower cutoff on `N`.

This changes the candidate critical exponent for `k=7`.  In particular,

\[
 N^{2/3}\ll g_7(N)\ll N^{7/8},                             \tag{3}
\]

and the earlier random-hypergraph lower bound
`N^(5/9)(log N)^(1/9)` is no longer the leading lower term.

The construction also disproves the log-corrected `BAL5` proposal.  It gives
sets `T subset [1,X]` with

\[
 |T|\asymp X^{2/3},\qquad \Lambda(T)=0.                    \tag{4}
\]

Thus no fixed positive constants `c,C` can make

\[
 24\Lambda(T)\ge c\frac{|T|^{10}}{X^5}-C|T|\log X          \tag{5}
\]

hold for all `T`: along this family the main term has order `q^5`, while the
proposed error has order only `q^2 log q`.

## 1. The finite-field connection set

Let `q` be an odd prime.  Choose a nonsquare `nu in F_q` and put

\[
 V=\mathbb F_q^2,
 \qquad
 Q(x,y)=x^2-\nu y^2.                                      \tag{6}
\]

Its polar form is

\[
 B((x,y),(x',y'))=xx'-\nu yy',                             \tag{7}
\]

so

\[
 Q(u+v)=Q(u)+Q(v)+2B(u,v).                                 \tag{8}
\]

The choice of `nu` makes `Q` anisotropic:

\[
 Q(u)=0\quad\Longrightarrow\quad u=0.                     \tag{9}
\]

Indeed, if `y!=0`, equation `x^2=nu y^2` would make `nu` a square; if
`y=0`, then `x=0`.  In particular `B` is nondegenerate.

In the additive group

\[
 G=V\times\mathbb F_q\cong\mathbb F_q^3                 \tag{10}
\]

define the paraboloid

\[
 P=\{(u,Q(u)):u\in V\}.                                   \tag{11}
\]

Plainly `|P|=q^2` and `|G|=q^3`.

## 2. The paraboloid Cayley-sum graph is `K_5`-free

### Lemma 2.1 (four equi-inner-product vectors)

There do not exist four distinct nonzero vectors
`v_1,v_2,v_3,v_4 in V` and a scalar `lambda` such that

\[
 B(v_i,v_j)=\lambda\qquad(i\ne j).                         \tag{12}
\]

#### Proof

Suppose first that some pair, say `v_1,v_2`, is linearly independent.  A
vector `v` satisfying

\[
 B(v_1,v)=B(v_2,v)=\lambda                                \tag{13}
\]

is unique, because `B` is nondegenerate and `v_1,v_2` form a basis.  Both
`v_3` and `v_4` satisfy (13), so `v_3=v_4`, a contradiction.

It remains that every pair is linearly dependent.  All four vectors are
therefore nonzero multiples `v_i=t_i v_1`.  Comparing

\[
 B(v_1,v_2)=t_2Q(v_1),\qquad
 B(v_1,v_3)=t_3Q(v_1)                                    \tag{14}
\]

and using anisotropy, hence `Q(v_1)!=0`, gives `t_2=t_3`.
This again contradicts distinctness.  ∎

### Lemma 2.2 (no five group witnesses)

There are no five distinct elements

\[
 X_i=(a_i,b_i)\in G\qquad(1\le i\le5)                    \tag{15}
\]

such that

\[
 X_i+X_j\in P\qquad(1\le i<j\le5).                       \tag{16}
\]

#### Proof

Condition (16) says

\[
 b_i+b_j=Q(a_i+a_j).                                      \tag{17}
\]

Set

\[
 c_i=b_i-Q(a_i).
\]

By (8),

\[
 c_i+c_j=2B(a_i,a_j).                                     \tag{18}
\]

Normalize at the first witness by defining

\[
 u_i=a_i-a_1,
 \qquad
 e_i=c_i-2B(a_i,a_1)+Q(a_1).                              \tag{19}
\]

Then the map `(a_i,b_i) -> (u_i,e_i)` is injective and (18) becomes

\[
 e_i+e_j=2B(u_i,u_j).                                     \tag{20}
\]

Since `u_1=0`, equation (20) gives

\[
 e_j=-e_1\qquad(2\le j\le5).                             \tag{21}
\]

Consequently

\[
 B(u_j,u_k)=-e_1=:\lambda
 \qquad(2\le j<k\le5).                                  \tag{22}
\]

The four vectors `u_2,u_3,u_4,u_5` are pairwise distinct: their associated
`e`-coordinates are all equal, while the normalized pairs `(u_i,e_i)` are
distinct.  They are also nonzero.  If, say, `u_j=0`, then (22), applied with
some other `k`, gives `lambda=0`, hence `e_1=e_j=0`; this would make
`(u_j,e_j)=(u_1,e_1)`, contrary to injectivity.

Thus (22) contradicts Lemma 2.1.  ∎

### Proposition 2.3 (exact collision structure and homomorphism count)

Although `P` has no injective five-clique, it has degenerate five-clique
homomorphisms.  Every such ordered homomorphism has exactly one repeated
value block, and its equality partition is one of

\[
 5,\qquad4+1,\qquad3+1+1.                               \tag{22a}
\]

Moreover,

\[
 H_5(P)=q^2\bigl[1+5(q^2-1)+10(q^2-1)(q-1)\bigr].       \tag{22b}
\]

#### Proof

Suppose a value `A=(a,b)` occurs at least twice.  Its loop condition gives

\[
 2A\in P\quad\Longrightarrow\quad b=2Q(a).              \tag{22c}
\]

There cannot be a second distinct repeated value `A'=(a',b')`.  Indeed, its
loop condition gives `b'=2Q(a')`, while `A+A' in P` gives

\[
 Q(a)+Q(a')=2B(a,a'),
\]

or `Q(a-a')=0`.  Anisotropy forces `a=a'` and hence `A=A'`.

Write every remaining singleton as `Y=(a+u,d)`.  The condition `A+Y in P`
uniquely determines

\[
 d=Q(2a+u)-2Q(a),                                       \tag{22d}
\]

and `Y!=A` is equivalent to `u!=0`.  For two singleton differences `u,v`,
substitution of (22d) into `Y+Z in P` reduces exactly to

\[
 B(u,v)=0.                                               \tag{22e}
\]

There are at most two pairwise orthogonal nonzero vectors in this
two-dimensional anisotropic space.  Hence the repeated block has size at
least three, proving (22a).

It remains to count.  There are `q^2` choices for `a`, hence for the repeated
value `A` in (22c).

* Type `5` contributes `q^2` tuples.
* For type `4+1`, choose the singleton position in `5` ways and its nonzero
  difference `u` in `q^2-1` ways.  This contributes
  `5q^2(q^2-1)`.
* For type `3+1+1`, choose the repeated positions in `binom(5,3)=10` ways,
  then an ordered nonzero `u` in `q^2-1` ways and a nonzero
  `v in u^perp` in `q-1` ways.  Anisotropy makes `u,v` automatically
  distinct.  This contributes `10q^2(q^2-1)(q-1)`.

Adding the three contributions proves (22b).  ∎

Thus the obstruction is not homomorphism-free: it converts every five-point
homomorphism into a highly structured triple-or-larger vertex collision.  In
particular `H_5(P) asymp q^5`, the same order as the random main term
`|P|^10/|G|^5=q^5`.  Any sharp upper argument must distinguish injective
configurations from precisely this rank-two collision mass.

## 3. A carry-free affine encoding into odd integers

Represent every field element by its integer representative in
`{0,1,...,q-1}`.  Put

\[
 \beta=2q,
 \qquad
 \iota(a,b,c)=a+\beta b+\beta^2c.                         \tag{23}
\]

The only Freiman property needed below is the forward implication

\[
 \iota(p_1)+\iota(p_2)=\iota(p_3)+\iota(p_4)
 \quad\Longrightarrow\quad
 p_1+p_2=p_3+p_4\quad\hbox{in }G.                         \tag{24}
\]

To verify it, each coordinate sum lies in `[0,2q-2]`, which is strictly
smaller than the base `beta=2q`.  Hence equality of the encoded sums has no
carry ambiguity and implies equality of all three coordinate sums over the
integers, and therefore modulo `q`.

Now define

\[
 T_q=\{2\iota(p)+1:p\in P\}.                            \tag{25}
\]

Then every element of `T_q` is odd,

\[
 |T_q|=q^2,                                               \tag{26}
\]

and

\[
 T_q\subseteq[1,L_q],
 \qquad
 L_q\le2(q-1)(1+2q+4q^2)+1<8q^3.                         \tag{27}
\]

### Lemma 3.1 (both affine five-point modes are absent)

For either fixed `epsilon=0` or `epsilon=1`, there are no five distinct
integers `z_1,...,z_5` such that

\[
 z_i+z_j+\epsilon\in T_q
 \qquad(1\le i<j\le5).                                  \tag{28}
\]

#### Proof

Suppose (28) holds, write

\[
 t_{ij}=z_i+z_j+\epsilon=2\iota(p_{ij})+1,
 \qquad p_{ij}\in P.                                    \tag{29}
\]

For four distinct indices, the edge labels obey all matching identities,
for example

\[
 t_{ij}+t_{k\ell}=t_{ik}+t_{j\ell}.                      \tag{30}
\]

The affine constants in (29) cancel from (30).  Property (24) therefore
gives

\[
 p_{ij}+p_{k\ell}=p_{ik}+p_{j\ell}                       \tag{31}
\]

in `G`, and likewise for the third matching of the same four indices.

Because multiplication by `2` is invertible in `G`, the matching identities
(31) are sufficient for the complete edge-label array to have the form

\[
 p_{ij}=Y_i+Y_j\qquad(1\le i<j\le5)                       \tag{32}
\]

for some `Y_1,...,Y_5 in G`.  For completeness, one may set

\[
 2Y_1=p_{12}+p_{13}-p_{23},
 \qquad
 Y_i=p_{1i}-Y_1\quad(i\ge2),                              \tag{33}
\]

and use (31) to check (32).

Here is the check without suppressing a consistency step.  The definition
immediately gives (32) on the four edges incident with vertex `1`, and the
formula for `2Y_1` gives it on edge `23`.  For `i>=4`, the three matching
identities on `{1,2,3,i}` give it on edges `2i` and `3i`.  Finally, for
`i,j>=4`, the matching identities on `{1,2,i,j}` give it on edge `ij`.

The `Y_i` are distinct.  If `Y_i=Y_j`, choose
`k notin {i,j}`.  Then `p_{ik}=p_{jk}`.  Since `iota` is injective,
`t_{ik}=t_{jk}`, and (29) gives `z_i=z_j`, a contradiction.

Thus (32) is a five-clique in the Cayley-sum graph generated by `P`,
contradicting Lemma 2.2.  ∎

The proof actually works for every common integer shift `epsilon`; only the
two values in Lemma 3.1 are needed here.

### Corollary 3.2 (the BAL5 injective count vanishes)

In the BAL5 normalization, `24 Lambda(T)` is the number of ordered, pairwise
distinct five-tuples `(x_1,...,x_5)` lying either all in `Z` or all in
`Z+1/2`, with every `x_i+x_j` in `T`.  This is the usual bijection with an
ordered `K_4` in one of the graphs `G_t(T)`: choose `x_1` as the root, put
`t=2x_1` and `a_i=x_1+x_i` for `i>=2`; the inverse is
`x_1=t/2`, `x_i=a_i-t/2`.

For `T=T_q`, an integral tuple is exactly the forbidden `epsilon=0` case of
Lemma 3.1.  A half-integral tuple can be written `x_i=z_i+1/2`, and is exactly
the forbidden `epsilon=1` case.  Hence

\[
 \Lambda(T_q)=0.                                         \tag{33a}
\]

## 4. Return to `g_7`

Fix `N` with `8q^3<=N` and put

\[
 \mathcal O_N=\{1,3,5,\ldots,2N-1\},
 \qquad
 A=\mathcal O_N\cup 2T_q.                                \tag{34}
\]

The two pieces are disjoint, `|O_N|=N`, and (27) gives
`2T_q subset [1,2N]`.  Therefore

\[
 |A|=N+q^2.                                               \tag{35}
\]

Moreover, every even member of `A` is congruent to `2 mod 4`.

Suppose seven distinct integers `b_1,...,b_7` had all pair sums in `A`.
There can be at most two even `b_i`: among any three even integers, two have
the same residue modulo `4`, and their sum is divisible by `4`, whereas `A`
has no multiple of `4`.  Hence at least five of the `b_i` are odd.  Select
five and write them as

\[
 b_i=2z_i+1.
\]

Their pair sums are even and therefore belong to `2T_q`.  Dividing by `2`
gives

\[
 z_i+z_j+1\in T_q\qquad(1\le i<j\le5),                   \tag{36}
\]

contradicting Lemma 3.1.  Thus (34) has no seven-witness configuration, and
(2) follows.

Finally, for sufficiently large `N`, put

\[
 x=(N/64)^{1/3},\qquad n=\lfloor x\rfloor.
\]

Bertrand's postulate supplies a prime `q` with `n<q<2n`.  For large `N`
this prime is odd.  Since `q` is an integer, `q>floor(x)` implies `q>x`,
while `q<2n<=2x=(N/8)^(1/3)`.  Consequently `8q^3<N` and

\[
 q^2> (N/64)^{2/3}=\frac1{16}N^{2/3}.                    \tag{37}
\]

This proves (1).

## 5. Consequences for the proof programme

1. The exponent `5/9` is the generic sparse-hypergraph scale, but it is not
   the deterministic extremal exponent.  A codimension-one algebraic surface
   already gives exponent `2/3`.
2. Both the original `O(M)` BAL5 error and its `O(M log X)` repair are false.
   The failure is structural, not a missing logarithm.
3. The first plausible matching target is now `g_7(N)=Theta(N^(2/3))`, though
   the construction alone does not prove that this is the final order.
4. Witness-number monotonicity immediately also gives
   `g_8(N) >> N^(2/3)`.  For `k>=9`, the uniform logarithmic construction may
   be stronger; the best lower bounds should be taken pointwise.
5. The remaining upper-bound task is to reduce `7/8` toward `2/3`, while
   allowing precisely these anisotropic-paraboloid obstructions.  Any valid
   supersaturation theorem must have an algebraic-structure alternative;
   a universal random-main-term inequality cannot be correct.
