# Clean Lean Build Result

The paper-local Lean package was archived without `.lake`, extracted into a
new temporary directory, and checked before any cache existed.  The target
source SHA-256 was
`9cca441b163868a8b7c3e032ec87fb573b3eecd450c317f5485e18974cc0cccf`,
matching the file at public commit
`0392cb2f2cb270e025aebf2c3a246b159117775d`.

Commands:

```bash
lake exe cache get
timeout 900s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound
lake env lean AxiomAudit.lean
```

Results:

- Dependency retrieval: passed.
- Target build: passed (`8002` build jobs completed).
- Declaration and axiom audit: passed.
- Lean toolchain: `leanprover/lean4:v4.27.0`.
- mathlib revision:
  `a3a10db0e9d66acbebf76c5e6a135066525ac900`.

All three paper-facing declarations depend only on `propext`,
`Classical.choice`, and `Quot.sound`.  The audit reports no `sorryAx`,
project-local axiom, or native-compiler trust dependency.
