# Failure-retrieval route: corpus, effect, and priority audit

Date: 2026-08-20

Decision: stop this route as an independent Q2/Q1 paper

Evidence boundary: historical outputs remain read-only; confirmatory execution and manuscript revision remain locked.

## Actual corpus state

The raw file contains 68 unique candidates from 50 URLs: 35 paper-abstract snippets, 26 GitHub-issue snippets, and 7 GitHub-README snippets. They span 32 topic-hint strings and map to 80 problem identifiers, but this is retrieval metadata rather than a validated failure corpus.

None of the 68 records contains the fields required by the frozen failure-record schema: source content hash, mechanism text, outcome text, evidence span, or annotation status. The structured failure file has zero rows. Consequently there are no double-annotated records and no reliability estimate. Several raw items are generic limitation or challenge statements rather than records of an attempted experiment with a diagnosed failure mechanism.

Against the frozen gate, the route therefore has:

- 68/500 raw failure candidates, but 0/500 schema-valid failure records;
- at most 80 mapped problem identifiers, but 0/150 problems supported by validated failure records;
- 0%/25% double annotation;
- no frozen source bytes or source hashes for the candidate excerpts.

The missing work is not a small annotation pass. It requires constructing a new, traceable corpus, a label codebook, independent annotation and adjudication, held-out splits, generation under commensurate prompts, blinded judging, and downstream experiment execution.

## Existing effect does not justify expansion

The latest archived audit reconstructs 41 held-out comparison problems but also documents condition and provenance problems. Its strict common-support contrast reports a mean mechanism-score difference of `-0.059837398373983726` for mechanism-filtered retrieval minus literature-only retrieval (95% interval `[-0.1003252032520325, -0.02292682926829266]`). This historical value is descriptive only because the underlying failure records and judge reliability do not satisfy the new protocol. Even at face value, it points in the wrong direction for the proposed benefit.

The older project review also identifies unresolved condition-label/sample-size conflicts, a noncommensurate random-failure baseline, incomplete per-problem provenance, and no repeated independent generation and judging. These defects affect the estimand rather than presentation.

## Current priority landscape

The central idea is now directly covered by stronger 2026 work:

- *Negative Knowledge as Failure-aware Shared Memory for AutoResearch* converts failed attempts into bounded typed records, makes later research agents adopt or reject retrieved records, and evaluates same-task retry plus cross-task scientific transfer: <https://arxiv.org/abs/2606.21024>.
- *Harnessing agent memory to build lifelong AI partners for materials scientists* stores failure boundaries and executable skills, evaluates 138 real-world subtasks, and reports avoiding 91.7% of a repeated initialization failure across material families: <https://arxiv.org/abs/2608.11224>.
- *Causal Episodic Memory for Feedback-Driven Agent Repair* uses typed failure-conditioned hybrid retrieval and finds that negative memory contributes only modestly and that type conditioning is dataset dependent, reinforcing the need for strong verified outcomes rather than LLM-judged idea scores: <https://arxiv.org/abs/2608.05906>.

The local distinction—mechanism-filtered retrieval for idea generation—would only remain competitive if supported by a uniquely valuable, independently labeled corpus and downstream executed experiments. Neither exists, while the current descriptive contrast is negative.

## Decision

Do not expand the candidate pool, purchase annotation, run new generations, or update the manuscript on the present route. The preregistered corpus gate fails, the historical directional result does not motivate scale-up, and direct 2026 priority overlap covers typed negative research memory and experimentally verified failure avoidance.

A future restart would require a new contribution not supplied here, such as a public gold corpus of genuinely executed and mechanistically adjudicated scientific failures, plus prospective evidence that retrieval prevents the same failure in real downstream experiments. Generic abstract limitations and GitHub snippets are not adequate substitutes.
