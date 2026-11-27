# Lean Build Result

The archive `wowii19_lean_support.v1.zip` was extracted into a new temporary
directory with no pre-existing `.lake` directory.  From
`amra_library/formal`, the following commands were run:

```bash
lake exe cache get
timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build \
  AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture13
timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build \
  'AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«05_wowii_conjecture19»'
lake env lean ../../AxiomAudit.lean
```

Results:

- WOWII 13 module: passed (`1230` build jobs completed).
- WOWII 19 target module: passed (`1258` build jobs completed).
- Axiom audit: passed; complete output is recorded in `AXIOM_AUDIT.txt`.
- Target declaration: `wowii19_formal_conjectures_original_shape`.
- Imported declaration: `SimpleGraph.conjecture13`.
- Build resource envelope: one Lean thread, 22 GB virtual-memory limit, and a
  600 second timeout per target.

The two audited declarations depend only on Lean's standard logical axioms
`propext`, `Classical.choice`, and `Quot.sound`.  The audit reports no
`sorryAx`, user axiom, or native-compiler trust dependency.  Direct scans of
the two paper-relevant source files also found no `sorry`, `admit`, `axiom`,
or placeholder marker.
