# Reproducibility Statement for Local-Neighborhood Independence in Two Lean-Verified WOWII Graph Statements

Zenodo Version DOI: `10.5281/zenodo.21559555`
Published attachment: `wowii58-322-lean-support-v1.0.0.zip`
Published attachment SHA-256: `40d1b221fea92fad26f17818097ac1c6211e2c4dffaaf7c81d2e318bd0f07b97`
Lean support package: `https://github.com/chainstart/formal_proof/tree/9c22fc7326329d9bc1e6c453a9559afad73ee63e/wowii_local_independence_58_322`
Formal proof repository commit: `9c22fc7326329d9bc1e6c453a9559afad73ee63e`
Paper-local archive: `supplement/wowii_local_independence_58_322_9c22fc732632.tar.gz`
Paper-local archive SHA-256: `1006c3dc44c1cac33f3b7d7730c5fd238393bf82b237aa6f215c10e42fcac5e2`
Lean target modules: `AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture58`, `AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture322`
Build command: `lake build`
Axiom audit command: `lake env lean AxiomAudit.lean`
Axiom audit result: WOWII 322 uses only standard logical axioms; the finite WOWII 58 certificate additionally uses `Lean.ofReduceBool` and `Lean.trustCompiler` through `native_decide`
Clean-extraction build report: `../lean/CLEAN_BUILD_RESULT.md`
Verification status: `verified after local rebuild`
Scope note: Lean verifies the 61-vertex Conjecture 58 instance and the Conjecture 322 rigidity theorem. The family statement for all `k >= 55` is proved in the manuscript rather than formalized as a parameterized Lean theorem.
