# Venue fit assessment, 2026-06-03

Target journal: European Journal of Combinatorics.

Template source: Elsevier `elsarticle` LaTeX template and the European Journal of Combinatorics Guide for Authors. The EJC guide describes the journal as a pure mathematics combinatorics journal, asks for editable source files, encourages Elsevier's LaTeX template, requires a concise abstract, and uses numbered references in square brackets.

Local template files used: `writing/paper/elsarticle.cls`, `writing/paper/elsarticle-num.bst`, `writing/paper/elsarticle-harv.bst`, `writing/paper/elsarticle-num-names.bst`.

Edits made for this venue:

- Replaced the AKCE/Taylor-style front matter with `elsarticle` preprint front matter in `writing/paper/main.tex`.
- Set `\journal{European Journal of Combinatorics}` and used numbered Elsevier references.
- Added venue-facing declarations for competing interest, funding, data/code availability, and generative-AI use.
- Added a separate highlights file, `highlights_ejc_20260603.txt`, for the optional EJC/Elsevier submission item.
- Preserved the construction, theorem statements, proof structure, appendix, and Lean-support description.

Content fit:

The paper is a finite graph construction and counterexample note in combinatorics, and it fits the EJC subject scope. At 19 pages with proof details, appendix material, figures, and formal verification support, it is closer to a full research paper than a short communication.

Remaining risk:

EJC emphasizes high standards and full-length research papers. The main risk is significance: the counterexample resolves a narrow local-average formulation, so the paper should continue to present the result as a precise extremal counterexample with reproducible support rather than a broad theory. No proof-level change is required, but a stronger related-work paragraph would help if aiming for a higher editorial threshold.

Checked sources:

- https://www.sciencedirect.com/journal/european-journal-of-combinatorics/publish/guide-for-authors
- https://www.elsevier.com/en-au/researcher/author/policies-and-guidelines/latex-instructions
