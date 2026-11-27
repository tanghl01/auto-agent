# Theorem statements

Let `n_k>=2k` be the least integer `n` for which exactly one member of
`n,n-1,...,n-k+1` fails to divide `binom(n,k)`. Then

`liminf_(k->infinity) n_k log(k)/k^2 >= 1`.

Equivalently, for every fixed `epsilon>0`,

`n_k > (1-epsilon) k^2/log(k)`

for all sufficiently large `k`.

For the upper direction, put `L_k=lcm(1,...,k-1)`. For every sufficiently
large integer `k`,

`log(n_k/L_k) <= (-7/200+o(1))k`,

and in particular

`n_k <= L_k exp(-k/30) <= L_k^(59/60)`.

Together these are rigorous two-sided estimates, but the polynomial lower
bound and exponential upper bound are far apart; Erdős Problem 1063 remains
open.
