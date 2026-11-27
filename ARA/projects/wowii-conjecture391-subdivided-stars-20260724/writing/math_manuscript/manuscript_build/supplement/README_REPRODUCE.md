# Reproduction instructions

## Environment

The archived run uses Python 3.12.3 and NetworkX 3.5.  The checker contains no
random choices and performs no floating-point computation.

## Commands

From an unpacked copy of the distributed `supplement/` directory, run:

```bash
python -m pip install -r requirements-lock.txt
python verify_wowii_391.py \
  --output verification_certificate.regenerated.json \
  --compare-to verification_certificate.json \
  --quiet
```

The archived `verification_certificate.json` is never overwritten.  The
comparison ignores only the recorded Python and NetworkX version strings; it
requires equality of every invariant, witness, formula-grid record, and Graph
Atlas count.  A successful run prints `Invariant certificate matches ...`.

The submission-ready archive `wowii391_computational_support.v1.zip` is
distributed alongside the manuscript.  It contains this complete
`supplement/` directory and the review supplement manifest; the archive
digest is recorded in `SUPPLEMENT_ARCHIVE_MANIFEST.json` beside the paper.

## Expected certificate

The five-vertex witness has edge set
`[(0,1),(0,2),(0,3),(3,4)]`, graph6 record `DBc`,
\(\gamma_2=4\), path-covering number \(2\), and conjectured right-hand side
\(3\).  The family spot checks for \(3\le r\le9\), the star checks for
\(2\le q\le6\), the unbounded-gap caterpillar checks for \(2\le m\le5\),
and the double-star checks for \(1\le a\le b\le6\) agree with the proved
formulas.  A further 50 nonisomorphic centered depth-two trees of order at
most eleven agree with the complete diameter-four formulas and violation
classification.  The nondecreasing branch-count convention removes
permutation duplicates.

The complete connected-unlabelled audit tests 994 graphs:

| order | connected graphs | violations |
|---:|---:|---:|
| 3 | 2 | 0 |
| 4 | 6 | 0 |
| 5 | 21 | 1 |
| 6 | 112 | 4 |
| 7 | 853 | 16 |

The only minimum-order Atlas representative has graph6 record `DBc`; the
string encodes that representative's vertex ordering and is not an
isomorphism-canonical graph6 label.

The checker first relabels every supplied graph to consecutive integer labels.
The Graph Atlas is used only as the complete list of unlabelled graphs through
seven vertices.  For every graph, the checker independently enumerates
2-dominating sets, detects path vertex sets and minimizes a set partition by
subset dynamic programming, and computes matching numbers by an exact
recurrence.  Thus the computational evidence establishes minimum-order
uniqueness; the infinite-family statement and the complete radius-two tree
classification rest on separate elementary proofs.  The checker also confirms
the first four members of the unbounded-gap family, but the universal formula
and unboundedness conclusion rest on the separate proof.
