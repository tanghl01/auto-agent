# Native ARA revision brief: target 7

Date: 2026-07-30

## Baseline

- Native ARA LLM self-review: 4/10.
- Dimensions: clarity 7, soundness 4, significance 5, novelty 6.
- Conference recommendation: `reject`.
- Journal recommendation: `reject_and_resubmit`.
- Review source: `../../writing/revisions/final_self_review.json`.
- The run was review-only and the manuscript tree was unchanged.

The ResearchWrite score of 8.85 is an authoring-QA result, not the score
targeted by this brief.

## Evidence-first disposition

| Review request | Existing evidence | Revision action | Claim policy |
|---|---|---|---|
| Define the complete-split transfer objects and prove the page-union bridge | `result_bundle/artifacts/fixed_page_general_structure.md`; AMRA `REPORT.md`, Sections 5.3 and 5.12; reduction tests | Add exact normalization, combinatorial definitions, stable-range quantifiers, the active-page union identity, and binomial inversion to `complete_split.tex` | Preserve the first-spoke-layer scope; do not promote the full Rayleigh conjecture |
| Supply the heat-operator calculation and remainder ledger | `result_bundle/artifacts/growing_depth_theorem.md`, equations (20)--(39); independent growing-depth audit | Replace the proof sketch in `growing_bottom.tex` by the finite-operator identity, weighted-composition bound, convolution cancellations, and explicit constants | Keep the exact critical-scale limitation |
| Prove finite-loss marked degree reduction and determinant cancellations | AMRA `FIXED_TOP_DEPTH_ASYMPTOTIC_THEOREM.md`, Lemma 2 and equations (11)--(15); explicit top-window theorem and audit | Add the marked finite-loss lemma and its inclusion--exclusion proof; display both degree cancellations and the binomial falling-moment identity in `top_window.tex` | No stronger top-window exponent or threshold |
| Make the first-seven certificates reviewable | Third through seventh active-layer theorem files, independent audits, exact verifiers, residual tables | Add an appendix concordance giving the exact Newton formula, stable shifts/ranges, complete residual sets, and verifier paths; add a review-packet manifest | Computation closes only finite residual sets and transcription checks |
| Correct the activity quantifier | Uniform-forest probability identity and the existing two-orbit specialization | State that uniform negative correlation is equivalent to the Rayleigh difference at unit activities; distinguish the all-positive-activity Rayleigh property | Do not claim equivalence for a fixed graph at arbitrary activities |
| Strengthen novelty placement | Existing Rayleigh/stability sources; Sokal's verified rooted-forest total-positivity paper | Compare activity-variable stability, component-index total positivity, and the present size-parameter finite differences; state non-implications | No absolute priority claim |
| Establish polynomiality, degree, and monicity before use | Complete-graph extraction, capacity argument, top ordinary coefficient \(b_{k,0}=1\) | Add a foundational proposition near the determinant definition | State all domains and small-\(k\) conventions |

## Acceptance contract

The round is successful only if all of the following hold:

1. canonical LaTeX compiles with no undefined citations or references;
2. theorem/evidence tests pass;
3. the native ARA mathematical reviewer gives overall score at least 7;
4. conference recommendation is at least `weak_accept`;
5. journal recommendation is `accept`;
6. `scientific_ready=true`;
7. no unsupported theorem, citation, numerical result, or formalization claim
   is introduced.

ResearchWrite stopping rules apply: at most three scored revision rounds;
stop earlier if the target is reached or if a central claim lacks evidence
that exists in neither the manuscript nor the AMRA evidence corpus.
