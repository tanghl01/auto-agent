# Drafting Brief

Write a mathematics manuscript for a Lean-verified proof of the OEIS A357513 generalized numerator supercongruence.  The theorem states that for every nonnegative integer m and every prime p > 2*m + 6, the numerator u_m(p-1) is congruent to 0 modulo p^4.  This proves the OEIS finite-exception conjecture with explicit exception set {0,1,...,2*m+6}.

Use the Lean theorem general_supercongruence_source_statement as the strict source-facing proof boundary, with general_supercongruence_eventual as the stronger effective form.  The manuscript should explain the proof through four components: unit denominators modulo p^4, binomial-summand expansion modulo p^4, inverse-power-sum vanishing, and common-denominator transfer from the rational sum to the numerator.

Source provenance should cite OEIS A357513, the raw FormalConjectures source, and Straub's Apéry/supercongruence background.  State priority cautiously: the OEIS source records the general statement as a conjecture and the local audit did not locate a public proof, but an absolute first-proof claim requires final independent literature checking.
