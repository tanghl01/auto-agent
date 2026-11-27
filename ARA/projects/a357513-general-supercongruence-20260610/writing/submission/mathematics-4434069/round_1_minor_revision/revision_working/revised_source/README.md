# Mathematics 4434069 revised LaTeX source

Main file: `main.tex`

Compile from this directory with:

```bash
latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
```

The package includes:

- the revised article source and six section files;
- the verified 12-entry BibTeX database;
- the current official MDPI bibliography style at
  `Definitions/mdpi.bst`; and
- the paper-local Lean supplementary artifact under
  `supplement/lean_artifact/`.

The inner Lean source ZIP is an exact 34-file snapshot of the project
directory at GitHub commit
`b7351db516d97340a8b967a5330eef9e80d5fbf5`; see
`supplement/lean_artifact/GITHUB_SNAPSHOT_AUDIT.md`.
The supplement also contains the unabridged 29 July 2026 clean-build log,
its reusable driver, the dependency lock, manifest, checksums, primary MIT
license, retained third-party license notice, and Zenodo citation metadata.

The verified build produces an eight-page PDF with no unresolved citation,
reference, underfull-box, or overfull-box warning.
