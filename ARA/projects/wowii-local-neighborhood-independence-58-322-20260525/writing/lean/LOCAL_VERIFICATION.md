# Local Verification

Run:

```bash
lake build
lake env lean AxiomAudit.lean
```

The manuscript cites the following Lean declarations:

- `SimpleGraph.wowii_conjecture58_counterexample_certified`
- `SimpleGraph.Wowii58Vertex.l_avg_eq`
- `SimpleGraph.locally_clique_of_indepNeighborsCard_le_one`
- `SimpleGraph.isTotalDominatingSet_pair_of_adj_of_indepNeighborsCard_compl_le_one`
- `SimpleGraph.card_eq_two_of_isMinimalTotalDominatingSet_of_indepNeighborsCard_compl_le_one`
- `SimpleGraph.isWellTotallyDominated_of_indepNeighborsCard_compl_le_one`
- `SimpleGraph.conjecture322`

The first two declarations use native evaluation and depend on
`Lean.ofReduceBool` and `Lean.trustCompiler`; the WOWII 322 declarations do
not. See `AXIOM_AUDIT.txt` for the recorded output and
`CLEAN_BUILD_RESULT.md` for the independent clean-extraction check.
