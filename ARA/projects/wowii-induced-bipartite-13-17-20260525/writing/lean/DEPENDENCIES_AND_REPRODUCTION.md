# Dependencies and Reproduction

Toolchain: `leanprover/lean4:v4.26.0`

The Lake manifest pins mathlib and its transitive dependencies. To reproduce:

```bash
lake build
```

For focused checks:

```bash
lake build AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture13
lake build AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture17
lake env lean AxiomAudit.lean
```

The last command prints the exact signatures and axiom dependencies of every
declaration cited by the manuscript.  Its recorded output is included as
`DECLARATION_AND_AXIOM_AUDIT.txt`; the independent clean-extraction build is
recorded in `CLEAN_BUILD_RESULT.md`.
