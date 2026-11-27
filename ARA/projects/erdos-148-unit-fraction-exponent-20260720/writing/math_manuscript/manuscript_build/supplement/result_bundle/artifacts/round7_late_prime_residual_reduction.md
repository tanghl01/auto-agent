# Erdős #148: a large-prime split of the critical BE window

Date: 2026-07-21 (Asia/Hong_Kong)

Status: `strict_partial_reduction`; no new global exponent is claimed.

## 1. Purpose and notation

The round-5 bottleneck is the central Browning--Elsholtz shell

\[
 U=X^{10/61},\quad V=X^{58/61},\quad
 R=X^{54/61},\quad D=R^{1/3}=X^{18/61},               \tag{1}
\]

where the pointwise cost is \(D^2\), there are \(O(V)\) legal outer
\((u,v)\)-pairs, and the resulting exponent is \(VD^2=X^{94/61}\).

This note treats the prime-denominator test case from the precise round-5
target.  Write the original denominator as \(n=p\), with \(p\) prime, so
\(X=p^2\).  Put

\[
 N=p(p+u),\qquad w=\frac{N+v}{u},\qquad B=Nw.           \tag{2}
\]

After reducing \(v/B=m/P\), the ratio \(P/m=B/v=R\) is unchanged.  In the
relative-gcd parametrisation,

\[
 P=x_1x_2x_3h_{12}h_{13}h_{23}h_{123},                 \tag{3}
\]

and

\[
 m d y_{12}y_{13}y_{23}
 =x_1x_2h_{12}y_{12}+x_1x_3h_{13}y_{13}
  +x_2x_3h_{23}y_{23}.                                 \tag{4}
\]

The new conclusion is that all but one sharply described class of the central
window already have a fixed power saving.  The untouched class has the unique
surviving large prime \(p\) allocated only to the largest tail denominator,
and has a large first-tail slack.

## 2. Exact outer recovery identity

Let

\[
 L=d y_{12}y_{13}y_{23},\qquad
 Q=x_1x_2h_{12}y_{12}+x_1x_3h_{13}y_{13}
   +x_2x_3h_{23}y_{23}.
\]

Then (4) says \(Q=mL\).  Write

\[
 g=(v,B),\qquad v=gm,\qquad B=gP.
\]

The outer congruence is

\[
 v\equiv-p^2\pmod u,
\]

and hence it has the exact inner-variable form

\[
 uL\mid p^2L+gQ.                                       \tag{5}
\]

Moreover \(B=gP\) gives

\[
 p^2u^2-(gP-2p^3-pgm)u+p^2(p^2+gm)=0.                 \tag{6}
\]

Thus fixed \((g,P,Q,L)\) recover at most two outer values of \(u\).  This does
not by itself improve the exponent: freeing \(P\) replaces the thin
\(O(V)\)-point outer family by as many as \(O(B\log^6 B)\) seven-factor
tuples.  Since \(B/V=R\), naive inversion loses \(R\), more than the whole
\(D^2=R^{2/3}\) one hoped to save.  Equations (5)--(6) are therefore a valid
incidence interface, not a stand-alone counting proof.

## 3. The subfamily \(p\mid w\) is harmless

In (1), \(u<p\) for sufficiently large \(p\), so \((u,p)=1\).  Since
\(N\equiv0\pmod p\), (2) gives

\[
 p\mid w\quad\Longleftrightarrow\quad p\mid v.          \tag{7}
\]

For a fixed \(u\asymp U\), the conditions

\[
 v\equiv-N\pmod u,qquad v\equiv0\pmod p
\]

pick one residue class modulo \(up\).  Therefore the number of outer pairs
with \(p\mid w\) is

\[
 \ll\sum_{u\asymp U}\left(1+\frac{V}{up}\right)
 \ll U+\frac Vp.                                       \tag{8}
\]

The general central-shell bound \(F_D\ll X^\epsilon D^2\) consequently gives

\[
 \sum_{\substack{u,v\\p\mid w}}F_D(v,B)
 \ll X^\epsilon (U+V/p)D^2.                            \tag{9}
\]

Both terms have a fixed power saving over \(VD^2\); the larger has exponent

\[
 94/61-1/2=127/122<94/61.                              \tag{10}
\]

## 4. Large prime on the smallest-denominator side

Now suppose \(p\nmid w\).  From (2), \(p\nmid v\), while
\(v_p(B)=1\).  Thus the reduced denominator \(P\) also contains \(p\)
exactly once.  By (3), that copy of \(p\) occurs in exactly one of the seven
displayed factors.

Let

\[
 S_1=x_1h_{12}h_{13}h_{123}.
\]

The smallest tail denominator is

\[
 t_1=S_1d y_{12}y_{13}\leq3P/m=3R.                    \tag{11}
\]

Consider the allocation subcase \(p\mid S_1\), namely the copy of \(p\) in
\(P\) lies in one of

\[
 x_1, h_{12}, h_{13}, h_{123}.                       \tag{12}
\]

After exchanging indices 2 and 3 if necessary, take
\(y_{12}\leq y_{13}\).  For \(D\leq d<2D\), (11) yields

\[
 y_{12}^2\leq y_{12}y_{13}
 \leq\frac{3R}{S_1D}
 \leq\frac{3R}{pD}.                                    \tag{13}
\]

The divisor-factorisation step in Browning--Elsholtz Lemma 2 says that after
fixing the base factors, \(d\), and \(y_{12}\), the remaining two \(y\)'s
have only \(P^{o(1)}\) choices.  Summing (13) therefore gives the refined
subcase estimate

