# ARA Handoff Notes

- Schema version: `amra.ara_handoff_notes.v1`
- Consumer: `ARA`
- Problem ID: `imo_2025_p1`
- Bundle producer: `AMRA`
- Deterministic local path: true

## Consume Order

1. Read `artifact_manifest.json` for file roles, checksums, and verification boundaries.
2. Read `theorem_statement.md` and `problem_metadata.json` for statement/provenance.
3. Read `lean_build_report.json` and `verified_declarations.json` before citing any formal claim.
4. Use `natural_language_proof_sketches.json`, `proof_summary.md`, and `writing_brief.md` only for research context and drafting.
5. Check `unresolved_blockers.md` and `limitations.md` before downstream publication or promotion.

## Lean Status

- Build status: `passed`
- Verification status: `verified`
- Verified declarations: `1`
- Formal claim source: `verified_declarations.json`

## Drafting Boundary

- `writing_brief.md` contains drafting guidance, not formal proof certification.
- Natural-language proof artifacts may explain the route, but they are not Lean-verified declarations.
- Natural-language proof artifacts exported: `1`.

## Blockers And Limitations

- Limitation: Natural-language proof sketches are research evidence only and are not Lean verification evidence.
- Limitation: Proof sketches may guide follow-up writing, but formal claims must be sourced from `verified_declarations.json`.
