# Public-Shift Conformal Benchmark Paper Workspace

This ARA workspace contains the manuscript sources and the small amount of
project code needed to maintain the paper. The complete reproducibility
release, including run-level result tables, checksums, and release metadata,
is maintained separately at
<https://github.com/chainstart/public-health-shift-conformal-benchmark>.

## Versioned in ARA

- `writing/paper_jbi/`: current Journal of Biomedical Informatics manuscript,
  cover letter, supplement, LaTeX tables, figure-generation script, and every
  image referenced by the LaTeX source.
- `writing/paper/` and `writing/paper_cn/`: English and Chinese companion
  LaTeX sources with their referenced figures.
- `writing/scripts/`: manuscript figure-generation helpers.
- `exp/tasks/v3_benchmark/code/`: the two experiment entry scripts retained
  as source code; local experiment outputs remain ignored.
- `analysis_reports/`, `ara_handoff/`, `idea/`, and `writing/PAPER_BLUEPRINT.md`:
  human-readable project and evidence documentation.

## Deliberately local or external

- `benchmark_release/` is a checkout of the separate public support repository
  and is not vendored into ARA.
- CSV results, compiled PDFs, ZIP packages, LaTeX build files, revision rounds,
  self-review traces, and unused image variants remain local.
- Required LaTeX figures are explicit exceptions in the repository root
  `.gitignore`; do not replace the figure allowlist with a broad image rule.

## Build

Build each manuscript from its own directory so that relative table and figure
paths resolve correctly:

```bash
cd writing/paper_jbi
latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
latexmk -pdf -interaction=nonstopmode -halt-on-error cover_letter.tex
cd supplementary
latexmk -pdf -interaction=nonstopmode -halt-on-error supplementary_material.tex
```

The English companion uses `latexmk -pdf`; the Chinese companion uses
`latexmk -xelatex`.

