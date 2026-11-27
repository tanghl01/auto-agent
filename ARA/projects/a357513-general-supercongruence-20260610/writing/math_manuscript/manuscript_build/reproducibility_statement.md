# Reproducibility Statement for An Eventual Supercongruence for the Numerators in OEIS A357513

Zenodo Version DOI: `10.5281/zenodo.21559547`
Published attachment: `a357513-lean-support-v1.0.0.zip`
Published attachment SHA-256: `af08f3b7c9b22a02f3a5c1629d14a9a0fd959a8a282595b61fca67c1e62b4eb1`
Lean support package: `supplement/lean_artifact/a357513_lean_support.v1.zip`
Archive SHA-256: `2e62e6c354411cc1ccb1b47e24734256aeec98ec8fa87ad8c0646d004d9f131f`
Public formal-proof commit: `b7351db516d97340a8b967a5330eef9e80d5fbf5`
Lean target module: `AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«04_general_supercongruence_zmod_cast»`
Build command: `lake build 'AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«04_general_supercongruence_zmod_cast»'`
Axiom audit: `lake env lean ../AxiomAudit.lean`; all four paper-facing declarations depend exactly on `propext`, `Classical.choice`, and `Quot.sound`
Verification status: `verified`
Target theorems: `OeisA357513NextRound20260606.general_supercongruence_source_statement, OeisA357513NextRound20260606.general_supercongruence_eventual`
