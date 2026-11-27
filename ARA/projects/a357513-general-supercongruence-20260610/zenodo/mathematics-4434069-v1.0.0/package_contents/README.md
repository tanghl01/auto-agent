# An Explicit Eventual \(p^4\)-Divisibility Theorem for an Apéry-Type
# Numerator Family: Lean 4 Formalization and Reproduction Package

Version: 1.0.0
Persistent identifier: `10.5281/zenodo.21661682`

This archive freezes the complete Lean package used for the explicit-threshold
OEIS A357513 theorem and its existential corollary. It contains supporting
software and reproducibility records only; the manuscript, peer-review
reports, and revision correspondence are intentionally excluded.

## Frozen source

- Public `chainstart/formal_proof` commit:
  `b7351db516d97340a8b967a5330eef9e80d5fbf5`
- Lean toolchain: `leanprover/lean4:v4.26.0`
- mathlib revision:
  `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`
- Full source archive: `a357513_lean_support.v1.zip`
- Target source SHA-256:
  `eec4e116aa4e1c8083868b6f3ccb25100be59cffffe1b328ca514cfb1064e654`

The ZIP is a byte-identical snapshot of the complete tracked
`a357513_general_supercongruence` directory at the frozen public commit.  Its
34 files include the Lean source, Lake configuration and lock file,
toolchain, imported AMRA source files, FormalConjectures source, repository
documentation, and the repository's own verification records.  No source in
that snapshot has been edited for this release.

For immediate inspection, `sources/` also contains byte-identical copies of
the target theorem file and the FormalConjectures source statement.
`GITHUB_SNAPSHOT_AUDIT.md` records the 29 July 2026 comparison with the
pinned public commit and distinguishes the unchanged repository snapshot
from the release packaging and audit files.
`FORMALCONJECTURES_SOURCE_AUDIT.md` records that the archived 3.6 KB
FormalConjectures inspection copy is byte-identical to Google DeepMind
commit `9dcbcfabb8e94866f6a83418c0707a3dc7c25f7f` and distinguishes it from
the separate AlphaProof/proof-sketch snapshot cited in the manuscript.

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
`build_reports/BUILD_RESULT.md`. The unabridged timestamped terminal output,
including every command and exit status, is preserved in
`build_reports/CLEAN_BUILD_LOG.txt`; the reusable driver is
`build_reports/run_clean_build.sh`. The complete `#print axioms` output is
also recorded separately in `AXIOM_AUDIT.txt`. All four audited paper-facing
declarations depend only on `propext`, `Classical.choice`, and `Quot.sound`;
none has a `sorryAx`, user axiom, or native-compiler trust dependency.

## Integrity and license

`SHA256SUMS` and `ARTIFACT_MANIFEST.json` identify the release payload and
the frozen source archive. Author-contributed release packaging, source code,
and documentation are distributed under the MIT License; see `LICENSE`.
Bundled third-party material retains its original license. In particular, the
Formal Conjectures OEIS A357513 source is Apache-2.0 licensed; see
`THIRD_PARTY_NOTICES.md` and `LICENSES/Apache-2.0.txt`.

## Citation

Please cite this exact version as
<https://doi.org/10.5281/zenodo.21661682>. Machine-readable citation metadata
are provided in `CITATION.cff`.
