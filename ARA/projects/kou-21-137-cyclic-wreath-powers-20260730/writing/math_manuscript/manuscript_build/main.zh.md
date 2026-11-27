# 【机器翻译待补】

Power-Value Closure in Prime Cyclic Wreath Products: An Exact Criterion and a Minimum-Order Exponent-Eight 2-Group Classification

## 摘要

【机器翻译待补】

For a prime \(p\), write \(\Vp pG=\{g^p:g\in G\}\) for the raw
\(p\)-power value set, as distinct from the verbal subgroup it generates.
We determine exactly when \(\Vp p{A\wr C_p}\) is a subgroup.  For an
arbitrary group \(A\), closure holds if and only if either
\(\Vp pA=A\), or
\[
 \Vp pA=A'<A
 \quad\text{and}\quad
 x^A=xA'\ \text{ for every }x\notin A'.
\]
Here \(x^A\) denotes the conjugacy class of \(x\) in \(A\).
In the proper case the value subgroup is the \(p\)-fold fibre product of
\(A\) over \(A/A'\).  For finite seeds, the criterion combines with the
classification of finite Camina groups to give five structural branches.
For finite nonabelian \(2\)-group seeds it is equivalent to being
semi-extraspecial.

The square map of a semi-extraspecial \(2\)-group is a vectorial Boolean
bent map onto its centre.  Consequently every such seed \(A\) gives an
exponent-eight wreath product in which
\[
 \Vp2{A\wr C_2}=(A\wr C_2)'=\Phi(A\wr C_2)
 \cong A\times Z(A)
\]
is nonabelian and not powerful.  A negative example for the \(2\)-primary
subquestion of Kourovka Notebook Problem 21.137 was already public; our
results prove the structural mechanism, infinite families, and a
minimum-order classification over all finite \(2\)-groups, not only wreath
products.  A complete SmallGroups computation, using
two predicate implementations with a shared catalogue source, proves that
\(128\) is the minimum possible order.  Precisely the ten groups with GAP
identifiers \([128,i]\), \(928\leq i\leq937\), occur.  They are stem central
lifts of a common group of order \(64\), arranged in two presentation
families with six and four parameter orbits.  The odd-prime subquestion
remains open.

## 引言

【机器翻译待补】

\label{sec:introduction}

For a positive integer \(n\), the set of \(n\)-th powers in a group need
not be a subgroup.  This elementary distinction is easy to hide
notationally: throughout the paper we therefore write
\[
 \Vp nG=\{g^n:g\in G\},
 \qquad
 G^n=\langle\Vp nG\rangle.
\]
For conjugacy classes we use
\(x^G=\{g^{-1}xg:g\in G\}\).
The first object is a word-value set and the second is the verbal subgroup
it generates.  The question studied here is when these two objects coincide
for a cyclic wreath product.

This is a one-group raw-value closure question.  It imposes no condition on
other power words or on sections of the displayed group.  Mann's foundational
study of the power structure of finite \(p\)-groups belongs to the stronger
section-wise tradition \citep{mann1976}.  We therefore state all quantifiers
explicitly and do not use ``power closed'' as an unqualified synonym for the
property \(\Vp pG=G^p\) considered here.

Our primary result is an exact closure criterion for \(A\wr C_p\), valid
for an arbitrary seed group \(A\).  It yields a five-branch classification
of finite seeds and, in the square case, a complete minimum-order
classification among all finite \(2\)-groups.  The Kourovka problem below
is the principal application of this structural theorem.

Problem 21.137 of the Kourovka Notebook, proposed by L.\ Wilson, asks
whether \(\Vp pG\), if it is a subgroup of a finite \(p\)-group \(G\),
must be powerful \citep{kourovka21}.  Recall that a finite \(p\)-group
\(H\) is powerful if \(H'\leq H^p\) for odd \(p\), and if
\(H'\leq H^4\) for \(p=2\).  In the exponent regimes singled out in the
problem this asks whether the closed value subgroup must be abelian:
\(G\) has exponent \(p^2\) for odd \(p\), or exponent \(8\) when \(p=2\).

An individual negative example for \(p=2\) was already public before the
present work.  A Lean development posted by Judin on 14 April 2026 verifies
that \(D_8\wr C_2\), where \(D_8\) is the dihedral group of order \(8\),
has order \(128\), exponent \(8\), and a closed nonabelian square-value set
\citep{judin2026}.  Thus the existence of this example is not a contribution
of the present paper.  Our purpose is instead to explain the mechanism,
classify its finite seeds, and determine the complete minimum-order
boundary.

\paragraph{Closest-result comparison.}
Proposition~4.3 of Kundu and Mondal characterizes powers in
\(G\wr S_n\) through conjugacy-class cycle data
\citep[Proposition~4.3]{kunduMondal2022}; our coordinate formula is the
prime-cyclic specialization, while that result does not test whether the
value set is a subgroup.  Kappe and Ying define \(n\)-power closure and,
for odd \(p\), prove \(C_p\wr C_p\) power closed
\citep[Definitions~2.1, 2.3 and Example~6.4]{kappeYing1992}; this is one
positive cyclic seed, not an if-and-only-if criterion for arbitrary \(A\).
Kappe and Mendoza instead determine minimal orders for failure of power
closure \citep{kappeMendoza2010}, whereas our minimum theorem concerns
closed square sets that are nonabelian.  Chuah's Theorem~1.2 derives
\(G'\subseteq\Vp2G\) from square closure, and Theorem~1.4 classifies the
orders for which every group has the property
\citep[Theorems~1.2 and 1.4]{chuah2021}; neither result is a cyclic-wreath
seed classification.

Bennett's published abstract advertises sufficient nilpotency conditions
for power sets to be subgroups \citep{bennett2012}.  Mann's 1976 paper
supplies foundational section-wise power-structure context
\citep{mann1976}; this is logically stronger than, and terminologically
distinct from, the single-group raw-square closure used in KOU-21.137.
Mann's 2005 paper is also directly relevant \citep{mann2005}, but only
abstract and metadata records were available for that paper and Bennett's
thesis, so their theorem-level relationship to the present work remains
unresolved.  Mann's 1990 paper is a distinct, accessible source: its
Theorem~1(b) is an explicit proof dependency below, whereas the 2005 paper
is retained only as unresolved priority context.  Subject to those
qualifications, to the authors'
knowledge the wreath-specific if-and-only-if criterion, its finite Camina
synthesis, and the minimum closed-but-nonpowerful classification do not
occur in the inspected literature.

Our first result has no finiteness hypothesis.

\begin{theorem}[Prime-wreath closure criterion]\label{thm:intro-criterion}
Let \(A\) be a group, let \(p\) be prime, and set \(W=A\wr C_p\).
Then \(\Vp pW\) is a subgroup if and only if one of the following holds:
\begin{enumerate}
\item \(\Vp pA=A\);
\item \(\Vp pA=A'<A\) and
      \(x^A=xA'\) for every \(x\notin A'\).
\end{enumerate}
In the second case
\[
 \Vp pW=
 \{(a_0,\ldots,a_{p-1})\in\Base Ap:
     a_0A'=\cdots=a_{p-1}A'\}.
\]
\end{theorem}

The second condition is the Camina condition away from \(A'\).  Combining
it with the structure theory of finite Camina groups gives five finite-seed
branches.  In the case most directly relevant to KOU-21.137 the statement
becomes especially clean.

\begin{theorem}[Finite \(2\)-group seeds]\label{thm:intro-seed}
Let \(A\) be a finite nonabelian \(2\)-group.  Then
\[
 \Vp2{A\wr C_2}\text{ is a subgroup}
 \quad\Longleftrightarrow\quad
 A\text{ is semi-extraspecial}.
\]
When these equivalent conditions hold, write
\(|A:Z(A)|=2^{2n}\) and \(|Z(A)|=2^m\).  Then \(m\leq n\),
\(\Vp2A=Z(A)\), and
\[
 \Vp2{A\wr C_2}
 =(A\wr C_2)'=\Phi(A\wr C_2)
 \cong A\times Z(A).
\]
The wreath product has order \(2^{4n+2m+1}\) and exponent \(8\); its
square-value subgroup has order \(2^{2n+2m}\) and is neither abelian nor
powerful.
\end{theorem}

The square map \(A/Z(A)\to Z(A)\) is a vectorial Boolean bent function.
This connection gives a short proof of its surjectivity and a uniform lower
bound on every fibre.  The perfect-nonlinear value-distribution results
used in that interpretation are established theory
\citep{nyberg1991,kolschPolujan2024}.  The encoding of a special
\(2\)-group by its quadratic square map, including its scalar Boolean
components, is likewise established group-theoretic machinery
\citep[Sections~2.1 and 2.3]{kaurKulshrestha2015}; here these ingredients
are joined to the semi-extraspecial derivative condition and placed inside
the wreath-closure criterion.

The same criterion also locates the value subgroup canonically.  In the
proper case put \(B=A/A'\) and \(H=\Vp p{A\wr C_p}\).  Modulo
\(\Base{A'}p\), the subgroup \(H\) is the diagonal in \(\Base Bp\), while
the derived subgroup is the augmentation kernel.  Consequently
\[
 H\leq (A\wr C_p)',
 \qquad
 [(A\wr C_p)':H]=|B|^{p-2}
\]
when \(B\) is finite.  If \(A\) is a finite \(p\)-group, the derived
subgroup equals the Frattini subgroup.  Thus equality with the raw value
subgroup is a specifically \(2\)-primary phenomenon.

Our final result is computer-assisted.

\begin{theorem}[Minimum order]\label{thm:intro-minimum}
The least order of a finite \(2\)-group \(G\) of exponent \(8\) for which
\(\Vp2G\) is a nonabelian subgroup is \(128\).  At that order the complete
list is
\[
 \SG{128}{i},\qquad 928\leq i\leq937.
\]
All ten groups satisfy
\[
 \Vp2G=G'=\Phi(G),\qquad |\Vp2G|=16,\qquad
 G/G'\cong C_2^3,
\]
have nilpotency class \(4\) and centre of order \(2\), and have the same
central quotient of order \(64\).  They are exhausted by two central-lift
presentation patterns with six and four isomorphism classes.
\end{theorem}

The exhaustive computation covers all \(2669\) SmallGroups isomorphism
types of \(2\)-power order at most \(128\).  A table-only predicate
implementation and a native GAP implementation agree exactly.  They share
the catalogue and export environment, so the theorem is catalogue-assisted
rather than independently replicated; the supplement contains the full
table stream, programs, transcripts, certificate, and hashes.

\paragraph{Organization.}
\Cref{sec:wreath-values} computes the value set and the subgroup it
generates.  \Cref{sec:closure} proves
\Cref{thm:intro-criterion} and locates the result inside the derived and
Frattini subgroups.  \Cref{sec:finite-seeds} gives the finite five-branch
classification.  \Cref{sec:semiextraspecial} proves the bent square-map
theorem and \Cref{thm:intro-seed}.  \Cref{sec:kourovka} applies it to the
Kourovka problem.  \Cref{sec:order128} proves the computer-assisted
minimum-order and central-lift results.  \Cref{sec:reproducibility} records
the certificate boundary, and \Cref{sec:discussion} separates the
\(2\)-primary conclusions from the open odd-prime regime.

## wreath_values

【机器翻译待补】

\label{sec:wreath-values}

Let \(p\) be prime and let
\[
 W=A\wr C_p=\Base Ap\rtimes\langle t\rangle,
 \qquad |t|=p,
\]
where \(t\) cyclically permutes the coordinates.  Because the top group is
finite, there is no distinction here between restricted and unrestricted
wreath products.  Indices are read modulo \(p\), and we fix the action
convention
\[
 tE_i(a)t^{-1}=E_{i-1}(a),
\]
where \(E_i(a)\) is supported on coordinate \(i\).  Thus, for
\(b=(a_0,\ldots,a_{p-1})\), coordinate \(i\) of \((bt)^p\) is
\[
 a_i a_{i+1}\cdots a_{p-1}a_0\cdots a_{i-1}.
\]
We use \([x,y]=x^{-1}y^{-1}xy\) throughout.  Set
\[
 Q=\Vp pA
\]
as a raw set; no closure property of \(Q\) is assumed.

\begin{lemma}[Exact value set]\label{lem:value-set}
For an arbitrary group \(A\),
\begin{equation}\label{eq:value-set}
 \Vp pW
 =
 \Base Qp\ \cup\
 \bigcup_{C\in\Cl(A)}\Base Cp ,
\end{equation}
where \(\Cl(A)\) is the set of conjugacy classes of \(A\), and the
superscript \({\times p}\) denotes a Cartesian power.
\end{lemma}

\begin{proof}
The \(p\)-th power of a base element is computed coordinatewise, giving
\(\Base Qp\).  Now consider an element of the nontrivial top coset
\(\Base Ap\,t^k\), where \(1\leq k<p\).  In its \(p\)-th power, each
coordinate is a product of the \(p\) base entries, read in the cyclic order
with step \(k\).  Consecutive coordinates are cyclic rotations of that
product, hence are conjugate.  As \(k\) is invertible modulo \(p\), the
step-\(k\) order visits every coordinate once.  Thus every such value lies
in \(\Base Cp\) for some conjugacy class \(C\).

Conversely, first take \(k=1\) and prescribe
\(c_0,\ldots,c_{p-1}\) in one conjugacy class.  Choose
\(a_0,\ldots,a_{p-2}\) successively so that
\[
 c_{i+1}=a_i^{-1}c_i a_i
 \qquad(0\leq i<p-1).
\]
Writing \(a=a_0\cdots a_{p-2}\), set \(a_{p-1}=a^{-1}c_0\).
Then \(a_0\cdots a_{p-1}=c_0\).  If
\[
 r_i=a_i a_{i+1}\cdots a_{p-1}a_0\cdots a_{i-1},
\]
then \(r_0=c_0\) and
\(r_{i+1}=a_i^{-1}r_i a_i=c_{i+1}\).  By the fixed action convention,
these \(r_i\) are exactly the coordinates of
\(((a_0,\ldots,a_{p-1})t)^p\).  Hence
\((c_0,\ldots,c_{p-1})\) is the \(p\)-th power of an element in
\(\Base Ap\,t\).  Reindexing the coordinates by multiplication by
\(k\) modulo \(p\) gives the same conclusion in every nontrivial top
coset.  This proves \eqref{eq:value-set}.
\end{proof}

For \(p=2\), \eqref{eq:value-set} becomes the particularly transparent
formula
\[
 \Vp2{A\wr C_2}
 =
 (\Vp2A\times\Vp2A)
 \cup
 \{(x,y):x\text{ and }y\text{ are conjugate in }A\}.
\]
Indeed, \((a,b)^2=(a^2,b^2)\), whereas
\(((a,b)t)^2=(ab,ba)\).

The closure argument needs not only the value set but also the subgroup it
generates.  Put
\[
 V=\langle Q\rangle A'.
\]
The set \(\langle Q\rangle\) is characteristic in \(A\), so \(V\) is a
normal subgroup.

\begin{lemma}[Generated subgroup]\label{lem:generated-subgroup}
With the notation above,
\begin{equation}\label{eq:generated-subgroup}
 \langle\Vp pW\rangle=\diag A\,\Base Vp
 \leq\Base Ap.
\end{equation}
\end{lemma}

\begin{proof}
The first term of \eqref{eq:value-set} generates
\(\Base{\langle Q\rangle}p\).  The second term contains the diagonal
\(\diag A\).  Fix \(x\in A\).  For arbitrary conjugates
\(c_i\in x^A\), the tuple \((c_0,\ldots,c_{p-1})\) is a value by
\Cref{lem:value-set}.  In particular, for \(c=x^g\) the value tuple with
\(c\) in coordinate \(i\) and \(x\) elsewhere, multiplied by
\(\diag(x^{-1})\), is
\[
 E_i(x^g x^{-1}).
\]
The elements \(x^g x^{-1}\), as \(x\) and \(g\) vary, generate \(A'\).
Thus the values generate an independent copy of \(A'\) on every
coordinate, as well as \(\diag A\).  They therefore contain the
right-hand side of \eqref{eq:generated-subgroup}.

Conversely, every conjugate of \(x\) belongs to \(xA'\).  Hence each tuple
in \(\Base Cp\) belongs to \(\diag A\,\Base{A'}p\), while
\(\Base Qp\subseteq\Base Vp\).  This proves the reverse inclusion.
Since \(V\trianglelefteq A\), the displayed product is a subgroup.
\end{proof}

\begin{remark}\label{rem:formula-priority}
The calculation in \Cref{lem:value-set} is compatible with the cycle-data
description of powers in \(G\wr S_n\) developed by Kundu and Mondal
\citep{kunduMondal2022}.  We use the prime cyclic case because it turns the
subgroup-closure question into the coordinate-axis rigidity proved next;
we do not claim the general computation of powers in wreath products.
\end{remark}

## closure_criterion

【机器翻译待补】

\label{sec:closure}

We now prove \Cref{thm:intro-criterion}.  The key observation is that the
raw value set and the subgroup it generates have visibly different
intersections with a coordinate axis unless the seed is rigid.

For \(0\leq i<p\) and \(X\subseteq A\), write \(E_i(X)\) for the copy of
\(X\) supported on coordinate \(i\), consistently with the notation fixed
in \Cref{sec:wreath-values}.

\begin{lemma}[Coordinate-axis rigidity]\label{lem:axis}
Let \(S=\Vp pW\) and \(H=\langle S\rangle\).  Then
\[
 S\cap E_i(A)=E_i(Q),
 \qquad
 H\cap E_i(A)=E_i(V),
\]
where \(Q=\Vp pA\) and \(V=\langle Q\rangle A'\).
\end{lemma}

\begin{proof}
The first equality follows from \eqref{eq:value-set}.  The Cartesian set
\(\Base Qp\) meets the axis in \(E_i(Q)\).  A tuple in \(\Base Cp\) with
all but one coordinate equal to \(1\) must have \(C=\{1\}\), so it
contributes no additional axis element.

For the second equality, \(\Base Vp\leq H\) gives one inclusion.  Conversely,
write an axis element using \eqref{eq:generated-subgroup} as
\[
 (1,\ldots,1,a,1,\ldots,1)
 =(x,\ldots,x)(v_0,\ldots,v_{p-1})
\]
with \(x\in A\) and \(v_j\in V\).  Any identity coordinate gives
\(xv_j=1\), hence \(x\in V\), and then \(a=xv_i\in V\).
\end{proof}

\begin{theorem}[Prime-wreath closure criterion]\label{thm:criterion}
Let \(p\) be prime and \(A\) an arbitrary group.  Put
\(Q=\Vp pA\) and \(W=A\wr C_p\).  Then \(\Vp pW\) is a subgroup if and
only if either
\begin{enumerate}
\item \(Q=A\); or
\item \(Q=A'<A\) and \(x^A=xA'\) for every \(x\notin A'\).
\end{enumerate}
In the second case,
\begin{equation}\label{eq:fibre-product}
 \Vp pW=
 \{(a_0,\ldots,a_{p-1})\in\Base Ap:
   a_0A'=\cdots=a_{p-1}A'\}.
\end{equation}
\end{theorem}

\begin{proof}
Suppose first that \(S=\Vp pW\) is a subgroup.  Then \(S=H\), and
\Cref{lem:axis} gives \(Q=V\).  Thus closure forces the raw value set
\(Q\) itself to be a subgroup containing \(A'\).

If \(Q=A\), the first alternative holds.  Suppose that \(Q<A\), and fix
\(x\notin Q\).  For arbitrary \(q_1,\ldots,q_{p-1}\in Q\), the tuple
\[
 (x,xq_1,\ldots,xq_{p-1})
\]
belongs to \(\diag A\,\Base Qp=H=S\).  It does not belong to
\(\Base Qp\), so \Cref{lem:value-set} puts all its coordinates in a single
conjugacy class.  Consequently
\[
 xQ\subseteq x^A\subseteq xA'\subseteq xQ.
\]
The middle inclusion is valid in every group, and the last uses
\(A'\leq Q\).  Hence \(x^A=xQ\).  If \(q\in Q\), the conjugacy of \(xq\)
and \(x\) shows \(q\in A'\).  Therefore \(Q=A'\), proving necessity of
the second alternative.

Conversely, if \(Q=A\), the first term of \eqref{eq:value-set} is all of
\(\Base Ap\), so \(S=\Base Ap\) is a subgroup.  Under the second
alternative, \(\Base Qp=\Base{A'}p\) is the identity fibre in
\eqref{eq:fibre-product}.  Each \(x\notin A'\) satisfies
\(x^A=xA'\), so \(\Base{xA'}p\) supplies the entire fibre above the
nonidentity coset \(xA'\).  The remaining conjugacy-class tuples lie
already in the identity fibre.  Thus \eqref{eq:value-set} is exactly
\eqref{eq:fibre-product}, which is a subgroup.
\end{proof}

\begin{remark}\label{rem:camina}
We use the nondegenerate convention that a Camina group \(G\) satisfies
\(G'<G\) and \(x^G=xG'\) for every \(x\notin G'\).  Thus, in the proper
nonabelian case, the second condition says exactly that \(A\) is a Camina
group.  The theorem also includes the abelian case.  If \(A\) is abelian and
\(Q<A\), then \(Q=A'=1\), so \(A\) has exponent \(p\) and
\(\Vp pW=\diag A\).
\end{remark}

The fibre-product description makes it possible to compare the raw value
subgroup with standard characteristic subgroups.  Continue in the proper
case, put
\[
 B=A/A',\qquad W=A\wr C_p,\qquad H=\Vp pW,
\]
and let
\(\pi:\Base Ap\to\Base Bp\) be the coordinate quotient.  Since every
\(p\)-th power of \(A\) lies in \(A'\), the nontrivial group \(B\) is an
elementary abelian \(p\)-group.  Write
\[
 \diag B=\{(b,\ldots,b):b\in B\}\leq B^p
\]
for its diagonal subgroup.

\begin{theorem}[Diagonal and augmentation]\label{thm:structural-position}
Under the hypotheses above,
\begin{align}
 H&=\pi^{-1}(\diag B),\label{eq:H-diagonal}\\
 W'&=\pi^{-1}\!\left(\ker\left(
     \Sigma:\Base Bp\longrightarrow B\right)\right),
 \qquad
 \Sigma(b_0,\ldots,b_{p-1})=\sum_i b_i.
 \label{eq:W-augmentation}
\end{align}
Consequently \(H\leq W'\).  If \(B\) is finite, then
\begin{equation}\label{eq:derived-index}
 [W':H]=|B|^{p-2}.
\end{equation}
If \(A\) is a finite \(p\)-group, then
\[
 \Phi(W)=W'.
\]
In particular,
\[
 p=2\Longrightarrow H=W'=\Phi(W),
 \qquad
 p\text{ odd}\Longrightarrow H<W'=\Phi(W).
\]
\end{theorem}

\begin{proof}
Equation \eqref{eq:H-diagonal} is just
\eqref{eq:fibre-product}.  To identify \(W'\), define
\[
 \rho:W\longrightarrow B\times C_p,
 \qquad
 \rho((a_0,\ldots,a_{p-1})t^j)
 =\left(\sum_i a_iA',t^j\right).
\]
The cyclic shift preserves the coordinate sum, so \(\rho\) is a
surjective homomorphism to an abelian group.  Its kernel is the right-hand
side of \eqref{eq:W-augmentation}; hence \(W'\) is contained there.

For the reverse inclusion, commutators inside the base contain
\(\Base{A'}p\).  Modulo this subgroup, commutators with \(t\) are cyclic
difference tuples:
\[
 [(b_0,\ldots,b_{p-1}),t]
 =(b_1-b_0,b_2-b_1,\ldots,b_0-b_{p-1}),
\]
up to reversing the chosen cyclic orientation.  These tuples have sum
zero.  Conversely, given \((c_0,\ldots,c_{p-1})\) with
\(\sum_i c_i=0\), take
\[
 b_0=0,\quad b_1=c_0,\quad
 b_2=c_0+c_1,\quad\ldots,\quad
 b_{p-1}=c_0+\cdots+c_{p-2}.
\]
The resulting difference tuple is \(c\), after the same harmless choice of
orientation.  Thus base--top commutators fill the augmentation kernel,
proving \eqref{eq:W-augmentation}.

Because \(B\) has exponent \(p\),
\(\Sigma(b,\ldots,b)=pb=0\).  Hence
\(\diag B\leq\ker\Sigma\) and \(H\leq W'\).  For finite \(B\),
\[
 |\diag B|=|B|,
 \qquad
 |\ker\Sigma|=|B|^{p-1}.
\]
The two inverse images have the same kernel \(\Base{A'}p\), which gives
\eqref{eq:derived-index}.

Finally suppose \(A\), and hence \(W\), is a finite \(p\)-group.  The
Frattini formula gives \(\Phi(W)=W^pW'\), where \(W^p\) is the verbal
subgroup.  Since the raw value set \(H\) is already a subgroup,
\(W^p=H\leq W'\), and therefore \(\Phi(W)=W'\).  The last assertions
follow from \eqref{eq:derived-index}, since \(B\neq1\).
\end{proof}

There is also a seed-independent description of the quotient by the value
subgroup.  Because the word-value set \(H=\Vp pW\) is a subgroup, it equals
the verbal subgroup \(W^p\).  Hence \(H\) is characteristic in \(W\), in
particular normal, so the quotient below is defined.

\begin{proposition}[The universal quotient]\label{prop:universal-quotient}
Let
\[
 R=\F_p[C_p]\cong\F_p[u]/(u^p),
 \qquad u=t-1.
\]
Then
\[
 W/H\cong
 \left(B\otimes_{\F_p}R/(u^{p-1})\right)\rtimes C_p,
\]
where \(t\) acts as multiplication by \(1+u\).  This quotient has
nilpotency class exactly \(p-1\).
\end{proposition}

\begin{proof}
By \eqref{eq:H-diagonal},
\[
 \Base Ap/H\cong\Base Bp/\diag B.
\]
Identify the regular permutation module \(\Base Bp\) with
\(B\otimes_{\F_p}R\).  The diagonal is generated by
\[
 1+t+\cdots+t^{p-1}=(t-1)^{p-1}=u^{p-1}
\]
in characteristic \(p\), which gives the displayed semidirect product.
Commuting a base-module element with \(t\) multiplies it by \(u\).
For \(2\leq k\leq p\),
\[
 \gamma_k(W/H)
 \cong B\otimes u^{k-1}R/u^{p-1}R.
\]
For odd \(p\), the term at \(k=p-1\) is nonzero and the term at \(k=p\)
is zero.  For \(p=2\), the quotient is nontrivial and abelian.  In both
cases the class is \(p-1\).
\end{proof}

## finite_seeds

【机器翻译待补】

\label{sec:finite-seeds}

For finite \(A\), the first branch of \Cref{thm:criterion} has a simple
order-theoretic interpretation.

\begin{lemma}\label{lem:finite-surjective}
If \(A\) is finite, then \(\Vp pA=A\) if and only if \(p\nmid |A|\).
\end{lemma}

\begin{proof}
If \(p\nmid|A|\), choose \(r\) with
\(pr\equiv1\pmod{\exp(A)}\).  Then \(a=(a^r)^p\) for every \(a\in A\).
Conversely, if \(p\mid|A|\), Cauchy's theorem gives a nonidentity element
whose \(p\)-th power is \(1\).  The finite power map is not injective and
therefore cannot be surjective.
\end{proof}

Recall that a finite \(p\)-group \(A\) is \emph{special} when
\[
 Z(A)=A'=\Phi(A)
\]
is elementary abelian.  It is \emph{semi-extraspecial} if it is special
and \(A/N\) is extraspecial for every maximal subgroup \(N<Z(A)\).
Equivalently, class-two Camina \(p\)-groups are semi-extraspecial
\citep[Theorem~1.2]{verardi1987};
see also \citet[Theorem~5.2]{lewis2017semi}.

\begin{proposition}[Finite Camina structure used below]
\label{prop:camina-structure-package}
Let \(G\) be a finite nonabelian group with \(G'<G\) and
\(x^G=xG'\) for every \(x\notin G'\); that is, a Camina group under the
convention of \Cref{rem:camina}.  Exactly one of the following alternatives
holds.
\begin{enumerate}
\item \(G\) is an \(r\)-group for a prime \(r\).  Its nilpotency class is
      \(2\) or \(3\).  In class \(2\), \(G\) is semi-extraspecial.  In
      class \(3\),
      \[
       \gamma_3(G)<G',
       \qquad
       \exp\bigl(G/\gamma_3(G)\bigr)=r,
      \]
      and \(r\) is odd.
\item \(G\) is a Frobenius group with cyclic complement.
\item \(G\) is a Frobenius group with complement \(Q_8\).
\end{enumerate}
\end{proposition}

\begin{proof}
The external inputs, separated by conclusion, are the following.
\begin{enumerate}
\item The three ambient alternatives are the Dark--Scoppola main theorem
      \citep[Main theorem]{darkScoppola1996}, restated as Theorem~1 of
      \citet{lewis2014}; the quaternion-complement step uses the corrected
      unnumbered main theorem of \citet{isaacsLewis2015}.
\item For the \(r\)-group alternative, the odd-prime class-\(2\)-or-\(3\)
      assertion is part of the Dark--Scoppola theorem, while
      Macdonald's Theorem~3.1 gives class \(2\) when \(r=2\)
      \citep[Theorem~3.1]{macdonald1986}.
\item The class-two Camina--semi-extraspecial equivalence is
      Theorem~1.2 of \citet{verardi1987}, restated as Theorem~5.2 of
      \citet{lewis2017semi}.
\item In class \(3\), the exponent assertion is exactly Theorem~1(b) of
      \citet{mann1990}, restated explicitly by
      \citet[p.~15]{lewis2018}.
\end{enumerate}
The 2005 Mann paper cited in the introduction is not used in this
dependency chain.

It remains only to derive the strict containment and the restriction on
the prime in the first alternative.  Nilpotency gives
\(\gamma_3(G)<\gamma_2(G)=G'\): equality would imply
\(\gamma_3(G)=[\gamma_3(G),G]=\gamma_4(G)=1\), contradicting class \(3\).
If \(r=2\), then \(G/\gamma_3(G)\) has exponent \(2\) and is abelian,
although the strict containment just proved makes that quotient class
\(2\).  Hence \(r\) is odd.
\end{proof}

\begin{lemma}[Frobenius displacement]\label{lem:frobenius-displacement}
Let \(K\rtimes H\) be a finite Frobenius group.  For
\(1\neq h\in H\), the map
\[
 \delta_h:K\longrightarrow K,\qquad
 \delta_h(y)=y^{-1}hyh^{-1}
\]
is bijective, and \([K,\langle h\rangle]=K\).
\end{lemma}

\begin{proof}
If \(\delta_h(y_1)=\delta_h(y_2)\), then
\[
 y_2y_1^{-1}h=hy_2y_1^{-1}.
\]
Thus \(y_2y_1^{-1}\in C_K(h)=1\) by the fixed-point-free Frobenius
action, so \(y_1=y_2\).  Finiteness makes \(\delta_h\) bijective.
Moreover \(\delta_h(y)=[y,h^{-1}]\), so its image is contained in
\([K,\langle h\rangle]\).  Surjectivity gives the asserted equality.
\end{proof}

\begin{lemma}[Frobenius coprimality]\label{lem:frobenius-coprime}
If \(K\rtimes H\) is a finite Frobenius group, then
\(\gcd(|K|,|H|)=1\).
\end{lemma}

\begin{proof}
Suppose a prime \(r\) divides both orders, and choose \(h\in H\) of order
\(r\).  In \(L=K\rtimes\langle h\rangle\), choose a Sylow \(r\)-subgroup
\(P\) containing \(h\).  Since \(L/K\cong C_r\), the normal subgroup
\(P\cap K\) of \(P\) is a nontrivial Sylow \(r\)-subgroup of \(K\).
Every nontrivial normal subgroup of a finite \(r\)-group meets its centre
nontrivially, so
\[
 1\neq Z(P)\cap P\cap K\leq C_K(h),
\]
contrary to the fixed-point-free Frobenius action.
\end{proof}

\begin{theorem}[Finite seed classification]\label{thm:finite-seeds}
Let \(A\) be a finite group and \(p\) a prime.  Then
\(\Vp p{A\wr C_p}\) is a subgroup if and only if exactly one of the
following holds:
\begin{enumerate}
\item \(p\nmid|A|\);
\item \(A\) is a nontrivial elementary abelian \(p\)-group;
\item \(A\) is a nonabelian semi-extraspecial \(p\)-group and
      \(\Vp pA=A'\);
\item \(A=K\rtimes C_p\) is a Frobenius group with nontrivial
      \(p'\)-kernel \(K\);
\item \(p=2\) and \(A=K\rtimes Q_8\) is a Frobenius group with nontrivial
      abelian kernel \(K\) of odd order.
\end{enumerate}
In branch \(3\), the power-surjectivity condition is automatic for
\(p=2\), but is a genuine additional condition for odd \(p\).
\end{theorem}

Here \(K\) denotes the Frobenius kernel, and the displayed subgroup
\(C_p\) or \(Q_8\) is a Frobenius complement.

\begin{proof}
By \Cref{lem:finite-surjective}, the surjective branch of
\Cref{thm:criterion} is precisely branch \(1\).  Suppose now that the proper
branch holds:
\begin{equation}\label{eq:proper-finite}
 \Vp pA=A'<A,\qquad x^A=xA'\quad(x\notin A').
\end{equation}
If \(A\) is abelian, then \(A'=1\), so \(A\) has exponent \(p\).  This is
branch \(2\).

Assume that \(A\) is nonabelian.  Then \eqref{eq:proper-finite} says that
\(A\) is a finite Camina group and \(A/A'\) has exponent \(p\).  We apply
the three alternatives of \Cref{prop:camina-structure-package}.

Suppose \(A\) is a \(q\)-group.  Since the nontrivial quotient \(A/A'\) is
both a \(q\)-group and of exponent \(p\), one has \(q=p\).  In the
class-three case, \Cref{prop:camina-structure-package} gives
\(\exp(A/\gamma_3(A))=p\).  Hence every \(p\)-th power lies in
\(\gamma_3(A)<A'\), contradicting \(\Vp pA=A'\).  Thus \(A\) has class
two.  The proposition already rules out the class-three branch when
\(p=2\), so this reduction covers every prime occurring in the theorem.

Now \(A'\leq Z(A)\).  A central element outside \(A'\) would have a
singleton conjugacy class, contrary to \eqref{eq:proper-finite}; hence
\(Z(A)=A'\).  Moreover
\[
 \Phi(A)=A^pA'=A',
\]
because every \(p\)-th power lies in \(A'\).  It remains to check the
exponent condition in the definition of special.  Since \(A/A'\) has
exponent \(p\), one has \(x^p\in A'\leq Z(A)\) for every \(x\in A\).
Class-two commutator calculus therefore gives
\[
 [x,y]^p=[x^p,y]=1.
\]
The central subgroup \(A'\) is generated by such commutators, so it is
elementary abelian.  Thus \(A\) is special, and the class-two Camina
property identifies it as semi-extraspecial.  The remaining equality
\(\Vp pA=A'\) is exactly the additional condition in branch \(3\).

For odd \(p\), the subgroup \(A'\) has exponent \(p\), and class-two
collection gives
\[
 (xy)^p=x^py^p[y,x]^{\binom p2}=x^py^p.
\]
For \(z\in A'\), centrality and \(z^p=1\) give
\((xz)^p=x^pz^p=x^p\), so \(xA'\mapsto x^p\) is well defined.
The displayed collection identity then makes it a linear map
\(A/A'\to A'\), whose
surjectivity is not automatic.  For \(p=2\) the square map is quadratic;
its surjectivity for every semi-extraspecial \(2\)-group is proved in
\Cref{thm:bent-square}.

In the cyclic-complement Frobenius branch write \(A=K\rtimes H\).
Since \(H\) is abelian, \(A'\leq K\), while
\Cref{lem:frobenius-displacement} gives
\(K=[K,\langle h\rangle]\leq A'\) for \(1\neq h\in H\).  Hence \(A'=K\), while
\(A/A'\cong H\) is cyclic of exponent \(p\).  Thus \(H\cong C_p\),
giving branch \(4\).

In the quaternion-complement branch
\Cref{lem:frobenius-displacement} likewise gives \(K\leq A'\), while
passage to \(A/K\cong Q_8\) gives
\[
 A'=K\rtimes Q_8'=K\rtimes\langle z\rangle,
\]
where \(z\) is the central involution of \(Q_8\).  Therefore
\[
 A/A'\cong Q_8/Q_8'\cong C_2^2.
\]
The exponent condition forces \(p=2\), giving branch \(5\).  The map
\(\delta_z\) is bijective, and it follows that \(z\) acts by inversion:
if \(x=\delta_z(y)=y^{-1}zyz^{-1}\), then
\(zxz^{-1}=x^{-1}\).  Since inversion is an
automorphism of \(K\), the kernel \(K\) is abelian.  Also \(K\) and the
Frobenius complement have coprime orders by
\Cref{lem:frobenius-coprime}.  Hence \(K\) has odd order.  This completes
necessity.

For sufficiency, branches \(1\) and \(2\) follow immediately from
\Cref{thm:criterion}, and branch \(3\) does so by its hypotheses.  Consider
branch \(4\).  The fixed-point-free \(C_p\)-action implies
\(p\nmid|K|\) by \Cref{lem:frobenius-coprime}, so the \(p\)-power map is
onto \(K\).  Every \(p\)-th
power in \(A\) maps trivially to \(A/K\cong C_p\), and hence
\[
 \Vp pA=K=A'.
\]
For \(1\neq h\in C_p\),
\Cref{lem:frobenius-displacement} makes \(\delta_h\) bijective.  Since
\[
 h^y=y^{-1}hy=\delta_h(y)h,
\]
conjugation by \(K\) fills \(Kh\).  Now take an arbitrary
\(x=kh\notin K\).  Bijectivity of \(\delta_h\) makes \(x\) conjugate to
\(h\), while the cyclic complement centralizes \(h\); hence
\[
 x^A=h^A=Kh=xK=xA'.
\]
This verifies the Camina condition for every element outside \(A'\).

Finally consider branch \(5\).  With \(z\) as above,
\[
 A'=K\rtimes\langle z\rangle.
\]
Since \(A/A'\cong C_2^2\), every square in \(A\) lies in \(A'\).
Squares in the odd-order abelian group \(K\) cover \(K\).  If \(h\in Q_8\)
has order four, additive notation on \(K\) gives
\[
 (k,h)^2=((1+h)k,z).
\]
As endomorphisms of \(K\),
\[
 (1-h)(1+h)=1-h^2=1-z=2.
\]
Multiplication by \(2\) is invertible on \(K\).  Hence the composite
\((1-h)(1+h)\) is bijective, so \(1+h\) is injective and therefore
bijective on the finite group \(K\).  The squares cover \(Kz\), and hence
\(\Vp2A=A'\).

It remains to make the Camina condition explicit.  Conjugation by \(K\)
fills \(Kh\), because \(\delta_h\) is bijective for every
order-four \(h\in Q_8\).  Inside \(Q_8\), the conjugacy class of \(h\) is
\(\{h,h^{-1}\}=\{h,hz\}\).  Conjugating first by \(K\) and then by the
quaternion complement therefore fills
\[
 Kh\cup Khz=A'h.
\]
These are exactly the three nonidentity \(A'\)-cosets, so
for an arbitrary \(x\notin A'\), choose an order-four \(h\in Q_8\) with
\(x\in A'h\).  The same two conjugations show that \(x\) is conjugate to
either \(h\) or \(hz\), which are conjugate in \(Q_8\).  Therefore
\[
 x^A=A'h=xA'.
\]
\Cref{thm:criterion} applies.
\end{proof}

\begin{corollary}\label{cor:p-group-seeds}
Let \(A\) be a nontrivial finite \(p\)-group.  Then
\(\Vp p{A\wr C_p}\) is a subgroup if and only if either \(A\) is
elementary abelian, or \(A\) is nonabelian semi-extraspecial with
\(\Vp pA=A'\).  In particular, a finite nonabelian \(2\)-group is a seed
if and only if it is semi-extraspecial.
\end{corollary}

\begin{remark}[Dependency boundary]\label{rem:finite-source-boundary}
The reduction in \Cref{thm:finite-seeds} uses the published classification
of finite Camina groups, its corrected quaternion-complement argument, and
the class-three exponent theorem collected in
\Cref{prop:camina-structure-package}.  The wreath criterion and the
power-surjectivity tests are proved here.
\end{remark}

## semiextraspecial

【机器翻译待补】

\label{sec:semiextraspecial}

We now prove the square-surjectivity assertion deferred in
\Cref{thm:finite-seeds}.  Let \(A\) be a finite semi-extraspecial
\(2\)-group and write
\[
 Z=Z(A),\qquad V=A/Z.
\]
Both are vector spaces over \(\F_2\).  Write
\[
 |V|=2^{2n},\qquad |Z|=2^m.
\]
The even dimension of \(V\) follows, for example, by passing to any
extraspecial quotient \(A/N\).

Because \(A\) is special, squares lie in \(Z\) and \(Z\) is elementary
abelian.  Thus
\[
 q:V\longrightarrow Z,\qquad q(xZ)=x^2
\]
is well defined.  Its polar form is the commutator bimap
\[
 b(v,w)=q(v+w)+q(v)+q(w).
\]
This quadratic encoding is classical rather than a novelty claim:
\citet[Section~2.1 and Theorem~2.1]{kaurKulshrestha2015} associate
\(q(xZ)=x^2\) to a special \(2\)-group and record the converse
reconstruction, while their Section~2.3 studies the scalar components
\(\lambda\circ q\).  The point needed here is more specific.  For a
semi-extraspecial group every nonzero component of the polar bimap is
nondegenerate, equivalently every nonzero vector derivative of \(q\) is
balanced; Nyberg's criterion then places this familiar group-theoretic
map in the vectorial-bent class.

Semi-extraspecial groups are class-two Camina groups
\citep[Theorem~1.2]{verardi1987};
equivalently, by \citet[Theorem~5.2]{lewis2017semi},
\begin{equation}\label{eq:commutator-surjective}
 b(v,V)=Z\qquad(0\neq v\in V).
\end{equation}
For completeness, \eqref{eq:commutator-surjective} can also be read
directly from the definition.  If \([x,A]\) were contained in a maximal
subgroup \(N<Z\), then \(xN\) would be central in the extraspecial quotient
\(A/N\), forcing \(x\in Z\).

\begin{definition}\label{def:perfect-nonlinear}
Let \(U\) and \(Y\) be finite vector spaces over \(\F_2\).  A map
\(F:U\to Y\) is \emph{perfect nonlinear} if, for every \(0\neq a\in U\),
the derivative
\[
 D_aF(x)=F(x+a)+F(x)
\]
is balanced, meaning that each \(y\in Y\) occurs exactly
\(|U|/|Y|\) times.  A Boolean function \(f:U\to\F_2\), with
\(\dim U=2n\), is \emph{bent} if every Walsh coefficient has absolute
value \(2^n\).  The map \(F\) is \emph{vectorial bent} if
\(\lambda\circ F\) is bent for every nonzero
\(\lambda\in Y^\vee\).
\end{definition}

For maps between binary vector spaces these two map-level conditions are
equivalent.  Indeed, \(D_aF\) is balanced exactly when
\[
 \sum_{x\in U}(-1)^{\lambda(D_aF(x))}=0
 \quad\text{for every }0\neq\lambda\in Y^\vee.
\]
The Boolean derivative criterion for bentness says that the right-hand
condition, for every \(a\neq0\), is equivalent to every nonzero component
\(\lambda\circ F\) being bent
\citep[Theorems~2.3 and 3.1]{nyberg1991}.  This is the convention used
below.

\begin{theorem}[The bent square map]\label{thm:bent-square}
The map \(q:V\to Z\) is perfect nonlinear, equivalently vectorial Boolean
bent.  One has \(m\leq n\), and for every \(z\in Z\),
\begin{equation}\label{eq:fibre-bound}
 |q^{-1}(z)|
 \geq
 2^{n-m}\bigl(2^n-2^m+1\bigr)>0.
\end{equation}
In particular,
\[
 \Vp2A=Z(A).
\]
\end{theorem}

\begin{proof}
For \(0\neq a\in V\), the derivative of \(q\) is
\[
 D_aq(v)=q(v+a)+q(v)=q(a)+b(v,a).
\]
By \eqref{eq:commutator-surjective}, the linear map \(b(-,a):V\to Z\)
is onto.  Hence every derivative \(D_aq\) is balanced, which is the
definition of perfect nonlinearity.

The classical semi-extraspecial centre bound is
Lemma~2.1(2)--(3) of \citet{brennerCaminaLewis2025}: in the present
notation it states
\[
 |Z|^2\leq |A:Z|,\qquad\text{that is,}\qquad
 2^{2m}\leq2^{2n}.
\]
Hence \(m\leq n\).  This is also the standard vectorial-bent dimension
bound.

We include a short Fourier proof of the fibre estimate.  For
\(\lambda\in Z^\vee=\operatorname{Hom}(Z,\F_2)\), put
\[
 Q_\lambda=\lambda\circ q,\qquad
 S_\lambda=\sum_{v\in V}(-1)^{Q_\lambda(v)}.
\]
If \(\lambda\neq0\), then the polar form
\(\lambda\circ b\) is nondegenerate.  Indeed, a nonzero radical vector
\(a\) would make \(\lambda\) vanish on
\(b(a,V)=Z\).  Therefore
\[
\begin{aligned}
 S_\lambda^2
 &=\sum_{u\in V}(-1)^{Q_\lambda(u)}
   \sum_{v\in V}(-1)^{\lambda(b(v,u))}\\
 &=2^{2n},
\end{aligned}
\]
because the inner character sum vanishes unless \(u=0\).  Thus
\(|S_\lambda|=2^n\) for every nonzero \(\lambda\).

Fourier inversion on \(Z\) now gives
\[
\begin{aligned}
 |q^{-1}(z)|
 &=2^{-m}\sum_{\lambda\in Z^\vee}
   (-1)^{\lambda(z)}S_\lambda\\
 &\geq
 2^{-m}\left(2^{2n}-(2^m-1)2^n\right)\\
 &=2^{n-m}\bigl(2^n-2^m+1\bigr).
\end{aligned}
\]
The last expression is positive because \(m\leq n\).  Hence \(q\) is
onto.  Since every square lies in \(Z\), this is precisely
\(\Vp2A=Z\).
\end{proof}

\begin{remark}[Relation to the quadratic-map literature]
The theorem does not introduce the square-map encoding of special
\(2\)-groups, nor the general value-distribution theory of perfect
nonlinear maps.  Its contribution is the bridge
\[
 \begin{gathered}
 \text{semi-extraspecial commutator surjectivity}\\
 \Downarrow\\
 \text{balanced derivatives of }q
 \ \Longleftrightarrow\ \text{vectorial bentness},
 \end{gathered}
\]
and the use of the resulting surjectivity and fibre bound in the
power-value closure problem.
\end{remark}

The bound \eqref{eq:fibre-bound} is the specialization of the general
perfect-nonlinear fibre bound of K{\"o}lsch and Polujan
\citep[Theorem~2.4 and Corollary~2.7]{kolschPolujan2024}.  The proof above
is retained to make the
surjectivity used by the group-theoretic argument transparent; no
independent value-distribution priority is asserted.

\begin{theorem}[Square-wreath structure]\label{thm:square-wreath}
Let \(A\) be a finite semi-extraspecial \(2\)-group with parameters
\(|A:Z(A)|=2^{2n}\) and \(|Z(A)|=2^m\), and put
\(W=A\wr C_2\).  Then
\begin{align*}
 |W|&=2^{4n+2m+1},&
 \exp(W)&=8,\\
 \Vp2W&=W'=\Phi(W)\cong A\times Z(A),&
 |\Vp2W|&=2^{2n+2m}.
\end{align*}
The subgroup \(\Vp2W\) is nonabelian and not powerful.
\end{theorem}

\begin{proof}
By \Cref{thm:bent-square},
\(\Vp2A=Z(A)=A'\).  The class-two Camina property gives
\(x^A=xZ(A)\) outside \(Z(A)\).  Thus \Cref{thm:criterion} applies, and
\Cref{thm:structural-position} gives
\[
 \Vp2W=W'=\Phi(W).
\]
The fibre product is
\[
 \{(x,y)\in A\times A:xZ=yZ\}.
\]
The map
\[
 A\times Z\longrightarrow\Vp2W,\qquad
 (a,z)\longmapsto(a,az)
\]
is an isomorphism, because \(Z\) is central.

The order formulas follow from \(|A|=2^{2n+m}\).  A special \(2\)-group
has exponent at most \(4\), and nonabelianity rules out exponent \(2\);
hence \(A\) has exponent \(4\).  It follows directly that \(W\) has
exponent at most \(8\).  If \(a\in A\) has order \(4\), then the switched
element \((a,1)t\) has square \((a,a)\), so it has order \(8\).

Finally \(\Vp2W\cong A\times Z\) is nonabelian and has exponent \(4\).
If it were a powerful \(2\)-group, its derived subgroup would lie in its
fourth-power subgroup, which is trivial.  This contradicts the
nonabelianity of \(A\).
\end{proof}

\begin{corollary}[Extraspecial families]\label{cor:extraspecial}
If \(A\) is an extraspecial \(2\)-group of order \(2^{2n+1}\), then
\(A\wr C_2\) has order \(2^{4n+3}\), exponent \(8\), and
\[
 \Vp2{A\wr C_2}\cong A\times C_2
\]
of order \(2^{2n+2}\).  Both extraspecial types therefore give infinite
families.  At \(n=1\), the seeds are \(D_8\) and \(Q_8\).
\end{corollary}

\begin{corollary}[Unitriangular families]\label{cor:unitriangular}
Let \(q=2^r\) and \(A=\operatorname{UT}_3(\F_q)\).  Then
\[
 |A\wr C_2|=2q^6=2^{6r+1},
 \qquad
 |\Vp2{A\wr C_2}|=q^4=2^{4r},
\]
and the conclusions of \Cref{thm:square-wreath} hold.
\end{corollary}

\begin{proof}
Write
\[
 u(a,b,c)=
 \begin{pmatrix}
 1&a&c\\0&1&b\\0&0&1
 \end{pmatrix}.
\]
In characteristic \(2\),
\[
 u(a,b,c)^2=u(0,0,ab),
\]
so the square values cover the centre
\(\{u(0,0,c):c\in\F_q\}\).  The commutator of
\(u(a,b,c)\) and \(u(a',b',c')\) has central coordinate
\(ab'+a'b\).  For fixed \((a,b)\neq(0,0)\), this is a nonzero
\(\F_q\)-linear functional of \((a',b')\), and hence is onto.  Thus \(A\)
has \(A'=Z(A)\).  Since its squares also cover \(Z(A)\),
\(\Phi(A)=A^2A'=Z(A)\); this subgroup is elementary abelian.  The displayed
commutator surjectivity then shows directly that \(A\) is
semi-extraspecial.  Now \(|A|=q^3\), \(|Z(A)|=q\), and
\Cref{thm:square-wreath} applies.
\end{proof}

## kourovka

【机器翻译待补】

\label{sec:kourovka}

We can now isolate the exact answer supplied by cyclic wreath products.

\begin{theorem}\label{thm:kourovka-negative}
There are infinitely many finite \(2\)-groups of exponent \(8\) whose
square-value sets are subgroups that are neither abelian nor powerful.
Consequently the \(2\)-primary subquestion of KOU-21.137 has a negative
answer.
\end{theorem}

\begin{proof}
Take any finite nonabelian semi-extraspecial \(2\)-group \(A\) and set
\(W=A\wr C_2\).  By \Cref{thm:square-wreath}, \(W\) has exponent \(8\)
and
\[
 \Vp2W=W'=\Phi(W)\cong A\times Z(A).
\]
This subgroup is nonabelian and has exponent \(4\), so its fourth-power
subgroup is trivial.  It therefore fails the defining condition
\((\Vp2W)'\leq(\Vp2W)^4\) for a powerful \(2\)-group.  Infinite
families of pairwise different orders follow from either
\Cref{cor:extraspecial} or \Cref{cor:unitriangular}.
\end{proof}

The smallest wreath seeds in \Cref{cor:extraspecial} are \(D_8\) and
\(Q_8\).  They give groups of order \(128\):
\[
 D_8\wr C_2,\qquad Q_8\wr C_2.
\]
For either seed \(A\), the square subgroup is \(A\times C_2\), of order
\(16\).  In particular,
\[
 \Vp2{D_8\wr C_2}\cong C_2\times D_8,\qquad
 \Vp2{Q_8\wr C_2}\cong C_2\times Q_8.
\]
As noted in \Cref{sec:introduction}, the first of these examples was already
made public in a Lean development \citep{judin2026}.  The structural theorem
explains why it works and supplies all semi-extraspecial seeds; it is not a
claim to rediscover that individual group.

The argument also clarifies why the direct odd-prime analogy is different.
Let \(p\) be odd and let \(A\) be a nonabelian exponent-\(p\)
semi-extraspecial group.  Then \(\Vp pA=\{1\}\neq A'\), so
\Cref{thm:criterion} says that \(\Vp p{A\wr C_p}\) is not closed.
On the other hand, if an odd-prime semi-extraspecial seed has exponent
\(p^2\) and its \(p\)-power map is onto \(A'\), then its wreath product
does have a closed value subgroup, by \Cref{thm:finite-seeds}.  In this
case choose \(a\in A\) with \(a^p\neq1\).  For
\[
 w=((a,1,\ldots,1)t)\in A\wr C_p
\]
the coordinate formula gives \(w^p=(a,\ldots,a)\), which has order
\(p^2\).  Thus \(w\) has order \(p^3\); conversely the coordinate formula
gives the upper bound \(p^3\).  The wreath product therefore has exponent
exactly \(p^3\) and falls outside the exponent-\(p^2\) regime in
KOU-21.137.

There is a second structural asymmetry.  In every proper closed case,
\Cref{thm:structural-position} gives
\[
 [W':\Vp pW]=|A/A'|^{p-2}.
\]
At \(p=2\) this index is one, forcing the raw square values to coincide
with \(W'\) and, for finite \(2\)-group seeds, with \(\Phi(W)\).  At odd
primes the value subgroup is strictly smaller.  Thus the successful
square construction rests on a diagonal--augmentation coincidence that
has no direct odd-prime counterpart.  Nothing in the present paper settles
the remaining odd-prime subquestion.

## order128

【机器翻译待补】

\label{sec:order128}

For a finite \(2\)-group \(G\), let \(\mathcal T(G)\) denote the conjunction
\[
 \exp(G)=8,\qquad
 \Vp2G\leq G,\qquad
 \Vp2G\text{ is nonabelian}.
\]
The notation \(\Vp2G\leq G\) means that the raw square-value set is a
subgroup.  The GAP SmallGroups library provides every isomorphism type at
the \(2\)-power orders considered below
\citep{bescheEickObrien2002,gap2022,smallgrp}.

\begin{theorem}[Computer-assisted minimum classification]
\label{thm:minimum-computational}
No group of order less than \(128\) satisfies \(\mathcal T\).  At order
\(128\), precisely
\[
 G_i=\SG{128}{i},\qquad 928\leq i\leq937,
\]
satisfy \(\mathcal T\).
\end{theorem}

\begin{proof}
The certified computation traverses every isomorphism type at orders
\[
 1,2,4,8,16,32,64,128.
\]
The numbers of catalogue groups are respectively
\[
 1,1,2,5,14,51,267,2328,
\]
for a total of \(2669\).  The result by order is shown in
\Cref{tab:minimum-scan}.  A table-only Python/NumPy route reconstructs
the identity, inverses, element orders, exponent, square-value set,
closure, noncommutativity, derived subgroup, and Frattini subgroup from
complete Cayley tables, and verifies all associativity triples.  A GAP
route separately evaluates the semantic group predicates.  The two
predicate implementations share the SmallGroups catalogue and exporter,
but not the target-predicate code.  The certificate is emitted only when
they agree on every per-order count and on the ordered hit list.  The exact
implementation and integrity data are recorded in
\Cref{sec:reproducibility}.
\end{proof}

\begin{table}[htbp]
\centering
\caption{Complete SmallGroups scan for the target property.  Each of the
last three predicate columns is conditioned on \(\exp(G)=8\).  Within
that stratum, ``nonabelian \(\Vp2G\)'' counts raw square-value sets
containing a noncommuting pair, whether or not they are closed.}
\label{tab:minimum-scan}
\small
\begin{tabular}{rrrrrr}
\toprule
\(|G|\)&groups&\(\exp=8\)&closed \(\Vp2G\)&
nonabelian \(\Vp2G\)&target\\
\midrule
1   &1    &0    &0   &0  &0\\
2   &1    &0    &0   &0  &0\\
4   &2    &0    &0   &0  &0\\
8   &5    &1    &1   &0  &0\\
16  &14   &5    &5   &0  &0\\
32  &51   &21   &11  &0  &0\\
64  &267  &137  &60  &4  &0\\
128 &2328 &1269 &493 &55 &10\\
\bottomrule
\end{tabular}
\end{table}

The ten hits have a strikingly uniform profile.

\begin{proposition}\label{prop:ten-profile}
For \(928\leq i\leq937\),
\[
 \Vp2{G_i}=G_i'=\Phi(G_i),\qquad
 |\Vp2{G_i}|=16,\qquad
 G_i/G_i'\cong C_2^3.
\]
Each \(G_i\) has nilpotency class \(4\), generator rank \(3\), centre of
order \(2\), lower-central-series orders
\[
 128,16,4,2,1,
\]
and derived-series orders
\[
 128,16,2,1.
\]
The individual invariants are listed in \Cref{tab:ten-groups}.
\end{proposition}

\begin{table}[htbp]
\centering
\caption{The ten groups.  The three middle columns count elements of exact
order \(2,4,8\), respectively.}
\label{tab:ten-groups}
\begin{tabular}{rrrrrl}
\toprule
\(i\)&\(\#|x|=2\)&\(\#|x|=4\)&\(\#|x|=8\)&
\(|\Aut(G_i)|\)&\(G_i'\)\\
\midrule
928&43&68&16&512 &\(C_2\times D_8\)\\
929&27&84&16&256 &\(C_2\times D_8\)\\
930&27&84&16&512 &\(C_2\times D_8\)\\
931&35&76&16&512 &\(C_2\times D_8\)\\
932&35&76&16&256 &\(C_2\times D_8\)\\
933&19&92&16&512 &\(C_2\times D_8\)\\
934&35&44&48&1536&\(C_2\times Q_8\)\\
935&19&60&48&512 &\(C_2\times Q_8\)\\
936&27&52&48&512 &\(C_2\times Q_8\)\\
937&11&68&48&1536&\(C_2\times Q_8\)\\
\bottomrule
\end{tabular}
\end{table}

The endpoints are the two smallest wreath examples:
\[
 G_{928}\cong D_8\wr C_2,\qquad
 G_{937}\cong Q_8\wr C_2.
\]
Only these two are ordinary wreath products.  Indeed, an \(A\wr C_2\) of
order \(128\) has \(|A|=8\), and checking the five groups of order \(8\)
gives catalogue IDs
\[
 67,\ 628,\ 928,\ 937,\ 1578.
\]

\subsection{A common central quotient}\label{subsec:common-quotient}

The ten entries admit a common description that does not depend on their
catalogue labels.  We use
\([x,y]=x^{-1}y^{-1}xy\), and omitted commutators are trivial.  Define
\[
\begin{aligned}
\mathcal Q=\langle q_1,\ldots,q_6\mid\;&q_i^2=1\ (1\leq i\leq6),\\
 &[q_2,q_1]=q_4,\quad [q_3,q_1]=q_5,\\
 &[q_4,q_3]=q_6,\quad [q_5,q_2]=q_6\rangle .
\end{aligned}
\]
Collection gives
\[
 |\mathcal Q|=64,\quad \exp(\mathcal Q)=4,\quad
 \class(\mathcal Q)=3,\quad
 |Z(\mathcal Q)|=2,\quad |\mathcal Q'|=8.
\]
For reference, \(\mathcal Q\cong\SG{64}{138}\), but the presentation is the
definition used here.

\begin{theorem}[Computer-assisted common quotient]\label{thm:common-quotient}
For a group \(G\) of order \(128\),
\[
\mathcal T(G)
\quad\Longleftrightarrow\quad
 |Z(G)|=2\ \text{ and }\ G/Z(G)\cong\mathcal Q.
\]
Among isomorphism types of groups \(G\) of order \(128\), exactly ten have
\(|Z(G)|=2\) and \(G/Z(G)\cong\mathcal Q\); they are precisely the ten
groups in \Cref{thm:minimum-computational}.  In every one,
\[
 Z(G)\leq G',
\qquad
 G/\gamma_3(G)\cong\SG{32}{27}.
\]
Thus they are stem central extensions of \(\mathcal Q\) by \(C_2\).
\end{theorem}

\begin{proof}
The verifier first forms the quotient of the free group on
\(q_1,\ldots,q_6\) by every displayed power relation, the four displayed
nontrivial commutator relations, and the remaining trivial commutators.  It
calls GAP's \texttt{IsomorphismPcGroup} on that finitely presented quotient.
This interface returns an isomorphism from its source onto an isomorphic pc
group, not an epimorphism onto an unspecified finite quotient.  The script
explicitly asserts that the map's source is the displayed quotient and that
the map is bijective before taking its image.  It then checks directly that
the exact presented group's order, exponent, class, centre, and
derived-subgroup order are \(64,4,3,2,8\), respectively.  Only after this
presentation-level check does it call \texttt{IdGroup}, obtaining
\([64,138]\).

It then constructs two lists by traversing all
\(\texttt{NumberSmallGroups}(128)=2328\) catalogue entries.  For the first
list it computes
\[
 \exp(G),\qquad S=\{g^2:g\in G\},\qquad \langle S\rangle
\]
and accepts precisely when \(\exp(G)=8\),
\(|S|=|\langle S\rangle|\), and \(\langle S\rangle\) is nonabelian.  For
the second list it computes \(Z=Z(G)\) and accepts precisely when
\(|Z|=2\) and \(\texttt{IdGroup}(G/Z)=[64,138]\).  The program asserts
that both lists, independently, are exactly
\([928,\ldots,937]\), and then asserts their equality.  Since the
SmallGroups traversal contains one representative of every isomorphism
type of order \(128\), equality of the two complete lists proves both
directions and exhaustion within the declared catalogue.

Finally, for every accepted entry the verifier checks
\[
 Z(G)\leq G',\qquad G/\gamma_3(G)\cong\SG{32}{27},
\]
together with all equalities in \Cref{prop:ten-profile}.  Thus the
additional structural assertions do not follow merely from the coincidence
of the two ID lists; they are tested on each of the ten groups.
\end{proof}

\subsection{Two lift patterns}\label{subsec:lift-patterns}

The common quotient can be lifted constructively.  Let
\(g_1,\ldots,g_7\) be presentation generators and put \(z=g_7\).  The
relations below are ordinary relators in a free group, written in
power--commutator order; they are not assumed a priori to be a consistent
pc presentation.  The verifier forms the finitely presented quotient,
converts it to a pc group, and then checks its order.  In every
presentation below we impose \(z^2=1\) and
\([z,g_i]=1\) for \(1\leq i\leq6\).  For
\(1\leq i<j\leq6\), every commutator \([g_j,g_i]\) not displayed is
imposed equal to \(1\).  Quotienting by \(\langle z\rangle\) gives
\(\mathcal Q\).

For the \(D\)-pattern, with \((a,b,c)\in\F_2^3\), impose
\begin{align*}
&g_1^2=g_4^2=g_5^2=g_6^2=z^2=1,\qquad
  g_2^2=z^a,\quad g_3^2=z^b,\\
&[g_2,g_1]=g_4,\quad [g_3,g_1]=g_5,\quad [g_6,g_1]=z,\\
&[g_5,g_2]=g_6z,\quad [g_4,g_3]=g_6,\quad
  [g_5,g_4]=z,\quad [g_3,g_2]=z^c.
\end{align*}
For the \(Q\)-pattern, impose
\begin{align*}
&g_1^2=g_6^2=z^2=1,\qquad
  g_4^2=g_5^2=z,\qquad
  g_2^2=z^a,\quad g_3^2=z^b,\\
&[g_2,g_1]=g_4,\quad [g_3,g_1]=g_5,\\
&[g_4,g_1]=[g_5,g_1]=[g_6,g_1]=z,\\
&[g_4,g_2]=z,\quad [g_5,g_2]=g_6z,\quad
  [g_4,g_3]=g_6,\\
&[g_5,g_3]=z,\quad [g_5,g_4]=z,\quad
  [g_3,g_2]=z^c.
\end{align*}

\begin{theorem}[Computer-assisted central-lift classification]
\label{thm:lift-classification}
All eight parameter triples give groups of order \(128\) satisfying
\(\mathcal T\) in each pattern.  In lexicographic order
\[
 000,001,010,011,100,101,110,111,
\]
their SmallGroups IDs are
\[
\begin{array}{c|cccccccc}
D&928&931&929&932&929&932&930&933\\
Q&934&936&935&936&935&936&935&937.
\end{array}
\]
The \(D\)-pattern has six parameter orbits and the \(Q\)-pattern has four;
together they exhaust the ten groups in
\Cref{thm:minimum-computational}.
\end{theorem}

\begin{proof}
For each of the sixteen ordinary finite presentations, GAP's
\texttt{IsomorphismPcGroup} constructs a certified bijection from the
presented group to a pc group; the verifier checks \texttt{Source} and
\texttt{IsBijective} and then verifies that the image has order \(128\).
It then computes its centre, checks that the quotient by the centre has ID
\([64,138]\), evaluates \(\mathcal T\) directly, and records the group's
SmallGroups ID.  These operations produce the two displayed rows.  Their sets are
\([928,\ldots,933]\) and \([934,\ldots,937]\); together with
\Cref{thm:common-quotient}, this proves that the two presentation families
exhaust all ten central covers satisfying \(\mathcal T\).

A separate relation-level computation supplies explicit isomorphisms
within the repeated-parameter classes.  Starting from each parameter
triple, it enumerates all six ordered bases of \(\F_2^2\), every
order-two lift of \(g_1G'\), and all corrections of the candidate
\(g_2,g_3\) by elements of \(G'\).  From such a choice it rebuilds
\(g_4,g_5,g_6\) as the prescribed commutators.  A candidate is accepted
only if the resulting seven-tuple generates the order-\(128\) group and
satisfies all seven power relations and all twenty-one ordered commutator
relations of a normalized presentation.  The accepted tuple therefore
induces a surjection from the corresponding order-\(128\) presented group
onto the source group, hence an isomorphism.

In the \(D\)-pattern the accepted changes fix \(c\) and interchange \(a\)
and \(b\).  Thus, for each \(c\), the weights \(0,1,2\) of \((a,b)\) give
three orbits, for a total of six.

In the \(Q\)-pattern put
\[
 w=(a+c,b+c)\in\F_2^2.
\]
Normalized generating changes realize \(\operatorname{GL}(2,2)\) on \(w\)
while fixing \(c\).  For each \(c\), the two orbits \(w=0\) and
\(w\neq0\) give four orbits in total.  The verifier checks every defining
relation after each accepted change and checks generation; these
generating changes prove the positive identifications within each stated
orbit.  The logically separate nonidentification step uses the distinct
SmallGroups IDs of the ten orbit representatives: different catalogue IDs
denote nonisomorphic groups, so no additional isomorphisms can merge the
six \(D\)-orbits or the four \(Q\)-orbits.  Thus the orbit computation is
not inferred only from repeated catalogue IDs, while the absence of
further abstract isomorphisms is certified by the complete catalogue.
\end{proof}

\begin{remark}\label{rem:cohomology-boundary}
The two patterns and their finite generating-change orbits give a
constructive classification of the ten lifts.  We do not claim that the
three binary parameters form a coordinate system on
\(H^2(\mathcal Q,C_2)\), nor that the computation is a cohomological classification
of every central extension outside the stated order and centre conditions.
\end{remark}

\subsection{The order-64 boundary}

The assertions in this subsection are computer-assisted.  The complete
sub-\(128\) loop and all profile assertions are in
\path{supplement/validate_order128_structure.g}; its terminal transcript is
\path{supplement/order128_structure.txt}, with both hashes recorded in
\path{supplement_manifest.md}.

The four groups
\[
 \SG{64}{32},\quad\SG{64}{33},\quad
 \SG{64}{36},\quad\SG{64}{37}
\]
are the only groups below order \(128\) that have exponent \(8\) and
nonabelian Frattini subgroup.  Each has \(12\) square values, generating
its Frattini subgroup of order \(16\), but the raw value set is not closed.
The first pair has Frattini subgroup \(C_2\times D_8\), and the second pair
has \(C_2\times Q_8\).  They are therefore exact near misses: the
nonabelian subgroup generated by the squares already exists at order
\(64\), while raw-value closure first appears at order \(128\).

## reproducibility

【机器翻译待补】

\label{sec:reproducibility}

This section separates three kinds of support used in the paper:
human-readable proof, bounded theorem regression, and exhaustive
catalogue computation.  The proofs of
\Cref{thm:criterion,thm:structural-position,thm:finite-seeds,thm:bent-square}
are mathematical arguments independent of the scans.  The bounded
regressions are falsification checks for those arguments.  By contrast,
\Cref{thm:minimum-computational,thm:common-quotient,thm:lift-classification}
are explicitly computer-assisted classification theorems.

\subsection{Two predicate implementations for the minimum theorem}

The first route begins with complete multiplication tables exported from
GAP.  The exporter is deliberately predicate-free: it records only
software versions, catalogue coordinates, tables, and table hashes.
A Python/NumPy verifier then independently performs the following tasks.
\begin{enumerate}
\item It requires the exact catalogue counts and every expected
      \((|G|,i)\) coordinate exactly once.  Duplicate envelope records,
      duplicate coordinates, and out-of-range identifiers are rejected.
\item It checks that every row and column is a permutation, finds the
      unique two-sided identity and inverses, and checks all
      \(|G|^3\) associativity triples for every group.
\item It computes every element order and the exponent.
\item It computes the raw square-value set, tests inverse and product
      closure, and tests whether that set contains a noncommuting pair.
\item It constructs the derived subgroup from commutators and the Frattini
      subgroup as \(G^2G'\).
\end{enumerate}
Vectorization changes the running time but not the set of triples or
entries tested.

The second route uses GAP group objects and native predicates.  It
separately records all per-order counts and the final hit IDs.  For every
hit it also computes the square, derived, Frattini, and centre subgroups,
nilpotency class, generator rank, automorphism-group order, element-order
distribution, and central-series data.  The final certificate is written
only if the two routes agree exactly.

The implementations are independent at the predicate level: one receives
only tables and reconstructs the operations, whereas the other asks GAP
for group-theoretic invariants.  They nevertheless share the GAP
SmallGroups catalogue and the initial export environment.  Agreement can
therefore expose parser, transport, and predicate-code errors, but not a
catalogue error common to both routes.  The complete submitted supplement
contains the deterministic exporter and its \(15{,}789{,}051\)-byte
compressed table stream, so a reviewer can rerun the table route without
trusting the prose summary.

The trusted computing base is the completeness and coordinate semantics of
SmallGrp \(1.5.3\) at the declared orders; GAP \(4.12.1\) group operations,
quotients, identification, and fp-to-pc conversion; and Python/NumPy table
transport and arithmetic.  The two routes do not independently certify
these shared components.

\subsection{Algorithms for the structural classification}

The common-quotient theorem uses a second complete order-\(128\) traversal,
not a filter applied only to the ten target hits.  The verifier constructs
\(\mathcal Q\) from its free-group presentation and checks its invariants
before identifying it as \(\SG{64}{138}\).  For every catalogue group
\(G\), it separately evaluates the square-value predicate and the
condition
\[
 |Z(G)|=2,\qquad \texttt{IdGroup}(G/Z(G))=[64,138].
\]
It stores both complete ID lists and requires each to equal
\([928,\ldots,937]\).  The centre-in-derived condition, the common
class-two quotient, and the series data are then tested group by group.

The same structural verifier exhausts every SmallGroups entry of
\(2\)-power order below \(128\) before reporting the boundary statement.
It explicitly requires the exponent-eight groups with nonabelian Frattini
subgroup to be exactly
\[
 [64,32],\ [64,33],\ [64,36],\ [64,37],
\]
then checks for each entry that there are \(12\) square values, that they
generate the Frattini subgroup of order \(16\), and that they are not
closed.  Thus the near-miss paragraph is an output of the named exhaustive
verifier, not an uncited catalogue observation.

For the lift theorem, each displayed relation set is first treated as an
ordinary finite presentation.  The exact conversion call is
\texttt{IsomorphismPcGroup}; by GAP's interface it returns an isomorphism
from the supplied group onto an isomorphic pc group.  The script additionally
asserts \texttt{Source(map)=fp\_group} and
\texttt{IsBijective(map)} before taking \texttt{Image(map)}.  Consequently,
the order-\(128\) check is an order check on the full presented group, not
only on a finite quotient.  The verifier then checks the central quotient
and target predicate and identifies all sixteen presentations.  The companion orbit program enumerates all
normalized basis changes, outside-involution lifts, and derived-subgroup
corrections; it accepts a transformed generating tuple only after checking
generation, all power relations, and all commutator relations.  Such a
tuple gives an explicit isomorphism within a parameter orbit.  Distinct
SmallGroups identifiers for the orbit representatives provide the
separate proof that no further abstract isomorphisms merge those orbits.
The full algorithms and their terminal outputs are included in the
supplement, so neither theorem relies on an unnamed black-box predicate.

\subsection{Integrity records}

The computation used GAP \(4.12.1\), SmallGrp \(1.5.3\), and NumPy
\(2.3.5\).  The principal SHA-256 records are
\begin{description}
\item[classification certificate]\mbox{}\\[-2pt]
{\small\texttt{dde78d035b2ba833538a6dfb743a685c}}\\[-2pt]
{\small\texttt{8b1a1b4b16a69084afd11043da45805f}}
\item[native GAP transcript]\mbox{}\\[-2pt]
{\small\texttt{2d6c709df7b94d3160a9ccefeddfd93}}\\[-2pt]
{\small\texttt{bce1ffd1738ac5f6adedba61f9c63636e}}
\item[compressed Cayley-table stream]\mbox{}\\[-2pt]
{\small\texttt{c740fdcc2899e076798d8540a690503d}}\\[-2pt]
{\small\texttt{d3464e5b20fbf6c4ab3be0ef283a624f}}
\end{description}
The submitted supplement includes that \(15{,}789{,}051\)-byte stream,
the \(946{,}412\)-byte classification certificate, the native GAP
transcript, the deterministic exporter, and the verification scripts.
A duplicate is retained in the AMRA research archive.

\paragraph{Code availability.}
The compact bundle includes
\path{verify_smallgroups_classification.py},
\path{gap_predicate_crosscheck.g},
\path{validate_order128_structure.g},
\path{validate_order128_parameter_orbits.g},
\path{validate_general_prime_wreath_criterion.g},
\path{validate_general_prime_finite_seeds.g}, and
\path{validate_semiextraspecial_square_surjectivity.g}.
The certificate and native transcript are included beside these files.
The supplement includes these files under \path{supplement/}; their
manifest and exact replay commands are in
\path{supplement_manifest.md}.  Before journal submission, the same source
archive must additionally be placed in a persistent public or
journal-approved repository.  Inclusion in the present supplement is
inspectable support, but is not a substitute for a durable public deposit.
Complete terminal transcripts for the common-quotient and parameter-orbit
verifiers are included as \path{order128_structure.txt} and
\path{order128_parameter_orbits.txt}.

The ARA-generated file
\path{formal_proof_support_manifest.json} is labelled and used here as a
\emph{computational evidence index}.  The schema filename is retained only
for pipeline compatibility: its empty \texttt{target\_theorems} field and
\texttt{not\_formally\_verified} status record explicitly that no
proof-assistant verification is claimed.

\subsection{Regression summary}

The unrestricted criterion was tested by enumerating actual wreath
products with the named script in the supplement:
\[
\begin{array}{c|c|c|c}
p&\text{seed orders}&\text{groups}&\text{criterion hits}\\
\hline
3&1\text{--}16&42&34\\
5&1\text{--}10&18&16.
\end{array}
\]
An independent finite-seed recognizer checked the five branches across
all \(3596\) SmallGroups catalogue groups of orders at most \(128\):
\[
\begin{array}{c|r|ccccc}
p&\text{criterion hits}&1&2&3&4&5\\
\hline
2&164 &107&7&11&38&1\\
3&2990&2975&4&1&10&0\\
5&3401&3395&3&1&2&0.
\end{array}
\]
The entries in the last five columns are the branch counts from
\Cref{thm:finite-seeds}.  The semi-extraspecial regression separately
scanned the \(2665\) \(2\)-groups of orders \(8\) through \(128\), found
\(11\) semi-extraspecial types, and confirmed square surjectivity for all
of them.

The order-\(128\) structure script produced
\begin{quote}\small
\texttt{PASS|Q\_presentation\_order=64|Q\_id=[64,138]|}\\
\texttt{target\_iff\_central\_cover=10|D\_types=6|Q\_types=4|}\\
\texttt{Camina\_bases=5|near\_misses=4|}\\
\texttt{ordinary\_wreath\_endpoints=[928,937]}
\end{quote}
and the independent parameter script produced
\begin{quote}\small
\texttt{PASS|D\_action=S2\_on\_(a,b)\_with\_c\_fixed|D\_orbits=6|}\\
\texttt{Q\_action=GL(2,2)\_on\_(a+c,b+c)\_with\_c\_fixed|Q\_orbits=4}.
\end{quote}

\subsection{Literature and verification boundaries}

The literature search cutoff is 30 July 2026.  The official problem
statement \citep{kourovka21}, the prior Lean example \citep{judin2026},
and accessible full texts on wreath powers, power closure, Camina groups,
and perfect nonlinear maps were checked.  Only abstract and metadata
records were available for Mann's 2005 paper and Bennett's 2012 thesis
\citep{mann2005,bennett2012}; their exact overlap therefore remains a
priority question.  The supplemental literature record gives the detailed
search record.  The computations have not been externally replicated;
this does not change the stated hypotheses or the internal proofs.

## 讨论

【机器翻译待补】

\label{sec:discussion}

The central mechanism of the paper is rigidity of raw word values.  In
\(A\wr C_p\), values from the base give independent \(p\)-th powers,
whereas values from nontrivial top cosets give Cartesian powers of one
conjugacy class.  The subgroup generated by these two pieces is much easier
to fill than the pieces themselves.  Requiring the raw union to equal that
subgroup forces equality on a single coordinate axis, and hence forces
\(\Vp pA\) to be a subgroup containing \(A'\).  In the proper case, one
additional mixed tuple collapses this to
\(\Vp pA=A'\) and the Camina condition.  This explains why the closure
criterion is stronger than a formula that merely counts or recognizes
powers.

The finite classification is a synthesis rather than a new classification
of Camina groups.  Its inputs are the Dark--Scoppola--Lewis structure,
including the corrected quaternion-complement branch
\citep{darkScoppola1996,lewis2014,isaacsLewis2015}, the class-three exponent
restriction \citep{lewis2018}, and the established equivalence between
class-two Camina and semi-extraspecial groups
\citep{verardi1987,brennerCaminaLewis2025}.  The additional content is the
power-value filter imposed by \Cref{thm:criterion}: in a
semi-extraspecial \(p\)-group the raw \(p\)-power map must cover \(A'\),
whereas the Frobenius branches satisfy the condition through
fixed-point-free action.

The equality
\[
 \Vp2{A\wr C_2}=(A\wr C_2)'=\Phi(A\wr C_2)
\]
is not an isolated coincidence.  It is the equality of two subspaces of
\(\Base{(A/A')}2\): the diagonal and the augmentation kernel.  At an odd
prime these subspaces differ by \(p-2\) copies of \(A/A'\), as measured by
\eqref{eq:derived-index}.  This linear-algebraic difference is a concise
reason that the exponent-eight construction does not simply transfer to
the exponent-\(p^2\) odd-prime problem.

The order-\(128\) computation supplies a second kind of explanation.  The
threshold is not merely the order of the known wreath example.  The
computer-assisted boundary scan in \Cref{sec:reproducibility} finds that at
order \(64\), four groups already have the correct nonabelian
Frattini-subgroup types, but their \(12\) square values fail closure.  At
order \(128\), ten
central lifts of one common quotient repair closure.  Only two of those
lifts are ordinary wreath products, so the minimum layer contains a
larger central-extension phenomenon than the seed construction alone
reveals.

Two mathematical directions remain.  The odd-prime subquestion requires a
mechanism that preserves exponent \(p^2\), which the wreath criterion alone
does not provide.  The two order-\(128\) lift patterns also invite a
cohomological explanation of their parameter orbits; the present result
claims only the exhaustive relation-level classification.

## 结论

【机器翻译待补】

\label{sec:conclusion}

We have converted the raw \(p\)-power values in \(A\wr C_p\) into an exact
closure criterion.  In the proper case the seed is Camina off its derived
subgroup and the value subgroup is a fibre product over \(A/A'\).  The
finite criterion has five structural branches; for nonabelian finite
\(2\)-group seeds, it is equivalent to being semi-extraspecial.

The semi-extraspecial square map is perfect nonlinear and onto the centre.
Its wreath product therefore has exponent \(8\), while its square values
form the nonabelian subgroup
\[
 (A\wr C_2)'=\Phi(A\wr C_2)\cong A\times Z(A).
\]
The existence of a negative \(2\)-primary example was already public.  The
results proved here give the structural mechanism and its sharpening:
the complete catalogue computation shows that order \(128\) is minimal,
exactly ten isomorphism types occur, and they are the \(6+4\) central
lifts of a common order-\(64\) quotient described in
\Cref{sec:order128}.

The odd-prime problem remains open.
