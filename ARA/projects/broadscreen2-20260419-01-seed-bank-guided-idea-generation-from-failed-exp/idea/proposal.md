# Research Proposal: Structured Failure Memory for Better Hypothesis Generation

## 1. Motivation
Automated research systems usually treat failed experiments as dead ends. That is a missed opportunity: failures often contain boundary conditions, causal clues, and negative evidence that can improve the next idea. The gap is not just storage, but representation. A plain execution log preserves provenance, but it does not make failed runs reusable as candidate hypotheses.

This project tests whether a structured “failure seed bank” is better than an unstructured failure log for generating useful follow-up ideas under limited budget.

## 2. Related Work
This builds on three lines of work:

- **Failed experiments can be scientifically valuable.** Raccuglia et al. showed that machine learning trained on “dark reactions” could predict successful syntheses and even surface new hypotheses from failed materials experiments [Raccuglia et al., 2016].
- **Scientific workflows need provenance, but provenance is not the same as hypothesis memory.** Workflow provenance research emphasizes reproducibility and reuse of execution traces, not semantic abstraction of failures [Kanwal et al., 2017; Lin et al., 2023].
- **LLMs can generate scientific hypotheses, but the quality depends on the context they receive.** Recent work has shown that LLMs can propose hypotheses with laboratory validation, suggesting that better retrieval inputs could matter materially [Abdel-Rehim et al., 2025].
- **Dormant-state memory is a useful conceptual analogy.** The seed-bank coalescent formalizes how dormant lineages preserve diversity across long gaps, which is a good metaphor for keeping failed experiments available for later reactivation [Blath et al., 2015].

## 3. Research Question & Hypothesis
**Research question:** Does a structured representation of failed experiments improve downstream hypothesis generation compared with a raw failure log?

**Hypothesis:** A failure memory that stores experimental context, failure mode, and a compact causal interpretation will produce more useful and more novel follow-up hypotheses than an unstructured archive of failed runs.

## 4. Proposed Methodology

### Data
We need:
- A corpus of failed and successful experiments from a narrow domain, preferably chemistry or materials science.
- Experimental metadata: inputs, outputs, protocol, and observed failure mode.
- If real lab data is limited, augment with public “dark reaction” style datasets and benchmark them with synthetic failure annotations.

Primary source candidate:
- The dark-reactions materials dataset used by Raccuglia et al. [2016].

### Method
Compare two memory systems inside the same hypothesis-generation loop:

- **Baseline:** raw failure log with retrieved past runs.
- **Proposed:** structured failure seed bank with fields for:
  - experiment setup
  - observed outcome
  - failure mode
  - suspected causal explanation
  - reactivation conditions
  - confidence / uncertainty

Then use the same generator, e.g. an LLM or template-based synthesizer, to produce follow-up hypotheses from retrieved memory items.

A minimal implementation:
- encode each failed experiment as a typed record
- retrieve by task similarity
- ask the generator to convert top retrieved failures into candidate hypotheses
- optionally fine-tune a small reranker on utility labels

### Evaluation
Metrics:
- **Hypothesis utility:** expert or proxy score for plausibility and actionability
- **Novelty:** semantic distance from past runs and from training examples
- **Downstream success rate:** fraction of proposed follow-ups that improve outcome
- **Retrieval quality:** relevance of retrieved failures to current task
- **Budget efficiency:** best outcome reached per experiment or per proposal

Baselines:
- success-only archive
- raw failure log
- recency-based replay
- reward-based replay
- random retrieval

## 5. Expected Results
Support for the hypothesis would look like:
- structured failure memory produces more actionable hypotheses than a raw log
- follow-up experiments reach useful results with fewer trials
- retrieved failures are judged more relevant to the current task
- the system produces fewer repetitive or trivial mutations of old failures

The hypothesis is weakened if:
- structured fields do not improve retrieval or hypothesis utility
- the generator mostly paraphrases failure text without adding causal value
- gains disappear once the baseline log is given a stronger retriever

## 6. Feasibility Assessment

### Compute requirements
Low to moderate:
- can be run with a small LLM or even a prompt-based setup
- retrieval, reranking, and evaluation are lightweight
- no large-scale training is required

### Data availability
Moderate:
- public dark-experiment datasets exist in materials and chemistry
- if domain data is sparse, the project can start with a curated benchmark built from archived lab records or published negative results

### Timeline estimate
1. Build the structured failure schema
2. Convert a small corpus of failed experiments into seed-bank records
3. Implement baseline and proposed retrieval pipelines
4. Generate hypotheses from both systems
5. Score utility, novelty, and retrieval relevance
6. Run ablations on schema fields

### Key risks
- limited labeled data for “good hypothesis” quality
- expert evaluation may be expensive
- structured records may help retrieval but not generation
- domain transfer may be weak outside the pilot field

**Bottom line:** this is the best first project because it is feasible, novel, and directly tests whether failed experiments can become reusable scientific memory rather than discarded noise.

**Citations:** Raccuglia et al., 2016; Blath et al., 2015; Kanwal et al., 2017; Lin et al., 2023; Abdel-Rehim et al., 2025.