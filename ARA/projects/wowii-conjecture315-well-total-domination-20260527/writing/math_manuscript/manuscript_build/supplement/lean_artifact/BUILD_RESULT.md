# Clean reproduction result

- Reproduced: 2026-07-25
- Frozen AMRA commit:
  `5a738f42159e9daf67972abd1bf8bf751d7c94e1`
- Starting state: a newly created directory containing only the extracted
  support ZIP; no pre-existing `.lake` directory
- Dependency setup: `lake exe cache get`

Commands:

```bash
cd amra_library/formal
lake exe cache get
env LEAN_NUM_THREADS=1 lake build \
  AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture315
lake env lean ../../AxiomAudit.lean
```

Result:

```text
Built AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WellTotallyDominated
Built AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.LargestInducedTree
Built AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture315
Build completed successfully (3091 jobs).

'SimpleGraph.nonpendant_adjacent_pendant_of_indepNum_eq_pendant_card'
  depends on axioms: [propext, Classical.choice, Quot.sound]
'SimpleGraph.conjecture315'
  depends on axioms: [propext, Classical.choice, Quot.sound]
```

The target source contains no `sorry`, `admit`, user `axiom`, `opaque`
placeholder, or `sorryAx` dependency.
