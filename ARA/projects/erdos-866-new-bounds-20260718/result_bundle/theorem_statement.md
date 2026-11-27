# Erdős Problem 866: the first open case

For integers `k >= 3` and `N >= 1`, let `g_k(N)` be the least nonnegative
integer `m` such that every set `A` contained in `{1,...,2N}` with
`|A| >= N + m` contains all pairwise sums of `k` distinct integer witnesses.
The witnesses need not be positive and need not belong to `A`.

The principal manuscript theorem is the partial `k = 7` frontier

`N^(2/3) << g_7(N) << N^(7/8)`.

The lower bound is supplied by an anisotropic-paraboloid construction and is
currently proved in audited natural language. The upper bound is proved in
natural language and independently checked in Lean. The accompanying
quadratic-graph barrier shows that a `K_5`-free quadratic graph construction
cannot have exponent greater than `2/3`.
