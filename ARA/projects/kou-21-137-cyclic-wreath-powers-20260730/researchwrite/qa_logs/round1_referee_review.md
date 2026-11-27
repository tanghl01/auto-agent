# Round 1 referee-style review

Date: 2026-07-30  
Manuscript reviewed: ARA first complete draft, 21 pages  
Evidence boundary: local AMRA/ARA theorem, audit, certificate, and source files

## Reviewer 1

### Overall assessment

The manuscript contains a coherent specialist-paper argument: a clean
prime-wreath value formula is promoted to an exact closure criterion, then
combined with Camina structure and a semi-extraspecial square-map argument.
The main theorem chain is plausible and substantially stronger than the
already public \(D_8\wr C_2\) example.  Score: **7.4/10**.

### Strengths

- The raw value set \(V_p(G)\) is kept distinct from the verbal subgroup
  \(G^p\).
- The coordinate-axis argument is an efficient proof of necessity.
- The diagonal/augmentation comparison explains why \(p=2\) is special.
- The semi-extraspecial Fourier argument is short and self-contained.

### Major concerns

1. The proof that conjugacy-class tuples generate independent coordinate
   copies of \(A'\) is compressed into one sentence.  Display the actual
   axis element and state why these elements generate \(A'\).
2. In the quaternion Frobenius branch, the final Camina-coset step is also
   compressed.  Spell out how conjugation by \(K\) fills \(Kh\) and
   conjugation inside \(Q_8\) joins \(Kh\) to \(Khz\).
3. The five-branch theorem depends on the corrected finite Camina
   classification and the class-three exponent statement.  The dependency
   is disclosed, but the final draft should make clear that this is a
   theorem dependency rather than computational evidence.

### Minor concerns

- Remove the PDF-string warning caused by mathematics in a subsection
  heading.
- State the commutator convention before it is first used in the lift
  presentations, as the manuscript does, and keep it visible in the final
  source.

## Reviewer 2

### Overall assessment

The computer-assisted minimum theorem is unusually well documented for a
draft, with two routes, complete catalogue counts, and integrity hashes.
The result is credible within its declared scope.  Score: **7.2/10**.

### Strengths

- The table-only route does not import the target predicates from GAP.
- Exhaustive associativity checks and exact catalogue envelopes are
  fail-closed.
- The ten-group structural verifier and parameter-orbit verifier are
  separated from the minimum scan.
- The order-\(64\) near misses make the threshold conceptually useful.

### Major concerns

1. The three SHA-256 strings overflow the text block in the compiled PDF.
   This is a visible submission defect.
2. Reproducibility is described, but the exact replay script names and the
   archive/deposition obligation should be consolidated in a short code
   availability paragraph.
3. The full Cayley-table stream remains only in AMRA.  The paper correctly
   says so, but a public or supplementary deposit is required before
   submission.

### Minor concerns

- Preserve exact software versions in both the certificate and prose.
- Do not let deterministic ARA preflight language be mistaken for peer
  review.

## Reviewer 3

### Overall assessment

The paper is responsibly framed and does not claim the known
\(D_8\wr C_2\) example.  Its strongest candidate contribution is the
closure/classification/minimum-order package.  Priority is not yet cleared,
so the manuscript is a strong pre-submission draft rather than a
submission-ready paper.  Score: **7.1/10**.

### Strengths

- Judin, Kundu--Mondal, Kappe--Ying, and Chuah are distinguished from the
  scoped contribution.
- Perfect-nonlinear fibre bounds are explicitly credited.
- The odd-prime branch is not oversold.
- The conclusion introduces no new theorem.

### Major concerns

1. Mann (2005) and Bennett (2012) remain direct full-text blockers.  Keep
   them visible in the abstract-adjacent framing or reproducibility section,
   and do not use “new” or “first”.
2. The original Macdonald and Verardi sources should still be obtained
   before submission, even though later open literature corroborates the
   statements.
3. The title is appropriate, but the manuscript status should remain
   “pre-submission” until specialist review and citation chaining are done.

### Minor concerns

- A compact contribution-versus-prior-work sentence in the discussion is
  sufficient; no promotional novelty table is needed.
- The bibliography metadata for Kölsch--Polujan should follow the
  publisher record, not inconsistent secondary pagination.

## Cross-review synthesis

The three reports agree that the manuscript has a valid specialist-paper
core and already exceeds a minimal completeness threshold.  They also agree
that it is not submission ready.  The immediate revision contract is:

1. expand the two compressed algebraic steps;
2. repair all LaTeX overflow and PDF-string warnings;
3. add exact replay/deposition information;
4. preserve the priority and verification boundaries;
5. rerun ARA compilation, bibliography validation, structural preflight,
   text extraction, and visual page review.

Mean referee score: **7.23/10**.  
Recommendation: **major revision within the existing theorem scope**.

