# Paper Blueprint

## Title

**Calibrated Margin Thresholds for Selective Classification on Lightweight Tabular Benchmarks**

## Abstract

Selective classification is attractive for tabular prediction problems in which deployment constraints favor lightweight models but incorrect predictions still carry nontrivial cost. This paper studies a deliberately simple abstention rule: thresholding a calibrated class margin rather than introducing heavier uncertainty machinery such as ensembles, Bayesian approximations, or conformal wrappers. The empirical record currently available for the project indicates a benchmark subset of 15 tabular tasks, 38 ledger rows, and completed artifacts for multiple selective-risk metrics, including achieved coverage at target risks from 0.01 to 0.15 and achieved risk at target coverages from 0.60 to 0.95. The most concrete cross-dataset comparison exposed in the record summarizes four datasets and shows that heavier uncertainty baselines are competitive but not uniformly dominant: deep ensembles achieve mean accuracy 0.8991 with mean AURC 0.0508, MC dropout achieves 0.8897 accuracy with 0.0563 AURC, and a tabular MLP achieves 0.8921 accuracy with 0.0597 AURC. Relative to the tabular MLP, deep ensembles reduce mean AURC by 0.0089 and MC dropout by 0.0034 on this four-dataset slice. At the same time, the current record also contains a runtime shape-mismatch failure, so the paper should present the benchmark as a strong, compute-aware baseline study rather than a claim of exhaustive superiority. The central contribution is therefore a rigorous framing of calibrated margin abstention as the baseline to beat for in-distribution tabular selective classification, together with transparent reporting of where heavier methods do and do not justify their added complexity.

## 1. Introduction

Selective classification addresses a practical deployment problem that ordinary accuracy metrics obscure: in many applications, a model does not need to answer every instance, but it must know when to refrain. This perspective is especially important for tabular classification, where models are often used in applied decision pipelines and where lightweight architectures remain attractive because they are inexpensive to train, easy to audit, and operationally simple. In such settings, the relevant question is not only whether a classifier is accurate on average, but how gracefully it trades coverage for risk when allowed to abstain. A study centered on lightweight tabular models is therefore practically motivated even before introducing new architecture classes, because abstention policy can materially change deployment behavior without changing the underlying predictor.

The specific gap is that tabular benchmark research has concentrated far more on point prediction quality than on selective prediction behavior. Work on tabular deep learning, tree methods, and benchmark curation has established increasingly careful comparisons for accuracy, log loss, and robustness, yet the project record motivating this paper argues that the risk-coverage frontier under abstention remains underdeveloped as a benchmark target for lightweight tabular classifiers. The resulting uncertainty is substantive rather than cosmetic: if a calibrated margin threshold already captures most of the attainable selective-classification benefit on standard in-distribution tabular tasks, then much of the added complexity of ensembles or Bayesian approximations may be unnecessary for many real deployments. Conversely, if simple margins fail systematically, then the field gains a clean empirical justification for heavier uncertainty modeling.

Existing approaches to abstention and uncertainty provide useful ingredients but an incomplete baseline story for this setting. Selective classification theory formalized reject-option prediction long before deep learning \citep{chow1970optimum,herbei2006classification,elyaniv2010foundations}, while modern deep-learning work emphasized confidence scores, calibration, and integrated reject mechanisms \citep{hendrycks2017baseline,guo2017calibration,geifman2017selective,geifman2019selectivenet}. In parallel, predictive uncertainty methods such as deep ensembles and MC dropout became standard empirical comparators \citep{gal2016dropout,lakshminarayanan2017simple}. Yet those strands have only partially intersected with the modern tabular-learning literature, where model comparisons have focused more on predictive performance across datasets than on abstention rules for lightweight systems \citep{grinsztajn2022tree,gorishniy2021revisiting}. The paper should therefore frame calibrated margin thresholding not as a replacement for this literature, but as the missing baseline connecting it.

This paper takes that baseline question seriously and structures the contribution around calibration, margins, and transparent selective-risk evaluation on tabular benchmarks. The available project record already supports a narrow but concrete empirical anchor: on a four-dataset aggregate, deep ensembles obtain mean accuracy 0.8991 and mean AURC 0.0508, MC dropout obtains 0.8897 and 0.0563, and a tabular MLP obtains 0.8921 and 0.0597, while the experiment infrastructure tracks target-risk and target-coverage summaries across a larger artifact set. The paper’s contribution is thus best presented as a benchmark-and-baseline study rather than a broad new-method claim.
- It formalizes calibrated class margin thresholding as a lightweight abstention rule for tabular classification.
- It benchmarks this rule against heavier uncertainty baselines using selective-risk metrics centered on AURC, achieved risk, and achieved coverage.
- It reports results conservatively, including the currently available four-dataset aggregates and the observed pipeline failure that limits broader claims.

