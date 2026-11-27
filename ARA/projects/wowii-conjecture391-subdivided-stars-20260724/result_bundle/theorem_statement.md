# Main theorems

## Unbounded error on bounded-degree caterpillars

For \(m\ge2\), let \(B_m\) be obtained from an \(m\)-vertex path by
subdividing every path edge once and attaching two leaves to every original
path vertex.  Then \(B_m\) is a bipartite caterpillar of maximum degree at
most four, with \(\Delta(B_2)=3\) and \(\Delta(B_m)=4\) for \(m\ge3\), and
\[
\gamma_2(B_m)=3m-1,\qquad
\rho(B_m)=2m-1,\qquad
\mu(B_m[D_2])=|E(B_m[D_{\ge3}])|=0,\qquad
\mu(B_m)=m.
\]
The conjectured right-hand side is \(2m\), so the violation gap is \(m-1\)
and is unbounded.  Meanwhile
\(\gamma_2(B_m)=\rho(B_m)+\mu(B_m)\), so the published global matching
bound is sharp throughout the family.

## Complete radius-two tree classification

For positive integers \(a,b\), let \(S_{a,b}\) be the double star obtained by
joining the centers of \(K_{1,a}\) and \(K_{1,b}\).  A tree of order greater
than two and diameter at most three violates WOWII Conjecture 391 exactly
when it is \(S_{1,b}\) for some \(b\ge2\), up to symmetry.

Every diameter-four tree has a unique centered representation
\(T(q;a_1,\ldots,a_k)\), where the center has \(q\ge0\) direct leaves and
\(k\ge2\) support neighbors, and support \(i\) has \(a_i\ge1\) leaves.  Put
\[
t=|\{i:a_i=1\}|,\qquad d=q+k.
\]
Then \(T(q;a_1,\ldots,a_k)\) violates WOWII Conjecture 391 if and only if
one of the following holds:

1. \(d=2\) and \(t=0\);
2. \(d\ge3\), \(t\ge1\), and \(q+t\ge2\).

Every violation has gap one.  These statements completely classify all trees
of radius at most two.

## The subdivided-star subfamily

For each integer \(r\ge3\), let \(H_r\) be obtained from \(K_{1,r}\) by
subdividing one edge once.  Then
\[
\gamma_2(H_r)=r+1,\qquad
\rho(H_r)=r-1,\qquad
\mu(H_r[D_2(H_r)])=0,\qquad
|E(H_r[D_{\ge3}(H_r)])|=0.
\]
Thus the conjectured right-hand side is \(r\), one less than the left-hand
side.  The chosen Read--Wilson Atlas representative of \(H_3\) has graph6
record `DBc`; exact enumeration through order seven certifies that \(H_3\) is
the unique minimum-order counterexample up to isomorphism.

## Degree-crossing correction

Let \(X(G)\) contain exactly the edges not internal to \(G[D_2(G)]\) or
\(G[D_{\ge3}(G)]\), and set \(\xi(G)=\mu(X(G))\).  Every connected graph
satisfies
\[
\gamma_2(G)\le
\rho(G)+\mu(G[D_2(G)])+|E(G[D_{\ge3}(G)])|+\xi(G).
\]
Consequently, the original right-hand side becomes valid after adding
\(\max\{0,\xi(G)-1\}\).  Both corrected forms are sharp on every \(H_r\)
and every \(B_m\).
