# Erdős #148: p-adic descent in the last-denominator residual

Date: 2026-07-22 (Asia/Hong_Kong)

Status: `strict_partial_reduction`; the prime-denominator test case and the
official problem remain open.

This note continues `late_prime_residual_reduction.md`.  In its sole remaining
class

\[
 p\nmid w,qquad p\mid x_3,qquad
 mt_1-P\geq P/p^{133/183},                             \tag{1}
\]

it gives an exact p-adic descent and removes, with the same power saving as
the earlier branches, every solution whose last denominator is not extremely
large.

## 1. The p-bearing denominator has exact valuation one

Write the reduced three-term tail as

\[
 \frac mP=\frac1{t_1}+\frac1{t_2}+\frac1{t_3},
 \qquad t_1<t_2<t_3,qquad (m,P)=1.                    \tag{2}
\]

In the prime-denominator outer problem, (1) has \(v_p(P)=1\) and
\(p\nmid m\).  Let \(e_i=v_p(t_i)\).  By the definition of the relative-gcd
singleton factor \(x_3\), the condition \(p\mid x_3\) is equivalent to

\[
 e_3>\max(e_1,e_2).                                   \tag{3}
\]

Indeed, if \(e_0=\min(e_1,e_2,e_3)\), then the exponent of \(p\) in
\(x_3\) is

\[
 e_3-\min(e_1,e_3)-\min(e_2,e_3)+e_0,
\]

which is positive exactly in (3).

Let \(L=\operatorname{lcm}(t_1,t_2,t_3)\).  Under (3), the summand
\(L/t_3\) is a p-adic unit, while \(L/t_1\) and \(L/t_2\) are divisible by
\(p\).  Thus the numerator of

\[
 \frac{L/t_1+L/t_2+L/t_3}{L}
\]

is not divisible by \(p\).  Reduction of (2) consequently gives
\(v_p(P)=e_3\).  Since \(v_p(P)=1\),

\[
 \boxed{p\nmid t_1t_2,qquad v_p(t_3)=1.}              \tag{4}
\]

This conclusion is stronger than merely knowing that the displayed copy of
\(p\) occurs in \(x_3\).

## 2. Exact descent to a two-term equation

Put

\[
 P=pP_0,qquad t_3=pz.
\]

By (4), \(p\nmid P_0mt_1t_2z\).  Clearing denominators in (2) gives

\[
 m t_1t_2z
 =pP_0z(t_1+t_2)+P_0t_1t_2.                         \tag{5}
\]

In particular,

\[
 \boxed{mz\equiv P_0\pmod p}.                         \tag{6}
\]

Hence

\[
 \ell:=\frac{mz-P_0}{p}
\]

is a positive integer, and (5) becomes the exact two-term equation

\[
 \boxed{\frac{\ell}{P_0z}=\frac1{t_1}+\frac1{t_2}.}   \tag{7}
\]

For fixed \(z\), both \(\ell\) and the fraction in (7) are fixed.  The
standard factorisation

\[
 (\ell t_1-P_0z)(\ell t_2-P_0z)=(P_0z)^2             \tag{8}
\]

therefore leaves only \(X^\varepsilon\) possible pairs \((t_1,t_2)\), as
long as \(z\) is of polynomial size in the ambient parameter \(X=p^2\).

The second binary slack also simplifies.  If

\[
 s=mt_1-P,qquad r=st_2-Pt_1,
\]

then \(r>0\), and (2) gives

\[
 \boxed{rz=P_0t_1t_2.}                                \tag{9}
\]

Substitution of the relative-gcd formulae yields the further exact identity

\[
 \boxed{
 r=x_1^2x_2^2h_{12}^3h_{13}h_{23}h_{123}^2
     d\,y_{12}^2.}                                    \tag{10}
\]

Thus \(r\) is p-free and, importantly, is independent of
\(x_3,y_{13},y_{23}\).  Equations (6), (9), and (10) give a concrete
divisor-in-a-residue-class interface for the remaining average problem.

