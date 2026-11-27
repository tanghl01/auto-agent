# Complete proof certificate

Let \(r\ge3\).  Construct \(H_r\) from a center \(c\), direct leaves
\(\ell_1,\ldots,\ell_{r-1}\), a degree-two vertex \(x\), and a terminal leaf
\(y\), with edge set

\[
\{c\ell_i:1\le i\le r-1\}\cup\{cx,xy\}.
\]

This is the star \(K_{1,r}\) with the edge to \(y\) subdivided once.

## The 2-domination number

Every vertex of degree at most one must belong to every 2-dominating set:
otherwise it would need two neighbors in the set but has at most one neighbor
in the whole graph.  Hence every 2-dominating set of \(H_r\) contains its
\(r\) leaves

\[
L=\{\ell_1,\ldots,\ell_{r-1},y\}.
\]

If both \(c\) and \(x\) were omitted, then \(x\), whose neighborhood is
\(\{c,y\}\), would have only the selected neighbor \(y\).  Thus every
2-dominating set contains at least one of \(c,x\), proving
\(\gamma_2(H_r)\ge r+1\).

For the reverse inequality, take \(L\cup\{x\}\).  Its only omitted vertex is
\(c\), which is adjacent to \(x\) and to the \(r-1\) selected direct leaves.
Since \(r\ge3\), it has at least two selected neighbors.  Therefore
\(L\cup\{x\}\) is 2-dominating and

\[
\gamma_2(H_r)=r+1.
\]

## The path-covering number

Consider any vertex-disjoint path cover of \(H_r\).  Exactly one covering path
contains \(c\), and a path can use at most two edges incident with \(c\).
Consequently that path contains at most two leaves of \(H_r\).  Any leaf not
on the path containing \(c\) cannot share a covering path with a leaf on
another branch, because the unique path between distinct branches passes
through the already used vertex \(c\).  Each of the remaining at least \(r-2\)
leaves therefore lies in a distinct additional covering path.  This gives
\(\rho(H_r)\ge1+(r-2)=r-1\).

The path

\[
y-x-c-\ell_1
\]

together with the \(r-2\) singleton paths
\(\ell_2,\ldots,\ell_{r-1}\) covers every vertex.  Hence

\[
\rho(H_r)=r-1.
\]

## The induced terms and the contradiction

The degree-two set is \(\{x\}\), so its induced subgraph has matching number
zero.  The degree-at-least-three set is \(\{c\}\), so its induced subgraph has
no edges.  The right-hand side in WOWII Conjecture 391 is therefore

\[
\rho(H_r)+1+\mu(H_r[D_2])+|E(H_r[D_{\ge3}])|
=(r-1)+1+0+0=r.
\]

The asserted inequality would require \(r+1\le r\), a contradiction.

## Comparison with the established global matching bound

The edges \(xy\) and \(c\ell_1\) form a matching of size two.  No matching can
have size three: at most one matched edge is incident with \(c\), and after
removing \(c\) the only edge among the remaining non-isolated vertices is
\(xy\).  Thus \(\mu(H_r)=2\), and the published bound
\(\gamma_2(G)\le\rho(G)+\mu(G)\) is attained:

\[
\gamma_2(H_r)=r+1=(r-1)+2=\rho(H_r)+\mu(H_r).
\]

This shows precisely why the proposed localization fails: both matching edges
cross the degree classes ignored by the two induced terms.

## An unbounded-gap caterpillar family

For \(m\ge2\), obtain \(B_m\) from the path on centers
\(c_1,\ldots,c_m\) by subdividing every center-path edge once, with \(x_i\)
between \(c_i\) and \(c_{i+1}\), and attaching leaves \(a_i,b_i\) to every
\(c_i\).  This is a bipartite caterpillar of order \(4m-1\), maximum degree
at most four, and diameter \(2m\).  More exactly,
\(\Delta(B_2)=3\) and \(\Delta(B_m)=4\) for \(m\ge3\).

All \(2m\) leaves are forced into every 2-dominating set.  For any such set
\(D\), let \(C=\{i:c_i\in D\}\) and let
\(e(C)=|\{i:i,i+1\in C\}|\).  A subdivision vertex \(x_i\) can be omitted
only when both adjacent centers are selected.  Thus at least
\[
|C|+(m-1)-e(C)
\]
nonleaves are selected.  This quantity is \(m-1\) when \(C\) is empty.  If
\(C\) is nonempty, the index-path subgraph induced by \(C\) is a nonempty
forest, so \(e(C)\le|C|-1\), and the quantity is at least \(m\).  Selecting
all leaves and all \(m-1\) subdivision vertices attains the lower bound,
because each omitted center sees its two leaves.  Hence
\[
\gamma_2(B_m)=2m+(m-1)=3m-1.
\]

