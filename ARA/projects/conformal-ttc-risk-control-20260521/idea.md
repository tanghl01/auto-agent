# Conformal Test-Time Compute for Reliable LLM Reasoning

Novel contribution: learn a cost-aware conformal policy that chooses among direct answer, extra sampling, verifier-style checking, retrieval/checking, or abstention for each reasoning item. Unlike prior test-time compute scaling work that optimizes expected accuracy under a compute budget, and unlike conformal abstention work that treats abstention as the main action, this project studies whether a finite-sample risk certificate can be attached to the compute allocation itself.

Prior-art contrast: test-time compute papers show that adaptive inference can beat fixed best-of-N style scaling, while conformal calibration and conformal abstention papers provide risk or factuality controls. The gap is a policy that jointly controls accepted-answer risk and token/cost while deciding whether more computation is worth buying before abstaining.

Validation path: evaluate on a staged benchmark starting with a reproducible synthetic reasoning pilot, then real math/code/factual QA datasets. Compare direct answering, fixed self-consistency, verifier-only, heuristic difficulty routing, and the proposed conformal test-time compute policy. Metrics are false-answer risk at fixed coverage, cost per accepted answer, risk-cost Pareto frontier, and error modes under difficulty/domain shift.

