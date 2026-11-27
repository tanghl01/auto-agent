# Literature and priority search record

Search cutoff: 30 July 2026.

## Scope

The search targeted four possible overlaps:

1. the exact raw-value formula for prime cyclic wreath products;
2. the if-and-only-if subgroup-closure criterion;
3. the five-branch finite-seed synthesis;
4. the minimum-order and ten-group classification for KOU-21.137.

The paper distinguishes computation of powers in wreath products from the
new candidate claims about closure, fibre-product structure, seed
classification, and the order-128 boundary.

## Sources inspected

- The official 21st Kourovka Notebook edition was checked for the exact
  statement and exponent regimes of Problem 21.137.
- Judin's public Lean development dated 14 April 2026 was checked.  It
  already verifies the individual example `D_8 wr C_2`; the manuscript
  expressly disclaims priority for that example.
- Kundu--Mondal's work on powers in wreath products was checked against
  the coordinate value formula.  The manuscript treats its prime-cyclic
  calculation as a specialization of that background and does not claim
  the general power computation.
- Kappe--Ying and Chuah were checked for earlier power-closure and
  square-subgroup results.  They are cited as predecessors rather than
  represented as consequences of this paper.
- Mann (1976), *The power structure of \(p\)-groups. I*, was added as the
  foundational section-wise power-structure context.  The manuscript now
  explicitly distinguishes that stronger all-sections tradition from its
  one-group equality between a raw power-value set and the verbal subgroup
  it generates.
- Accessible finite-Camina and semi-extraspecial sources, and the
  perfect-nonlinear/vectorial-bent value-distribution sources, were checked
  for the structural reductions used in the proof.
- Kaur--Kulshrestha (arXiv:1510.06583), Sections 2.1 and 2.3, was inspected
  in full for the established correspondence between special \(2\)-groups
  and their quadratic square maps, the reconstruction theorem, and the
  scalar components of those maps.  The manuscript therefore does not
  claim that encoding as new; it isolates the additional
  semi-extraspecial-to-balanced-derivative bridge used for wreath closure.
- The published open Brenner--Camina--Lewis article was rechecked for the
  centre bound.  Its published Lemma 3(2)--(3) states that
  \(|G:Z(G)|=p^{2a}\) and \(|Z(G)|=p^b\) with \(b\leq a\); the manuscript
  now gives that exact pointer and translates it to
  \(|Z(G)|^2\leq|G:Z(G)|\).  The corresponding statement is numbered
  Lemma 2.1(2)--(3) in arXiv:2502.01598v1; this version difference is
  stated explicitly in the manuscript.
- Lewis's public and published 2018 text was rechecked for the operative
  class-three exponent statement.  The statement that \(G/G_3\) has
  exponent \(p\) occurs in the final paragraph of Section 5, not Section 6;
  all proof-dependency locators in the manuscript use Section 5.
- The then-current arXiv record, including arXiv:2607.17477, was checked
  for KOU-21.137; no competing statement of the results claimed here was
  identified.

No inspected full-text source was found to state the prime-wreath
if-and-only-if closure criterion, its fibre-product conclusion, the five
finite branches in the manuscript's form, or the ten-group minimum-order
classification.  This is a bounded search result, not an absolute priority
claim.

The final dependency pointers used in the manuscript are Lewis (2014),
Theorem 1, for the three Camina branches; the unnumbered main theorem of
Isaacs--Lewis (2015) for the corrected quaternion-complement step; and
Mann (1990), Theorem 1(b), as quoted explicitly in the final remarks of
Lewis (2018, p. 15), for the exponent of the class-three quotient.  The
quoted formulation assumes a finite Camina \(p\)-group of nilpotence class
3 without an odd-prime restriction.  It also implies that the prime must
be odd: at \(p=2\), the class-two quotient would have exponent 2 and hence
be abelian.

## Full-text resolution and remaining obligation

A. Mann (2005), *The number of generators of finite \(p\)-groups*, was
initially unavailable through the publisher session.  On 30 July 2026 the
authors supplied a lawfully held PDF, which was copied unchanged to
`idea/references/mann2005.pdf` (SHA-256
`0a37f6fc56436046feb0485fe44897b1f9d08c705b2a1474c06fa21676a2bc30`).
The definition on p. 319, Corollary 6 on p. 327, and Theorem 16 on p. 333
were checked against the page images.  Mann studies the stronger condition
that the power-value closure property hold in every section.  The paper
does not state an arbitrary-seed criterion for \(A\wr C_p\), the five-branch
Camina synthesis, or the order-\(128\) minimum classification.  The
block-grounded reader and claim-level comparison are stored under
`idea/references/mann2005_reader/`.

C. A. Bennett (2012), *The Set of Powers in a Group* (master's thesis),
remains unresolved.  Its official BearWorks record exposes a download link
labelled “Campus Only”; the PDF request returned HTTP 403, and no legitimate
open-access or author-provided copy was found in the targeted search.  This
outcome is recorded as `no_authorized_pdf_found`, not as a generic download
failure.

Bennett's bibliographic metadata and abstract are sufficient to require
disclosure but not sufficient to assert theorem-level overlap or non-overlap.
The manuscript therefore:

- makes no absolute priority claim for the unrestricted criterion or the
  finite synthesis;
- labels full inspection of Bennett as a remaining priority-audit task;
- scopes the contribution as a candidate structural and classificatory
  result supported by the evidence packet;
- does not treat this access limitation as mathematical evidence.

Original copies of Macdonald and Verardi are also desirable for a final
line-by-line source audit, although the structural statements used here
are corroborated by accessible later literature.  Exact upstream theorem
numbers should be added when those originals are obtained.

## Priority conclusion permitted by this record

The individual negative `D_8 wr C_2` example is prior public work.  The
current evidence supports mathematical correctness of the manuscript's
structural mechanism and computational classification, but only a
provisional novelty position.  Submission readiness and absolute priority
clearance are not claimed.
