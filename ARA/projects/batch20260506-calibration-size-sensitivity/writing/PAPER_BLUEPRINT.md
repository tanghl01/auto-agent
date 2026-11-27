# Paper Blueprint

## Title

**Low-Compute Calibration-Skipping Decision Rules for Selective Classification on OpenML Tabular Tasks**

## Abstract

Post-hoc calibration is often applied by default, although a small labeled calibration split can make the fitted mapping unstable precisely when selective classification depends on reliable confidence ordering. This paper studies a low-compute decision rule that chooses among unmodified probabilities, temperature scaling, and diagonal calibration for trained classifiers on OpenML tabular tasks. The evaluation targets area under the risk–coverage curve (AURC), accuracy-normalized excess AURC, error-detection AUROC, and selective risks at coverages \(0.50\), \(0.70\), \(0.80\), \(0.90\), and \(0.95\). It performs zero base-classifier refits, resolves action ties within \(10^{-12}\) by preferring raw, then temperature-scaled, then diagonal-calibrated output, and uses stable original-example order for AURC score ties. Paired dataset effects are aggregated by dataset family and assessed using 10,000 whole-family bootstrap repetitions, sign-flip tests, Holm correction, and \(\alpha=0.05\). The completed claim audit contains 13 confirmatory rows and 122 descriptive rows, while 2 claims are withdrawn, yielding 137 status-coded rows. The aggregate results supplied here do not expose task counts, policy effect sizes, confidence intervals, adjusted \(p\)-values, or action frequencies, so they do not establish that the rule improves selective risk or reliably identifies tasks on which calibration is harmful. The defensible contribution is therefore an auditable decision-and-evaluation framework whose efficacy remains bounded by the unavailable disaggregated policy and outer-partition estimates.

## 1. Introduction

Probabilistic classifiers support decisions that depend not only on predicted labels but also on the reliability and ordering of their confidence scores. Post-hoc calibration addresses discrepancies between predicted confidence and empirical correctness, and temperature scaling has become a particularly influential baseline because it changes probability sharpness without changing the predicted class \citep{guo2017calibration}. Selective classification introduces a related but distinct objective: a classifier abstains on low-confidence cases so that risk decreases as coverage is reduced \citep{chow1970reject,geifman2017selective}. This objective makes the ordering of examples at least as important as the numerical accuracy of individual probabilities. A transformation can consequently improve a proper scoring rule such as negative log-likelihood while leaving the ordering unchanged or making abstention less effective. The tension is especially relevant on tabular tasks with limited labeled data available for fitting and selecting calibration maps.

The central problem is not whether calibration sometimes succeeds, but whether a practitioner can determine when applying it is preferable to retaining the raw classifier output. Flexible calibration maps can consume scarce calibration information and introduce estimation variance, particularly in multiclass settings \citep{kumar2019verified,kull2019dirichlet}. The decision therefore has three relevant outcomes in the present study: preserve raw probabilities, apply temperature scaling, or apply diagonal calibration. Treating the raw output as an explicit action distinguishes calibration selection from comparisons that assume some calibrated model must be used. The target is selective performance across several deployment coverages rather than calibration error alone. This formulation converts split sensitivity into a compact policy problem over an already trained classifier and a limited calibration sample.

Existing approaches offer only partial answers to this decision problem. Scalar temperature scaling is parsimonious but cannot express class-specific corrections, whereas diagonal calibration is more flexible and consequently presents a larger finite-sample estimation problem. Integrated selective architectures optimize abstention during model training \citep{geifman2019selectivenet}, but they do not address settings in which retraining is unavailable or unnecessarily expensive. Conventional calibration studies also emphasize average probability quality, while AURC, fixed-coverage risk, and error-detection AUROC assess different properties of the score ordering. Benchmark-wide averages can further obscure dependence among related OpenML tasks and differences between dataset-level and family-level aggregation. A credible skip-calibration rule therefore requires both an explicit no-calibration action and inference that preserves the benchmark’s dependence structure.

This paper evaluates calibration as a three-action decision under a zero-refit design, thereby isolating post-hoc intervention from changes to the base classifier. The protocol evaluates five fixed-coverage operating points alongside integrated and ranking-based selective metrics. It reports paired dataset effects, family macro-aggregates, whole-family bootstrap uncertainty, sign-flip tests, and Holm-adjusted confirmatory tests. Separate outputs examine outer-partition evidence, action frequencies, matched-diagnostic validity, missing-feature sensitivity, cross-fitting feasibility, and fallback behavior. The available evidence supports the following bounded contributions:

