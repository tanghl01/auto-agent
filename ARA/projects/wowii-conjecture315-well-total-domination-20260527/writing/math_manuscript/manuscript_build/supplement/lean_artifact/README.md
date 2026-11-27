# WOWII Conjecture 315 Lean support

This directory is the paper-local, immutable reproduction package for
`SimpleGraph.conjecture315`.

- Upstream repository: AMRA
- Frozen AMRA commit: `5a738f42159e9daf67972abd1bf8bf751d7c94e1`
- Lean toolchain: `leanprover/lean4:v4.26.0`
- Target source SHA-256:
  `d008277018f5ef1275bdc9ff119039f3d869156c7cadcecba93baacc9826bf81`
- Source archive: `wowii315_lean_support.v1.zip`

The ZIP contains the complete tracked `amra_library/formal` workspace from
the frozen commit, without local Lake caches or generated object files. It
also includes this README, `AxiomAudit.lean`, `AXIOM_AUDIT.txt`, and
`BUILD_RESULT.md` at the archive root.

From an extracted archive, run:

```bash
cd amra_library/formal
lake exe cache get
env LEAN_NUM_THREADS=1 lake build \
  AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture315
lake env lean ../../AxiomAudit.lean
```

The recorded axiom audit reports only `propext`, `Classical.choice`, and
`Quot.sound`. No `sorryAx`, user axiom, or native compiler trust appears in
the target theorem.