## 2. Related Work

\paragraph{Selective classification and reject-option learning.} The first thematic block should situate the paper in the classical reject-option literature, beginning with \citet{chow1970optimum}, \citet{herbei2006classification}, and \citet{elyaniv2010foundations}, then moving to deep selective prediction in \citet{geifman2017selective} and \citet{geifman2019selectivenet}. The narrative should emphasize that this literature provides the conceptual language of coverage, selective risk, and abstention thresholds, but most of its most visible empirical demonstrations are not centered on modern lightweight tabular benchmarks. The paper differs by shifting the focus from integrated reject architectures to a simpler intervention that can be applied on top of ordinary tabular classifiers. That distinction matters because the practical question here is baseline strength under realistic compute constraints, not architectural novelty for its own sake.

\paragraph{Calibration and predictive uncertainty.} The second thematic block should connect abstention to calibration and uncertainty estimation. A coherent sequence is \citet{platt1999probabilistic}, \citet{zadrozny2002transforming}, \citet{guo2017calibration}, \citet{gal2016dropout}, and \citet{lakshminarayanan2017simple}, with optional mention of conformal prediction through \citet{vovk2005algorithmic} and set-valued prediction through \citet{sadinle2019least}. The key point is that calibrated probabilities and uncertainty surrogates are often treated as ingredients for reliability, but the paper asks a narrower question: after calibration, is the margin between the top two class probabilities already a strong abstention statistic for lightweight tabular models? The distinction from prior work is therefore empirical and cost-sensitive, because the comparison is explicitly against heavier mechanisms that require additional sampling, multiple models, or wrapper procedures.

\paragraph{Tabular benchmarks and lightweight models.} The final thematic block should place the study inside the modern tabular-learning ecosystem, citing benchmark-oriented and model-comparison work such as \citet{vanschoren2014openml}, \citet{grinsztajn2022tree}, \citet{gorishniy2021revisiting}, \citet{hollmann2023tabpfn}, and \citet{gorishniy2024tabr}. This paragraph should note that the recent literature substantially improved evaluation practice and architectural breadth for tabular prediction, but has rarely treated abstention behavior as a first-class outcome. The paper differs by taking a benchmark perspective on selective classification itself rather than proposing another high-capacity tabular learner. That framing is consistent with the project motivation: the novelty lies in clarifying whether a cheap, reproducible abstention baseline is already strong enough to matter.

## 3. Method

\paragraph{Base predictor, calibration, and margin score.} The method section should define a lightweight probabilistic classifier \(f\) that outputs class probabilities \(p(x) \in \Delta^{K-1}\), followed by a calibration map \(g\) fit on held-out validation data to obtain calibrated probabilities \(\tilde{p}(x) = g(p(x))\). The abstention score is the calibrated top-two margin,
\[
\gamma(x) = \tilde{p}_{(1)}(x) - \tilde{p}_{(2)}(x),
\]
where \(\tilde{p}_{(1)}(x)\) and \(\tilde{p}_{(2)}(x)\) are the largest and second-largest calibrated class probabilities. A prediction is accepted when \(\gamma(x) \ge \tau\) and rejected otherwise. The paper should stress the intuition that this score is sensitive not only to the winning class confidence but also to class ambiguity, which makes it more directly tied to abstention than raw maximum probability in multiclass settings. Because the project record does not expose the exact calibration family used in every run, the blueprint should describe calibration generically and avoid overclaiming on method-specific calibration choices.

\paragraph{Selective risk objective and evaluation metrics.} The second method paragraph should formalize the evaluation targets. For accepted instances \(A_\tau = \{x : \gamma(x) \ge \tau\}\), coverage is
\[
\mathrm{Cov}(\tau) = \frac{|A_\tau|}{n},
\]
and selective risk is
\[
\mathrm{Risk}(\tau) = \frac{1}{|A_\tau|}\sum_{i: x_i \in A_\tau} \mathbf{1}\{\hat{y}_i \ne y_i\}.
\]
The principal aggregate metric is area under the risk-coverage curve (AURC), because the experiment record provides explicit AURC summaries for the heavy baselines. The paper should additionally explain that the infrastructure logs achieved coverage at fixed target risks \(0.01, 0.02, 0.05, 0.10,\) and \(0.15\), as well as achieved risk at fixed target coverages \(0.60, 0.70, 0.80, 0.90,\) and \(0.95\). This detail is important because it shows the evaluation is not limited to one scalar summary and supports a more operational reading of abstention performance.