- We formalize calibration skipping as selection among raw, temperature-scaled, and diagonal-calibrated probabilities rather than as a contest restricted to calibrators.

- We define a deterministic, low-compute evaluation protocol spanning five deployment coverages, zero classifier refits, and 10,000 family-cluster bootstrap repetitions.

- We provide an explicit evidence audit containing 13 confirmatory rows, 122 descriptive rows, and 2 withdrawn claims while withholding directional conclusions unsupported by the aggregate report.

## 2. Related Work

Probability calibration maps classifier scores to probabilities whose numerical values better agree with observed outcomes. \citet{zadrozny2002multiclass} developed score transformations for multiclass probability estimation, while \citet{niculescu2005probabilities} compared supervised learners according to the quality of their probability estimates. \citet{guo2017calibration} established temperature scaling as a strong post-hoc baseline for modern classifiers, largely because a single fitted parameter limits distortion and computational cost. Finite-sample reliability remains central, as demonstrated by the verification perspective of \citet{kumar2019verified}. \citet{kull2019dirichlet} introduced Dirichlet calibration, whose additional class-specific flexibility can address multiclass misspecification but also enlarges the fitted calibration map. The present work differs by treating calibration itself as optional and evaluating the action choice through selective-classification outcomes rather than assuming that improvement in a calibration score settles the deployment decision.

Reject-option learning and selective classification study prediction systems that abstain when their confidence is insufficient. \citet{chow1970reject} characterized the classical trade-off between recognition error and rejection, and \citet{elyaniv2010foundations} developed foundational learning-theoretic results for selective classifiers. \citet{geifman2017selective} translated selective classification to deep models using confidence-based selection, while \citet{geifman2019selectivenet} jointly optimized prediction and coverage through an integrated architecture. \citet{ding2020uncertainty} emphasized that uncertainty methods can receive different rankings under calibration and failure-detection evaluations. These studies motivate risk–coverage analysis but primarily focus on confidence functions or selectively trained models. The present study instead holds the base classifier fixed and asks whether a post-hoc calibration action preserves or damages its usefulness for abstention.

Reproducible benchmark inference requires attention to task composition, evaluation units, and multiplicity. \citet{vanschoren2014openml} established OpenML as infrastructure for sharing machine-learning tasks and results, while \citet{bischl2021suites} formalized benchmark suites that support standardized cross-task comparisons. \citet{demsar2006comparisons} showed why comparisons over multiple datasets require paired, dataset-aware statistical analysis rather than treating individual observations as independent replicates. \citet{holm1979multiple} supplied the sequential rejection procedure used here to control familywise error across confirmatory comparisons. Calibration evaluation itself is sensitive to estimand and estimator choices, as discussed by \citet{vaicenavicius2019evaluation}. The present protocol combines these concerns through paired effects, family-level macro-aggregation, whole-family resampling, deterministic tie handling, and an explicit separation between confirmatory and descriptive claim rows.

## 3. Method

### 3.1 Calibration as a Three-Action Decision

Let a trained \(K\)-class classifier produce raw probabilities \(p_0(x)\in\Delta^{K-1}\) and, where applicable, a score vector \(z(x)\). The intervention set contains exactly three actions:

\[
\mathcal{A}
=
\left\{
a_{\mathrm{raw}},
a_{\mathrm{temp}},
a_{\mathrm{diag}}
\right\}.
\]

The raw action returns \(p_0(x)\), temperature scaling uses the standard form \(p_{\mathrm{temp}}(x)=\operatorname{softmax}(z(x)/T)\), and the diagonal action applies the recorded diagonal calibration map \(C_{\mathrm{diag}}\) to obtain \(p_{\mathrm{diag}}(x)=C_{\mathrm{diag}}(p_0(x))\). The compact evidence does not specify the parameterization or fitting objective of \(C_{\mathrm{diag}}\), so no stronger equivalence to a particular diagonal Dirichlet implementation is asserted. Let \(d\) denote the calibration-split diagnostics available to the recorded policy and let \(\widehat L(a\mid d)\) denote its estimated action loss. The decision rule is represented operationally as

\[
\pi(d)
=
\underset{a\in\mathcal A}{\arg\min}^{(\varepsilon,\prec)}
\widehat L(a\mid d),
\qquad
\varepsilon=10^{-12},
\qquad
a_{\mathrm{raw}}\prec a_{\mathrm{temp}}\prec a_{\mathrm{diag}}.
\]

