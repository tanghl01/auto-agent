# Erdős #1063: a quadratic-over-logarithmic lower bound

Date: 2026-07-22 (Asia/Hong_Kong)

Status: `PASS_MATH_independent_QA_Q2_stop_gate_preliminary_novelty_only`.

This note strengthens the previously checked bound
`n_k >= k^(43/30-o(1))`.  The new point is to count all primes in one
near-top band at once.  The number of `floor(n/p)` cells meeting that band is
small enough that the integer endpoint loss can be paid explicitly.

## 1. Candidate theorem

Let `n_k` be the least integer `n>=2k` for which exactly one of

\[
 n,n-1,\ldots,n-k+1
\]

fails to divide `binom(n,k)`.  Then

\[
 \boxed{\liminf_{k\to\infty}{n_k\log k\over k^2}\geq 1.}       \tag{1}
\]

Equivalently, for every fixed real `c<1`,

\[
 \boxed{n_k>c\,{k^2\over\log k}}                              \tag{2}
\]

for all sufficiently large `k`.  Logarithms are natural.  This is a new
lower-bound candidate; it does not determine the order of `n_k` and hence
does not close the original open-ended problem.

## 2. Frozen high-prime divisibility lemma

Suppose `n>=2k` is a candidate and `e` is its unique failure index.  If

\[
 {k\over2}<p<k,
 \qquad n\bmod p\geq k-p,                                  \tag{3}
\]

then the exact local valuation computation gives

\[
 p\mid n-e.                                                 \tag{4}
\]

Indeed, the numerator block of `binom(n,k)` has exactly one multiple
`n-a` of `p`, where `a=n mod p`; because `p^2>k`, its `p`-adic valuation in
the binomial coefficient is exactly one less than in `n-a`.  Unique failure
therefore forces `a=e`.  Consequently, for every set of distinct primes
satisfying (3),

\[
 \sum_p\log p\leq\log(n-e)\leq\log n.                       \tag{5}
\]

Put

\[
 \lambda={n\over k}.
\]

The previously checked bad-interval construction also supplies, for every
`lambda>=2`, a disjoint family of intervals in `(k/2,k)` whose primes all
satisfy (3), with total length at least `k/40` and with at most
`O(1+lambda)` components.  The construction and its endpoint audit are in
`high_prime_interval_lower_bound.md` and
`qa/1063_independent_math_qa.md`.

## 3. A self-contained disposal of small `lambda`

We first record that a candidate under a polynomial upper bound cannot have

\[
 \lambda\leq(\log k)^2.                                    \tag{6}
\]

For the bad family just described, the prime number theorem in the standard
uniform form

\[
 \vartheta(x)=x+O\!\left(x\exp\left[-A
 { (\log x)^{3/5}\over(\log\log x)^{1/5}}\right]\right)     \tag{7}
\]

is applied at all endpoints.  They lie in `[k/2,k]`; under (6) there are
only `O((log k)^2)` endpoints.  The sum of all endpoint errors in (7) is
therefore `o(k)`.  The bad primes have Chebyshev mass at least `k/80` for
all sufficiently large `k` (removing a possible endpoint `p=k` costs only
`O(log k)`).  Equation (5) then gives

\[
 \log n\geq k/80.                                          \tag{8}
\]

This contradicts every upper bound `n<=k^C` with fixed `C`.  In particular,
inside the contradiction argument for (2), we may and shall assume

\[
 \lambda>(\log k)^2.                                      \tag{9}
\]

## 4. Exact good-cell accounting near `k`

Set

\[
 H=k^{3/5},\qquad B=(k-H,k).                               \tag{10}
\]

For `p in B`, put `q=floor(n/p)`.  Its exact cell is

\[
 C_q=\left({n\over q+1},{n\over q}\right].                 \tag{11}
\]

Within this cell, condition (3) is equivalent to

\[
 p\leq R_q:={n-k\over q-1}.                                \tag{12}
\]

If `q<=lambda`, then `R_q>=n/q`, so the whole relevant cell is bad.  If
`q>lambda`, all good points in that cell lie in the single outer interval

\[
 \left(R_q,{n\over q}\right]
\]

(it can extend left of the cell and is then clipped by the cell and by `B`),
whose length is at most

\[
 g_q={n\over q}-{n-k\over q-1}
     ={k(q-\lambda)\over q(q-1)}.                           \tag{13}
\]

Let `Q` be the integers `q>lambda` whose cells meet `B`, and put

\[
 R={\lambda H\over k-H}.                                   \tag{14}
\]

Cell intersection gives `0<q-lambda<=R`; hence

\[
 \#Q\leq R+1.                                              \tag{15}
\]

Moreover `q(q-1)>=lambda(lambda-1)`, and the positive numbers
`q-lambda` are one-spaced and at most `R`.  Thus the total length `L` of all
good pieces in `B` satisfies the exact upper estimate

\[
\begin{aligned}
 L
 &\leq {k\over\lambda(\lambda-1)}R(R+1)\\
 &= {k\lambda\over\lambda-1}{H^2\over(k-H)^2}
   +{kH\over(\lambda-1)(k-H)}.                             \tag{16}
\end{aligned}
\]

