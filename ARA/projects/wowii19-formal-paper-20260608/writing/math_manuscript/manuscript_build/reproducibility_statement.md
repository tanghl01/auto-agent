# Reproducibility Statement for A Lean-Verified Proof of WOWII Conjecture 19

Zenodo Version DOI: `10.5281/zenodo.21559535`
Published attachment: `wowii19-lean-support-v1.0.0.zip`
Published attachment SHA-256: `68fb3e784f8d8e9ebfccb5b4fd2b7f3c5c77fa732f5f4977371cd0db15906567`
Lean support package: `supplement/lean_artifact/wowii19_lean_support.v1.zip`
Archive SHA-256: `15e2ec6e412fef8f7bb64c6e95ac461d3ff3441749f226ffa5a5539d8f9feaaf`
AMRA commit: `e4e339e5b380375cf1c7838251966d0fc3c06929`
Lean target module: `AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«05_wowii_conjecture19»`
Build commands: `lake build AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture13`, then `lake build 'AmraLibrary.OpenProblemBatches.TrueOpenNextRound20260606.«05_wowii_conjecture19»'`
Axiom audit: `lake env lean ../../AxiomAudit.lean`; recorded dependencies are exactly `propext`, `Classical.choice`, and `Quot.sound`
Verification status: `verified`
Target theorems: `wowii19_formal_conjectures_original_shape`
