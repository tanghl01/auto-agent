# Local Verification

- Status: `verified`
- Build command: `lake build FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound`
- Build return code: `0`
- Axiom audit command: `lake env lean AxiomAudit.lean`
- Axiom audit result: `propext`, `Classical.choice`, and `Quot.sound` only
- Placeholder scan command: `rg -n "\bsorry\b|\badmit\b|axiom|constant|opaque" FormalConjectures/WrittenOnTheWallII/LocalGirthInducedTreeBound.lean`
- Placeholder scan return code: `1`
- Placeholder matches: `0`

Detailed command tails are stored in `verification_report.json`,
`CLEAN_BUILD_RESULT.md`, `DECLARATION_AND_AXIOM_AUDIT.txt`, and
`ARTIFACT_MANIFEST.json`.
