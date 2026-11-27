# Evidence-gated replacement claims

Claim labels: **confirmatory** means directly supported by the inspected evidence; **descriptive** reports manuscript or artifact scope without asserting independent verification; **unresolved** means a deterministic evidence gate did not pass.

## Replacement title

Claim label: **descriptive**

> The WOWII Average-Eccentricity Bound for Induced Bipartite Subgraphs, with a Lean Formalization Relative to Pinned Imports

## Replacement formal-artifact statement

Claim label: **unresolved**

> The attempted transitive axiom audit produced no child Lean exit status and no parsed axiom report for either central declaration; the recorded diagnostic was: no enclosing lakefile.lean or lakefile.toml was found for the supplied AxiomAudit.lean. The appendix preserves the complete raw stdout, stderr, exit-status file, and available command provenance without substituting the wrapper status for a missing child status. Accordingly, the present evidence does not establish that the transitive dependency closures of `wowii19_formal_conjectures_original_shape` and `SimpleGraph.conjecture13` are free of `sorryAx`. The formal claim is therefore limited to a Lean formalization relative to the pinned imports and to any separately recorded target-module build; this audit supplies no stronger trust claim.

## Replacement related-work discussion

Claim label: **unresolved**

> The closest identified predecessor is Ermelinda DeLaViña and Bill Waller, *Some Conjectures of Graffiti.pc on the Maximum Order of Induced Subgraphs*, Congressus Numerantium 166, pp. 11–32 (2004). The available evidence resolves this bibliographic identity, but the exact theorem/proof location remains unresolved: no page-preserving 2004 full text was available. Whether the 2004 proof fixes the neighborhood vertex before construction remains unresolved, so no novelty claim is made for that feature. Whether the published witness reaches the self-centered equality-case target remains unresolved, so no novelty claim is made for that feature. The published witness cardinality is not page-anchored in the available evidence and is therefore left unresolved. The current manuscript's equality-case witness constructs an induced bipartite witness of order `d + lambda(G)` in the WOWII Conjecture 19 proof. This last statement describes the current argument; any priority statement is limited to features whose absence is established by the inspected 2004 proof, and no global-priority claim is made.

## Claim register

| Claim | Label | Evidence | Deterministic gate |
|---|---|---|---|
| The audit wrapper outcome and raw stream sizes are directly recorded. | confirmatory | formal_audit_manifest.json and complete raw stream files | Direct artifact observation |
| Both transitive dependency lists are free of sorryAx. | unresolved | table_formal_audit.csv and formal_artifact_appendix.md | Not passed |
| The identified 2004 predecessor has stable bibliographic metadata. | confirmatory | prior_work_source.json canonical metadata record | Source-record hash verified |
| The 2004 source has a precise theorem/proof location. | unresolved | theorem_location.json and table_prior_work_comparison.csv | Unresolved: No page-preserving 2004 full text was available |
| The present fixed-vertex feature is absent from the 2004 proof. | unresolved | page-anchored 2004 witness comparison | Absence not established; novelty claim suppressed |
| The present self-centered equality feature is absent from the 2004 proof. | unresolved | page-anchored 2004 witness and bound comparison | Absence not established; novelty claim suppressed |
| The current manuscript presents an equality-case witness of order d + lambda(G). | confirmatory | current-manuscript evidence records CUR-EQ-03--CUR-EQ-05 | Page-anchored current-manuscript description |
| The replacement title accurately states the bounded trust claim. | descriptive | formal claim gate | Strong title retained only when the formal gate passes |
