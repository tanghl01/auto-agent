# Round 1 pre-submission review

Date: 2026-07-30

## Review setup

- **Input scope:** Complete 22-page English manuscript, compiled bibliography,
  validated ARA claim bundle, theorem/audit sources, and the final OPG-1757 test
  corpus.
- **Assessment boundary:** This is an internal, source-grounded pre-submission
  review. It is neither external peer review nor an editorial decision. The
  supporting Zenodo record is not yet public in this round, so its final DOI and
  public replay path cannot yet be tested.
- **Shared manuscript claim summary:** For the disjoint-core-edge orbit of a
  two-orbit complete-split forest model, the first nonzero spoke layer reduces
  to a complete-graph determinant. Its base-four Newton coefficients have an
  exact lower support boundary, positive bottom and top endpoint windows, and
  an unresolved linear-width middle.
- **Visible evidence base:** Exact reduction identities; Liu--Chow component
  formulas; exact symbolic certificates for the first seven and top nine
  layers; uniform heat and shifted-Stirling estimates; independent local
  audits; and a final regression run with 125 passing tests.
- **Missing materials affecting confidence:** The public evidence DOI,
  deposited manifest, and replay of the deposited archive are pending. No
  external specialist review or proof-assistant formalization is available.

## Reviewer 1

- **Overall assessment:** The theorem boundary is unusually disciplined, and
  the visible evidence supports a coherent endpoint-positivity paper. The main
  technical weakness is expository: two central computer-assisted or
  constant-heavy steps are represented in the paper by abbreviated proof
  ledgers while their complete reconstruction lives outside the manuscript.
- **Who would be interested in the results, and why:** Researchers working on
  negative dependence, graphic matroids, forest measures, finite differences,
  and asymptotic algebraic combinatorics would be interested in the exact
  complete-split reduction and the two distinct endpoint mechanisms.
- **Major strengths:** The paper separates the first spoke layer from the full
  Rayleigh problem; the alternating Newton prefix is controlled rather than
  silently discarded; the exact critical-scaling gap is stated; parity and
  boundary cases are visible; and independent implementations are available.
- **Major concerns:** The proof of the uniform determinant estimate compresses
  the jump from componentwise remainders to the aggregate constant
  \(2^{50}\). The first-seven and top-nine proofs do not identify the exact
  certificate/replay objects inside the cited record. A reader should not have
  to infer which external file closes which finite boundary.
- **Technical failings that need to be addressed before the case is
  established:** Add a theorem-to-artifact table with stable paths and replay
  commands; state explicitly which claims are analytic, which use exact
  symbolic reconstruction, and which finite residual ranges are certified.
  Expand the uniform-remainder proof boundary enough that the role of the
  retained double-remainder product is auditable.
- **Assessment against Nature-style criteria:** Originality is supported for
  the Newton-coefficient geometry, not for complete-graph negative
  correlation. Scientific importance is credible within algebraic
  combinatorics but broad significance is not yet demonstrated.
  Interdisciplinary reach is limited. Technical soundness is strong subject to
  public replay of the identified artifacts. Readability for specialists is
  good; the most compressed proof ledgers remain hard to audit.
- **Recommendation posture:** Supportive after reproducibility locators and
  proof-boundary clarifications are added.

## Reviewer 2

- **Overall assessment:** The contribution is specific and plausibly novel:
  it studies the Newton geometry of a coefficient induced by a complete-split
  reduction, rather than reproving known probability inequalities on complete
  graphs. The manuscript is careful, but this distinction should be made even
  more explicit and less dependent on time-sensitive wording.
- **Who would be interested in the results, and why:** The immediate audience
  is the negative-dependence and enumerative-combinatorics community; the exact
  endpoint windows may also interest researchers studying positivity in
  nonstandard polynomial bases.
- **Major strengths:** The introduction cites the main complete-graph
  precedents and says what the paper does not prove. The bottom and top
  windows are driven by different mathematics, which gives the paper a clear
  conceptual contribution beyond a list of computations.
