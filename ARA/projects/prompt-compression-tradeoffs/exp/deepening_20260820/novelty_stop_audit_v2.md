# Prompt-compression novelty and continuation audit

Date: 2026-08-20

Paper: `20260305aillm0002`

Decision: **stop the larger matrix and do not continue this as an independent Q2/Q1 paper**.

This decision is a portfolio stop, not a claim that the 896-record exploratory
pilot is invalid.  The pilot is a reproducible local observation, but its proposed
headline contribution is no longer sufficiently distinct from work available by
the audit date.

## Audited candidate contribution

The deepening protocol proposed to evaluate prompt compression using realized
end-to-end cost rather than input-token reduction alone.  The intended novelty
was to account jointly for compressor overhead, target-model latency, output-token
growth, failures or retries, task quality, and the resulting quality--cost Pareto
front across models and tasks.

The 2-model x 2-task pilot contains 896 records and measures target-model input
tokens, output tokens, latency, peak allocated GPU memory, and task quality.  It
does not execute a learned compressor, does not measure compressor inference
overhead, and uses only head truncation and a lightweight query-aware extractive
heuristic.  Its previous `rank_reversal_cells` diagnostic compares the method
with the fewest tokens against the method with the highest quality at a nominal
retention level.  That comparison can reverse mechanically and is not, by itself,
evidence of a deployment-relevant method-ranking reversal.

## Priority and overlap check

The following primary sources materially cover the proposed contribution:

1. Pan et al., *LLMLingua-2* (Findings of ACL 2024), already measured compressor
   speed and end-to-end latency across multiple tasks and models, reporting
   end-to-end acceleration rather than input-token reduction alone.
   <https://aclanthology.org/2024.findings-acl.57/>
2. Lajewska et al., *Understanding and Improving Information Preservation in
   Prompt Compression for LLMs* (Findings of EMNLP 2025), introduced a broader
   evaluation framework spanning downstream quality, grounding, and information
   preservation for hard and soft compressors.
   <https://aclanthology.org/2025.findings-emnlp.949/>
3. Johnson and Lee, *Prompt Compression in Production Task Orchestration: A
   Pre-Registered Randomized Trial* (arXiv:2603.23525, March 2026), explicitly
   treated output tokens as a first-class cost outcome, evaluated multiple
   retention policies in a preregistered production trial, and documented that
   aggressive compression can increase total cost through output expansion.
   <https://arxiv.org/abs/2603.23525>
4. Johnson, *Compression Method Matters: Benchmark-Dependent Output Dynamics in
   LLM Prompt Compression* (arXiv:2603.23527, March 2026), evaluated 5,400 API
   calls across benchmarks and providers, directly analyzed output expansion and
   task-structure moderation, and added direct GPU energy measurements.
   <https://arxiv.org/abs/2603.23527>
5. Kummer et al., *Prompt Compression in the Wild* (arXiv:2604.02985, April
   2026), ran more than 30,000 end-to-end experiments across open models, APIs,
   and three hardware classes; it separated compression overhead from decoding
   latency, tracked quality and memory, and released a latency break-even
   profiler.  This directly dominates the planned systems-measurement scope.
   <https://arxiv.org/abs/2604.02985>
6. Adeyemi et al., *CAVEWOMAN* (arXiv:2606.24083, June 2026), evaluated eight
   models, five datasets, and five reduction levels and showed that input
   compression can raise realized cost through compensatory output expansion.
   <https://arxiv.org/abs/2606.24083>
7. Weinberger and Hozez, *Token Reduction Is Not Cost Reduction*
   (arXiv:2607.12161, July 2026), extended the same principle to agentic coding
   with paired provider-billed runs, cache traffic, task success, and
   success-adjusted cost.
   <https://arxiv.org/abs/2607.12161>
8. Song, *Cache-Aware Prompt Compression* (arXiv:2607.15516, July 2026), further
   incorporated real prefix-cache behavior and public task success into the
   cost--quality comparison.
   <https://arxiv.org/abs/2607.15516>

Together these works cover every planned headline axis: end-to-end latency,
compressor overhead, output expansion, task dependence, direct energy or memory,
production cost, retries/trajectory effects through success-adjusted cost, and
cache-aware deployment.  Merely expanding the local pilot to more small open
models and tasks would therefore be a scale replication with weaker baselines,
not a distinct contribution likely to support a Q2 paper.

## Decision against possible rescue routes

- **Run the originally planned 4-model x 6-task matrix:** no; it would remain
  smaller than the April and June 2026 studies and lacks their strong compressors
  and hardware diversity.
- **Claim output-token expansion as novel:** no; three March--June 2026 studies
  address this directly.
- **Claim end-to-end accounting as novel:** no; LLMLingua-2 and Prompt Compression
  in the Wild already measure it more comprehensively.
- **Add cache or agent retries:** no; the July 2026 studies already cover cache
  economics and success-adjusted billed cost with substantially stronger data.
- **Publish the local pilot as a narrow replication:** not at the requested Q2+
  target.  It may be retained as an internal reproducibility exercise or cited as
  a small negative replication if later merged into a genuinely distinct project.

## Resource consequence

No additional GPU model downloads or inference matrix are authorized for this
paper.  Confirmatory evidence and manuscript rewriting remain locked.  A future
restart requires a new method or theorem that is demonstrably outside the eight
overlapping contributions above; simply adding datasets, model sizes, or another
cost component is insufficient.