The superscript records that estimates within \(10^{-12}\) are treated as tied and resolved according to the stated action priority. Preferring raw output under numerical equivalence implements the least-intervention interpretation of calibration skipping. Zero base-classifier refits keep predictive parameters fixed, reduce computational demand, and isolate the effect of the post-hoc action. The exact diagnostic coordinates and fitted functional form of \(\pi\) are not included in the aggregate record and therefore remain outside the supported methodological specification.

### 3.2 Selective Prediction and Evaluation Metrics

For action \(a\), confidence is naturally represented by \(s_a(x)=\max_k p_{a,k}(x)\), and prediction is \(\hat y_a(x)=\arg\max_k p_{a,k}(x)\). At target coverage \(c\), the selector retains the \(c\)-fraction of examples with the largest scores and abstains on the remainder. If \(A_{a,c}\) is the accepted index set, selective risk is

\[
R_a(c)
=
\frac{1}{|A_{a,c}|}
\sum_{i\in A_{a,c}}
\mathbf{1}\!\left\{\hat y_a(x_i)\neq y_i\right\},
\qquad
c\in\{0.50,0.70,0.80,0.90,0.95\}.
\]

AURC integrates risk across the coverage continuum,

\[
\operatorname{AURC}_a=\int_0^1 R_a(c)\,dc,
\]

so it captures the overall quality of confidence ordering rather than performance at one operating point. Error-detection AUROC instead treats prediction error as the target and evaluates how well uncertainty separates correct from incorrect predictions. The configured analysis also includes accuracy-normalized excess AURC, although its precise normalization formula is absent from the supplied record and is not reconstructed here. Stable original-example order resolves score ties in the AURC calculation, making repeated evaluation deterministic. Negative log-likelihood motivates the calibration problem, but no numerical NLL endpoint appears in the reported configuration or claim summary.

### 3.3 Paired, Family-Aware Inference

For dataset \(i\), metric \(m\), and action or policy \(a\), define a loss-oriented paired effect against raw output as

\[
\Delta_{i,m}(a)
=
\ell_m(a;i)-\ell_m(a_{\mathrm{raw}};i),
\]

where \(\ell_m\) is oriented so that smaller values indicate better performance. Pairing removes between-dataset level differences and concentrates the comparison on the intervention applied to the same predictive task. For a dataset family \(g\) containing \(n_g\) tasks, the macro-effect is

\[
\overline{\Delta}_{g,m}(a)
=
\frac{1}{n_g}
\sum_{i\in g}\Delta_{i,m}(a).
\]

The analysis computes dataset effects and family macros separately rather than treating every task as an independent replicate. Uncertainty is estimated through 10,000 bootstrap repetitions that resample whole families, preserving within-family dependence. Sign-flip tests supply paired randomization evidence, and Holm adjustment controls multiplicity among confirmatory tests at \(\alpha=0.05\). Outer-partition results and matched-diagnostic checks provide separate evidence channels for policy evaluation, although their partition counts and numerical estimates are unavailable. The claim audit distinguishes 13 confirmatory rows from 122 descriptive rows and withdraws 2 claims; these are evidence-status records, not 137 independent experiments or effect estimates.

## 4. Experiments

### 4.1 Setup

The empirical setting comprises OpenML tabular classification tasks, but the aggregate report does not enumerate task identifiers, dataset count, family count, sample sizes, class counts, imbalance ratios, or calibration-split sizes. It consequently supports no claim about the prevalence of binary versus multiclass tasks or the representativeness of any named OpenML suite. The evaluated actions are raw output, temperature scaling, and diagonal calibration, with raw output serving as both a baseline and a legitimate policy choice. The base classifier is not refitted during the reported evaluation, as the configuration records exactly 0 classifier refits. Selective evaluation covers AURC, accuracy-normalized excess AURC, error-detection AUROC, and risks at five coverages from \(0.50\) through \(0.95\). The deterministic implementation uses a \(10^{-12}\) action-tie tolerance, the priority order raw–temperature–diagonal, and stable original-example order for AURC ties. Statistical evaluation combines paired dataset effects, family macro-effects, 10,000 whole-family bootstrap repetitions, sign-flip tests, and Holm correction at \(0.05\). The software versions, base-classifier family, random seeds, split construction, calibrator optimizer, and hardware configuration are not present in the available evidence and cannot be specified without overclaiming.

