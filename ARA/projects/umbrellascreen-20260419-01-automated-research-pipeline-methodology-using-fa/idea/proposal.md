# Research Proposal: Failure-Aware Triage for Automated Research Pipelines

## 1. Motivation

Automated research systems waste most of their budget on projects that were already weak after the first serious review. The problem is not only low paper quality; it is low allocation quality. Once early reviews expose novelty debt, scope debt, or evidential gaps, the system still tends to keep repairing the same line of work instead of stopping or narrowing it.

This project studies whether early failure signals can be turned into a structured triage policy. Instead of treating failed projects and weak reviews as dead ends, we treat them as labeled evidence about when to continue, when to attempt a minimal repair, and when to stop.

## 2. Related Work

This project sits between three lines of work:

- **Learning under triage / defer**: prior work formalizes routing examples between a model and an expert, but the unit is usually an instance rather than a research project.
- **Automated science / AI research agents**: recent systems can generate ideas, run experiments, and draft papers, but they say much less about portfolio-level stopping rules.
- **Meta-science on negative results**: there is broad agreement that failures are informative, but few practical systems turn failure traces into explicit project-routing policies.

Our contribution is narrower and more operational than those literatures: we focus on project-level triage inside an automated research loop, using the system's own review and revision traces as data.

## 3. Research Question & Hypothesis

**Research question:** Can structured early failure signals from reviews, revisions, and experiment logs predict whether a project should be continued, minimally repaired, or stopped?

**Hypothesis:** A triage policy built from early project traces will outperform naive continue-everything or score-threshold heuristics on two fronts:

- it will reduce wasted repair effort on low-upside projects
- it will preserve most of the projects that later show meaningful score gains

## 4. Proposed Methodology

### Data

Use the ARA repository itself as the study corpus. Each project contributes a trace assembled from:

- initial and repeated local reviews
- revision histories and action plans
- scientific-repair plans and budget guardrails
- experiment task outcomes and stage statuses
- final self-review score trajectories when available

The unit of analysis is an early project state, such as "after the first review" or "after the first repair round".

### Method

Construct a compact triage dataset where each early project state is labeled retrospectively as one of:

- `continue`: the project later achieved a substantial score gain or clearly improved its evidential profile
- `minimal_repair`: a narrow repair was justified but broad continued investment was not
- `stop`: later work did not materially improve the paper and the early signals already pointed to low upside

Compare three policy families:

- fixed heuristics based on score thresholds and blocker counts
- score-only regression/classification using current review numbers alone
- **failure-aware triage** using structured features from weaknesses, blocker types, review variance, experiment failures, and revision outcomes

Use lightweight models only, such as logistic regression and gradient-boosted trees. The goal is not a large predictive model; it is a defensible empirical policy study.

### Evaluation

Primary evaluation:

- leave-one-project-out prediction accuracy for `continue / minimal_repair / stop`
- wasted-effort reduction relative to continue-everything and threshold heuristics
- recall on genuinely promising projects
- calibration of predicted upside

Secondary analysis:

- which early blockers are most predictive of low upside
- whether repeated local review variance is itself a triage feature
- whether budget guardrails align with retrospective best decisions

## 5. Micro-Pilot & Go/Kill Criteria

### Minimal decisive experiment

Build the retrospective trace dataset from existing ARA artifacts and test whether simple structured models beat current heuristic policies under leave-one-project-out evaluation.

### Go signal

Scale the study up if a structured triage model improves decision quality over heuristic baselines and identifies a small set of failure signatures that are stable across held-out projects.

### Kill signal

Stop if the corpus is too small or noisy to beat trivial baselines, or if all improvements collapse under leave-one-project-out evaluation.

## 6. Expected Results

The likely best-case result is not "a perfect router." It is a narrower, more believable claim:

- some early failure signatures are strong indicators that a project should be stopped or sharply narrowed
- simple triage rules can recover much of the benefit of more elaborate portfolio management
- repeated local review variance is informative rather than just nuisance noise

Negative results would still be useful. If the traces do **not** support reliable triage, that is evidence that current automated research pipelines need richer logging or stronger exogenous evaluation before project-routing automation is credible.

## 7. Feasibility Assessment

- **Compute requirements:** Low. This is a retrospective analysis over local JSON, Markdown, and status files.
- **Data availability:** Strong. The repository already contains multiple projects, revisions, review batches, and experiment traces.
- **Timeline estimate:**
  1. Harvest project traces
  2. Define retrospective labels and heuristic baselines
  3. Fit lightweight triage models
  4. Run leave-one-project-out evaluation
  5. Generate figures and failure-taxonomy tables
- **Main risks:**
  - the corpus may still be small
  - retrospective labels may require careful manual rules
  - results may support only a narrow portfolio-management claim

This is still a good paper candidate because the evidence burden is modest, the failure mode is actionable, and the negative-result story is publishable.
