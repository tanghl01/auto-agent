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

Use Python 3.11 or 3.12. Install the CLI and research dependencies from the ARA directory.
On Linux or WSL, run these commands.

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m ara --help
~~~

On Windows PowerShell, run these commands.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m ara --help
~~~

Prepare the Docker image before live experiments. The supplied profile uses the
OpenAI API. Choose a different [hosted model API](#hosted-model-apis) as needed.
Install a LaTeX distribution with pdflatex and bibtex for PDF generation.
See the [container build and runtime guide](docs/docker.zh.md) for image
dependencies, real API runs, container checks, and recovery.

~~~bash
docker build -f Dockerfile.experiment -t ara-experiment:local .
~~~

On Linux or WSL, install Python venv support, Node.js 22, and curl, then run bash frontend/start.sh. The launcher builds the frontend
and serves the UI and API on 127.0.0.1:8000. Use bash frontend/stop.sh to stop the
API. Running workers retain their task IDs.

On Windows PowerShell, run the following from ARA to start the dashboard.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r frontend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m frontend.api_server
~~~

Open the dashboard at `http://127.0.0.1:8000` after starting it.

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

## Runtime and recovery

The dashboard stores task admission and worker heartbeats in SQLite under
.ara-runtime/. A duplicate submission returns the existing task ID. When the
worker heartbeat expires and its project lock is released, the interrupted job
can be resumed. Use the dashboard recovery button or pass --resume-run with the
original run ID, project, topic, phases, and config. The dashboard reconnects
to persisted tasks after a restart. Stage receipts and archived results are
stored under projects/<name>/.ara-runs/<run-id>/.

A task plan can declare project-relative `input_files`, `required_output_files`,
and `required_result_fields`. Results are reusable when the receipt agrees with
the task definition, generated script, declared inputs, dependency outputs,
and checked result files. A task without a valid receipt is rerun on resume.
Previous outputs are archived under the task's `.ara-previous-*` directories.

Tasks can declare `metric_checks` for accuracy, MAE, and RMSE. Each check names a
top-level `result_key`, a `metric` (`accuracy`, `mae`, or `rmse`), and a
task-relative `evidence` CSV with `actual` and `predicted` columns. The verifier
recomputes the declared metrics before committing task results and again before
building the analysis report. The report records both values. Changed evidence
or a mismatch blocks report generation.

The Docker backend copies the script and declared inputs into an isolated
temporary workspace. It uses a non-root user, a read-only container filesystem,
disabled networking, and CPU, memory, process, and time limits. Add the required
Python packages to the image before running a task. Supply datasets as declared
project inputs. Existing local workflows can explicitly select
execution.backend: trusted_host for reviewed scripts and external repository
commands.

For remote access, set ARA_API_HOST, ARA_ALLOWED_HOSTS, and ARA_ACCESS_TOKEN
and serve the UI and API through the same HTTPS origin. The browser can use
HTTP Basic with username ara and the token as the password. API clients can
send a bearer token. Operators can enable exact configuration paths through
ARA_ALLOWED_CONFIGS, separated by the platform path separator. Authenticated
dashboard runs require Docker. The dashboard assumes a single trusted operator.

## Hosted model APIs

Set the provider's key in the process environment before starting ARA or its
dashboard. The dashboard labels providers with a configured key and accepts
model IDs beyond the suggested list. The provider account determines which
models are accessible. Keys stay on the server.

| Provider | CLI ID | API key environment variable |
| --- | --- | --- |
| [OpenAI](https://developers.openai.com/api/docs/models/all) | `openai` | `OPENAI_API_KEY` |
| [Anthropic Claude](https://docs.anthropic.com/en/docs/about-claude/models/overview) | `anthropic` | `ANTHROPIC_API_KEY` |
| [Google Gemini](https://ai.google.dev/gemini-api/docs/openai) | `gemini` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` |
| [DeepSeek](https://api-docs.deepseek.com/) | `deepseek` | `DEEPSEEK_API_KEY` |
| [Qwen / DashScope](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope) | `qwen` | `DASHSCOPE_API_KEY` |
| [Kimi / Moonshot](https://platform.kimi.com/docs/get-api-key) | `kimi` | `MOONSHOT_API_KEY` |
| [Zhipu GLM](https://docs.bigmodel.cn/cn/guide/models/text/glm-5.1) | `glm` | `ZHIPUAI_API_KEY` or `ZHIPU_API_KEY` |
| [Doubao / Volcengine Ark](https://console.volcengine.com/ark/region%3Acn-beijing/docs/compatible-with-openai-sdk) | `doubao` | `ARK_API_KEY` |
| [MiniMax](https://platform.minimax.cn/docs/api-reference/text-openai-api) | `minimax` | `MINIMAX_API_KEY` |
| [Mistral](https://docs.mistral.ai/api/endpoint/chat) | `mistral` | `MISTRAL_API_KEY` |
| [xAI Grok](https://docs.x.ai/developers/models) | `xai` | `XAI_API_KEY` |
| [OpenRouter](https://openrouter.ai/docs/quickstart) | `openrouter` | `OPENROUTER_API_KEY` |

~~~bash
python -m ara --list-models
python -m ara --provider deepseek --model deepseek-flash --stop-after ideation "Probability calibration for small classifiers"
~~~

To set persistent defaults, use `llm.backend: <provider>-api` and
`llm.<provider>.model` in the YAML configuration. A provider's
`llm.<provider>.base_url` can point to its account's region or workspace
endpoint. For Volcengine Ark, `--model` also accepts an account's inference
endpoint ID. Dashboard recovery reuses the recorded provider and model. When
resuming from the CLI, pass the same provider and model used for the original run.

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

## Checking repository paths

Run these commands from the repository root. The first checks newly added or
renamed staged paths. The second scans all tracked files, including legacy paths.

~~~powershell
python -B .github/scripts/check_repo_paths.py --staged
python -B .github/scripts/check_repo_paths.py --all
~~~

New paths have a budget of 180 UTF-16 code units to leave room for the Windows
checkout directory. The [path workflow](../.github/workflows/paths.yml) checks
ARA and AMRA for path length, reserved Windows filenames, invalid characters,
and case conflicts. Use short run IDs for new experiment and reproduction
directories. Record the full topic, inputs, and artifact provenance in the
manifest. The ARA runtime workflow checks out the source and test fixtures it
needs so legacy paths stay outside its Windows checkout.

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
