# Reproducing the Lean check

Requirements: Git, `elan`, and network access for the first dependency fetch.
The file `lean-toolchain` pins Lean to `v4.26.0`; `lake-manifest.json` pins
mathlib to commit `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67` and records all
transitive Lake dependencies.

From this directory run:

```sh
lake update
lake build
lake env lean MathProject/ErdosProblem866K7AxiomAudit.lean
```

The final command should print the same axiom set for each audited theorem:

```text
'propext'
'Classical.choice'
'Quot.sound'
```

These are standard logical dependencies from Lean/mathlib.  The distributed
source is also scanned for `sorry`, `admit`, user `axiom`, `opaque`, and
placeholder declarations; the build report records the exact command,
timestamp, exit status, and source-tree hash used for the manuscript release.