\[
 F_D^{(p\mid S_1)}(m,P)
 \ll_\epsilon P^\epsilon D
 \left(1+\sqrt{\frac{R}{pD}}\right).                    \tag{14}
\]

At the central scale \(D=R^{1/3}\), the nontrivial term is

\[
 \ll_\epsilon P^\epsilon\frac{D^2}{\sqrt p}.            \tag{15}
\]

Since \(p=X^{1/2}\), summing (15) over all \(O(V)\) outer pairs saves
\(X^{1/4}\):

\[
 \sum_{u,v}F_D^{(p\mid S_1)}(m,P)
 \ll X^\epsilon VD^2X^{-1/4}.                          \tag{16}
\]

This is a genuine power saving, not a relabelling of the local
\((d,y_{12})\) cost.

## 5. A slack split solves two of the three late allocations

Define the positive first-tail slack

\[
 s=mt_1-P.
\]

After choosing \(t_1\), the remaining equation is

\[
 \frac{s}{Pt_1}=\frac1{t_2}+\frac1{t_3},
\]

with exact factorisation

\[
 (st_2-Pt_1)(st_3-Pt_1)=(Pt_1)^2.                      \tag{17}
\]

Consequently, each fixed \(t_1\) has only \(X^\epsilon\) completions.

Let \(0<\alpha<1\).  The number of \(t_1\)'s with
\(0<s<P/p^\alpha\) is at most

\[
 1+\frac{P}{mp^\alpha}=1+\frac{R}{p^\alpha}.
\]

Thus, for every allocation of \(p\), the small-slack contribution per outer
pair is

\[
 \ll X^\epsilon\left(1+\frac{R}{p^\alpha}\right).       \tag{18}
\]

Suppose next that \(s\geq P/p^\alpha\).  Since \(t_1\leq3R\),

\[
 t_2\leq\frac{2Pt_1}{s}\leq6Rp^\alpha.                 \tag{19}
\]

If the copy of \(p\) in (3) lies in \(x_2\) or \(h_{23}\), then

\[
 p\mid S_2:=x_2h_{12}h_{23}h_{123},
 \qquad t_2=S_2d y_{12}y_{23}.
\]

Equations (19) and \(d\geq D\) give

\[
 y_{12}y_{23}\leq 6D^2p^{\alpha-1}.                    \tag{20}
\]

Fix the smaller of \(y_{12},y_{23}\).  The same algebraic factorisation used
in BE Lemma 2 (cyclically permuted when the smaller variable is
\(y_{23}\)) leaves only \(P^\epsilon\) choices for the other two \(y\)'s.
Hence the large-slack contribution of these two allocations is

\[
 \ll X^\epsilon D^2p^{-(1-\alpha)/2}.                  \tag{21}
\]

In terms of \(p\), \(R=p^{108/61}\) and \(D^2=p^{72/61}\).  Balancing the
saving in (18) against that in (21) means

\[
 \alpha-\frac{36}{61}=\frac{1-\alpha}{2},
 \qquad \alpha=\frac{133}{183}.
\]

Both pieces then save

\[
 p^{25/183}=X^{25/366}                                  \tag{22}
\]

against the central pointwise cost \(D^2\).  Thus the \(x_2\) and
\(h_{23}\) allocations are also harmless after the slack split.

## 6. Exact remaining obstruction

Equations (9), (16), and (18)--(22) leave only

\[
 \boxed{
 p\nmid w,\qquad
 p\mid x_3,\qquad
 mt_1-P\geq P/p^{133/183}.
 }                                                       \tag{23}
\]

In (23), the copy of the large prime supported by the reduced denominator is
attached only to the largest denominator.  Bounds for \(t_1\) and \(t_2\)
therefore cannot insert \(p\) into the product of relative-gcd variables
being enumerated.

Consequently, the next incidence target is strictly narrower than round 5:
prove a \(D^\delta\) average saving only for (23).  A possible next split is
by the second binary slack

\[
 r=(mt_1-P)t_2-Pt_1,
\]

for which \(t_3=Pt_1t_2/r\).  A mere divisor bound does not make small
\(r\) sparse, so a second genuinely averaged input is still needed.

## 7. Finite adversarial replay

`probe_late_prime_residual.py` reconstructs every strict triple in the
round-5 \(p=17\) box and checks (3), (4), and (13).  It returned

```text
outer pairs: p|w = 11, p∤w = 161
strict triples checked = 71634
central smallest-side triples = 3680
central late-side triples = 13729
central exact residual (23) triples = 1559
status = PASS
```

The late side is the majority in this small box, so the successive residual
cannot be dismissed as a negligible symmetry case.  The computation is only
a falsifier for the case split; the displayed estimates above are the proofs.

Reproduction:

```bash
ulimit -v 4194304
taskset -c 1 nice -n 10 env OMP_NUM_THREADS=1 \
  OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
  python3 artifacts/erdos_campaign_20260721_round7_q2_gate_10h/work/148/probe_late_prime_residual.py
```

Observed wall time was 7.77 seconds and peak RSS was 11,648 KiB on one
pinned CPU.

## 8. Claim boundary

- The prime test case is a strict subproblem of the uniform estimate needed
  for the full five-term bound; it is not by itself enough to improve
  \(F(k)\).
- All central-window classes except (23) now have proved power savings in the
  prime-denominator test case.
- The largest-denominator, large-slack class (23) remains open.
- Thus this round advances the structural reduction but does not change the
  currently audited exponent \(94/61\), nor the corresponding bound for the
  official problem.
