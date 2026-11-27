# A357513 Natural-Language Proof Package

Generated: 2026-06-10

## Theorem

For `m >= 0`, define

```text
u_m(n) = numerator of
  sum_{k=1}^n binom(n,k)^2 binom(n+k,k)^2 / k^(2*m+1),
```

where numerator means the absolute value of the numerator of the rational
number in lowest terms.

Then, for every prime `p > 2*m + 6`,

```text
u_m(p - 1) == 0 (mod p^4).
```

Consequently the OEIS A357513 finite-exception conjecture holds with the
explicit exception set `{0,1,...,2*m+6}`.

This is the effective form of the Lean theorem
`OeisA357513NextRound20260606.general_supercongruence_eventual`.  The
source-facing wrapper
`OeisA357513NextRound20260606.general_supercongruence_source_statement`
matches the raw FormalConjectures statement.

## Source Note

The OEIS general comment writes the generalized sum as starting at `k = 0`,
but the summand has the factor `1/k^(2*m+1)`, so the `k = 0` term is
undefined.  The raw FormalConjectures file explicitly records this as an
apparent typo and uses `k = 1`.  The proof package and Lean theorem use this
same `k = 1..n` convention.

## Notation

Fix a prime `p` and set

```text
R = Z / p^4 Z.
```

For `1 <= k <= p - 1`, the residue class of `k` is a unit in `R`.  We write
`k^(-e)` for the inverse of `k^e` in `R`.  Define the finite
hypergeometric residue sum

```text
S_m(p) =
  sum_{k=1}^{p-1}
    binom(p-1,k)^2 binom(p-1+k,k)^2 k^(-(2*m+1))
    in R.
```

The proof has two main parts:

1. Prove `S_m(p) = 0` in `R` for `p > 2*m+6`.
2. Transfer this vanishing from the residue sum to the numerator
   `u_m(p-1)`.

## Lemma Group A: Units

If `1 <= k <= p - 1`, then `gcd(k,p) = 1`, hence
`gcd(k,p^4) = 1`.  Therefore `k` is a unit modulo `p^4`.  This justifies all
inverses of `k`, `k^e`, and common denominators built from products of
`k^e`.

Lean anchors:

- `zmod_range_coprime_mod_fourth_power`
- `zmod_unit_denominator_for_range`

## Lemma Group B: Binomial Reduction Modulo p^4

In `R`, for `1 <= k <= p - 1`, the binomial factors have product forms

```text
binom(p-1,k)
  = (-1)^k * product_{j=1}^k (1 - p/j),

binom(p-1+k,k)
  = (p/k) * product_{j=1}^{k-1} (1 + p/j).
```

Here division means multiplication by the inverse in `R`.

After squaring and pairing the products

```text
product_{j=1}^{k-1} (1 - p/j)(1 + p/j)
  = product_{j=1}^{k-1} (1 - p^2/j^2),
```

the extra product contributes only terms of order `p^4` after the leading
factor `p^2` is taken into account.  Thus it disappears modulo `p^4`.
The remaining factor `(1 - p/k)^2` gives

```text
binom(p-1,k)^2 binom(p-1+k,k)^2 / k^(2*m+1)
  =
  p^2 / k^(2*m+3) - 2*p^3 / k^(2*m+4)
  in Z / p^4 Z.
```

Lean anchors:

- `zmod_p_minus_one_choose_factor_expansion_mod_p4`
- `zmod_p_minus_one_add_choose_factor_expansion_mod_p4`
- `zmod_hypergeometric_summand_expansion_mod_p4`

Summing over `k = 1,...,p-1` gives

```text
S_m(p)
  = p^2 * H_{2*m+3} - 2*p^3 * H_{2*m+4}
  in Z / p^4 Z,
```

where

```text
H_e = sum_{k=1}^{p-1} k^(-e).
```

Lean anchor:

- `zmod_hypergeometric_sum_expansion_mod_p4`

## Lemma Group C: Vanishing of the Reduced Sums

