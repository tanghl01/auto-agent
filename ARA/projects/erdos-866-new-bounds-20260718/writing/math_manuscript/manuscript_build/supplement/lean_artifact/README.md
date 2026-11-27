# Erdős Problem 866 Lean verification records

The frozen standalone Lean project is distributed at
`../../erdos866_lean_support.v1.zip`.  Its SHA-256 digest is
`4113996a47b50905171fc0e48c60011b8fd502b8006d446596e29afe21e8338c`.

The archive contains the complete `MathProject` tree, `lakefile.lean`,
`lake-manifest.json`, `lean-toolchain`, its original build report, and the
axiom-audit module.  It deliberately excludes `.lake` build products.

On 2026-07-25 the frozen ZIP was extracted into a new temporary directory,
its pinned dependencies were fetched, and the following commands succeeded:

```bash
lake update
lake exe cache get
lake build
lake env lean MathProject/ErdosProblem866K7AxiomAudit.lean
```

See `build_reports/CLEAN_BUILD_RESULT.md` for the independent clean-extraction
replay and `build_reports/AXIOM_AUDIT.txt` for the exact audit output.
`SHA256SUMS` covers this README, both reports, and the frozen ZIP.
