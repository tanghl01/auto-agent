# Proof summary

For the lower bound, let `e` be the unique failed index of an admissible
integer `n`. If `k/2<p<k` and `n mod p>=k-p`, exact p-adic valuation shows
that `p` divides the common integer `n-e`. Write `lambda=n/k` and
`q=floor(n/p)`. In the exact q-cell `(n/(q+1),n/q]`, the complementary good
part is contained in an interval of length

`k(q-lambda)/(q(q-1))`.

Take a near-top band of length `H=k^(3/5)`. The Guth--Maynard every-interval
asymptotic supplies `(1+o(1))H/log(k)` primes there. Under the contradictory
hypothesis `n<=c k^2/log(k)`, the cells meeting the band contribute at most
`(c+o(1))H/log(k)` integer endpoints, while their total continuous length is
`o(H/log(k))`. Thus `(1-c-o(1))H/log(k)` distinct high primes divide `n-e`,
forcing `log(n-e)>>H`, contrary to `log n=O(log k)`. This holds for every
fixed `c<1` and yields the liminf constant 1. A separate classical-PNT
bridge disposes of small `lambda` without silently assuming uniform growth.

For the upper bound, delete all primes in a fixed-ratio band above `k/2`
from `kL_k`. A factorial-endpoint Bonferroni--CRT lemma retains the exact
product density and the bound `e_j(c)<=C^j/j!`, producing a common multiplier
of logarithmic cost `(2/25+o(1))k/2`. The deleted product has logarithm
`(3/20+o(1))k/2`. A four-case valuation argument proves that the constructed
integer has failure set exactly `{0}`, giving
`log(n_k/L_k)<=(-7/200+o(1))k` and the displayed safe corollaries.
