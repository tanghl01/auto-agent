# Research Proposal: Matched-Compute Rank Reversal in Few-Shot Text Classification with LoRA

## 1. Motivation
LoRA rank is often treated as a simple capacity knob: higher rank should help, or at least not hurt, if everything else is held fixed. But the existing literature does not cleanly test that assumption in the regime where many practitioners actually use parameter-efficient fine-tuning: very small labeled datasets and modest compute budgets.

This matters for two reasons. First, in few-shot text classification, over-parameterized adaptation can plausibly hurt through worse optimization efficiency or weaker implicit regularization. Second, many published rank comparisons are confounded by unequal training budgets, layer allocation, or rank-dependent optimization artifacts. The result is that we still do not know whether low-rank adapters can genuinely outperform higher-rank adapters when total training compute is matched.

The most promising project is therefore the direct matched-compute test of rank reversal in small-data text classification. Among the candidate hypotheses, it best balances feasibility, novelty, and impact: it can be executed with standard models and public datasets, does not require building a synthetic benchmark or new optimization method, and would answer a concrete unresolved question with immediate practical relevance.

## 2. Related Work
LoRA introduced low-rank adaptation as an efficient alternative to full fine-tuning and argued that task-specific updates often lie in a low-intrinsic-rank subspace (Hu et al., 2021, https://arxiv.org/abs/2106.09685). That paper motivates the possibility that very small ranks may already be sufficient for many downstream tasks, but it does not study whether lower rank can beat higher rank under matched compute in few-shot settings.

AdaLoRA showed that uniform fixed rank is often suboptimal and that budget allocation across layers matters substantially (Zhang et al., 2023, https://arxiv.org/abs/2303.10512). This is important background because any observed rank effect could partly reflect where capacity is placed, not only how much capacity exists. Still, AdaLoRA does not isolate fixed-rank reversal under a compute-controlled design.

rsLoRA argued that standard LoRA scaling penalizes higher ranks, making naïve comparisons potentially misleading (Kalajdzievski, 2023, https://arxiv.org/abs/2312.03732). LoRA+ similarly showed that optimization details, especially asymmetric learning rates for the LoRA factors, improve performance and training efficiency (Hayou et al., 2024, https://arxiv.org/abs/2402.12354). LoRA-Pro extended this critique by arguing that low-rank adapters are often not properly optimized under standard training rules (Wang et al., 2024, https://arxiv.org/abs/2407.18242). Together, these papers imply that a fair test of rank reversal must either control optimization carefully or explicitly acknowledge that some reversal effects may be artifacts.

DoRA proposed a modified parameterization that improves capacity usage relative to vanilla LoRA (Liu et al., 2024, https://arxiv.org/abs/2402.09353), while LoRATRF emphasized task-relevant feature enhancement rather than rank alone (2024, https://arxiv.org/abs/2412.09827). These papers reinforce the broader lesson that “larger rank” is not a sufficient explanation of downstream performance.

Finally, the 2025 comparative study of LoRA, IA3, and ReFT for low-resource text classification shows that PEFT behavior in small-data NLP remains practically important and under active study (Frontiers, 2025, https://www.frontiersin.org/journals/big-data/articles/10.3389/fdata.2025.1677331/full). But it does not answer the narrower question here: whether lower LoRA rank can outperform higher rank when training budget is explicitly equalized.

## 3. Research Question & Hypothesis
**Research question:** In few-shot text classification, can low-rank LoRA adapters outperform higher-rank LoRA adapters when total training compute, update count, and data exposure are matched?

**Hypothesis:** There exists a low-data regime in which rank-2 to rank-8 LoRA outperforms rank-16 to rank-64 LoRA under strictly matched training budgets, because lower rank provides a better optimization and generalization trade-off per unit compute. This advantage will be strongest in the smallest data slices and will weaken as the number of examples per class increases.

A secondary expectation is that the effect will be most visible in stability-sensitive metrics such as macro-F1 and variance across random seeds, not only mean accuracy.

## 4. Proposed Methodology

### Data: what data do we need and how to obtain it
Use public text classification datasets that are standard, lightweight, and varied in label structure:

- SST-2 for binary sentiment
- TREC for question type classification
- AG News for 4-class topic classification
- Emotion for multi-class emotion labeling
- CB for small, difficult natural language inference-style classification

All are available through Hugging Face datasets or equivalent public sources. From each dataset, construct class-balanced few-shot slices with 8, 16, 32, 64, and 128 examples per class. Keep validation and test sets fixed using the standard splits where possible. For datasets without ideal standard few-shot splits, create stratified subsamples from training data while preserving a held-out validation partition.

To measure stability, generate multiple independent subsamples and multiple training seeds per condition. A practical target is 10 slice draws and 5 training seeds each for the main grid, with deeper replication on the most informative regimes.

### Method: specific algorithms/approaches
Use encoder-style pretrained backbones suitable for classification and modest compute:

- RoBERTa-base
- DeBERTa-v3-base

Apply LoRA to attention projection matrices first, since this is standard and easy to control. Keep the target modules fixed across ranks.

Compare fixed ranks:

- `r = 2, 4, 8, 16, 32, 64`

The core experimental design is **matched compute**, not matched epochs. For each rank, equalize:

- Total number of optimizer update steps
- Total number of training examples seen
- Estimated forward/backward FLOPs attributable to training
- Batch size or effective batch size where feasible

If exact FLOP equality is cumbersome, use a pre-registered approximation based on trainable adapter dimensions and number of updates, and report the budget formula explicitly. The main point is to prevent higher-rank models from receiving extra effective optimization simply because they contain more parameters or run for more steps.

Use a stable training recipe:

- Same tokenizer, max sequence length, and classifier head setup across all conditions
- Same optimizer family and scheduler across ranks
- Same early-stopping policy, or preferably no early stopping in the main matched-budget experiment
- Same hyperparameter search budget across ranks, ideally with a small validation-tuned grid shared across all ranks

Because optimization artifacts are a known confound, the main proposal should include two training settings:

- Vanilla LoRA training
- rsLoRA-style scaling correction

This keeps the project feasible while preventing the result from being dismissed as purely a scaling artifact. LoRA+ and LoRA-Pro can be left for follow-up work if compute is constrained.

### Evaluation: metrics and baselines
Primary metrics:

- Accuracy
- Macro-F1
- Mean performance across seeds
- Standard deviation across seeds

Secondary metrics:

- Expected calibration error
- Brier score
- Win rate of each rank against others across matched seed pairs
- Area under the compute-performance frontier across ranks

Baselines:

- Full fine-tuning on a reduced subset of settings, mainly as an anchor
- Linear probe or frozen-encoder classifier head
- Standard fixed-rank LoRA at commonly used ranks such as 8 and 16
- rsLoRA-corrected counterparts

Statistical analysis:

- Mixed-effects regression with rank, examples-per-class, model backbone, and dataset as fixed effects, and slice/seed as random effects
- Paired bootstrap confidence intervals for rank comparisons within each slice condition
- Interaction analysis to test whether low-rank advantage is concentrated in the smallest data regimes

The key output is not a single best table, but a **rank-performance frontier under matched compute** for each dataset and sample regime.

## 5. Expected Results
The hypothesis would be supported if:

- In the smallest slices, low ranks such as 2, 4, or 8 outperform higher ranks such as 16, 32, or 64 on average under matched compute
- The advantage appears consistently across multiple datasets or at least across multiple slice regimes within a dataset
- Lower ranks show lower seed variance and better macro-F1 or calibration, even when mean accuracy differences are modest
- The low-rank advantage shrinks or disappears as examples per class increase

The hypothesis would be weakened or rejected if:

- Higher ranks consistently match or exceed low ranks once compute is properly controlled
- Any apparent low-rank win disappears after rsLoRA scaling correction
- Results are too dataset-specific or unstable to support a general claim

A nuanced but still valuable outcome would be: rank reversal exists, but only in a narrow regime defined by very small sample size and vanilla LoRA scaling. Even that result would clarify the field by separating genuine small-data regularization effects from optimization artifacts.

## 6. Feasibility Assessment

### Compute requirements
This project is feasible with limited compute because it uses:

- Base-sized encoder models rather than large generative LLMs
- Public classification datasets with short sequences
- LoRA rather than full fine-tuning
- Small few-shot slices

The main cost driver is replication over ranks, datasets, and seeds. A realistic compute-constrained version would start with:

- 2 backbones
- 3 datasets in phase 1
- 5 slice sizes
- 4 ranks initially: 2, 8, 16, 64
- 5 seeds per condition

That is enough to detect whether rank reversal is likely real before expanding. A full version can then add more datasets, ranks, and deeper replication. This is materially more feasible than the synthetic-benchmark project and more publishable than a purely metric-focused extension.

### Data availability
Data availability is excellent. All proposed datasets are public, standard, and easy to access. No annotation or data collection is required. The only extra work is controlled slice generation, which is straightforward.

### Timeline estimate (in experiment steps, not calendar time)
1. Implement the training harness with explicit compute-budget accounting and fixed-rank LoRA support.
2. Validate reproducibility on one model and one dataset with a small slice.
3. Run a pilot rank sweep on SST-2 and TREC using RoBERTa-base.
4. Add rsLoRA scaling correction and repeat the pilot.
5. Expand to the remaining slice sizes and second backbone.
6. Add AG News, Emotion, and optionally CB.
7. Run the full replicated grid with fixed seeds and stored slice definitions.
8. Fit mixed-effects models and bootstrap confidence intervals.
9. Produce compute-frontier plots and per-regime rank comparisons.
10. If time remains, run a small follow-up with LoRA+ or adaptive allocation to test robustness.

### Key risks
- **Matched compute may be hard to define perfectly.** Mitigation: pre-register a transparent budget formula and report sensitivity analyses.
- **Observed reversal may vanish after scaling correction.** This would still be a useful result, because it would show that many low-rank wins are artifacts rather than intrinsic advantages.
- **Effects may be small and noisy.** Mitigation: emphasize replicated few-shot slices, variance-aware metrics, and mixed-effects analysis rather than single-run averages.
- **Results may depend strongly on architecture or dataset.** Mitigation: use at least two backbones and several dataset types, and frame conclusions conditionally if needed.

Overall, this is the best single project to pursue because it targets a sharp unanswered question, can be executed with modest resources, and would produce either a positive result or a clean negative result that is still scientifically informative.