For path covering, let \(F\) be the spanning linear forest formed by the
cover edges.  Every edge of \(B_m\) has exactly one endpoint in the center
set, and every center has \(F\)-degree at most two.  Therefore
\[
|F|=\sum_{i=1}^m d_F(c_i)\le2m.
\]
Taking all \(2m\) pendant edges attains equality.  Since a spanning forest in
a tree has \(|V|-|F|\) components,
\[
\rho(B_m)=(4m-1)-2m=2m-1.
\]

The vertices \(x_i\) are exactly the degree-two vertices and form an
independent set.  The centers \(c_i\) are exactly the vertices of degree at
least three and also form an independent set because every spine edge is
subdivided.  Hence both local terms in Conjecture 391 vanish.  Its right-hand
side is \(2m\), and the violation gap is
\[
(3m-1)-2m=m-1.
\]
The error is therefore unbounded even on bipartite caterpillars of maximum
degree at most four.

Every edge is incident with one of the \(m\) centers, so a matching has at
most \(m\) edges.  One pendant edge at each center gives \(m\) disjoint
edges.  Thus \(\mu(B_m)=m\) and
\[
\gamma_2(B_m)=3m-1=(2m-1)+m=\rho(B_m)+\mu(B_m).
\]
The established global matching bound remains sharp throughout this
unbounded-gap family.

## Classification for diameter at most three

For \(a,b\ge1\), let \(S_{a,b}\) be the double star with adjacent centers
\(u,v\), with \(a\) leaves at \(u\) and \(b\) leaves at \(v\).  Every tree of
diameter three has this form, uniquely up to swapping \(a,b\).

All \(a+b\) leaves are forced into every 2-dominating set.  If \(a,b\ge2\),
the leaves already 2-dominate both centers.  If, say, \(a=1\), the leaves
alone fail at \(u\), while adding \(v\) makes \(u\) see its leaf and \(v\).
Consequently

\[
\gamma_2(S_{a,b})=
\begin{cases}
a+b,&a,b\ge2,\\
a+b+1,&\min\{a,b\}=1.
\end{cases}
\]

For path covering, first suppose \(a,b\ge2\).  If the centers share a cover
path, that path contains at most one leaf from each side, and every other leaf
is forced to be a singleton path; this uses at least \(a+b-1\) paths.  If the
centers lie on different cover paths, each center path contains at most two
of its own leaves, so at least
\[
2+(a-2)+(b-2)=a+b-2
\]
paths are required.  Two three-vertex leaf--center--leaf paths, plus the
remaining leaves as singletons, attain the latter bound.

If \(a=1\), a path containing both centers covers the sole leaf at \(u\) and
at most one leaf at \(v\), giving at least \(b\) paths in total.  Separate
center paths also require at least \(2+(b-2)=b\) paths when \(b\ge2\).
The central path leaf--\(u\)--\(v\)--leaf and the other \(b-1\) leaves as
singletons attain \(b\).  When \(a=b=1\), this central path is all of
\(P_4\).  Hence

\[
\rho(S_{a,b})=
\begin{cases}
a+b-2,&a,b\ge2,\\
a+b-1,&\min\{a,b\}=1.
\end{cases}
\]

A center has degree two exactly when its leaf parameter equals one.  Thus
\(\mu(S_{a,b}[D_2])=1\) exactly when \(a=b=1\), and it is zero otherwise.
Both centers have degree at least three exactly when \(a,b\ge2\), so
\(|E(S_{a,b}[D_{\ge3}])|=1\) exactly in that case and is zero otherwise.
Substitution yields three cases:

\[
\begin{array}{c|c|c}
\text{parameters}&\gamma_2(S_{a,b})&
\rho+1+\mu(S_{a,b}[D_2])+|E(S_{a,b}[D_{\ge3}])|\\
\hline
a=b=1&3&3\\
\min\{a,b\}=1<\max\{a,b\}&a+b+1&a+b\\
a,b\ge2&a+b&a+b.
\end{array}
\]

Therefore the violating double stars are exactly \(S_{1,b}\) with \(b\ge2\),
up to symmetry.  A tree of diameter two is a star \(K_{1,q}\), \(q\ge2\).
Its \(q\) leaves form a minimum 2-dominating set.  Any cover path through the
center contains at most two leaves, so \(\rho\ge q-1\); a leaf--center--leaf
path and the remaining singleton leaves attain equality.  Hence
\(\gamma_2=q\) and \(\rho=q-1\).  Both induced correction terms are zero,
so the proposed bound is attained.  This completes the classification of
every tree of order greater than two and diameter at most three.

## Classification for diameter four

Every diameter-four tree has a unique center \(c\).  Write it as
\(T(q;a_1,\ldots,a_k)\), where \(c\) has \(q\ge0\) direct leaves and
\(k\ge2\) nonleaf neighbors \(u_i\), and \(u_i\) has \(a_i\ge1\) leaf
neighbors.  Put
\[
L=q+\sum_i a_i,\qquad
t=|\{i:a_i=1\}|,\qquad
s=k-t,\qquad d=q+k.
\]
Thus \(L\) is the leaf count, \(t\) is the number of thin support branches,
\(s\) is the number of thick support branches, and \(d\) is the center
degree.

