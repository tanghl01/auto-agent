# Research Proposal: Repeated Local Review for Stable Acceptance Decisions

## 1. Motivation

Automated paper revision pipelines often make go/no-go decisions from a single local review. That is risky when the reviewer itself is stochastic. If one run says a paper is a `6` and another says `5`, the pipeline can over-invest, stop too early, or report misleading progress.

This project studies review instability directly inside ARA's own local-review workflow. The goal is not to argue that local review is useless. The goal is to quantify when it is unstable, how often it flips acceptance-relevant decisions, and whether simple aggregation rules such as the median or majority vote stabilize those decisions.

## 2. Related Work

This project connects three areas:

- **LLM-as-judge reliability**: prior work shows that LLM evaluations can be prompt-sensitive and sampling-sensitive, but most studies focus on task grading or pairwise preference rather than paper-level accept/reject decisions.
- **Peer review calibration and reproducibility**: the broader literature has long documented variance across human reviewers, motivating aggregation and uncertainty-aware decision rules.
- **Automated research agents**: systems now use local review not just for diagnosis but for control flow, yet little work studies how review variance changes project-routing outcomes.

Our contribution is practical and narrow: a retrospective study of local-review instability and aggregation in a live automated paper-revision pipeline.

## 3. Research Question & Hypothesis

**Research question:** How unstable are single-shot local paper reviews in ARA, and do repeated local reviews with simple aggregation materially improve decision stability?

**Hypothesis:** Single local reviews are often noisy near decision boundaries, especially for `5-6` papers, and median/majority aggregation yields more stable continue/stop decisions than any one review alone.

## 4. Proposed Methodology

### Data

Use existing local review artifacts from the repository:

- batch review runs across many projects
- repeated local reviews already collected for selected papers
- revision histories linking reviews to later outcomes when available

Construct a tidy review corpus with project id, paper version, scores, decision threshold, review batch, and whether repeated samples are available.

### Method

Run three analyses:

1. **Instability audit**
   - score variance by dimension
   - accept/reject flip rates at thresholds like `>=6`
   - whether instability concentrates near certain score bands
2. **Aggregation study**
   - compare single review, median of `k`, majority vote on thresholded decisions, and trimmed means
   - estimate how many repeats are needed before marginal stability gains saturate
3. **Routing relevance**
   - measure how often a single noisy review would have changed a project-routing decision relative to an aggregated rule

### Evaluation

Primary outputs:

- score standard deviation / MAD by dimension
- flip probability for `>=6` decisions
- stability improvement from aggregation
- boundary-band analysis for papers near `5-6`

Secondary outputs:

- per-project case studies
- calibration between single-review confidence and empirical instability

## 5. Micro-Pilot & Go/Kill Criteria

### Minimal decisive experiment

Use the existing repeated reviews and batch-review corpus to estimate decision-flip rates and test whether median/majority aggregation improves stability for thresholded acceptance decisions.

### Go signal

Proceed if repeated reviews show non-trivial decision instability and simple aggregation reduces flip rates without requiring many extra runs.

### Kill signal

Stop if instability is negligible or if aggregation offers no practical improvement over one review.

## 6. Expected Results

The likely result is a bounded systems claim:

- local review is usable for diagnosis
- but single-shot threshold decisions are unstable near the margin
- repeated review plus simple aggregation gives a better control signal for automated revision loops

Even a negative result is informative: it would show that repeated local review is mostly redundant and that effort should go elsewhere.

## 7. Feasibility Assessment

- **Compute requirements:** Low. This is a retrospective analysis over existing JSON review artifacts.
- **Data availability:** Strong for a small systems paper because the repository already contains many local reviews and some repeated-review subsets.
- **Timeline estimate:**
  1. harvest review corpus
  2. compute instability and aggregation metrics
  3. run threshold simulations
  4. write figures and paper
- **Main risks:**
  - repeated-review subsets may still be small
  - some review artifacts may correspond to different paper versions and need careful grouping

This is still paperable because the claim is narrow, the evidence burden is modest, and the outcome matters operationally for automated research systems.
