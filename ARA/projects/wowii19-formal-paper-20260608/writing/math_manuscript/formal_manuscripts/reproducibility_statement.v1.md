# Reproducibility Statement for A Lean-Verified Proof of WOWII Conjecture 19

Lean support package in this directory: `wowii19_lean_support.v1.zip`
Paper-local paths under `supplement/lean_artifact/` are members of `source_archive.v1.zip`.
Archive SHA-256: `15e2ec6e412fef8f7bb64c6e95ac461d3ff3441749f226ffa5a5539d8f9feaaf`
AMRA commit: `e4e339e5b380375cf1c7838251966d0fc3c06929`
Lean target module: `AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«05_wowii_conjecture19»`
Build commands: `lake build AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture13`, then `lake build 'AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«05_wowii_conjecture19»'`
Axiom audit: `lake env lean ../../AxiomAudit.lean`; recorded dependencies are exactly `propext`, `Classical.choice`, and `Quot.sound`
Verification status: `verified`
Target theorems: `wowii19_formal_conjectures_original_shape`
