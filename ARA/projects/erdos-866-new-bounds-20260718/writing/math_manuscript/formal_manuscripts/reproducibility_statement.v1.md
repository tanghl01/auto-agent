# Reproducibility Statement for New Bounds and Algebraic Obstructions for an Erdős Pairwise-Sum Problem

Paper-local Lean archive in this directory: `erdos866_lean_support.v1.zip`
The clean-build and axiom-audit reports under `supplement/lean_artifact/` are members of `source_archive.v1.zip`.
Archive SHA-256: `4113996a47b50905171fc0e48c60011b8fd502b8006d446596e29afe21e8338c`
Lean target module in the archive: `MathProject/ErdosProblem866K7Frontier.lean`
Pinned environment: Lean 4.26.0; mathlib commit `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67`
Build command: `lake update && lake exe cache get && lake build && lake env lean MathProject/ErdosProblem866K7AxiomAudit.lean`
Clean-extraction report: `supplement/lean_artifact/build_reports/CLEAN_BUILD_RESULT.md`
Axiom-audit output: `supplement/lean_artifact/build_reports/AXIOM_AUDIT.txt`
Independent replay status: passed on 2026-07-25; complete build, 3087 jobs
Verification status: `verified`
Target theorems: `MathProject.erdos866_k7_verified_frontier, MathProject.erdos866_k7_upper_seven_eighths`
