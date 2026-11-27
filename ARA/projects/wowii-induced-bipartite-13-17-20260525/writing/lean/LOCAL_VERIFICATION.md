# Local Verification

Run:

```bash
lake build
lake env lean AxiomAudit.lean
```

The manuscript cites the following Lean declarations:

- `SimpleGraph.conjecture13`
- `SimpleGraph.exists_diam_add_indepNeighborsCard_sub_one_bipartite_witness`
- `SimpleGraph.diam_add_indepNeighborsCard_sub_one_le_largestInducedBipartiteSubgraphSize`
- `WrittenOnTheWallII.GraphConjecture17.exists_diameter_pair_selection`
- `WrittenOnTheWallII.GraphConjecture17.int_ceil_div_three_cast`
- `WrittenOnTheWallII.GraphConjecture17.conjecture17_nat_bound`
- `WrittenOnTheWallII.GraphConjecture17.conjecture17_real_bound`
- `WrittenOnTheWallII.GraphConjecture17.conjecture17`

The complete `#check` and `#print axioms` output is recorded in
`DECLARATION_AND_AXIOM_AUDIT.txt`.  Every listed declaration reports exactly
`propext`, `Classical.choice`, and `Quot.sound`.  A clean-extraction build of
the two named target modules is recorded in `CLEAN_BUILD_RESULT.md`.
