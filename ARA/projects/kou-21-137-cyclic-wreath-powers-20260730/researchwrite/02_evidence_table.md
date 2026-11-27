# Claim--evidence table

| ID | Claim | Evidence | Level | Boundary |
|---|---|---|---:|---|
| C1 | Exact raw value-set formula and unrestricted closure criterion for \(A\wr C_p\) | `GENERAL_PRIME_WREATH_CRITERION.md`; `PROOF_AUDIT.md`; bounded GAP regressions | L4 | Natural-language proof; no Lean formalization |
| C2 | Five finite seed branches | `GENERAL_PRIME_FINITE_CLASSIFICATION.md`; `GENERAL_PRIME_WREATH_CRITERION.md`; finite seed regression | L4 | Uses the Dark--Scoppola--Lewis Camina classification; original-source audit incomplete |
| C3 | Semi-extraspecial \(2\)-groups are exactly the nonabelian finite \(2\)-group seeds; square map is onto with fibre bound | proof package and audit; Beisiegel/Verardi/Nyberg/Kölsch--Polujan sources; GAP regression | L4 | Value-distribution theorem is prior work; application to wreath closure is the scoped contribution |
| C4 | Closed wreath value set lies on diagonal, derived subgroup on augmentation kernel; Frattini consequences | `STRUCTURAL_POSITION_OF_POWER_SUBGROUP.md`; `PROOF_AUDIT.md`; exact \(p=3\) regressions | L4 | Frattini equality only for finite \(p\)-groups |
| C5 | Minimum order \(128\), exactly ten types | full `classification_certificate.json`; table-only verifier; independent GAP transcript | L4 | Computer-assisted; exhaustive only for the declared SmallGroups range |
| C6 | Common quotient and \(6+4\) central-lift classification | `validate_order128_structure.g`; `validate_order128_parameter_orbits.g`; audit transcript | L4 | Catalogue-assisted; no cohomological completeness claim |
| P1 | The original KOU question and its open status at issue 21 | official Kourovka Notebook PDF, 2026 | Source | Status is time-sensitive |
| P2 | \(D_8\wr C_2\) was already public in April 2026 | Elias Judin Lean gist | Source | Establishes prior disclosure of the individual example |

## Evidence sufficiency decision

The theorem chain is strong enough for a complete pre-submission draft.  It
is not strong enough for an absolute priority claim or immediate journal
submission.  The paper therefore separates mathematical correctness from
priority clearance and labels the exhaustive catalogue theorem as
computer-assisted.

