# Accepted-answer risk: novelty and continuation audit

Date: 2026-08-20

Paper: `20260524severification0001`

Decision: **stop the proposed open-model panel and do not continue the current
method as an independent Q2/Q1 paper**.

The historical synthetic and hosted-model pilots remain read-only evidence.  This
decision reflects the current priority landscape and the weakness of the proposed
increment over it; it does not retroactively alter those runs.

## Candidate contribution audited

The deepening protocol proposed a calibration-only domain-aware policy that
chooses among direct answering, additional reasoning or sampling, specialist
verification, and abstention.  It aimed to certify accepted-answer error below a
target while preserving nonzero coverage, and to decompose apparent gains into
between-domain allocation and within-domain ranking.

The proposed next experiment required at least three open-model families, four
domains, and 100 items per domain-model cell.  No candidate model or dataset had
yet been frozen in `panel_manifest.json`; therefore no prospective outcomes were
opened and no confirmatory claim was created.

## Priority and overlap check

Primary sources available by the audit date cover the central method and the
planned empirical axes:

1. Wang et al., *Conformal Thinking: Risk Control for Reasoning on a Compute
   Budget* (arXiv:2602.03814, February 2026), directly formulates adaptive
   test-time reasoning and stopping thresholds as distribution-free risk control
   under a compute budget.
   <https://arxiv.org/abs/2602.03814>
2. *SAFER* (ICLR 2026) calibrates both a test-time sampling budget and a
   conformal filtering stage for open-ended QA, including abstention when the
   requested risk is unattainable.
   <https://openreview.net/forum?id=kJmLmOvwLC>
3. Uddin and Bauer, *Conformal LLM Routing with Distribution-Free Safety
   Guarantees* (ACL SRW 2026), calibrates a safety gate for routing between cheap
   and expensive LLMs and evaluates feasibility across RouterBench models.
   <https://aclanthology.org/2026.acl-srw.70/>
4. Kotte, *When Can Conformal Risk Control Certify LLM Outputs?* (arXiv:
   2606.29054, June 2026), gives feasibility and impossibility results and
   compares risk bounds across six open-weight models, eight datasets, and four
   structured-generation tasks.
   <https://arxiv.org/abs/2606.29054>
5. Salem et al., *Hierarchical Group-Conditional Conformal Risk Control for
   Selective Prediction in Language Models* (arXiv:2607.24562, July 2026),
   directly addresses heterogeneous domains and simultaneous worst-group risk,
   including domain, prompt, difficulty, mixture, label-noise, and quantization
   shifts on three 4B--8B model families.
   <https://arxiv.org/abs/2607.24562>
6. Khosravi and Huo, *Conformal Selective Acting* (arXiv:2605.20270, May 2026),
   provides anytime pathwise selective-risk control for evolving RLVR deployment
   streams and evaluates multiple models and shifted streams.
   <https://arxiv.org/abs/2605.20270>
7. *UCCI: Calibrated Uncertainty for Cost-Optimal LLM Cascade Routing*
   (arXiv:2605.18796, May 2026) already combines calibrated per-query error
   estimates with constrained cost-optimal escalation.
   <https://arxiv.org/abs/2605.18796>
8. Chen et al., *CompassVerifier* (EMNLP 2025), supplies a large multi-domain
   verifier and VerifierBench across knowledge, math, science, reasoning, formula,
   and sequence-answer settings.
   <https://aclanthology.org/2025.emnlp-main.1698/>

The current proposal is consequently bounded on all sides: adaptive compute with
risk control, safe model routing, cost-aware escalation, group-conditional risk,
large cross-task certification studies, and multi-domain verification are already
present.  A between-domain/within-domain descriptive decomposition is useful as
an audit, but without a new theorem or method it is a standardization analysis,
not a sufficient Q2-level contribution.

## Comparison with the proposed panel

- The planned local panel would use smaller models and fewer datasets than the
  June and July 2026 studies.
- Its thresholding logic is less general than the compute-stopping, hierarchical
  group, and anytime-valid methods already available.
- Its verifier component would be weaker than the released multi-domain verifier
  benchmarks unless substantial new annotation and verifier training were added.
- Adding more items would increase precision but would not create methodological
  novelty.
- Merging the finite-pool hypergeometric note from `20260414aiuncertainty0002`
  would add a without-replacement audit detail, but the public-pool experiment for
  that note failed its preregistered universality gate and would not rescue the
  combined paper at Q2 level.

## Resource consequence

Do not download additional models or generate the proposed panel.  Confirmatory
and prospective unlocks remain unused, and manuscript updates remain locked.  A
restart requires a demonstrably new theorem or policy class beyond the cited
compute-control, routing, group-conditional, and anytime-valid methods; a larger
benchmark or a new score alone is insufficient.
