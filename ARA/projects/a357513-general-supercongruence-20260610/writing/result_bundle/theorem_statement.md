# OEIS A357513 Generalized Supercongruence

For every nonnegative integer m, define u_m(n) as the numerator of

sum_{k=1..n} binom(n,k)^2 * binom(n+k,k)^2 / k^(2*m+1).

For every prime p > 2*m + 6,

u_m(p - 1) == 0 (mod p^4).

Equivalently, the source finite-exception conjecture holds with explicit
exception set {0,1,...,2*m+6}.

Lean target: OeisA357513NextRound20260606.general_supercongruence_source_statement.
