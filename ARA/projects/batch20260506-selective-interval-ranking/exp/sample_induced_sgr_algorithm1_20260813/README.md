# Sample-induced SGR Algorithm 1 comparator

This immutable experiment supersedes the SGR rows in
`valid_sample_induced_sgr_20260813`. It follows the published Algorithm 1 in
the ascending-confidence position coordinate: a feasible candidate moves
toward a lower position and therefore expands the accepted suffix. Threshold
ties remain inclusive, the search makes `ceil(log2(m))` visits, and every
exact binomial upper bound receives `delta/ceil(log2(m))`.

The producer records every visited ascending position, induced threshold,
accepted count, error count, final bound, and action. `verify.py` reconstructs
the complete output from the immutable canonical count tensor in the
complementary descending-rank coordinate, uses the corresponding floor
midpoint and reversed branches, and runs hand-worked path and tie regressions.
It does not import the producer implementation.
