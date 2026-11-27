# OPG-1757 manuscript delivery

Completed: 30 July 2026

## Manuscript

**Title:** *Endpoint Newton Positivity in the First Rayleigh Layer of
Complete-Split Forests*

- Final PDF: `writing/final_manuscript/main.pdf`
- Final LaTeX source: `writing/final_manuscript/main.tex`
- Bibliography: `writing/final_manuscript/references.bib`
- Validation report: `writing/final_manuscript/VALIDATION.md`

The manuscript contains:

- five authors and the shared Shanghai DianJi University affiliation;
- two corresponding-author email addresses;
- National Natural Science Foundation of China funding
  (Grant No. 62501380);
- a version-specific Zenodo citation in the main text and bibliography;
- explicit statements that the linear-width middle, other activity layers,
  and OPG-1757 remain open.

## Main mathematical results reported

- exact complete-split to complete-graph extraction for the first spoke layer;
- exact base-four Newton support and first two active formulas;
- positivity of the first seven active bottom layers;
- fixed-depth and \(r=o(\sqrt{k})\) bottom asymptotics;
- explicit bottom window
  \(k\ge 9\cdot2^{58}\),
  \(0\le r\le\lfloor2^{-28}\sqrt{k}\rfloor\);
- exact critical exponential for the alternating main-term model only;
- exact top nine coefficients;
- uniform top window \(0\le d\le k^{1/8}\), with effective sufficient
  threshold \(k\ge2^{2584}\).

## Evidence record

- Zenodo version DOI: <https://doi.org/10.5281/zenodo.21704611>
- Concept DOI: <https://doi.org/10.5281/zenodo.21704610>
- Public record: <https://zenodo.org/records/21704611>
- License: CC BY 4.0
- Local package:
  `evidence/public/opg1757_support_v1.0.0.zip`
- Package SHA-256:
  `75b264394552c26fa471689bb57863d47a6a6e0ed52563a799e832f2b2738ffd`

The public ZIP was downloaded without authentication after publication; its
byte count and MD5 matched the local upload. Third-party PDFs, manuscript
reviews, credentials, and private correspondence are absent from the record.

## Verification

- Full final AMRA OPG-1757 campaign: 125 passed in 585.63 s.
- Curated public directory: 47 passed.
- Exact upload ZIP after extraction: 47 passed.
- ARA result bundle: valid, no errors or warnings.
- Final PDF/bibliography/LaTeX checks: pass.
- Paper-inventory and Zenodo unit tests: 28 passed.

## Self-review

- Round 1 ResearchWrite authoring-QA score: 8.28/10.
- Round 2 ResearchWrite authoring-QA score: 8.85/10.
- ARA deterministic mathematical structural preflight: 7.25/10.
- ARA native LLM review-only reassessment: 4/10
  (clarity 7, soundness 4, significance 5, novelty 6).
- Native recommendations: conference `reject`; journal
  `reject_and_resubmit`.

The native LLM reassessment does not pass the requested 7/10 threshold or
ARA's recommendation gates. It used the mathematical reviewer role,
`gpt-5.6-sol`, and `max` reasoning effort. The ResearchWrite scores above
remain authoring-workflow QA results and do not substitute for the native
ARA LLM score. All assessments are internal diagnostics, not external peer
review. The complete structured result is archived at
`writing/revisions/final_self_review.json`.
