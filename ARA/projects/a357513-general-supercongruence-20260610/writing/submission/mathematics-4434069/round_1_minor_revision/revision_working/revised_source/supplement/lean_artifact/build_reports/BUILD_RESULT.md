# Lean Build Result

The archive `a357513_lean_support.v1.zip` was extracted into a new temporary
directory.  Before dependency retrieval, the extracted package contained no
`.lake` directory.  From `a357513_general_supercongruence`, the following
commands were run:

```bash
lake exe cache get
timeout 600s prlimit --as=22000000000 -- \
  env LEAN_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  lake build \
  'AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«04_general_supercongruence_zmod_cast»'
lake env lean ../AxiomAudit.lean
```

The complete raw terminal transcript is preserved without abridgment in
`CLEAN_BUILD_LOG.txt`. It records the 29 July 2026 UTC start and end time,
the exact commands, tool versions, dependency checkout messages, build
output, axiom output, and the exit status of each step. The reusable driver
that generated the transcript is `run_clean_build.sh`.

Results:

- Dependency cache retrieval: passed (exit status 0).
- Target module: passed (`1248` build jobs completed).
- Target module build: passed (exit status 0).
- Axiom audit: passed (exit status 0); complete output is recorded in
  `CLEAN_BUILD_LOG.txt` and `AXIOM_AUDIT.txt`.
- Overall clean-build workflow: passed (exit status 0).
- Lean toolchain: `leanprover/lean4:v4.26.0`.
- mathlib revision:
  `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`.
- Build resource envelope: one Lean thread, 22 GB virtual-memory limit, and a
  600 second timeout.

The four audited declarations are:

- `OeisA357513NextRound20260606.zmod_u_eq_hypergeometric_sum_mod_p4_of_large`
- `OeisA357513NextRound20260606.zmod_u_vanish_mod_p4_of_large`
- `OeisA357513NextRound20260606.general_supercongruence_eventual`
- `OeisA357513NextRound20260606.general_supercongruence_source_statement`

Each depends only on Lean's standard logical axioms `propext`,
`Classical.choice`, and `Quot.sound`.  The audit reports no `sorryAx`, user
axiom, or native-compiler trust dependency.  A direct scan of the target file
also found no `sorry`, `admit`, `axiom`, or placeholder marker.
