# Venue fit assessment, 2026-06-03

Target journal: Journal of Graph Theory.

Template source: Wiley New Journal Design LaTeX authoring template. Wiley states that the NJD template is for LaTeX manuscripts in journals published by Wiley and that authors should include the compiled PDF plus all source and support files for LaTeX submissions.

Local template files used: `writing/paper/WileyNJDv5.cls`, `writing/paper/NJDnatbib.sty`, `writing/paper/WileyNJD-AMS.bst`, `writing/paper/lettersp.sty`.

Edits made for this venue:

- Replaced the AADM class front matter with Wiley/JGT front matter in `writing/paper/main.tex`.
- Set the journal metadata to Journal of Graph Theory and removed production DOI/history placeholders from the visible submission footer.
- Switched section citations from author-year `\citet` use to numeric `\cite` use where required by the Wiley numeric bibliography style.
- Preserved the mathematical theorem statements, proof structure, sharpness section, and Lean-support section.

Content fit:

The paper is squarely graph-theoretic and its main result is an exact local-additive girth bound for induced trees, so the scope fit with Journal of Graph Theory is natural. No theorem-level content change is needed for the venue.

Remaining risk:

JGT is selective. The main editorial risk is not formatting but whether the exact WOWII-motivated bound is viewed as sufficiently broad and novel. The current introduction already frames the result as an optimal local-additive theorem and limits the sharpness claim; if more time is available, the best content improvement would be a stronger comparison paragraph against known induced-tree lower bounds.

Checked sources:

- https://authorservices-ppd.wiley.com/author-resources/Journal-Authors/Prepare/new-journal-design.html
- https://authorservices-ppd.wiley.com/author-resources/book-authors/prepare-your-manuscript/wiley-latex-template.html
