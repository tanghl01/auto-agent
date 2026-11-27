# Erdős #1063 round 7: independent mathematical QA

Date: 2026-07-21 (Asia/Hong_Kong)

Verdict: **PASS_MATH; PASS_PRELIMINARY_NOVELTY; Q2-CALIBRE CANDIDATE.**

This verdict concerns the new lower bound

\[
 n_k>k\exp\!\left(c\frac{(\log k)^{3/5}}
 { (\log\log k)^{1/5}}\right)
\]

for some absolute \(c>0\) and all sufficiently large \(k\).  It does not say
that the open-ended problem “estimate \(n_k\)” is closed.

## 1. Frozen input

The independent check used these immutable snapshots:

```text
3ba4aedc6ec5bee0802b389b06df8d965eee7806d9926cb3ad1c23e9e1988843  high_prime_interval_lower_bound.md
7c411a016ea9c6a4c9190c5d623e9eaf03a9fb6e6eee160c11f46a5de653ba2a  internal_adversarial_check.md
2e3252d57b0ec8f96fe881d220ad116bfd943704b88a1a842ad84e494ffe35a7  falsify_high_prime_lower.py
```

No statement from the candidate's finite script is used as a premise in the
asymptotic proof.

## 2. Independent reconstruction of the local valuation lemma

Let \(e\) be the unique index for which \(n-e\nmid\binom nk\), take a prime
\(k/2<p<k\), and put \(a=n\bmod p\).  If \(a\ge k-p\), then among the indices
\(0\le i<k\), the only one congruent to \(a\pmod p\) is \(i=a\): the next is
\(a+p\ge k\), and the preceding one is negative.  Thus the numerator block
contains exactly one multiple of \(p\), namely \(n-a\).

For sufficiently large \(k\), \(p^2>k\).  If \(M=v_p(n-a)\), the \(p\)-level
contributes one numerator multiple and one denominator multiple, while each
level \(p^2,\ldots,p^M\) contributes one numerator multiple and no denominator
multiple.  Hence

\[
 v_p\binom nk=M-1<v_p(n-a).
\]

Therefore \(n-a\) fails divisibility, uniqueness gives \(a=e\), and every such
prime divides the same positive integer \(n-e\).  Consequently

\[
 \sum_{p\in\mathcal B(n,k)}\log p\le \log(n-e)\le\log n. \tag{QA.1}
\]

The argument also covers \(M=1\), when the list of higher levels is empty.

## 3. Independent reconstruction of the interval mass

Write \(\lambda=n/k\), \(q=\lfloor n/p\rfloor\).  Inside the exact cell

\[
 \frac n{q+1}<p\le\frac nq,
\]

the bad-residue condition is exactly

\[
 n-qp\ge k-p\quad\Longleftrightarrow\quad
 p\le\frac{n-k}{q-1}. \tag{QA.2}
\]

For \(2\le\lambda<24\), put \(m=\lfloor\lambda\rfloor\) and
\(\delta=\lambda-m\).  The portions selected from the \(q=m,m+1\) cells have
respective lengths

\[
 k\frac{1-\delta}{m+1},\qquad
 k\frac{m+2\delta-2}{m(m+2)}.
\]

The second length is nonnegative and their sum is at least \(k/(m+2)\ge k/25\).
The derivative in \(\delta\) is negative for \(m\ge2\), so the infimum occurs
as \(\delta\to1\); this independently verifies the endpoint used in the draft.

For \(\lambda\ge24\), take

\[
 \left\lceil4\lambda/3\right\rceil\le q
 \le\left\lfloor3\lambda/2\right\rfloor.
\]

There are at least \(\lambda/8\) such integers.  Every selected interval lies
strictly inside \((k/2,3k/4]\), different intervals lie in different exact
\(q\)-cells, and

\[
 |J_q|=k\frac{2\lambda-q-1}{q^2-1}>rac{k}{5\lambda}.
\]

