# Proof summary

For \(m\ge2\), let \(B_m\) be the caterpillar obtained by subdividing every
edge of an \(m\)-vertex center path and attaching two leaves to each center.
All \(2m\) leaves are forced.  If \(C\) is the set of selected centers and
\(e(C)\) is the number of center-path adjacencies internal to \(C\), then at
least
\[
|C|+(m-1)-e(C)
\]
nonleaves are selected.  This is \(m-1\) for \(C=\varnothing\) and at least
\(m\) otherwise, because \(e(C)\le|C|-1\) for a nonempty vertex set in a
path.  Selecting all subdivision vertices attains \(m-1\), so
\(\gamma_2(B_m)=3m-1\).

Every edge of \(B_m\) has exactly one center endpoint.  A spanning linear
forest therefore has at most \(2m\) edges, by summing its degrees at the
centers.  All pendant edges attain this bound, giving
\(\rho(B_m)=(4m-1)-2m=2m-1\).  The degree-two subdivision vertices and the
high-degree centers are each independent, so both localized terms vanish.
Thus the violation gap is \(m-1\), unbounded on bipartite caterpillars of
maximum degree at most four
(\(\Delta(B_2)=3\), while \(\Delta(B_m)=4\) for \(m\ge3\)).
A matching has at most one edge per center and this is attained by pendant
edges, so \(\mu(B_m)=m\) and the global matching bound is sharp.

Every tree of diameter three is a double star \(S_{a,b}\), and every tree of
diameter two is a star.  For \(S_{a,b}\), all \(a+b\) leaves are forced into
every 2-dominating set.  They already 2-dominate both centers when
\(a,b\ge2\); if one parameter equals one, exactly one center must be added.
This gives

\[
\gamma_2(S_{a,b})=
\begin{cases}
a+b,&a,b\ge2,\\
a+b+1,&\min\{a,b\}=1.
\end{cases}
\]

A path-cover case split according to whether the two centers share a cover
path gives

\[
\rho(S_{a,b})=
\begin{cases}
a+b-2,&a,b\ge2,\\
a+b-1,&\min\{a,b\}=1.
\end{cases}
\]

The two centers induce an edge inside the degree-two set exactly when
\(a=b=1\), and inside the degree-at-least-three set exactly when
\(a,b\ge2\).  Substitution shows equality in those two cases and a
one-unit violation exactly when one parameter is one and the other is at
least two.  Stars also attain equality.  This proves the complete
diameter-at-most-three classification.

Every diameter-four tree has a unique center and can be written as
\(T(q;a_1,\ldots,a_k)\), where the center has \(q\) direct leaves and
\(k\ge2\) support neighbors, with support \(i\) having \(a_i\ge1\) leaves.
Let
\[
L=q+\sum_i a_i,\qquad
t=|\{i:a_i=1\}|,\qquad
s=k-t,\qquad d=q+k.
\]
The forced-leaf argument and the choice of the center give
\[
\gamma_2(T)=L+\boldsymbol1_{\neg(q\ge2,\ t=0)}.
\]
A path cover of a tree is equivalently a spanning linear forest.  Maximizing
its edge count gives a baseline \(t+2s\) at the support vertices and
\(\min\{2,q+t\}\) profitable uses of the center, so
\[
\rho(T)=L+1-s-\min\{2,q+t\}.
\]
The local matching term is one exactly when \(d=2,t\ge1\), and the
high-degree edge term is \(s\) exactly when \(d\ge3\).  Substitution proves
that violation occurs exactly when either \(d=2,t=0\), or
\(d\ge3,t\ge1,q+t\ge2\).  Every violation has gap one.  This completes the
classification of all trees of radius at most two.

Every leaf of a graph lies in every 2-dominating set.  The graph \(H_r\) has
\(r\) leaves.  Let \(c\) be its center, let \(c-x-y\) be the subdivided leg,
and let \(L\) be the leaf set.  If neither \(c\) nor \(x\) is selected, then
the degree-two vertex \(x\) has only the selected neighbor \(y\), so at least
one of \(c,x\) must also be selected.  Hence
\(\gamma_2(H_r)\ge r+1\).  Conversely \(L\cup\{x\}\) is 2-dominating when
\(r\ge3\), giving equality.

In a vertex-disjoint path cover, the unique path containing \(c\) contains at
most two of the \(r\) leaves.  Every remaining leaf must occur in a distinct
path because all routes between branches use \(c\).  Therefore at least
\(1+(r-2)=r-1\) paths are needed.  The path
\(y-x-c-\ell_1\), together with the \(r-2\) remaining leaves as singleton
paths, realizes this bound.

Only \(x\) has degree two and only \(c\) has degree at least three, so both
induced correction terms are zero.  The full graph nevertheless has matching
number two, witnessed by \(xy\) and \(c\ell_1\).  This cross-degree matching
is exactly what the localized correction terms fail to detect.

For an always-valid correction, let \(X(G)\) contain all edges not internal
to \(G[D_2]\) or \(G[D_{\ge3}]\), and let \(\xi(G)=\mu(X(G))\).  Partitioning
a maximum matching by these three edge classes gives
\[
\mu(G)\le\mu(G[D_2])+|E(G[D_{\ge3}])|+\xi(G).
\]
The published bound \(\gamma_2\le\rho+\mu(G)\) then yields the corrected
degree-sensitive inequality.  On \(H_r\), \(\xi(H_r)=2\), and equality holds.