## 3. A balanced small-\(z\) power saving

At the critical shell,

\[
 R=P/m=p^{108/61},qquad D=R^{1/3}=p^{36/61}.          \tag{11}
\]

Fix any \(0<\kappa<2\), and restrict (1) further by

\[
 z\leq pD^{2-\kappa}.                                 \tag{12}
\]

For each fixed outer pair \((m,P)\), congruence (6) puts \(z\) in one
nonzero residue class modulo \(p\).  The number of possible values in (12)
is therefore at most

\[
 1+\frac{pD^{2-\kappa}}p=1+D^{2-\kappa}.              \tag{13}
\]

For every such \(z\), (8) gives only \(X^\varepsilon\) completions.  Hence
the whole subcase (12), even before imposing the central-\(d\) restriction,
has pointwise count

\[
 \ll_\varepsilon X^\varepsilon(1+D^{2-\kappa}).       \tag{14}
\]

This saves \(D^\kappa\) against the critical \(D^2\) cost.

The previous first-slack split saved \(p^{25/183}\).  Taking

\[
 \kappa=\frac{25}{108}
\]

balances (14) with exactly the same saving, because

\[
 D^{25/108}=p^{25/183}.                               \tag{15}
\]

Consequently all previously handled branches and the new range

\[
 z\leq pD^{191/108}
\]

save \(p^{25/183}\), up to \(X^\varepsilon\).  The unique remaining class
in the prime-denominator critical shell is now

\[
 \boxed{
 p\nmid w,quad p\mid x_3,quad
 mt_1-P\geq P/p^{133/183},quad
 z=\frac{t_3}{p}>pD^{191/108}.}                       \tag{16}
\]

Equivalently, (16) forces

\[
 t_3>p^2D^{191/108}.                                  \tag{17}
\]

This is a strict refinement of the earlier residual (23); it does not yet
bound its large-\(z\) tail.

## 4. What is still needed

Equations (6) and (9) say that \(z\) is simultaneously

* a divisor of \(P_0t_1t_2\), and
* a prescribed nonzero residue modulo the large prime \(p\).

A divisor bound alone ignores the second condition and cannot sum the
large-\(z\) tail in (16).  A viable next target is therefore an averaged
divisor-in-progressions estimate for the structured products
\(P_0t_1t_2\), with (10) retaining the central variable
\(d\asymp D\).  Any fixed power saving over the trivial \(D^2\) count on
that tail would finish the prime-denominator critical test case.

## 5. Finite adversarial replay

`probe_x3_padic_descent.py` checks (4), (6)--(10), and the balanced cutoff
on every one of the 1,559 residual triples in the existing \(p=17\) test
box.  It is a falsifier only.  A one-core replay used about 7.3 seconds and
12.4 MiB RSS and returned `status=PASS`.

The \(p=17\) sample has \(35\leq z\leq31,370,220\) and
\(4\leq r\leq15,362,160\).  Of its 1,559 residual triples, 294 lie below
the balanced cutoff and 1,265 remain above it.  A separate invocation with
\(p=19\) checked 1,306 residual triples (273 below and 1,033 above the
cutoff), again with `status=PASS`.  The wide spread confirms that the
unresolved large-\(z\) tail cannot be discarded on numerical size grounds.

## 6. Adversarial boundary

- The congruence (6) alone gives a saving only after an upper cutoff for
  \(z\); it does not make arbitrary divisors equidistributed modulo \(p\).
- The divisor bound following (8) is applied with \(z\) fixed.  Summing it
  beyond (12) without paying the number of residue-class representatives
  would erase the saving.
- The unique-maximum argument in Section 1 uses that \(m/P\) is reduced and
  that \(v_p(P)=1\).  It is specific to the prime-denominator branch
  \(p\nmid w\), not a uniform statement for composite original
  denominators.
- The finite scripts test identities and boundary classifications only;
  neither run is used to justify the asymptotic count (14).
- Result (16) is still a residual class, not a proof of a new global
  exponent for #148.
