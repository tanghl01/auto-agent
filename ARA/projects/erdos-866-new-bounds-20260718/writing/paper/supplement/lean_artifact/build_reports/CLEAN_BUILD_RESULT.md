# Clean extraction build result

- Status: **passed**
- Replay interval: 2026-07-25T08:03:54Z to 2026-07-25T08:07:49Z
- Input archive: `erdos866_lean_support.v1.zip`
- Archive SHA-256: `4113996a47b50905171fc0e48c60011b8fd502b8006d446596e29afe21e8338c`
- Lean: 4.26.0, commit `d8204c9fd894f91bbb2cdfec5912ec8196fd8562`
- mathlib: `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`
- Completed Lake jobs: 3087

The archive was extracted into a newly created temporary directory.  No
project-local `.lake` directory was copied into it.  `lake update` fetched
the dependencies pinned by the archive, `lake exe cache get` obtained the
matching mathlib cache, and `lake build` compiled the complete local project
successfully.

Commands:

```bash
lake update
lake exe cache get
lake build
lake env lean MathProject/ErdosProblem866K7AxiomAudit.lean
```

The final command audited these declarations:

- `MathProject.erdos866_k7_verified_frontier`
- `MathProject.erdos866_k7_upper_seven_eighths`
- `MathProject.erdos866_k7_upper_isBigO_seven_eighths`

Each depends only on `propext`, `Classical.choice`, and `Quot.sound`.
An independent source scan found zero occurrences of `sorry`, `admit`,
user-declared `axiom`, `opaque`, or `placeholder` in the distributed Lean
sources.  Compiler linter warnings in older exploratory modules were
non-fatal and do not alter any theorem statement or proof.
