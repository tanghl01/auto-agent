# Post-Zenodo and Mann-full-text self-review

Date: 2026-07-30  
Review type: targeted evidence-based internal self-review  
External peer review: no

## Reviewed version

- Canonical source: `writing/paper/main.tex`
- Canonical PDF: `writing/paper/main.pdf`
- PDF SHA-256:
  `2a3557e07c2bb4b4557246bebe3446ff60f7634957ff543eeecedf5c92bb98fa`
- PDF length and size: 27 pages; 460,669 bytes
- Prior full ARA review: round 11, overall 8/10

## New evidence checked after round 11

1. Zenodo's public API reports record `21700749` as published, version 1.0.0,
   with Version DOI `10.5281/zenodo.21700749`, Concept DOI
   `10.5281/zenodo.21700748`, license `cc-by-4.0`, and the five manuscript
   authors in manuscript order with the stated affiliation.
2. The deposited file is
   `kou21137-computational-support-v1.0.0.zip` (15,599,018 bytes; server MD5
   `131eed396f690102893803b3e1e2ba92`).  The local release copy has SHA-256
   `26c2225a296d4b6dfdbcb6b05478795c8b7c7d3030711e025f52c02953800974`.
3. The author-supplied Mann (2005) PDF is a complete, selectable-text
   21-page copy (227,072 bytes; SHA-256
   `0a37f6fc56436046feb0485fe44897b1f9d08c705b2a1474c06fa21676a2bc30`).
   The definition on p. 319, Corollary 6 on p. 327, and Theorem 16 on p. 333
   were visually checked.
4. The block-grounded comparison shows that Mann studies a stronger
   all-sections condition.  It contains no arbitrary-seed criterion for
   \(A\wr C_p\), no five-branch Camina synthesis, and no minimum-order
   classification matching this manuscript.
5. A GAP section audit records that all ten order-\(128\) minimum examples
   have closed square sets in the displayed group but fail Mann's stronger
   property, with order-\(16\) witness sections.
6. `latexmk` completed successfully.  The final log contains no undefined
   citations or references, no overfull or underfull boxes, and no other
   LaTeX warnings.  The title page and data-availability page were visually
   inspected.

## Scores

| Dimension | Score |
|---|---:|
| Clarity | 8 |
| Soundness | 8 |
| Significance | 8 |
| Novelty confidence | 7 |
| Reproducibility | 9 |
| Overall | **8** |

The requested threshold, overall score strictly greater than 7, remains
satisfied.  The Zenodo deposit materially improves reproducibility, and the
Mann full-text comparison removes one priority uncertainty without changing
the mathematical arguments.

## Remaining limitations

- Bennett (2012) has not been inspected in full, so the manuscript retains a
  claim-level priority qualification and makes no absolute “first” claim.
- The order-\(128\) computation has not been independently replicated outside
  the shared GAP/SmallGroups trust base.
- No external specialist or journal peer review is claimed.
- The Mann PDF is author-supplied literature and is not redistributed in the
  Zenodo package.
