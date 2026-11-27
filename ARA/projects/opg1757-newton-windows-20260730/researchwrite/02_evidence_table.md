# Claim--evidence table

Evidence levels follow the ResearchWrite convention: L4 denotes a
human-auditable proof with independent exact reconstruction or regression;
L3 denotes a complete proof package without a fully independent
implementation; L2 denotes bounded computational evidence only.

| ID | Claim | Primary AMRA evidence | Independent check | Level | Boundary |
|---|---|---|---|---:|---|
| C1 | Complete-split page transfer, factorization of \(B_k\), and extraction of \(c_k=[\beta^{2(k-2)}]F_k\) | `q1_eight_hour_campaign_2026-07-29/opg1757/FIXED_PAGE_GENERAL_STRUCTURE.md`; `GENERAL_K_LOW_COEFFICIENTS.md`; `GENERAL_F_LEADING_POSITIVITY_AUDIT.md` | `GENERAL_K_LOW_COEFFICIENTS_INDEPENDENT_AUDIT.md`; base-four audit and tests | L4 | Applies to the disjoint-core-edge orbit and the first spoke layer, not the full Rayleigh numerator |
| C2 | Exact support and exact first two active Newton coefficients | `FIRST_ACTIVE_NEWTON_THEOREM.md`; `verify_first_active_newton_theorem.py` | `independent_newton_audit_2026-07-30/INDEPENDENT_AUDIT.md`; exhaustive small-\(K_n\) enumeration | L4 | Polynomial-degree connection inherited from C1 |
| C3 | First seven active bottom layers are positive | third through seventh active-layer theorem directories | independent growing-depth audit rechecks the seventh layer; layer-specific exact tests | L4 | Seventh theorem begins at \(k\ge6\); inactive boundary zeros are not positive claims |
| C4 | Every fixed bottom depth is eventually positive | `FIXED_DEPTH_ASYMPTOTIC_THEOREM.md`; verifier | `fixed_depth_independent_audit/INDEPENDENT_AUDIT.md` | L4 | Final source includes the audit's three local corrections |
| C5 | Uniform bottom asymptotic for \(r=o(\sqrt{k})\) | `GROWING_DEPTH_ATTACK.md`; heat verifier | `growing_depth_independent_audit/INDEPENDENT_GROWING_DEPTH_AUDIT.md` | L4 | Final source includes the repaired double-remainder constant argument |
| C6 | Explicit \(2^{-28}\sqrt{k}\) bottom window and critical main-model resummation | `CRITICAL_SQRT_BOTTOM_WINDOW_THEOREM.md` | `CRITICAL_SQRT_BOTTOM_WINDOW_RED_TEAM_AUDIT.md`; independent verifier and certificate | L4 | Exact positivity is proved; exact critical scaling is not |
| C7 | Exact top nine coefficients | `TOP_SIX_NEWTON_TAIL_THEOREM.md`; `TOP_NINE_NEWTON_TAIL_THEOREM.md` | `INDEPENDENT_AUDIT.md`; `TOP_NINE_INDEPENDENT_AUDIT.md` | L4 | Existing active coefficients only |
| C8 | Uniform \(k^{1/8}\) top window and threshold \(2^{2584}\) | `EXPLICIT_POLYNOMIAL_TOP_WINDOW_THEOREM.md`; verifier | `EXPLICIT_POLYNOMIAL_TOP_WINDOW_INDEPENDENT_AUDIT.md` | L4 | Exponent is sufficient, not optimal |
| C9 | AMRA evidence corpus is internally regression-consistent | all tests under the final OPG-1757 directory | `python3 -m pytest -q`: 125 passed in 585.63 s on 30 July 2026 | L3 | Test success does not replace the human proofs |
| P1 | OPG-1757 is the general uniform-forest negative-correlation problem and remains open | Open Problem Garden record; Grimmett--Winkler; Huang; Tang--Zhang | Current source check through 30 July 2026 | Source | Open status is time-sensitive |
| P2 | Complete-graph and fixed-component prior results bound novelty | Stark (2011); Tang--Zhang (2026) | DOI/arXiv metadata and full Tang--Zhang text | Source | No absolute priority claim |

## Evidence sufficiency decision

The final theorem and audit chain is sufficient for a rigorous pre-submission
manuscript about endpoint Newton positivity.  It is not sufficient for a
paper claiming the complete coefficientwise conjecture or the general
uniform-forest conjecture.  The manuscript must display the unresolved
middle and the exact-model critical-scaling gap in the abstract, theorem
discussion, and conclusion.