- **Major concerns:** The phrase “Most recently” will age and does not sharpen
  the comparison. The paper would benefit from one compact paragraph
  contrasting the objects proved positive by Stark, Tang--Zhang, and the
  present work. The enormous effective thresholds should be framed as
  explicit certification costs rather than as practically informative
  numerical ranges.
- **Technical failings that need to be addressed before the case is
  established:** Verify all priority-sensitive claims against primary
  sources; keep the novelty statement at the level supported by those sources;
  and ensure the Zenodo record contains only author-owned evidence, not the
  third-party PDFs used for literature verification.
- **Assessment against Nature-style criteria:** Originality is well bounded
  and credible. Scientific importance is substantial for the stated
  coefficient problem but does not establish resolution of OPG-1757.
  Interdisciplinary readership is modest. Technical soundness is supported by
  the theorem/audit chain. Readability is strong for the target specialty.
- **Recommendation posture:** Promising specialist mathematics paper; revise
  the prior-work comparison and evidence-release boundary before submission.

## Reviewer 3

- **Overall assessment:** The manuscript has a coherent story, but the
  abstract reaches internal terminology—“spoke layer,” “base-four Newton
  support,” and “finite-loss profile”—before giving an intuitive reason these
  coefficients matter. The later consequences section supplies this logic,
  so a small amount should be moved forward.
- **Who would be interested in the results, and why:** Specialists will care
  about the new reduction and endpoint controls. A broader mathematical
  reader may care about how a probabilistic correlation question becomes a
  positivity problem in a binomial basis, provided that bridge is explained
  earlier.
- **Major strengths:** The title and final paragraphs accurately constrain
  scope. The unresolved middle is shown in a compact table. The distinction
  between the exact coefficient and the alternating main model is exemplary.
- **Major concerns:** “Page” and “first spoke layer” are not intuitive on
  first encounter. The abstract reports two immense thresholds without
  immediately explaining that they are deliberately non-optimal sufficient
  constants. The generated title page still has anonymous authors.
- **Technical failings that need to be addressed before the case is
  established:** Add one plain-language bridge in the introduction explaining
  why binomial-basis coefficient positivity is useful but insufficient;
  identify authors, affiliation, correspondence, and funding; and replace the
  provisional repository citation with a resolvable version DOI.
- **Assessment against Nature-style criteria:** Originality and technical
  soundness are visible. Scientific importance is strongest inside the
  specialty. Interdisciplinary interest is not established at a
  Nature-general level. Readability for nonspecialists is the weakest axis,
  though it can be improved without changing the mathematics.
- **Recommendation posture:** Readable specialist submission after framing,
  metadata, and repository-citation revisions.

## Cross-review synthesis

- **Consensus strengths:** Exact scope control; a clean reduction from the
  complete-split model; two mathematically distinct endpoint mechanisms;
  explicit disclosure of the open middle; and a substantial audited evidence
  base.
- **Consensus technical risks:** Several proof/certificate boundaries are too
  compressed in the manuscript; the final public replay route is not yet
  available; and the exact critical scaling must not be inferred from the
  main-model theorem.
- **Where emphasis differs across reviewers:** Reviewer 1 weights proof
  auditability, Reviewer 2 weights novelty and prior-work positioning, and
  Reviewer 3 weights entry-level explanation and metadata.
- **Broad-interest / significance readout:** The work makes a strong
  specialist contribution. The supplied evidence does not establish the
  immediate and far-reaching interdisciplinary implications expected of a
  general Nature Article, and this review does not claim such fit.
- **Most important issues to resolve before a strong case is established:**
  publish and replay a clean evidence record; add stable theorem-to-artifact
  locators; strengthen the proof-boundary explanations; clarify the
  prior-work comparison; and complete author/repository metadata.

## Risk / unsupported claims

- A claim that OPG-1757 is solved would be unsupported and is not made.
- A claim that the exact coefficient has the critical exponential limit would
  be unsupported and is expressly excluded.
- A claim of complete-graph negative-correlation priority would be unsupported;
  Stark and later work already cover complete-graph regimes.
- The final version DOI and public replay status are not assessable until the
  Zenodo record is published and downloaded independently.
- External peer-review status is not assessable; all present reviews are
  internal.

