# WOWII 19 Lean artifact

This paper-local artifact freezes the complete tracked AMRA formal workspace
needed to reproduce the manuscript's Lean claims.

## Frozen source

- AMRA commit:
  `e4e339e5b380375cf1c7838251966d0fc3c06929`
- Lean toolchain: `leanprover/lean4:v4.26.0`
- mathlib revision:
  `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`
- Full source archive: `wowii19_lean_support.v1.zip`
- WOWII 19 target source SHA-256:
  `357ce30e5688c410d7e961229ed0e300473880c1f9806d0ff9b057d820d6d8c0`
- Imported WOWII 13 source SHA-256:
  `bdca6dd9a60d6aa03c9fd1dea8ba90e81addcbecc1e8a3ef8fa881064f08d3e5`

The ZIP contains the complete tracked `amra_library/formal` tree from the
frozen commit, without `.lake` caches or generated object files. The two
paper-relevant source files are also copied next to this README for immediate
inspection.

## Clean reproduction

From an extracted archive:

```bash
cd amra_library/formal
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

The recorded clean-extraction build and complete axiom output are included as
`build_reports/BUILD_RESULT.md` and `AXIOM_AUDIT.txt`. Both
`wowii19_formal_conjectures_original_shape` and
`SimpleGraph.conjecture13` depend only on `propext`, `Classical.choice`, and
`Quot.sound`; neither has a `sorryAx`, user axiom, or native-compiler
dependency.
