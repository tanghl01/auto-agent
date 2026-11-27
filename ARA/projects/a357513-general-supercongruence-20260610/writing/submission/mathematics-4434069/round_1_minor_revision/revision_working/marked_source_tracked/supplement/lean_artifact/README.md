# OEIS A357513 Lean artifact

This paper-local artifact freezes the complete Lean package used for the
explicit-threshold A357513 theorem and its existential corollary.

## Frozen source

- Public `chainstart/formal_proof` commit:
  `b7351db516d97340a8b967a5330eef9e80d5fbf5`
- Lean toolchain: `leanprover/lean4:v4.26.0`
- mathlib revision:
  `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`
- Full source archive: `a357513_lean_support.v1.zip`
- Target source SHA-256:
  `eec4e116aa4e1c8083868b6f3ccb25100be59cffffe1b328ca514cfb1064e654`

The ZIP contains the complete tracked
`a357513_general_supercongruence` package at the frozen public commit,
including the Lean source, Lake configuration and lock file, toolchain,
imported AMRA source files, and the FormalConjectures source.  It excludes
`.lake` caches and generated object files.

For immediate inspection, `sources/` also contains byte-identical copies of
the target theorem file and the FormalConjectures source statement.

## Clean reproduction

From the extracted supplementary archive:

```bash
unzip a357513_lean_support.v1.zip
cd a357513_general_supercongruence
lake exe cache get
timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build \
  'AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«04_general_supercongruence_zmod_cast»'
lake env lean ../AxiomAudit.lean
```

The clean-extraction transcript is summarized in
`build_reports/BUILD_RESULT.md`, and the complete `#print axioms` output is
recorded in `AXIOM_AUDIT.txt`.  All four audited paper-facing declarations
depend only on `propext`, `Classical.choice`, and `Quot.sound`; none has a
`sorryAx`, user axiom, or native-compiler trust dependency.
