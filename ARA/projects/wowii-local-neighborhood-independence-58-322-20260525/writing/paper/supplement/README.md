# Supplementary formal artifact note

The clean current submission package includes the formal source tree directly under `lean/` rather than embedding a nested archive.

- Artifact package: `wowii_local_independence_58_322`
- Source repository: `https://github.com/chainstart/formal_proof`
- Commit: `9c22fc7326329d9bc1e6c453a9559afad73ee63e`
- Paper-local archive: `wowii_local_independence_58_322_9c22fc732632.tar.gz`
- Archive SHA-256: `1006c3dc44c1cac33f3b7d7730c5fd238393bf82b237aa6f215c10e42fcac5e2`
- Included source tree in current package: `lean/`
- Excluded from current package: local Lake build caches and generated object/olean files
- Axiom audit command: `lake env lean AxiomAudit.lean`
- Recorded audit: `lean/AXIOM_AUDIT.txt`
- Clean-extraction report: `lean/CLEAN_BUILD_RESULT.md`

The finite WOWII 58 certificate uses `native_decide` and therefore depends on
`Lean.ofReduceBool` and `Lean.trustCompiler`. The complement-local WOWII 322
declarations have only the standard `propext`, `Classical.choice`, and
`Quot.sound` dependencies reported by Lean.

The GitHub URL in the paper is a convenience pointer to the same commit-pinned source tree.
