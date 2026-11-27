# Submission audit: disjoint three-term relative-gcd refinement

Date: 2026-07-22 (Asia/Hong_Kong)

Status: exact symbolic correction and finite falsification aid. This note does
not change the global exponents `94/61` or `47/244`.

## 1. The overlap in the printed prescription

For a reduced representation

\[
\frac mP=\frac1{t_1}+\frac1{t_2}+\frac1{t_3},
\]

write the usual relative-gcd factors

\[
t_1=x_1x_{12}x_{13}x_{123},\quad
t_2=x_2x_{12}x_{23}x_{123},\quad
t_3=x_3x_{13}x_{23}x_{123}.
\]

The display following equation (5) of Browning--Elsholtz (2011) assigns
both `h_ij` and `h_123` by separate gcds with
`H=P/(x_1 x_2 x_3)`. These gcds need not be disjoint. The valid strict
representation

\[
\frac56=\frac12+\frac14+\frac1{12}
\]

has

\[
x_{123}=2,\quad x_{23}=2,\quad x_1=x_2=1,\quad x_3=3,\quad H=2.
\]

The two separate gcds therefore give `h_23=h_123=2`, and the displayed
product for `P` becomes 12 instead of 6. This is a concrete overlap, not an
indexing convention.

## 2. Disjoint definition and integrality

The manuscript uses

\[
h_{ij}=(H,x_{ij}),\qquad
h_{123}=\frac{H}{h_{12}h_{13}h_{23}},\qquad
y_{ij}=\frac{x_{ij}}{h_{ij}},\qquad
d=\frac{x_{123}}{h_{123}}.
\]

The pair factors `x_12,x_13,x_23` are pairwise coprime, so the product of
the three pair gcds divides `H`. It remains to show `h_123|x_123`.

After cancelling `x_1x_2x_3`, the cleared equation is

\[
m x_{12}x_{13}x_{23}x_{123}
=H(x_1x_2x_{12}+x_1x_3x_{13}+x_2x_3x_{23}).
\]

Fix a prime `q|H`, let `e=nu_q(H)`, `c=nu_q(x_123)`, and let
`a=nu_q(x_12 x_13 x_23)`. At most one pair factor contributes to `a`.
Since `(m,P)=1`, valuation of the cleared equation gives

\[
a+c=e+b
\]

for some `b>=0`. The exponent of `q` in `h_123` is
`e-min(e,a)`. It is zero when `a>e`; when `a<=e`, it is at most
`c=e+b-a`. Hence `h_123|x_123` prime by prime.

The definitions now give the exact identities

\[
P=x_1x_2x_3h_{12}h_{13}h_{23}h_{123},
\]

\[
mdy_{12}y_{13}y_{23}
=x_1x_2h_{12}y_{12}+x_1x_3h_{13}y_{13}
 +x_2x_3h_{23}y_{23},
\]

and the three denominator formulae used in the critical-window and prime
sections. No coprimality between `d` and the `h_ij` is asserted; the same
example already shows why such an assertion would be false.

## 3. Shell bounds under the corrected convention

The product for `P` leaves only `P^epsilon` choices for the seven base
factors. The least denominator satisfies `t_1<=3P/m=3R`; in a shell
`D<=d<2D`, this gives

\[
y_{12}y_{13}\ll R/D.
\]

For fixed base factors and `(y_12,y_13)`, the linear relation implies that
`y_23` divides a fixed positive integer, and then determines `d`. Summing
factor pairs gives

\[
F_D\ll P^\epsilon R/D.
\]

For the second estimate, suppose `y_12<=y_13`. Then
`y_12<<sqrt(R/D)`. After fixing the base factors, `d`, and `y_12`, the
other two variables are completed by

\[
(mdy_{12}y_{13}-x_2x_3h_{23})
(mdy_{12}y_{23}-x_1x_3h_{13})
=x_1x_2(md h_{12}y_{12}^2+x_3^2h_{13}h_{23}),
\]

so the divisor bound gives

\[
F_D\ll P^\epsilon\sqrt{RD}.
\]

Thus the corrected shell parameter satisfies the same two estimates used
for central localization, now with a self-contained proof.

## 4. Finite replay

`round5_verify_critical_window.py` now explicitly checks the overlap example,
uses the disjoint definition on every enumerated three-term tail, and asserts
the product and linear identities. The finite box remains a falsifier only;
the asymptotic shell bounds are justified by the symbolic argument above and
in the manuscript.
