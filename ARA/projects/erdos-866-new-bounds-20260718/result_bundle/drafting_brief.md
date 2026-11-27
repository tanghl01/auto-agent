# Drafting Brief

Write a research manuscript in additive and extremal combinatorics about the
first open case of Erdős Problem 866. The main narrative is the new interval

`N^(2/3) << g_7(N) << N^(7/8)`.

The lower bound comes from a binary anisotropic quadratic form over `F_q`, a
`K_5`-free paraboloid Cayley-sum graph, a carry-free base-`2q` encoding, and a
parity lift that adjoins all odd integers. The same construction has an exact
classification of degenerate five-clique homomorphisms. A separate theorem
shows that every `K_5`-free graph of a degree-at-most-two polynomial map
`F_q^d -> F_q^r` must satisfy `d <= 2r`, so this construction class cannot
beat exponent `2/3`.

The upper bound uses the Choi--Erdős--Szemerédi sparse even-set recurrence,
splits the even part of a dense set into a central layer and two tails, and
extends a central five-witness core by two witnesses chosen through the
almost-complete odd layer. The full `O(N^(7/8))` chain is Lean verified.

Keep the manuscript focused on `k = 7`. Exploratory general-`k` lower bounds
from the parent AMRA experiment are reserved for a separate paper and are not
claims of this result bundle.

Do not claim a solution of Erdős Problem 866 or a matching estimate for
`g_7`. Distinguish Lean-verified statements from complete but not yet
formalized natural-language proofs. State novelty cautiously pending a final
independent literature and priority audit.