\paragraph{Baselines and design rationale.} The third method paragraph should motivate the baseline stack as a compute ladder. The simplest comparator is a standard tabular MLP using its predictive scores for abstention, while heavier uncertainty baselines include MC dropout and deep ensembles, both of which are directly reported in the project record. The rationale is not that these methods exhaust the space of uncertainty estimators, but that they represent the central practical alternatives when one asks whether added machinery improves selective classification enough to justify the cost. This framing lets the paper argue from a clean decision problem: compare a calibrated, single-model margin threshold against increasingly expensive uncertainty estimators under the same selective-risk metrics. Because the record also contains a runtime shape mismatch, the design discussion should note that robustness and reproducibility are part of the baseline story, not merely engineering side notes.

## 4. Experiments

\paragraph{Setup.} The experiments section should describe a benchmark-oriented evaluation on public tabular classification tasks, carefully separating what is fully supported by the current record from what remains partial. The artifact scan identifies a benchmark subset of 15 tasks, 38 ledger rows, and completed outputs for prediction, score, calibration, and heavy-baseline artifacts. However, the currently exposed aggregate comparison for heavy baselines covers four datasets, and one run failed with the shape-mismatch error “mat1 and mat2 shapes cannot be multiplied (2048x108 and 107x256).” That means the paper should report the larger benchmark footprint descriptively while reserving quantitative cross-baseline claims for the four-dataset slice that is actually summarized. Metrics should be presented around AURC, achieved coverage at fixed risk, and achieved risk at fixed coverage, because those are the concrete metric families visible in the record.

\paragraph{Main results.} The clearest finding supported by the record is that heavier uncertainty methods improve the aggregate risk-coverage profile relative to an unadorned tabular MLP on the four datasets currently summarized. Deep ensembles achieve mean accuracy \(0.8991\) and mean AURC \(0.0508\), while MC dropout achieves mean accuracy \(0.8897\) and mean AURC \(0.0563\), compared with mean accuracy \(0.8921\) and mean AURC \(0.0597\) for the tabular MLP. Relative to the tabular MLP, the paired mean AURC deltas are \(-0.0089\) for deep ensembles and \(-0.0034\) for MC dropout, indicating that the ensemble delivers the best aggregate selective-risk curve among the reported heavy baselines. The paper should present these numbers directly in prose and avoid stronger claims than the record permits, because the calibrated-margin aggregate itself is not numerically exposed in the excerpt. That conservative presentation still yields a meaningful empirical statement: heavier uncertainty estimators buy measurable AURC improvements on the available four-dataset slice, but the size of that gain is modest enough to keep the lightweight-baseline question open.

\paragraph{Analysis.} The analysis subsection should interpret the results through the lens of score geometry and deployment cost. The fact that deep ensembles improve AURC more than MC dropout, while MC dropout underperforms the plain MLP in mean accuracy but still improves AURC, suggests that abstention quality and full-coverage accuracy are not interchangeable objectives in this setting. This is exactly why selective metrics matter: a model can become slightly worse at unconditional prediction yet better at ranking which cases to answer. The paper should also discuss the metric families from the experiment ledger as evidence that the benchmark is intended to support operational analysis at multiple risk and coverage targets rather than a single global scalar. Finally, the runtime shape-mismatch failure should be folded into the analysis as a reproducibility observation, because baseline methods that are only marginally better in AURC but materially more fragile in execution have a different practical value proposition than their mean scores alone suggest.

## 5. Discussion

\paragraph{Practical meaning of the results.} The main practical implication is that abstention on tabular tasks should be evaluated as a separate design problem rather than inferred from ordinary accuracy. Even in the limited four-dataset aggregate currently available, deep ensembles reduce mean AURC from 0.0597 to 0.0508 relative to the tabular MLP, while MC dropout reduces it to 0.0563, showing that uncertainty-aware methods can produce a cleaner risk-coverage frontier without uniformly improving full-coverage accuracy. For practitioners, the right interpretation is not simply that heavier models are better, but that the selective-prediction gain must be weighed against training and deployment overhead. That framing creates the exact opening for the paper’s central baseline question: if a calibrated single-model margin can approach these gains, it becomes an attractive default.

\paragraph{Surprising findings and limitations.} The most notable caution is that the current record is uneven in what it exposes. The infrastructure clearly spans more than the four summarized datasets, as shown by the benchmark subset count of 15, the 38 ledger rows, and the detected metric tables, yet the concrete heavy-baseline summary is currently limited to four datasets and one task ended in a dimensionality error. This means the paper cannot honestly claim a comprehensive benchmark victory for any method from the excerpt alone. A second subtle point is that the ranking between methods depends on whether one emphasizes unconditional accuracy or abstention quality, since MC dropout trails the tabular MLP in mean accuracy but improves AURC. That divergence should be discussed explicitly rather than treated as noise.

