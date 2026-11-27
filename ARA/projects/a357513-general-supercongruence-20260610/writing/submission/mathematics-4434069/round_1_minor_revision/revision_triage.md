# Round 1 Minor Revision Triage

## Decision metadata

- Journal: *Mathematics*
- Manuscript ID: `mathematics-4434069`
- Submitted title: *An Explicit Eventual \(p^4\)-Divisibility Theorem for an Apery-Type Numerator Family*
- Decision: Minor Revision
- Editorial email date: 27 July 2026
- Requested turnaround: within 5 days; confirm the exact portal deadline in SuSy
- Task mode: `implemented-conservative-revision`
- Package readiness: `needs_author_input` only for portal deadline and metadata confirmation

## Archived source files

The reviewer mapping below is based on the content and number of comments in
the two raw SuSy PDF downloads. Neither PDF, its metadata, nor the decision
email contains a reviewer-report ID. Two numeric IDs used in an earlier
working package could not be traced to an archived source, so they are no
longer printed in the response or inventory files.

| Role | File | SHA-256 |
|---|---|---|
| Submitted LaTeX source package | `mathematics-4434069.zip` | `366555c7cb6345edfdf5b78d0501796861b8f7a76f4889ab0bc9540688a48d85` |
| Reviewer 1: two-item report | `mathematics-4434069-review (1).pdf` | `797d68a7677930a5b272b2384059c6b5db8d3b1066909ce41d58a5d4ffee7d68` |
| Reviewer 2: five-item report | `mathematics-4434069-review.pdf` | `fb52a78dff0a579a15a4bd48ed57eca8341de82b42587d1f404d6fbd7fde392e` |
| Editorial decision email | `[Mathematics] Manuscript ID_ mathematics-4434069 - Minor Revision.eml` | `4ff73acaf45c7278a6bd984d92b8c8c308e887466930570df727845f266b30f5` |

## Editor instructions

| ID | Instruction | Required action |
|---|---|---|
| E.1 | Revise according to both reports within 5 days. | Confirm the exact SuSy deadline and upload before it. |
| E.2 | Ensure all references are relevant. | Retain only references used for a concrete mathematical or formalization comparison. |
| E.3 | Highlight all manuscript revisions. | Produce a marked PDF in addition to the clean revised manuscript. |
| E.4 | Respond point by point in a cover letter. | Prepare an editor-facing cover letter plus one independent response file for each reviewer. |
| E.5 | Critically assess reviewer-recommended references. | Neither reviewer requested a specific new citation; state that no reviewer-suggested reference was added. |
| E.6 | Explain any comment that cannot be addressed. | No comment appears impossible; address all seven directly. |

## Comment-response tracker

| ID | Reviewer concern | Type / severity | Current repository status | Recommended revision action |
|---|---|---|---|---|
| R1.1 | Use “Apéry” rather than “Apery” throughout. | Presentation, minor | Addressed in current LaTeX prose as `Ap\'ery`; the submitted title and external metadata still require synchronization. | Correct title, abstract, headings, body, keywords, response letter, SuSy metadata, and preprint metadata. Preserve bibliographic titles only when reproducing an official source title. |
| R1.2 | Construct the common numerator \(N\) and denominator \(D\) before invoking the numerator-transfer lemma. | Proof clarity, minor | Addressed by the explicit construction of \(N,D\). | Backport this proof organization without otherwise enlarging the theorem. |
| R2.1 | Display a Lean theorem whose type directly states `Prime p -> 2*m+6 < p -> ... = 0`, rather than exposing the bound only inside an existential proof term. | Methodological, major | Addressed in the current source by `zmod_u_vanish_mod_p4_of_large`. | Backport the direct declaration and explain that the existential theorem is its corollary. |
| R2.2 | Supply an immutable, self-contained Lean archive with exact sources, dependency lock, commands, manifest, and a clean build log; typeset commands readably. | Reproducibility, major | Addressed by `supplement/lean_artifact/`; all entries in `SHA256SUMS` validate. | Submit the checksummed artifact, but keep only the direct theorem, archive identifier, and short reproduction command in the article; move hashes and audit detail to the supplement. |
| R2.3 | Do not call every element of \(\{0,\ldots,2m+6\}\) a possible exceptional prime. | Precision, minor | Addressed in the current source, which calls it a finite witness set and distinguishes actual primes. | In the conservative revision write: every exceptional prime satisfies \(p\le 2m+6\), while \(E_m=\{0,\ldots,2m+6\}\) is a witness in \(\mathbb N\). |
| R2.4 | State precisely what is new and consolidate repeated novelty/scope qualifications. | Positioning, medium | Addressed in the revised Introduction and related-work discussion, including the current OEIS status and Kutal's exact classification posted during review. | State that the retained contribution is the direct explicit-threshold proof for this exact reduced-numerator family; formalization is supplementary validation. Explicitly distinguish Kutal's stronger exact classification and avoid a priority claim for it. |
| R2.5 | Shorten the manuscript, reduce repeated formal/provenance/scope discussion, move detailed artifact data to the supplement, and combine scope/conclusion. | Presentation, major | Addressed in the eight-page revised manuscript. | Keep the concise formalization section, move hashes/manifests/audit output to the supplement, and merge Scope and Conclusion. |