Assume `p > 2*m + 6`.

For the even exponent `2*m+4`, we have

```text
0 < 2*m+4 < p-1.
```

The standard finite-field power-sum identity over `F_p^*` gives

```text
sum_{k=1}^{p-1} k^(-(2*m+4)) = 0 mod p.
```

Therefore

```text
2*p^3 * H_{2*m+4} = 0 mod p^4.
```

For the odd exponent `2*m+3`, pair `k` with `p-k` modulo `p^2`.  Since the
exponent is odd,

```text
k^(-e) + (p-k)^(-e)
  = -e*p*k^(-(e+1)) mod p^2.
```

The exponent `e+1 = 2*m+4` is positive and less than `p-1`, so the
corresponding even power sum vanishes modulo `p`.  Hence

```text
sum_{k=1}^{p-1} k^(-(2*m+3)) = 0 mod p^2.
```

Therefore

```text
p^2 * H_{2*m+3} = 0 mod p^4.
```

Combining the two terms in the expansion of `S_m(p)` gives

```text
S_m(p) = 0 in Z / p^4 Z.
```

Lean anchors:

- `zmod_inverse_power_sum_eq_zero_mod_p_of_pos_lt`
- `zmod_inverse_power_sum_odd_eq_zero_mod_p2_of_pos_lt`
- `zmod_p3_mul_inverse_power_sum_even_eq_zero_mod_p4_of_large`
- `zmod_p2_mul_inverse_power_sum_odd_eq_zero_mod_p4_of_large`
- `zmod_hypergeometric_sum_vanish_mod_p4_of_large`

## Lemma Group D: From Rational Sum to Numerator

Let

```text
e = 2*m + 1,
A_k = binom(p-1,k)^2 binom(p-1+k,k)^2,
D = product_{k=1}^{p-1} k^e,
N = sum_{k=1}^{p-1} A_k * D/k^e.
```

Then

```text
sum_{k=1}^{p-1} A_k / k^e = N / D in Q.
```

Moreover, every factor of `D` is prime to `p`, so `D` is a unit modulo
`p^4`.  The residue computation above shows that

```text
N = D * S_m(p) = 0 mod p^4.
```

Let `q` be the rational sum in lowest terms.  Since `q = N/D`, the numerator
`q.num` differs from `N` by multiplication by a factor dividing `D`.  That
factor is again a unit modulo `p^4`.  Therefore

```text
q.num = 0 mod p^4.
```

The definition of `u_m(p-1)` is `natAbs(q.num)`, so

```text
u_m(p-1) = 0 mod p^4.
```

Lean anchors:

- `rat_common_den_sum_eq`
- `zmod_common_den_sum_eq`
- `zmod_natAbs_cast_zero_of_int_cast_zero`
- `zmod_u_eq_hypergeometric_sum_mod_p4_of_large`
- `zmod_u_vanish_mod_p4_of_large`

## Final Assembly

For fixed `m`, choose

```text
E_m = {0,1,...,2*m+6}.
```

If `p` is prime and `p notin E_m`, then `p > 2*m+6`.  The theorem above
applies and gives

```text
u_m(p - 1) == 0 (mod p^4).
```

This proves the finite-exception statement with an explicit exception set.

Lean anchors:

- `general_supercongruence_eventual`
- `general_supercongruence_source_statement`

## Claims Allowed for Paper Drafting

Allowed main claim:

> For every nonnegative integer `m`, the OEIS A357513 generalized numerator
> supercongruence holds outside the explicit finite set
> `{0,1,...,2*m+6}`; equivalently, for every prime `p > 2*m+6`,
> `u_m(p-1) == 0 (mod p^4)`.

Required limitations:

- The paper must explain the source typo `k = 0` versus the formal
  `k = 1` convention.
- The paper may say the OEIS source records the general statement as a
  conjecture and that AMRA proves it.  A stronger first-proof priority claim
  needs final independent literature checking.
- The result proves an eventual finite-exception theorem, not the minimal
  exceptional set for each `m`.