\paragraph{Broader implications.} Beyond this specific project, the study contributes to a broader shift in tabular evaluation from single-point prediction quality toward decision-aware reliability. Modern tabular benchmark papers have already made the case that architecture comparisons must be careful, reproducible, and cost-sensitive; selective classification extends that logic by asking which predictions deserve to be made at all. A calibrated margin baseline is appealing in that broader agenda because it is transparent, cheap, and easy to transfer across lightweight model classes. Even when heavier uncertainty methods are stronger on some aggregates, a simple baseline remains scientifically valuable because it defines the bar that extra complexity must clear. Framed this way, the paper can have impact even without introducing a new architecture: it sharpens the benchmark standard for abstention on tabular data.

## 6. Conclusion

This paper should conclude by positioning calibrated margin thresholding as a principled and practical baseline for selective classification on tabular benchmarks. The current project record supports a careful empirical narrative in which selective evaluation is operationalized through AURC and fixed-risk or fixed-coverage summaries, heavy uncertainty baselines show measurable AURC gains on four aggregated datasets, and the broader benchmark pipeline remains only partially complete because of an observed execution failure. The central contribution is therefore not an overextended claim of universal superiority, but a benchmark-driven clarification of what a lightweight abstention rule must match and how that comparison should be measured. The most natural future direction is to complete the full benchmark synthesis and report calibrated-margin aggregates alongside the already summarized ensemble and MC-dropout results, with special attention to reproducibility and compute-aware tradeoffs.

## References

Chow, C. K. 1970. “On Optimum Recognition Error and Reject Tradeoff.” *IEEE Transactions on Information Theory*.

El-Yaniv, R., and Y. Wiener. 2010. “On the Foundations of Noise-Free Selective Classification.” *Journal of Machine Learning Research*.

Herbei, R., and M. H. Wegkamp. 2006. “Classification with Reject Option.” *Canadian Journal of Statistics*.

Geifman, Y., and R. El-Yaniv. 2017. “Selective Classification for Deep Neural Networks.” *Advances in Neural Information Processing Systems*.

Geifman, Y., G. Uziel, and R. El-Yaniv. 2019. “SelectiveNet: A Deep Neural Network with an Integrated Reject Option.” *International Conference on Machine Learning*.

Hendrycks, D., and K. Gimpel. 2017. “A Baseline for Detecting Misclassified and Out-of-Distribution Examples in Neural Networks.” *International Conference on Learning Representations*.

Guo, C., G. Pleiss, Y. Sun, and K. Q. Weinberger. 2017. “On Calibration of Modern Neural Networks.” *International Conference on Machine Learning*.

Gal, Y., and Z. Ghahramani. 2016. “Dropout as a Bayesian Approximation: Representing Model Uncertainty in Deep Learning.” *International Conference on Machine Learning*.

Lakshminarayanan, B., A. Pritzel, and C. Blundell. 2017. “Simple and Scalable Predictive Uncertainty Estimation Using Deep Ensembles.” *Advances in Neural Information Processing Systems*.

Platt, J. 1999. “Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods.” *Advances in Large Margin Classifiers*.

Zadrozny, B., and C. Elkan. 2002. “Transforming Classifier Scores into Accurate Multiclass Probability Estimates.” *ACM SIGKDD International Conference on Knowledge Discovery and Data Mining*.

Vovk, V., A. Gammerman, and G. Shafer. 2005. *Algorithmic Learning in a Random World*. Springer.

Sadinle, M., J. Lei, and L. Wasserman. 2019. “Least Ambiguous Set-Valued Classifiers with Bounded Error Levels.” *Journal of the American Statistical Association*.

Vanschoren, J., J. N. van Rijn, B. Bischl, and L. Torgo. 2014. “OpenML: Networked Science in Machine Learning.” *ACM SIGKDD Explorations*.

Grinsztajn, L., E. Oyallon, and G. Varoquaux. 2022. “Why Do Tree-Based Models Still Outperform Deep Learning on Tabular Data?” *Advances in Neural Information Processing Systems*.

Gorishniy, Y., I. Rubachev, V. Khrulkov, and A. Babenko. 2021. “Revisiting Deep Learning Models for Tabular Data.” *Advances in Neural Information Processing Systems*.

Hollmann, N., S. Müller, K. Eggensperger, and F. Hutter. 2023. “TabPFN: A Transformer That Solves Small Tabular Classification Problems in a Second.” *International Conference on Learning Representations*.

Gorishniy, Y., I. Rubachev, N. Kartashev, D. Shlenskii, A. Kotelnikov, and A. Babenko. 2024. “TabR: Tabular Deep Learning Meets Nearest Neighbors.” *arXiv preprint*.

Chen, J., X. Liao, Y. Zhang, and colleagues. 2021. “DANets: Deep Abstract Networks for Tabular Data Classification and Regression.” *AAAI Conference on Artificial Intelligence*.