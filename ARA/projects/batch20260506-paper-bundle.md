# Batch 20260506 Paper Bundle

This bundle records the five paper projects generated in the 2026-05-06 batch:

- `batch20260506-calibration-size-sensitivity`
- `batch20260506-compression-density-effects`
- `batch20260506-lora-rank-reversal`
- `batch20260506-review-boundary-instability`
- `batch20260506-selective-interval-ranking`

The five project directories are versioned selectively. Repository-wide ignore
rules exclude raw data, checkpoints, caches, logs and intermediate predictions,
while retaining the reviewable paper materials:

- paper source files under `writing/paper/`, including TeX, BibTeX, local style
  files, figure assets, figure-generation scripts, and `main.pdf`;
- paper blueprints and idea metadata/proposals;
- experiment source code under `exp/**/run.py`;
- small experiment seeds, task plans, summary tables, metrics tables, and
  paper-facing figures.

The bundle intentionally omits large or local-only artifacts:

- raw prediction dumps and JSONL data tables;
- downloaded datasets, Hugging Face caches, benchmark caches, and parquet files;
- LoRA adapters, tokenizer copies, optimizer states, and checkpoints;
- stdout/stderr logs, status files, Codex runtime files, Python caches, and
  LaTeX build intermediates.