### 4.2 Main Results

Three numerical findings are recoverable, but they concern evidentiary scope rather than the direction or magnitude of policy performance. First, the status audit contains 137 rows: 13 confirmatory, 122 descriptive, and 2 withdrawn. Confirmatory rows therefore constitute approximately \(9.5\%\) of the status-coded ledger, while descriptive rows constitute approximately \(89.1\%\); these proportions describe claim classification rather than statistical significance or independent replication. Second, the configured evaluation crosses 3 actions with 5 fixed-coverage points, defining 15 action–coverage combinations per fully evaluated task in addition to integrated AURC and error-detection assessments. Third, uncertainty estimation uses 10,000 whole-family bootstrap repetitions and a confirmatory threshold of \(\alpha=0.05\), while the base-classifier refit count remains 0. The completed outputs include policy metrics, action frequencies, outer-partition results, and matched-diagnostic analyses, but their numerical contents are absent from the compact summary. No mean effect, median effect, confidence interval, adjusted \(p\)-value, task-level win count, or policy action frequency is therefore reportable. In particular, the evidence does not rank raw, temperature-scaled, and diagonal-calibrated outputs or establish that the learned policy outperforms any fixed action.

### 4.3 Diagnostic and Sensitivity Analysis

The artifact structure records several mechanism-oriented analyses: matched-diagnostic validity, missing-feature sensitivity, outer-evidence status, outer-partition results, policy action frequencies, long-form policy metrics, cross-fitting feasibility, and fallback rules. Matched-diagnostic analysis addresses whether policy diagnostics retain validity among comparable cases, while action frequencies reveal whether the rule uses all three actions or collapses to a constant choice. Missing-feature sensitivity examines reliance on diagnostics unavailable in reduced-information settings, and the fallback analysis records behavior when the preferred policy cannot be applied. Cross-fitting feasibility concerns the separation of diagnostic construction from policy assessment, whereas outer-partition results constitute the natural location for evidence protected from policy-selection leakage. The zero-refit configuration already provides one clear ablation-style isolation: observed differences among actions cannot be attributed to retraining the base classifier. No numerical sensitivity coefficient, action share, cross-fit estimate, or fallback frequency is included, however, so no mechanism is empirically identified from the aggregate summary alone. A publication figure can organize the available full results as aligned risk–coverage curves, a colorblind-safe action-frequency panel, and a family-effect forest plot, with uncertainty and significance annotations restricted to the archived numerical estimates rather than inferred from claim-status counts.

## 5. Discussion

Practically, the proposed formulation makes raw classifier output an active deployment decision rather than an unexamined pre-calibration state. This distinction matters because selective classification depends on which examples are ranked as reliable, not solely on how closely probability values match aggregate frequencies. A three-action rule also offers a compact intervention space: no change, a scalar correction, or a more flexible class-sensitive correction. The zero-refit design makes this choice computationally accessible when retraining is unavailable and isolates post-hoc effects from base-model changes. Family-aware inference appropriately shifts attention from the number of benchmark rows to the breadth of independent dataset families. Nevertheless, the available aggregates do not justify deploying the policy or recommending calibration skipping for any particular OpenML task.

The most striking feature of the reported evidence is the imbalance between 13 confirmatory and 122 descriptive rows, accompanied by 2 withdrawn claims. This accounting indicates substantial restraint in defining the confirmatory evidence base, but it does not reveal whether any confirmatory comparison rejected its null hypothesis. The absence of effect estimates, uncertainty intervals, adjusted \(p\)-values, action frequencies, and task counts prevents assessment of practical significance, statistical power, or policy stability. Missing task metadata also blocks analysis by sample size, class cardinality, imbalance, or calibration-set size, all of which are central to the proposed mechanism. The unspecified diagnostic vector and diagonal-calibrator parameterization further limit reproducibility. Deterministic tie handling improves computational reproducibility but does not resolve uncertainty arising from small calibration samples or benchmark selection.

