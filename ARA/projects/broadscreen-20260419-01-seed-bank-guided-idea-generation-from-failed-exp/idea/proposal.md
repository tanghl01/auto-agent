# Research Proposal: Mechanism-Filtered Failure Retrieval for Novel yet Feasible Idea Generation in Automated Research Systems

## 1. Motivation
Automated research systems are getting better at proposing ideas from literature, refining them, and even packaging results into papers, but they still treat failed experiments mostly as dead logs rather than reusable knowledge. That leaves a clear gap: current systems exploit published successes, while largely ignoring the information content of negative results and failed trials.

Among the candidate directions, the most practical project under limited compute is to test whether failure-aware prompting improves the novelty-feasibility frontier of generated ideas. This fills a narrow but important gap between memory design and idea generation: before building a full seed-bank architecture, we can ask a more tractable question about whether archived failures, when retrieved in a mechanism-aware way, provide better conditioning context than literature alone or than naive failure retrieval. If the answer is yes, it would justify more ambitious seed-bank memory systems later.

## 2. Related Work
The conceptual basis comes from seed-bank theory in population genetics. Blath et al. formalized the **seed-bank coalescent**, showing that dormant lineages can preserve diversity and re-enter evolutionary dynamics later, which changes long-run variability and genealogy structure ([Blath et al., 2015, *Genetic Variability Under the Seedbank Coalescent*](https://academic.oup.com/genetics/article/200/3/921/5936223)). Den Hollander and Pederzani extended this intuition to structured populations in **multi-colony Wright-Fisher with seed-bank**, where dormant reservoirs act as persistent stores across interacting subpopulations ([den Hollander & Pederzani, 2016/2017](https://www.sciencedirect.com/science/article/pii/S0019357717300186)). More recently, Jiao generalized this line with **Wright-Fisher diffusion and coalescent with a continuum of seed-banks**, reinforcing the idea that dormant reservoirs can be modeled as continuous memory resources rather than a single discrete cache ([Jiao, 2023 preprint](https://jglobal.jst.go.jp/en/detail?JGLOBAL_ID=202302203860150859)).

On the automated research side, current systems emphasize generation from literature rather than reuse of failures. **ResearchAgent** iteratively generates and refines ideas over scientific literature and reviewer feedback, but not archived failed experiments ([Baek et al., 2024](https://www.microsoft.com/en-us/research/publication/researchagent-iterative-research-idea-generation-over-scientific-literature-with-large-language-models/)). **The AI Scientist** automates idea generation, experimentation, and paper writing, but its loop is still centered on forward experimentation rather than structured revival of failures ([Lu et al., 2024](https://huggingface.co/papers/2408.06292)). **Scideator** supports scientific ideation through recombination of paper facets, again grounded in published literature rather than negative experimental memory ([Radensky et al., 2024](https://dblp.org/rec/journals/corr/abs-2409-14634)). For evaluation, **RINoBench** gives a concrete benchmark for novelty judgment of research ideas, which is directly useful here even though it does not study failure-conditioned generation ([Schopf & Färber, 2026](https://huggingface.co/papers/2603.10303)).

This project builds on those threads by importing the seed-bank idea as an operational retrieval principle: failed experiments become dormant seeds, and generation quality depends on how we choose which seeds to revive.

## 3. Research Question & Hypothesis
**Research question:**  
Does conditioning an automated idea generator on archived failed experiments improve idea novelty without reducing feasibility, and does mechanism-filtered retrieval outperform naive failure retrieval?

**Hypothesis:**  
Idea generators conditioned on **mechanistically relevant** archived failures will produce ideas that are more novel than literature-only generators, while maintaining equal or better feasibility than generators conditioned on random or outcome-only failure examples.

## 4. Proposed Methodology

- **Data: what data do we need and how to obtain it**
  - A compact corpus of research problems with both successful and failed experimental trajectories. The lowest-cost option is to use domains where failures are already observable in public experiment logs: ML ablation studies, benchmark submissions, open-source experiment repos, and agent-run research traces.
  - For a first version, construct a dataset of 200-500 failure cases from public ML repositories and papers. Each case should include: task, attempted idea, setup, observed failure mode, likely mechanism, and any nearby variants later shown to work.
  - Add a paired literature set for each problem using paper abstracts or related-work sections from Semantic Scholar/OpenAlex/arXiv metadata.
  - Create a small manually curated subset with expert annotations for failure mechanism labels such as `optimization instability`, `data mismatch`, `insufficient model capacity`, `evaluation artifact`, and `wrong causal assumption`.

- **Method: specific algorithms/approaches**
  - Build three prompting pipelines for idea generation:
    1. `Literature-only`: retrieve relevant papers and generate ideas from standard literature context.
    2. `Literature + random failures`: add randomly selected archived failures from the same broad topic.
    3. `Literature + mechanism-filtered failures`: retrieve failures whose inferred mechanism matches the current problem context.
  - Represent each failure as a compact structured object:
    - hypothesis attempted
    - experimental context
    - failure outcome
    - inferred mechanism
    - confidence
    - “salvage directions” field describing what might make the idea viable
  - For retrieval, compare a simple embedding baseline against a lightweight classifier or rule-based tagger for mechanism matching. This keeps compute modest.
  - Use a fixed frontier or near-frontier LLM as the generator and keep prompt length controlled so the experiment isolates retrieval quality rather than model scale.
  - Generate a fixed number of candidate ideas per problem, then optionally run a second-pass refinement prompt that explicitly asks the model to avoid previously failed mechanisms while preserving the motivating intuition.

- **Evaluation: metrics and baselines**
  - **Novelty:** score generated ideas with RINoBench-style rubric prompts and, where possible, human expert pairwise judgments.
  - **Feasibility:** expert ratings on clarity, testability, and likelihood of implementation success; optionally, a proxy score based on whether the idea can be mapped to a concrete experiment plan.
  - **Actionability:** whether the idea yields a nontrivial next experiment rather than a vague suggestion.
  - **Diversity:** semantic dispersion across generated ideas for the same problem.
  - **Failure avoidance quality:** whether the generated idea explicitly addresses the retrieved failure mechanism instead of repeating it.
  - **Baselines:** literature-only, literature-plus-random-failures, literature-plus-unstructured failure text, and recency-based failure retrieval.

## 5. Expected Results
Results would support the hypothesis if:

- mechanism-filtered failure retrieval increases novelty scores relative to literature-only generation;
- feasibility stays statistically unchanged or improves relative to random-failure retrieval;
- generated ideas more often contain explicit “repair moves” that address prior failure mechanisms;
- the best gains appear on problems where literature alone is saturated or incremental.

Results would weaken or reject the hypothesis if:

- failure-conditioned generation mainly increases novelty by producing less grounded or less executable ideas;
- random failures perform as well as mechanism-filtered failures, implying the structure is unnecessary;
- the model repeatedly overfits to negative evidence and becomes too conservative.

A likely outcome is not a universal gain, but a better novelty-feasibility tradeoff in settings where prior failures encode reusable causal constraints.

## 6. Feasibility Assessment

- **Compute requirements**
  - Low to moderate.
  - Main cost is LLM inference for retrieval-conditioned generation and evaluation, not model training.
  - No large-scale finetuning is required; a prompt-based or lightweight classifier setup is sufficient for the first paper.

- **Data availability**
  - Moderate but realistic.
  - Public ML experiment repositories, benchmark writeups, ablation sections, and open agent traces provide enough material for an initial dataset.
  - The main bottleneck is annotation quality for failure mechanisms, but this can be managed with a small expert-labeled subset plus weak supervision.

- **Timeline estimate (in experiment steps, not calendar time)**
  1. Define failure schema and mechanism taxonomy.
  2. Collect a pilot corpus of public failure cases and matched literature.
  3. Annotate a seed set for mechanism labels.
  4. Implement retrieval pipelines and generation prompts.
  5. Run pilot experiments on a small benchmark.
  6. Refine mechanism matching and prompt controls.
  7. Run full comparison against baselines.
  8. Perform human or expert evaluation on a stratified subset.
  9. Analyze failure modes and ablations.
  10. Write up results and release benchmark artifacts.

- **Key risks**
  - Publicly available “failures” may be biased toward easy-to-describe negative results rather than true dead ends.
  - Mechanism labels may be noisy, which could blur the advantage of filtered retrieval.
  - Automated novelty judges can be unreliable; RINoBench helps, but human validation is still needed on a subset.
  - Effects may be domain-specific; ML is the most feasible starting point, but external validity to biology or materials discovery would remain open.

This is the best project to pursue first because it is the cheapest credible test of the seed-bank idea, is still novel relative to current automated research systems, and can generate a publishable benchmark-plus-method result even if the gains are modest.