## Main strategic decision

**Decision recorded 2026-07-28:** the authors instructed implementation of the
recommended conservative minor-revision route. The stronger classification
manuscript in the current project was not substituted for the reviewed
submission.

**Subsequent-work update recorded 2026-07-29:** the current OEIS entry now
states that the general conjecture has been proved and links Ondrej Kutal's
exact classification. Kutal's repository first appeared on 18 July 2026,
after version 1 of the present preprint was posted on 2 July 2026. The
conservative revision is retained, but the later stronger result is now cited
and compared explicitly.

**Correspondence format recorded 2026-07-28:** reviewer correspondence is
split into two files. Each file responds first to that reviewer's overall
assessment and then to the numbered comments. No separate point-by-point
editor response is included.

The repository's current manuscript is not merely a cleaned-up version of the submission.
It changes the title to *Exceptional Primes for an Apéry-Type Reduced-Numerator
Congruence*, adds a proposition and corollary giving a complete exceptional-prime
classification, and expands the handwritten proof. The Lean artifact explicitly covers only
the original inequality-based \(p>2m+6\) result, not the new classification.

### Recommended: conservative minor-revision route

Use the submitted ZIP as the revision baseline and selectively backport only the changes
needed to answer E.1--E.6 and all seven reviewer comments:

1. Keep the original eventual-divisibility theorem and title structure, correcting
   “Apery” to “Apéry”.
2. Correct the exceptional-set language without adding the complete classification.
3. Display the direct threshold-form Lean declaration.
4. Attach the current clean, immutable Lean artifact and move its detailed audit material
   out of the main article.
5. Backport the corrected common-denominator proof.
6. Replace repeated novelty and scope language with one precise contribution paragraph.
7. Merge Scope and Conclusion and shorten the formalization section.

This route most directly answers the reports, respects the “Minor Revision” decision, and
avoids introducing a new headline theorem that the reviewers did not assess.

### Alternative: strengthened-classification route

Use the current manuscript only if the authors deliberately choose to revise the central
claim. In that case:

1. Tell the editor clearly that the result and title were strengthened during revision.
2. Synchronize the changed title in SuSy, the preprint, source package, and inventory.
3. Keep an explicit limitation that Lean verifies only the eventual corollary.
4. Obtain a fresh independent mathematical audit of the new proposition and corollary.
5. Still shorten the formalization, related-work, scope, and conclusion material.
6. Expect that the editor may send the substantially strengthened result back for review.

A local exact-arithmetic smoke test over \(m=0,\ldots,8\) and primes through \(59\)
found no mismatch in 153 tested pairs, but this is only a sanity check and is not a proof
or a replacement for referee assessment.

## Completed revision package

The following items are complete in `ready_to_upload/`:

1. clean revised manuscript PDF and source ZIP;
2. marked/highlighted revised manuscript PDF;
3. two point-by-point response files: Reviewer 1 covers the overall
   assessment and Comments 1--2; Reviewer 2 covers the overall assessment and
   Comments 1--5;
4. concise revision cover letter;
5. checksummed Lean supplementary archive and its README/build report;
6. a final consistency check across title, authors, emails, abstract, SuSy metadata, and
   preprint metadata;
7. an updated source/related-work discussion and Reviewer 2 Comment 4 response
   disclosing Kutal's subsequently posted exact classification.

## Author confirmations still needed

1. Confirm the exact SuSy deadline.
2. Synchronize the corrected `Apéry-Type` title spelling in SuSy and preprint
   metadata; update the preprint's source-status discussion and Kutal
   citation.
3. Synchronize the full ARA affiliation and Yan Feng's corrected email
   `32118@sdju.edu.cn` in SuSy and preprint metadata.
