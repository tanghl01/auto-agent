# Erdős #1063: quantitative BHP cluster deletion

## Theorem

Let \(L_k=\operatorname{lcm}(1,\ldots,k-1)\).  There is an absolute
\(c>0\) such that, for all sufficiently large \(k\),

\[
n_k\le L_k\exp(-c k^{19/40}\log k).
\]

The only nonstandard external input is the published final estimate of
Baker--Harman--Pintz:

\[
\pi(x+x^{21/40})-\pi(x)>
\frac9{100}\frac{x^{21/40}}{\log x}
\]

for all sufficiently large \(x\).

## 1. General deletion lemma

Let \(\mathcal P\) be distinct primes satisfying
\(\sqrt{k}<p<k\) and \(p\nmid k\).  Put

\[
u_p=\lfloor k/p\rfloor,\quad
a_p=k-u_pp,\quad
c_p=p-a_p=(u_p+1)p-k,
\]
\[
P=\prod_{p\in\mathcal P}p,\quad
A=kL_k/P,\quad
B=\sum c_p,\quad
\alpha=\sum c_p/p.
\]

Since \(p^2>k\), every selected \(p\) occurs exactly once in \(L_k\), so
\(A\) is an integer and a unit modulo every selected \(p\).  If
\(\alpha\le1/4\), the same residue-class union bound as in round 2 gives
some \(1\le t\le2B\) with

\[
tA\bmod p<a_p\qquad(p\in\mathcal P).
\]

Indeed, there are exactly \(c_p\) bad residue classes modulo \(p\), and on
\([1,T]\), \(T=2B\), their union has size at most
\(T\alpha+B\le3T/4<T\).

Set \(n=tA\) and suppose \(n\ge2k\).  For a deleted \(p\), write
\(r=n\bmod p<a_p\).  The \(p\)-divisible terms of the numerator block have
indices

\[
r,r+p,\ldots,r+u_pp.
\]

There are exactly \(u_p+1\) of them.  Since the block length is less than
\(p^2\), at most one is divisible by \(p^2\).  If the maximum valuation is
\(M\), their valuation sum is \(M+u_p\), while
\(v_p(k!)=u_p\).  Hence \(v_p\binom nk=M\), which covers them all.

Every undeleted prime is handled exactly as in the independently reviewed
round-2 proof: if \(q\le k\) and \(q\nmid k\), each layer \(q^j\le k\)
has one net numerator multiple and each higher target layer is unique; if
\(q\mid k\), the identity

\[
v_q\binom nk=v_q(n)-v_q(k)
\]

covers all \(i\ge1\) and strictly fails \(i=0\); if \(q>k\), the denominator
has no \(q\)-factor.  Thus the failure set is exactly \(\{0\}\).

This proves simultaneous deletion across all layers
\(k/(u+1)<p<k/u\), provided \(p>\sqrt{k}\).

## 2. Dense first-layer cluster

Put

\[
x=k/2,\qquad \theta=21/40,\qquad \gamma=1-\theta=19/40,
\]

and choose

\[
R=\left\lfloor\frac1{16}x^\gamma\right\rfloor.
\]

BHP supplies at least

\[
\frac9{100}\frac{x^\theta}{\log x}
\]

primes in \((x,x+x^\theta]\).  Since

\[
\frac{x^\theta/\log x}{x^\gamma}
=\frac{x^{2\theta-1}}{\log x}
=\frac{x^{1/20}}{\log x}\longrightarrow\infty,
\]

there are at least \(R\) such primes for all sufficiently large \(x\).
Select any \(R\) of them.  They lie in \((k/2,k)\), so the preceding lemma
has \(u_p=1\) and

\[
c_p=2p-k=2(p-x)\le2x^\theta.
\]

Consequently

\[
\alpha\le R\frac{2x^\theta}{x}\le\frac18<\frac14,
\qquad
B\le2Rx^\theta\le\frac{x}{8}.
\]

The common multiplier therefore satisfies \(t\le2B\le x/4=O(k)\).

Writing \(P\) for the selected prime product,

\[
\log P\le R\log k=O(k^\gamma\log k)=o(k).
\]

Since \(\log L_k=\psi(k-1)\sim k\), one has \(L_k/P\to\infty\), and hence
\(n=tkL_k/P\ge2k\) for all sufficiently large \(k\).  The deletion lemma
applies.

Finally \(P\ge x^R\) and \(t=O(x)\), so

\[
n\ll x^2L_k/x^R
\]

and, since \(R\gg x^\gamma\),

\[
\log(n/L_k)\le-cx^\gamma\log x
\le-c'k^{19/40}\log k.
\]

This proves the theorem.

## 3. Why this breaks the old quadratic barrier

If one uses only a next-prime gap \(O(x^\theta)\), the \(j\)-th prime above
an endpoint is only certified to have displacement \(O(jx^\theta)\).
For layer \(m=u+1\), its bad-density cost is then

\[
O(j k^{\theta-1}m^{2-\theta}).
\]

Selecting \(R_m\) primes in layer \(m\) has certified cost

\[
O(k^{\theta-1}m^{2-\theta}R_m^2).
\]

Because \(2-\theta>1\), Cauchy--Schwarz gives

\[
\left(\sum_mR_m\right)^2
\le
\left(\sum_m m^{2-\theta}R_m^2\right)
\left(\sum_m m^{-(2-\theta)}\right)
=O(k^{1-\theta}).
\]

Thus every construction certified only by iterated next-prime gaps and the
same union budget has \(\sum R_m=O(k^{(1-\theta)/2})\): adding layers cannot
improve the old power \(19/80\).

The quantitative BHP count places \(R\asymp x^{1-\theta}\) primes inside one
window of width \(x^\theta\).  The cost becomes linear rather than quadratic
in \(R\), doubling the exponent to \(1-\theta=19/40\).

## 4. Multi-layer envelope after the improvement

In layer \(m=u+1\), let \(x_m=k/m\), and use a quantitative cluster of width
\(x_m^\theta\).  Each selected prime has certified bad-density cost at most

\[
m x_m^{\theta-1}
=k^{\theta-1}m^{2-\theta}.
\]

Hence the union-bound envelope is

\[
\sum_m m^{2-\theta}R_m=O(k^{1-\theta}).
\]

It implies

\[
\sum_mR_m\log(k/m)=O(k^{1-\theta}\log k).
\]

Moreover, the gain per unit certified budget,
\(\log(k/m)/m^{2-\theta}\), decreases with \(m\).  Thus the first layer is
optimal within this worst-case cluster envelope; multiple layers cannot
improve the power \(19/40\).

This is a barrier for the stated information and union-bound certificate,
not an impossibility theorem for the actual pulled-back residue classes.

## 5. Narrow next lemma

Let \(\mathcal P\subset(x,x+x^\theta]\) consist of
\[
R\asymp x^{1-\theta}\log x
\]
primes, and let the forbidden classes modulo \(p\) be exactly the pullbacks
arising from \(A=kL_k/P\).  Prove that some polynomially bounded
\(1\le t\le x^C\) avoids every forbidden class.

Here the total bad density is only \(O(\log x)\), so a random-density
heuristic predicts polynomial waiting time.  Such a deterministic
lower-bound sieve would yield

\[
n_k\le L_k\exp(-c k^{19/40}(\log k)^2),
\]

strictly improving even the logarithmic factor.  Arbitrary residue sets can
cover short intervals, so the lemma must exploit the multiplicative
pullback structure; density alone is insufficient.
