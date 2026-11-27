# Conformal TTC Risk Control JSS Package

This directory is an organized submission copy of the AI/software-systems manuscript.

## Manuscript

- Title: `Auditing Accepted-Answer Risk in Verifier-Assisted LLM Software Systems: A Case Study in Domain Reallocation`
- Target journal format: `Journal of Systems and Software` / Elsevier `elsarticle`
- Authors: Zhipeng Chen, corresponding author, `chenzhipeng@sdju.edu.cn`; Qisheng Wang
- Affiliation: Agent Lab, School of Artificial Intelligence and Data Science, Shanghai Dianji University, Shanghai, China
- Organized copy date: `2026-05-26`

## Main Files

- `writing/paper/main.pdf`: current English JSS manuscript PDF.
- `writing/paper/main.zh.pdf`: Chinese companion PDF.
- `writing/paper/`: LaTeX source, figures, bibliography, generated figures script, and journal template files.
- `submission_package/`: clean current source package for submission.
- `evidence/`: selected experimental evidence, claim reports, domain-aware audits, mechanism audits, and `submission_evidence_manifest_20260531.json`.
- `experiments/`: runnable experiment scripts and cached benchmark/verifier data needed to reproduce the included evidence.

## Build

From `writing/paper/`:

```bash
latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
latexmk -xelatex -interaction=nonstopmode -halt-on-error main.zh.tex
```

`writing/paper/` is the sole canonical manuscript location in this project.