All \(L\) leaves are forced into every 2-dominating set.  They alone form a
2-dominating set exactly when \(q\ge2\) and \(t=0\): the center then sees two
direct leaves and every support sees at least two of its own leaves.  In every
other case the leaf set fails, while adding \(c\) always suffices.  Therefore
\[
\gamma_2(T)=L+\varepsilon,\qquad
\varepsilon=
\begin{cases}
0,&q\ge2\text{ and }t=0,\\
1,&\text{otherwise}.
\end{cases}
\]

For path covering, the used edges of any cover form a spanning linear forest,
and conversely.  Since the ambient graph is a tree, a spanning subgraph of
maximum degree at most two is a disjoint union of paths.  If it has \(m\)
edges, it has \(|V(T)|-m\) components.  Thus the path-covering number is the
order minus the largest number of edges in a spanning linear forest.

Let \(z_i\) indicate whether the center edge to support \(i\) is used, and
let \(y\) count used direct center--leaf edges.  The center constraint gives
\(y+\sum_i z_i\le2\) and \(y\le q\).  A thin branch contributes at most
\(1+z_i\) edges, while a thick branch contributes at most two regardless of
\(z_i\).  Therefore
\[
|F|\le t+2s+y+\sum_{\{i:a_i=1\}}z_i
\le t+2s+\min\{2,q+t\}.
\]
The bound is attained by taking one leaf edge at every thin support, two at
every thick support, and up to two center incidences among the direct leaves
and thin branches.  Hence
\[
\rho(T)
=|V(T)|-\bigl(t+2s+\min\{2,q+t\}\bigr)
=L+1-s-\min\{2,q+t\}.
\]

The degree-two vertices are the \(t\) thin supports and, exactly when \(d=2\),
the center.  Hence
\[
\mu(T[D_2])=\boldsymbol 1_{\{d=2,\ t\ge1\}}.
\]
The degree-at-least-three vertices are the \(s\) thick supports and, exactly
when \(d\ge3\), the center.  The only induced edges are the center--thick
support edges, so
\[
|E(T[D_{\ge3}])|=s\,\boldsymbol 1_{\{d\ge3\}}.
\]

Let \(\Delta\) be the proposed left-hand side minus the right-hand side.  If
\(d=2\), then \(q=0\), \(k=2\), \(s=2-t\), and
\[
\Delta=1-\boldsymbol 1_{\{t\ge1\}}.
\]
Thus violation occurs exactly when both support branches are thick
(\(t=0\)), and its gap is one.

If \(d\ge3\), the high-degree edge contribution cancels the \(-s\) term in
\(\rho\), giving
\[
\Delta=\varepsilon-2+\min\{2,q+t\}.
\]
For \(t=0,q\ge2\), this is zero.  For \(t=0,q=0\) it is \(-1\), and for
\(t=0,q=1\) it is zero.  For \(t\ge1\), it equals one exactly when
\(q+t\ge2\), and is zero only in the remaining case \(q=0,t=1\).
Consequently a diameter-four tree violates precisely when

1. \(d=2\) and \(t=0\); or
2. \(d\ge3\), \(t\ge1\), and \(q+t\ge2\).

Every violation has gap one.  Together with the star and double-star
calculation, this is a complete classification of all trees of radius at most
two.

## A valid degree-crossing correction

Let \(X(G)\) contain the edges of \(G\) that are not internal to either
\(G[D_2]\) or \(G[D_{\ge3}]\), and set \(\xi(G)=\mu(X(G))\).  Partition a
maximum matching \(M\) into its edges internal to \(D_2\), its edges internal
to \(D_{\ge3}\), and its remaining edges.  The respective part sizes are at
most
\[
\mu(G[D_2]),\qquad |E(G[D_{\ge3}])|,\qquad \xi(G).
\]
It follows that
\[
\mu(G)\le
\mu(G[D_2])+|E(G[D_{\ge3}])|+\xi(G).
\]
Combining this with the published theorem
\(\gamma_2(G)\le\rho(G)+\mu(G)\) proves
\[
\gamma_2(G)\le
\rho(G)+\mu(G[D_2])+|E(G[D_{\ge3}])|+\xi(G).
\]
Since \(\xi\le1+\max\{0,\xi-1\}\), one may equivalently retain the original
constant and add \(\max\{0,\xi-1\}\).  On \(H_r\), the two internal terms
vanish and \(\xi(H_r)=\mu(H_r)=2\), so both corrected forms hold with
equality.

On \(B_m\), the two internal terms also vanish and
\(\xi(B_m)=\mu(B_m)=m\).  Both corrected forms therefore have right-hand
side \((2m-1)+m=3m-1=\gamma_2(B_m)\).