Thus in both cases there is a disjoint union of at most \(O(1+\lambda)\) bad
intervals in \((k/2,k)\), of total real length at least \(k/40\).

## 4. PNT uniformity and the final contradiction

The Vinogradov--Korobov prime-number-theorem remainder supplies constants
\(A,C>0\) such that, after harmlessly decreasing \(A\) to absorb logarithmic
factors,

\[
 \vartheta(x)=x+O\!\left(xe^{-A\Phi(x)}\right),\qquad
 \Phi(x)=\frac{(\log x)^{3/5}}{(\log\log x)^{1/5}}.
\]

All interval endpoints are in \([k/2,k]\), where
\(\Phi(x)\ge\Phi(k)/2\) for sufficiently large \(k\).  Hence charging both
endpoints of all \(O(1+\lambda)\) intervals costs

\[
 O\!\left((1+\lambda)k e^{-A\Phi(k)/2}\right). \tag{QA.3}
\]

This is the key uniformity point: the number of intervals is not treated as
fixed.  Under the contradictory hypothesis
\(n\le k e^{c\Phi(k)}\), with a fixed \(0<c<A/4\), (QA.3) is \(o(k)\).
The main terms and the possible endpoint \(p=k\) therefore give

\[
 \sum_{p\in\mathcal B(n,k)}\log p\ge k/80
\]

for all sufficiently large \(k\).  Combining this with (QA.1) yields
\(\log n\ge k/80\), whereas the contradictory hypothesis gives
\(\log n\le\log k+c\Phi(k)=o(k)\).  The order of quantifiers is sound:
\(A\) is fixed first, then an absolute \(c\) is chosen, and the conclusion is
uniform in every legal \(n\) below the proposed threshold.

## 5. Independent executable replay

`1063_independent_replay.py` was written from scratch and does not import the
candidate's program.  It rebuilt the \(q\)-cells from (QA.2), used exact
fractions, and separately recomputed binomial coefficients and valuations.
It returned:

```text
status=PASS
exact_legal_candidates=1866
high_prime_implications=335
exact_interval_cases=115620
minimum_length_ratio=77292247/2064772710
minimum_case=(39, 1141)
```

The minimum observed ratio is about \(0.03743>1/40\).  Runtime was 15.76 s,
peak RSS 12,672 KiB, one pinned CPU.  These checks are adversarial tests only;
Sections 2--4 are the proof.

## 6. Preliminary literature and publication assessment

As checked on 2026-07-21, the official #1063 page still labels the problem
open and lists no incorporated partial solution.  Its discussion contains a
June 2026 lower bound supported only on prime powers dividing \(k\); it does
not contain the all-high-prime interval argument above.  Exact-phrase and
formula searches for the present mechanism found no paper or preprint.  This
is encouraging but is not a substitute for a MathSciNet/zbMATH expert search.

The analytic input is standard and independently documented, for example by
Johnston--Yang, *J. Math. Anal. Appl.* 527 (2023), 127460,
doi:10.1016/j.jmaa.2023.127460, and Johnston's later optimal-error treatment,
arXiv:2411.13791.  Both support the \(3/5,-1/5\) remainder shape used here.

The theorem is a uniform, asymptotically nontrivial lower bound for a named
open problem, is structurally different from the existing upper-bound work,
and survives an independent line-by-line audit.  Together with the campaign's
new upper bounds it is plausibly a main theorem of an SCI Q2-level paper.
Journal placement is not guaranteed, and a submission should still obtain
human expert review and a database-level novelty search.

## 7. Exact boundary of the verdict

- The lower-bound theorem passes independent mathematical QA.
- It does not determine the correct order of \(n_k\), so #1063 remains open.
- The website's absence of a prior result is not definitive priority proof.
- The stronger \(3/5,-1/5\) version should cite a precise PNT theorem; the
  de la Vallée Poussin \(\sqrt{\log k}\) corollary is independently valid.
