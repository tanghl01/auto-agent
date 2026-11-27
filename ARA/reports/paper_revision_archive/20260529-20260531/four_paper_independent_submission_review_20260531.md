# Four-paper independent submission review, 2026-05-31

Reviewer stance: author-side pre-submission check, focused on hard blockers rather than ARA LLM self-review convergence.

## Overall conclusion

I do not see a hard blocker that would make the current packages unsubmitable. The current ARA LLM self-review "not ready" labels mostly reflect venue-selectivity and scope/significance judgments, not newly discovered fatal flaws. The four current source packages compile, contain English and Chinese manuscripts, include the relevant source/materials, and pass zip integrity and duplicate-name checks.

Recommended action: submit rather than keep iterating on LLM self-review. Treat any further changes as journal-specific polishing after choosing the target venue.

## Paper-level judgments

### 20260525-induced-bipartite-13-17-jgt

Status: submittable as a modest proof-and-formalization exposition.

No hard mathematical blocker found in the fixed-vertex window proof or in the WOWII 17 path-selection framing. The manuscript now states clearly that the WOWII inequalities are resolved and that the contribution is exposition, fixed-vertex witnesses, and Lean support rather than priority for new inequalities.

Main risk: novelty is intentionally modest. This is a venue-fit risk, not a correctness or package-readiness blocker.

### 20260525-local-neighborhood-independence-58-322-akce

Status: submittable.

The counterexample family proof is clear: the clique side bounds induced bipartite subgraphs, the six-vertex obstruction bounds induced forests, and the local-average calculation gives the threshold \(k \ge 55\). The WOWII 322 complement-local total-domination argument is also straightforward and properly scoped.

Main risk: the paper is careful not to overclaim priority. A strict reviewer may still ask for stronger prior-art positioning, but the current framing is defensible.

### 20260524-conformal-ttc-risk-control-jss

Status: submittable as a case-study audit paper.

The current manuscript no longer overclaims broad verifier-assisted reliability. It foregrounds the domain-aware negative result, domain-matched baseline, math-routing boundary, and independent-panel zero-coverage rerun. The remaining LLM self-review requests for more baselines and prospective reruns are useful future-work suggestions, not required for submitting the narrower case-study claim.

Main risk: empirical scope. Reviewers may want more prospective panels, but the paper now treats that limitation as part of the finding.

### 20260522-local-girth-induced-tree-aadm

Status: submittable.

The rooted broom proof is line-by-line auditable after the recent edits. The theorem scope, sharpness claim, and formalization convention mismatch are all stated with appropriate limits. I did not find a proof-level blocker.

Main risk: significance/fit for a selective mathematics venue. This is not a reason to keep cycling self-review.

## Package/material checks

- Four current 20260531 source packages passed `unzip -tq`.
- No duplicate zip entries were found.
- The packages include `latex/main.tex`, `latex/main.pdf`, `latex/main.zh.tex`, `latex/main.zh.pdf`, and `latex/llm_self_review_current.json`.
- Lean-support papers include `lean/README.md` and the source trees.
- JSS package includes `evidence/submission_evidence_manifest_20260531.json`.
- No unresolved citations or LaTeX fatal errors were found. JSS has only BibTeX empty-page warnings for several references.
- The stale GitHub paths in JGT and AKCE contribution/reproducibility notes were corrected and their current packages were refreshed.

## Recommendation

Stop chasing the non-convergent ARA LLM self-review score. The current state is suitable for submission, with the caveat that target-venue fit should be chosen conservatively for the two modest WOWII exposition/formalization papers.
