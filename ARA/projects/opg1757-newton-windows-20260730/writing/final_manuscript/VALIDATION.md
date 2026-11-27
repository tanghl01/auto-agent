# Final validation

## Manuscript

- Final ARA native mathematical LLM review: 6/10 overall; clarity 6,
  soundness 7, significance 5, novelty 6; conference `borderline`, journal
  `minor_revision`, and `scientific_ready=true`.
- The final review used `gpt-5.6-sol` with `max` reasoning effort through
  ARA's native review-only batch
  `latest-two-postrevision-final-v18-20260731`. Its digest guard reported
  `manuscript_unchanged=true`.
- The latest 6/10 score is below the writing threshold of 7/10. A historical
  review reached 7/10, but it is not used to override the final score.
- The final review identified no central mathematical blocker. The remaining
  reservations concern scope/significance, proof architecture, and artifact
  navigation; objective quantifier, notation, and local-path issues named in
  that review were corrected after scoring without resampling.
- PDF: 58 pages, unencrypted, letter size; SHA-256
  `e501fe3e4cb4b9747fb5a1cfb0e3dbbf5cc247676eda9662ddc712e9c5b095ed`.
- Bibliography compiled; the final LaTeX log has no missing citations,
  unresolved references, errors, overfull boxes, or underfull boxes.
- Author, affiliation, correspondence, and NSFC Grant 62501380 metadata are
  complete.

## Evidence record

- Published Zenodo version: 1.1.0.
- Version DOI: `10.5281/zenodo.21712313`; concept DOI:
  `10.5281/zenodo.21704610`.
- License: CC BY 4.0.
- ZIP SHA-256:
  `ecd922e6a66e6ab2ff8c5a818264e47de551923829de0728f9eed2ee24272a9b`.
- Anonymous public downloads of the ZIP and checksum sidecar matched local
  sizes and MD5 checksums.
- Cold replay of the exact public ZIP: manifest `PASS`, reduction suite
  5/5, endpoint suite 42/42, total 47/47, claim audit 19/19.
- Manuscript-local review suite: 24/24 tests passed. Its 50 review-copy files
  and deposited-to-local path map pass `LOCAL_MANIFEST.sha256`.

The ARA score is an internal LLM diagnostic, not external peer review or a
formal proof. The evidence and build checks above are independent submission
facts.