By (9) and `H=k^(3/5)`, (16) gives

\[
 L=O\!\left({H^2\over k}+{H\over\lambda}\right)
   =o\!\left({H\over\log k}\right).                      \tag{17}
\]

A union of at most `#Q` real intervals of total length `L` contains at most
`L+#Q` integers.  Therefore the number of good primes in `B` is at most

\[
 L+R+1.                                                    \tag{18}
\]

This `+1 per cell` term is indispensable; (18), rather than continuous
length alone, is the reason the scale `k^2/log k` appears.

## 5. Prime mass in the near-top band

We use Guth--Maynard, *New large value estimates for Dirichlet polynomials*,
Annals of Mathematics **203** (2026), Corollary 1.3.  For every fixed
`eta>0`, uniformly when

\[
 x^{17/30+\eta}\leq y\leq x^{0.99},                        \tag{19}
\]

they prove

\[
 \pi(x+y)-\pi(x)
 ={y\over\log x}
 +O_\eta\!\left(y\exp[-(\log x)^{1/4}]\right).             \tag{20}
\]

Take

\[
 x=k-H,\qquad y=x^{3/5},\qquad \eta={1\over60}.             \tag{21}
\]

For sufficiently large `k`, (19) holds, while `0<y<H`; thus
`(x,x+y]` is contained in `B`.  Since `x~k` and `y~H`, (20) gives

\[
 \#\{p\in B:p\text{ prime}\}
 \geq(1-o(1)){H\over\log k}.                              \tag{22}
\]

## 6. Proof of the theorem

Fix `0<c<1` and suppose for a contradiction that

\[
 n=n_k\leq c\,{k^2\over\log k}                            \tag{23}
\]

along an unbounded sequence of `k`.  This is a polynomial upper bound, so
Section 3 gives (9).  Also

\[
 \lambda={n\over k}\leq c\,{k\over\log k}.                \tag{24}
\]

Equations (14)--(15), (24), and `H=o(k)` imply

\[
 \#Q\leq(c+o(1)){H\over\log k}.                           \tag{25}
\]

Combining (17), (18), (22), and (25), the interval `B` contains at least

\[
 (1-c-o(1)){H\over\log k}                                 \tag{26}
\]

distinct bad primes.  For all sufficiently large members of the assumed
sequence, this is at least

\[
 {1-c\over2}{H\over\log k}.                               \tag{27}
\]

Every such prime exceeds `k-H`; by (4), their product divides `n-e`.
Consequently,

\[
 \log n
 \geq\log(n-e)
 \geq {1-c\over2}{H\over\log k}\log(k-H)
 \geq {1-c\over3}H                                        \tag{28}
\]

for sufficiently large `k`.  But (23) gives `log n=O(log k)`, whereas
`H=k^(3/5)`.  This contradiction proves (2).  Since it holds for every
fixed `c<1`, (1) follows.  `square`

## 7. Independent QA and claim boundary

- No finite computation is used as an infinite-tail argument.
- The proof counts integer points in each good component; it does not infer
  prime counts from Lebesgue measure without paying one endpoint per cell.
- The small-`lambda` branch makes (17) uniform and avoids silently assuming
  that `lambda` tends to infinity fast enough.
- The selected Guth--Maynard interval lies strictly below `k`, so neither
  `p=k` nor the boundary of the local valuation lemma enters Section 6.
- Independent adversarial reconstruction returned `PASS_MATH`; see
  `qa/1063_quadratic_log_qa.md`.  The reviewer rederived (12)--(18), checked
  the exact quantifiers and orientation in Corollary 1.3, and verified the
  transition from all fixed `c<1` to the liminf statement.  The independent
  BHP reconstruction also confirmed the fallback constant `9/100`.
- `check_quadratic_over_log.py` exhaustively checked 838,101 finite `(k,n)`
  cell configurations and all exact length/cardinality inequalities.  This
  is a falsification audit only and is not used to prove the asymptotic
  theorem.
- A preliminary web/official-page search found no recorded partial result
  for #1063 beyond the known upper bounds.  This supports, but does not
  establish, novelty.  Under the campaign rule this theorem passes the
  plausible-standalone-SCI-Q2 stop gate, so work on #1063 stops for this
  round.
- Even after mathematical QA, novelty and publication priority require a
  database-level literature search and external expert review.

## References

L. Guth and J. Maynard, *New large value estimates for Dirichlet
polynomials*, Annals of Mathematics **203** (2026), 623--675,
doi:10.4007/annals.2026.203.2.6, Corollary 1.3.

R. C. Baker, G. Harman, and J. Pintz, *The Difference Between Consecutive
Primes, II*, Proc. London Math. Soc. (3) **83** (2001), 532--562.  Its final
display gives the independent fallback
`pi(x+x^(21/40))-pi(x) > (9/100)x^(21/40)/log x`, which by the same cell
argument yields the weaker constant `9/100` in (1).
