# Clean Lean Build Result

The paper-local Lean package was archived without `.lake`, extracted into a
new temporary directory, and checked before any build cache existed.  The
checked source is the package at public commit
`46972388bacc4d816a01fc27fc29c236d01e607e`.

Commands:

```bash
lake exe cache get
timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build \
    AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture13 \
    AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture17
lake env lean AxiomAudit.lean
```

Results:

- Dependency retrieval: passed.
- Target build: passed (`3092` build jobs completed).
- Declaration and axiom audit: passed.
- Lean toolchain: `leanprover/lean4:v4.26.0`.

All eight paper-facing declarations depend only on `propext`,
`Classical.choice`, and `Quot.sound`.  The audit reports no `sorryAx`,
project-local axiom, or native-compiler trust dependency.