More broadly, the study separates two questions that are often conflated: whether a probability map improves calibration and whether that map improves confidence-based abstention. Treating calibration as a selectable intervention aligns model assessment with the downstream operating objective rather than with a single universal score. The use of outer partitions, paired effects, whole-family resampling, and multiplicity correction also illustrates how benchmark decision rules can be evaluated without inflating evidence through correlated tasks or numerous metrics. Explicit claim statuses add a further layer of transparency by separating confirmatory inference from descriptive exploration and withdrawn statements. Full task-level and family-level estimates are necessary to connect this framework to substantive conclusions about sample scarcity, multiclass flexibility, and split sensitivity. Until those estimates are available, the broader implication is methodological: calibration and selective reliability require joint evaluation, but their empirical relationship remains an object of measurement rather than an assumption.

## 6. Conclusion

This paper formulates post-hoc calibration as a low-compute decision among raw probabilities, temperature scaling, and diagonal calibration for selective classification on OpenML tabular tasks. Its evaluation spans five fixed coverages, integrated risk–coverage performance, error detection, deterministic tie handling, zero base-classifier refits, and family-aware inference with 10,000 bootstrap repetitions. The evidence audit records 13 confirmatory rows, 122 descriptive rows, and 2 withdrawn claims. Because the aggregate report omits policy effects, uncertainty intervals, adjusted tests, action frequencies, and benchmark composition, it does not establish superiority for either the learned rule or a fixed calibration action. The immediate contribution is an auditable protocol that makes calibration skipping explicit and prevents descriptive analyses from being presented as confirmatory evidence. Future reporting needs to expose outer-partition estimates, diagnostic definitions, task metadata, calibration-set sizes, and action frequencies before the rule’s practical value and transfer across tabular benchmark families can be determined.

## References

Bischl, B., Casalicchio, G., Feurer, M., Hutter, F., Lang, M., Mantovani, R. G., van Rijn, J. N., and Vanschoren, J. (2021). “OpenML Benchmarking Suites.” *Advances in Neural Information Processing Systems, Datasets and Benchmarks Track*.

Chow, C. K. (1970). “On Optimum Recognition Error and Reject Tradeoff.” *IEEE Transactions on Information Theory*, 16(1), 41–46.

Demšar, J. (2006). “Statistical Comparisons of Classifiers over Multiple Data Sets.” *Journal of Machine Learning Research*, 7, 1–30.

Ding, Y., Liu, J., Xiong, J., and Shi, Y. (2020). “Revisiting the Evaluation of Uncertainty Estimation and Its Application to Explore Model Complexity–Uncertainty Trade-Off.” *IEEE/CVF Conference on Computer Vision and Pattern Recognition*.

El-Yaniv, R., and Wiener, Y. (2010). “On the Foundations of Noise-Free Selective Classification.” *Journal of Machine Learning Research*, 11, 1605–1641.

Geifman, Y., and El-Yaniv, R. (2017). “Selective Classification for Deep Neural Networks.” *Advances in Neural Information Processing Systems*.

Geifman, Y., and El-Yaniv, R. (2019). “SelectiveNet: A Deep Neural Network with an Integrated Reject Option.” *International Conference on Machine Learning*.

Guo, C., Pleiss, G., Sun, Y., and Weinberger, K. Q. (2017). “On Calibration of Modern Neural Networks.” *International Conference on Machine Learning*.

Holm, S. (1979). “A Simple Sequentially Rejective Multiple Test Procedure.” *Scandinavian Journal of Statistics*, 6(2), 65–70.

Kull, M., Perello-Nieto, M., Kängsepp, M., Silva Filho, T., Song, H., and Flach, P. (2019). “Beyond Temperature Scaling: Obtaining Well-Calibrated Multiclass Probabilities with Dirichlet Calibration.” *Advances in Neural Information Processing Systems*.

Kumar, A., Liang, P., and Ma, T. (2019). “Verified Uncertainty Calibration.” *Advances in Neural Information Processing Systems*.

Niculescu-Mizil, A., and Caruana, R. (2005). “Predicting Good Probabilities with Supervised Learning.” *International Conference on Machine Learning*.

Vaicenavicius, J., Widmann, D., Andersson, C., Lindsten, F., Roll, J., and Schön, T. B. (2019). “Evaluating Model Calibration in Classification.” *International Conference on Artificial Intelligence and Statistics*.

Vanschoren, J., van Rijn, J. N., Bischl, B., and Torgo, L. (2014). “OpenML: Networked Science in Machine Learning.” *SIGKDD Explorations*, 15(2), 49–60.

Zadrozny, B., and Elkan, C. (2002). “Transforming Classifier Scores into Accurate Multiclass Probability Estimates.” *ACM SIGKDD International Conference on Knowledge Discovery and Data Mining*.