# Claim-to-evidence map

| Claim group | Human-readable proof records | Primary replay | Independent route |
|---|---|---|---|
| Complete-split reduction and first spoke layer | `proof_sources/fixed_page_general_structure.md`; `proof_sources/base4_newton_extraction.md` | `code/q1_reduction/test_audit_general_f_leading_base4_newton.py` | `code/q1_reduction/test_audit_general_k_beta4_component_independent.py` |
| Exact support and first two active coefficients | `proof_sources/first_active_newton_theorem.md` | `code/final_opg1757/test_verify_first_active_newton_theorem.py` | `code/final_opg1757/independent_newton_audit_2026-07-30/test_independent_verify_newton.py` |
| First seven active bottom layers | Dated layer theorem files in `proof_sources/` | Dated layer tests in `code/final_opg1757/` | `proof_sources/growing_depth_independent_audit.md` and the diagonal cross-check |
| Fixed and growing bottom depth | `proof_sources/fixed_depth_asymptotic_theorem.md`; `proof_sources/growing_depth_theorem.md` | `test_verify_fixed_depth_asymptotic.py`; `test_verify_growing_depth_heat.py` | Tests in `fixed_depth_independent_audit/` and `growing_depth_independent_audit/` |
| Explicit square-root bottom window and main-model scaling | `proof_sources/critical_sqrt_bottom_window_theorem.md` | `test_verify_critical_sqrt_bottom_window.py` | `test_independent_verify_critical_sqrt_bottom_window.py` and its JSON certificate |
| Exact top nine coefficients | `proof_sources/top_six_newton_theorem.md`; `proof_sources/top_nine_newton_theorem.md` | `top_newton_tail_2026-07-30/test_verify_top_six_newton_tail.py`; `test_verify_top_nine_newton_tail.py` | `test_independent_verify_top_nine.py` |
| Explicit \(k^{1/8}\) top window | `proof_sources/explicit_polynomial_top_window_theorem.md` | `test_verify_explicit_polynomial_top_window.py` | `test_independent_verify_explicit_polynomial_top_window.py` and its JSON certificate |

`CLAIM_SCHEMA.json` refines the first-seven and top-nine rows into ten
parity-specific bottom-layer claims and nine individual top-depth claims.  It
records the exact input identity, certificate output, stable range, complete
residual set, proof source, verifier, and independence contract for each
entry.  `claim_audit.py` is the single claim-oriented replay for that schema;
it first checks `MANIFEST.sha256`, then runs all mapped exact tests (including
the independent top-nine reconstruction), and emits one JSON result per
claim.

Evidence levels used in the manuscript:

- **L4:** human-auditable proof with an independent exact reconstruction or
  regression route;
- **L3:** complete proof package with regression consistency but without a
  proof-assistant formalization.

All principal mathematical claims in the manuscript are mapped to L4
evidence. The statement that the complete deposited regression suite passes is
an L3 reproducibility claim and does not replace those proofs.
