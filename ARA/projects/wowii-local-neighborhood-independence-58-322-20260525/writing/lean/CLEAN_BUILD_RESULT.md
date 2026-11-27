# Clean Lean Build Result

The paper-local Lean tree was archived without `.lake`, extracted into a new
temporary directory, and checked before any build cache existed.  The checked
source corresponds to public commit
`9c22fc7326329d9bc1e6c453a9559afad73ee63e`.

Commands:

```bash
lake exe cache get
timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build \
    AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture58 \
    AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture322
lake env lean AxiomAudit.lean
```

Results:

- Dependency retrieval: passed.
- Target build: passed (`3092` build jobs completed).
- Declaration and axiom audit: passed.
- Lean toolchain: `leanprover/lean4:v4.26.0`.
- mathlib revision:
  `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`.

The two finite WOWII 58 declarations use `native_decide` and therefore report
`Lean.ofReduceBool` and `Lean.trustCompiler`, in addition to the standard
logical dependencies.  All five WOWII 322 declarations report only
`propext`, `Classical.choice`, and `Quot.sound`.  No cited declaration reports
`sorryAx` or a project-local axiom.
