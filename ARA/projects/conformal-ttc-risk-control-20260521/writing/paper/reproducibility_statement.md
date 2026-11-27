# Reproducibility Statement for Conformal TTC Risk Control JSS Manuscript

Title: *Auditing Accepted-Answer Risk in Verifier-Assisted LLM Software Systems: A Case Study in Domain Reallocation*

Repository material used for this manuscript is organized under `/home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521`.

## Manuscript build and checks

Build the manuscript from source:

```bash
cd /home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/writing/paper
latexmk -pdf -interaction=nonstopmode main.tex
latexmk -xelatex -interaction=nonstopmode main.zh.tex
```

Checks completed in this package:
- BibTeX and LaTeX compilation complete (`writing/paper/paper_validation_report.json`).
- Public evidence bundle exists at `submission_package/conformal_ttc_jss_public_evidence_bundle_20260527.zip`.
- Submission evidence pointer exists at `writing/formal_manuscripts/submission_evidence_pointer.v3.json`.
- Deterministic experimental artifacts and logs are included in `evidence/` and `experiments/`.

## Evidence and rerun notes

- The release-ready material bundle contains audit artifacts for the 540-item locked panel, domain-uncertainty audit outputs, independent-panel rerun outputs, and generation scripts.
- `writing/formal_manuscripts/post_revision_readiness_20260526.json` summarizes revision actions.
- `submission_evidence_pointer.v3.json` records gate status and identifies that external archival deposition + DOI assignment are currently handled outside this local repository.

## Commands for a minimal evidence sanity pass

```bash
cd /home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521
python experiments/run_real_benchmark_stage2.py --help
python experiments/run_verifier_stage3.py --help
```

The script help checks confirm runnable experiment entry points are present in this workspace and the generated artifacts referenced above are discoverable.
