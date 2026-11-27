# ARA: Auto Research Agent

ARA is a local research automation framework for research orchestration,
domain-lab dispatch, bundle validation, experiment reporting, formal
manuscript generation, structured revision, submission preparation,
reproduction gates, and release readiness.

The repository contains these main parts:

- `ara/`: the main framework and full paper pipeline
- `projects/`: generated or imported research project workspaces
- `paper_inventory/`: formal-paper registry, review records, and generated inventory
- `frontend/`: the maintained local React/FastAPI dashboard

## Main Pipeline

The main `python -m ara` entrypoint runs the restored full serial pipeline.
It combines the newer ARA platform code with the formal manuscript,
top-venue review, revision, Chinese companion, and submission tooling that had
been split into `ara-manuscript-private`.

The serial pipeline runs these stages in order:

1. `ideation`: generate a proposal and references
2. `planning`: turn the proposal into an experiment plan
3. `experiment`: execute tasks from `exp/task_plan.json`
4. `analysis_report`: generate an immutable LaTeX/PDF experiment analysis report snapshot
5. `writing`: generate a formal manuscript package
6. `revision`: run structured review and self-revision loops
7. `submission`: add author/affiliation metadata and prepare venue-specific
   submission recommendations and LaTeX adaptation

The supported main CLI entrypoint is `python -m ara`.

Platform utilities remain available as subcommands, including `labs`,
`bundles`, `pipeline`, `drafting`, `manuscript`, `reproduce`, `release`,
`catalog`, `dashboard`, `migration`, and `top-venue`.

Historical source snapshots no longer live on `main`; they remain recoverable
from Git history and archival commit `e6b12929`.

## Physical Rename Compatibility

This repository has completed the physical directory/repository rename from
`auto-research-agent` to `ara`. The Python package and CLI remain `ara`; old
paths are supported only through temporary compatibility symlinks.

Run the compatibility check before and after moving the working tree:

```bash
python3 -m ara migration check-rename --json
```

The check reports the current slug, the legacy slug, documented compatibility
references, script preservation, and whether a legacy path fallback is in
place. See `docs/ara_physical_rename_migration.zh.md` for the migration state.

## Repository Layout

```text
ara/                    Main ARA package and restored full paper pipeline
projects/               Research project directories
paper_inventory/        Formal-paper registry and generated inventory
frontend/               Maintained local dashboard
reports/                Curated historical review records
config.yaml             Main configuration
requirements.txt        Python dependencies
ara/cli.py              Main pipeline and platform CLI entrypoint (`python -m ara`)
```

Each project under `projects/` typically follows this shape:

```text
projects/<name>/
  idea/
  exp/
  analysis_reports/
  writing/
    paper/
    revisions/
    submission/
  pipeline_results.json
```

## Running

Install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run a full pipeline:

```bash
python -m ara "your research topic"
```

Run a named project from a later stage:

```bash
python -m ara --topic "your research topic" --name my-project --start-from planning
```

Run a local-only unattended night-run dry-run for operator review:

```bash
python3 scripts/run_unattended_night.py --projects blockchain-security-pilot --dry-run --max-hours 0.1 --json
```

Night-run dry-runs do not launch project commands or allow live external
calls. They snapshot per-project evidence under `.monitor/night_runs/` and
print a JSON summary suitable for overnight review.

Useful flags:

- `--name`: set the project directory name
- `--start-from`: start at `ideation|planning|experiment|analysis_report|writing|revision|submission`
- `--stop-after`: stop after a specific stage
- `--config`: use a different config file

Formal-paper operator scripts restored from the former manuscript package are
available under `scripts/`:

- `scripts/revise_to_target_score.py`
- `scripts/revise_from_external_reviews.py`
- `scripts/batch_review_papers.py`
- `scripts/audit_paper_outputs.py`
- `scripts/compare_paperbanana_image_models.py`
- `scripts/run_target_score_night.py`

The repository's current LLM self-review quality gate requires all three conditions:
overall score `>= 7.0`, conference recommendation `>= weak_accept`, and
journal recommendation `>= accept`. The recommendation floors are configurable as
`revision.conference_minimum_decision` and `revision.journal_minimum_decision`.
A failing manuscript is revised
up to three times, followed by an evaluation-only review of the third revision.
Per-round and retained gate results are written under `writing/revisions/`.

Each project now records run metadata in:

- `pipeline_status.json`: latest aggregate status
- `pipeline_run.json`: latest run metadata
- `pipeline_events.jsonl`: append-only stage/run event log

## Configuration

Main settings live in `config.yaml`:

- LLM backend selection
- literature search settings
- execution timeouts
- experiment analysis report settings
- formal writing, revision, and submission settings
- output directory location

Default runtime setup:

- `llm.backend: openai-api` (GPT API primary)
- `llm.backend: codex-cli` is available for subscription-login access via `codex exec`
- `llm.anthropic` and `llm.claude_code` remain optional fallback backends
- `diagrams.backend: paperbanana` remains available for diagram generation when downstream tooling uses it

To use subscription mode, run `codex login` once and set `llm.backend` to `codex-cli` in `config.yaml`

Current default output root is `projects/`.
Batch review and screening summaries are written under `reports/batches/`.

Experiment analysis reports are written under
`projects/<name>/analysis_reports/report_<timestamp>/` as
`analysis_report.tex` and `analysis_report.pdf`.

Formal manuscript artifacts are written under `projects/<name>/writing/`:

- `paper/main.tex`: primary LaTeX manuscript
- `paper/main.pdf`: compiled manuscript when LaTeX is available
- `paper/main.zh.md` and `paper/main.zh.tex`: Chinese companion manuscript when enabled
- `revisions/`: structured review rounds, 1--10 diagnostic scores, conference
  seven-point recommendations, journal five-point recommendations, and revision logs
- `submission/`: venue recommendations and adapted submission LaTeX

## Project and artifact policy

`projects/` mixes formal-paper workspaces with upstream evidence and historical
pipeline fixtures, so its directory count is not the formal-paper count. Formal
papers must be explicitly registered in `paper_inventory/config.json`.

Keep source code, plans, compact manifests and summaries, manuscript source,
the final manuscript PDF, and every image required by LaTeX in Git. Keep
datasets, row-level tables, predictions, models, checkpoints, caches and
non-manuscript generated plots out of the ARA Git history. Static public
support packages are archived directly in Zenodo; maintained software may use
GitHub plus a versioned Zenodo archive. See `paper_inventory/ZENODO_GUIDE.md`.

See `projects/README.md` and `docs/repository_hygiene.zh.md` for the detailed
policy. The audited formal-paper list is documented in
`paper_inventory/AUDIT_20260719.md`; submission-readiness triage is documented
separately in `paper_inventory/STATUS_AUDIT_20260720.md`.

## Paper Inventory

The repository-wide paper inventory finds registered canonical manuscripts under
`projects/`, records version evidence, extracts existing
self-review/readiness metadata, and checks supporting-material completeness.
Refresh the derived inventory from the repository root:

```bash
python3 -m paper_inventory scan
```

Start the maintained dashboard with `bash frontend/start.sh`, then open
<http://127.0.0.1:8000>. Submission facts and revision rounds are maintained
explicitly in `paper_inventory/config.json`; see `paper_inventory/README.md`
for the data rules and workflow.
