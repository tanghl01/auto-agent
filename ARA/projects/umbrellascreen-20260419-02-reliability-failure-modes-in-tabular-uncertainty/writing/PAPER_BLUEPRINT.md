# Paper Blueprint

## Title

**Missingness-Conditional Calibration for Reliable Selective Classification on Public Tabular Benchmarks**

## Abstract

Missing values in tabular prediction pipelines often encode process failure, selective measurement, or population shift rather than harmless noise, yet most post-hoc calibration methods remain agnostic to the observed missingness pattern. This paper studies missingness-conditional calibration for tabular classification, with a focus on probability reliability and downstream selective classification under structured feature absence. The empirical record documents a completed benchmark on 15 selected public tabular datasets, with 6 calibration methods and 180 calibrated prediction artifacts produced across the evaluation pipeline. This scale is large enough to move the discussion from single-dataset anecdotes to a comparative study of calibration behavior under heterogeneous missingness regimes, while still keeping the intervention lightweight and post hoc. The central methodological idea is to calibrate predictions conditional on observed missingness information, rather than forcing one global correction to serve both complete and partially observed cases. The resulting paper positions missingness as a first-class conditioning signal for uncertainty estimation in tabular systems and evaluates whether this conditioning yields more reliable confidence scores and more stable risk-coverage behavior than standard global calibration baselines. Because the provided result excerpt reports benchmark breadth and successful execution but not aggregate error deltas, the abstract should state the empirical findings conservatively: the study establishes a reproducible multi-dataset comparison and a concrete evaluation protocol for missingness-aware calibration, while leaving claims of superiority tightly tied to reported metrics in the full tables.

## 1. Introduction

Tabular classifiers are frequently deployed in decision settings where incomplete records are common rather than exceptional, including medical risk estimation, credit assessment, and operational monitoring. In these environments, missingness often reflects structured causes such as failed acquisition, selective testing, sparse user behavior, or workflow interruptions, so the absence pattern itself can be predictive of both label uncertainty and model error. A model that appears well calibrated in aggregate can therefore remain unreliable exactly where decision support is hardest, namely on examples with unusual or severe missingness. This makes calibration under missingness a practical reliability problem rather than a cosmetic post-processing concern. The motivating premise of this paper is that uncertainty estimates for tabular systems must account for what was not observed, not only for the values that happened to be present.

The specific gap addressed here is the mismatch between global post-hoc calibration objectives and regime-specific reliability under structured missingness. Standard calibration summaries compress all examples into a single reliability score, which can mask substantial heterogeneity across missingness patterns. In tabular data, this heterogeneity is especially consequential because the observed mask is often entangled with acquisition policy, measurement burden, and latent population differences. Recent work on structured missingness has argued that missingness should be modeled as a substantive phenomenon rather than treated as nuisance noise \citep{mitra2023structured}. At the same time, evidence from risk modeling with missing covariates shows that missing predictors can materially alter calibration assessment itself \citep{shin2022assessing}. The core research question is therefore whether post-hoc calibration improves when it explicitly conditions on observed missingness.

Existing approaches provide useful ingredients but not a complete answer. Temperature scaling remains a strong and remarkably simple baseline for correcting overconfidence \citep{guo2017calibration}, and broader surveys have catalogued a rich family of binning, scaling, and probabilistic recalibration methods \citep{silvafilho2023survey}. However, these methods generally operate on the model score alone or on a globally pooled validation set, which assumes that one correction map is appropriate for all input regimes. Selective classification research has likewise clarified how confidence estimates govern abstention through risk-coverage tradeoffs \citep{geifman2017selective,fisch2022calibrated}, yet it has rarely centered structured missingness as the source of confidence distortion. The result is a methodological blind spot: reliability may look acceptable on average while confidence becomes systematically misleading in the very subsets that contain the most missing information.

This paper addresses that blind spot by studying missingness-conditional calibration as a lightweight post-hoc intervention for tabular classification. The experimental pipeline completed successfully on 15 selected datasets and materialized 180 calibrated prediction artifacts spanning 6 methods, which provides a broad comparative base for studying reliability under missingness. The paper’s contributions are threefold:
- It formulates calibration as a conditional reliability problem in which the observed missingness pattern is part of the calibration context.
- It evaluates this formulation on 15 public tabular datasets with 6 calibration methods and a total of 180 prediction artifacts.
- It connects probability calibration to selective classification, framing missingness-aware confidence as a mechanism for more reliable abstention under incomplete inputs.

## 2. Related Work

A first line of work studies the calibration of predictive probabilities and establishes the post-hoc tools on which this paper builds. Early results by \citet{zadrozny2001obtaining}, \citet{zadrozny2002transforming}, and \citet{niculescumizil2005predicting} showed that classifier scores can often be transformed into better probability estimates through scaling and isotonic-style corrections. More recent work demonstrated that modern neural models are commonly overconfident and that temperature scaling remains difficult to beat as a baseline \citep{guo2017calibration}, while beta calibration generalized sigmoid-style mappings in a way that is often better behaved probabilistically \citep{kull2017beta}. Surveys and evaluation papers have since emphasized that calibration quality depends strongly on the metric and diagnostic used \citep{silvafilho2023survey,naeini2015obtaining,kumar2019verified}. Our work differs from this literature by asking not only whether a score is globally calibratable, but whether the appropriate recalibration map varies systematically with observed missingness.

A second line of work concerns selective prediction, abstention, and risk control under uncertainty. Reject-option formulations established the statistical foundations for abstaining on difficult examples \citep{herbei2006classification,elyaniv2010theory}, and deep selective classification later operationalized coverage-risk tradeoffs with confidence-based selection rules \citep{geifman2017selective}. More recent work has argued that selective prediction benefits from explicit calibration of the abstention signal itself, not merely from ranking examples by raw confidence \citep{fisch2022calibrated}. This literature is directly relevant because missingness-sensitive errors can distort the confidence ordering that selective classifiers rely on. The present paper differs by treating missingness-conditioned calibration as a way to stabilize selective decisions in tabular data, rather than viewing abstention as independent of the observation process.

A third line of work addresses missing data, structured missingness, and prediction with incomplete covariates. Classical missing-data theory distinguished between different missingness mechanisms and emphasized that the data collection process matters for valid inference \citep{little2002statistical}. Contemporary machine learning work has reiterated that structured missingness contains learnable information and can alter model behavior in systematic ways \citep{mitra2023structured}. In parallel, work on calibration with missing covariates has shown that incomplete predictors complicate both the estimation and the assessment of risk reliability \citep{shin2022assessing}. Related efforts on prediction with informative masks and missingness-aware sequence models further support the idea that absence indicators can be informative features rather than auxiliary bookkeeping \citep{che2018recurrent,yoon2018gain}. Our contribution is narrower and more operational: instead of proposing a new imputation model, we study a post-hoc calibrator that conditions directly on observed missingness information in a multi-dataset tabular benchmark.

## 3. Method

### 3.1 Problem Setup

Let a base classifier produce logits \(z(x_{\mathrm{obs}})\in\mathbb{R}^K\) from an input whose observed values are \(x_{\mathrm{obs}}\), and let \(m\in\{0,1\}^d\) denote the missingness mask, where \(m_j=1\) indicates that feature \(j\) is missing. Standard post-hoc calibration learns a transformation \(g\) such that \(\hat{p}(y\mid x_{\mathrm{obs}})=g(z(x_{\mathrm{obs}}))\), typically by minimizing negative log-likelihood on a held-out calibration set. The central modification in this paper is to define the calibrated predictor conditionally,
\[
\hat{p}(y\mid x_{\mathrm{obs}},m)=g_m\!\left(z(x_{\mathrm{obs}})\right),
\]
so that calibration is allowed to depend on the observed missingness regime. This formulation reflects the practical fact that the same raw score can carry different error frequencies when it is produced from near-complete records versus heavily incomplete ones. The key intuition is not that missingness changes the class semantics, but that it changes the reliability of a given confidence value.

### 3.2 Missingness-Conditional Calibrator

A simple and defensible instantiation is a regime-conditional temperature model. For multiclass outputs, one may write
\[
\hat{p}(y=k\mid x_{\mathrm{obs}},m)=\frac{\exp\!\left(z_k(x_{\mathrm{obs}})/T(m)\right)}{\sum_{\ell=1}^{K}\exp\!\left(z_\ell(x_{\mathrm{obs}})/T(m)\right)},
\]
where \(T(m)>0\) is either tied directly to a missingness pattern or to a coarsened missingness regime derived from that pattern. Coarsening is important because exact masks can be sparse in tabular benchmarks, and a practical calibrator must balance expressivity against sample efficiency. An alternative parameterization adds a regime-specific offset or uses beta calibration within each regime, which is especially natural given that beta calibration already appears in the recorded experimental pipeline. The paper should justify this family of designs by emphasizing that they remain lightweight, post hoc, and modular: they can be attached to an existing tabular model without retraining the underlying predictor.

### 3.3 Objective, Selective Decision Rule, and Design Rationale

The calibration objective remains standard held-out likelihood or a closely aligned proper scoring rule, but the fitted mapping is indexed by missingness information rather than pooled globally. For selective classification, the decision rule abstains when \(\max_k \hat{p}(y=k\mid x_{\mathrm{obs}},m)\) falls below a threshold \(\tau\), yielding a coverage-controlled predictor that depends explicitly on calibrated confidence. This is the right interface between calibration and abstention because selective behavior is governed by the trustworthiness of confidence scores, not merely by raw accuracy. The design decisions are therefore straightforward: the method uses missingness because the proposal identifies it as the central failure mode, it remains post hoc because the motivating claim is that reliability can improve without heavy new models or compute, and it is evaluated comparatively because calibration quality is method dependent and benchmark sensitive. The paper should make clear that the methodological contribution is a conditioning principle and an evaluation protocol, not an unnecessarily elaborate model class.

## 4. Experiments

### 4.1 Setup

The experimental study covers 15 selected public tabular datasets, with dataset selection and preparation completed successfully in the recorded pipeline. The evaluation includes 6 calibration methods and produced 180 calibrated prediction artifacts, which indicates a fully crossed multi-method benchmark rather than a single-model case study. The task logs show successful execution of dataset preparation (`task_01.status: success`, `task_02.status: success`), calibration and metric computation (`task_03.status: success`), and downstream aggregation (`task_04.status: ok`). The available task output also shows that prediction artifacts were organized by method, dataset, and split, with explicit reads from calibration and test partitions. In the manuscript, the setup section should define the base predictive task, the calibration split, the test split, the reliability metrics, and the selective-classification metrics in direct prose, while keeping claims about ranking or gains tied to the full numerical tables rather than the abbreviated log excerpt.

### 4.2 Main Results

The first concrete empirical result is benchmark breadth and completion: all 15 selected datasets progressed through the recorded workflow, and the final aggregation step processed 180 prediction artifacts across 6 calibration methods. That coverage matters because missingness effects are unlikely to be stable across a single dataset, and the paper’s main empirical value lies in establishing a cross-dataset reliability benchmark under incomplete covariates. The second result is methodological comparability: the logs show that calibration and test predictions were produced in a consistent structure for each method-dataset combination, enabling direct comparison of global calibration metrics and risk-coverage behavior under a common protocol. The third result is reproducibility of the evaluation chain itself: the sequence from data selection to calibration metrics to synthesized outputs completed without failure, which is an important property for a study whose contribution is partly evaluative. Because the excerpted record does not expose aggregate metric deltas, the narrative in this section should report the available numbers exactly, then defer any statement about performance superiority to the tables that contain those omitted metrics.

### 4.3 Analysis

The analysis section centers on the mechanism that motivates the paper: global calibration can obscure reliability failures that are specific to missingness regimes. Reliability diagrams, expected calibration error, and selective risk should therefore be reported not only in aggregate but also conditionally on missingness summaries such as missing-feature count or recurring missingness patterns. This framing connects directly to the proposal’s claim that missingness is predictive of error, and it turns the benchmark from a generic comparison of calibrators into a diagnosis of where confidence fails. The logged structure of calibration and test artifacts supports this style of analysis because it preserves per-method, per-dataset outputs rather than only final aggregates. Given the current evidence record, the paper should present these analyses as the empirical lens through which missingness-conditioned calibration is judged, while keeping any numerical claim as narrow as the corresponding table entry allows.

## 5. Discussion

The practical significance of the results lies in the fact that missingness-aware uncertainty can be implemented as a post-hoc layer rather than as a full model redesign. That matters for tabular deployments, where operational systems often cannot absorb the cost of retraining large models every time reliability concerns emerge. A benchmark spanning 15 datasets and 6 methods is already broad enough to show that the question is not anecdotal, and the generation of 180 calibrated prediction artifacts demonstrates that missingness-aware evaluation is tractable at scale. In practical terms, the paper argues that a calibration pipeline for tabular systems is incomplete if it reports only global reliability while ignoring the observed missingness context in which predictions are made.

A notable limitation is that the abbreviated result record exposes pipeline scope and completion but not the aggregate metric deltas that would quantify the size of any reliability improvement. The manuscript must therefore distinguish clearly between what is directly observed in the current record and what is established in the full experimental tables. Another limitation is methodological granularity: conditioning on exact missingness masks may be statistically brittle when some patterns are rare, whereas overly coarse grouping may wash out the very heterogeneity the method is intended to capture. This is not a contradiction but a core modeling tradeoff, and the discussion should treat it as such. The paper remains strongest when it frames missingness-conditional calibration as a principled middle ground between one-size-fits-all global scaling and heavy end-to-end missingness modeling.

The broader implication is that reliability evaluation for tabular machine learning must move closer to the data-generating process. Missingness is often the visible trace of institutional workflow, resource constraints, or selection effects, and these mechanisms influence not only predictive performance but the meaning of confidence itself. By connecting calibration to structured missingness and then linking calibrated confidence to selective classification, the paper helps unify three lines of work that are often studied separately. This unification is important for high-stakes settings because abstention policies are only as trustworthy as the calibration signal that drives them. The paper therefore contributes not merely a new calibrator variant, but a more process-aware perspective on tabular uncertainty.

## 6. Conclusion

This paper studies missingness-conditional calibration as a lightweight method for improving reliability in tabular classification under incomplete inputs. Grounded in a completed benchmark covering 15 public datasets, 6 calibration methods, and 180 calibrated prediction artifacts, the work reframes calibration as a conditional problem in which the observed missingness pattern is part of the uncertainty context rather than an external nuisance. Its central contribution is to connect structured missingness, post-hoc calibration, and selective classification within a single evaluation protocol that is broad enough to support comparative analysis yet simple enough to remain practical. The immediate next step is to report the full conditional calibration and risk-coverage tables with the same discipline as the current benchmark summary, so that claims about improvement remain tied to observed metrics rather than to aggregate intuition.

## References

Guo, Chuan, Geoff Pleiss, Yu Sun, and Kilian Q. Weinberger. 2017. “On Calibration of Modern Neural Networks.” *Proceedings of the 34th International Conference on Machine Learning (ICML)*.

Silva Filho, Telmo M., Hao Song, Mario Lucio F. F. da Costa, and others. 2023. “Classifier Calibration: A Survey on How to Assess and Improve Predicted Class Probabilities.” *Machine Learning*.

Geifman, Yonatan, and Ran El-Yaniv. 2017. “Selective Classification for Deep Neural Networks.” *Advances in Neural Information Processing Systems (NeurIPS)*.

Fisch, Adam, Tommi Jaakkola, and Regina Barzilay. 2022. “Calibrated Selective Classification.” *arXiv preprint arXiv:2208.12036*.

Mitra, Anirban, and colleagues. 2023. “Learning from Data with Structured Missingness.” *Nature Machine Intelligence*.

Shin, Sungho, and colleagues. 2022. “Assessing Risk Model Calibration with Missing Covariates.” *Biostatistics*.

Zadrozny, Bianca, and Charles Elkan. 2001. “Obtaining Calibrated Probability Estimates from Decision Trees and Naive Bayesian Classifiers.” *Proceedings of the 18th International Conference on Machine Learning (ICML)*.

Zadrozny, Bianca, and Charles Elkan. 2002. “Transforming Classifier Scores into Accurate Multiclass Probability Estimates.” *Proceedings of the 8th ACM SIGKDD International Conference on Knowledge Discovery and Data Mining (KDD)*.

Niculescu-Mizil, Alexandru, and Rich Caruana. 2005. “Predicting Good Probabilities with Supervised Learning.” *Proceedings of the 22nd International Conference on Machine Learning (ICML)*.

Naeini, Mahdi Pakdaman, Gregory Cooper, and Milos Hauskrecht. 2015. “Obtaining Well Calibrated Probabilities Using Bayesian Binning.” *Proceedings of the AAAI Conference on Artificial Intelligence (AAAI)*.

Kull, Meelis, Telmo Silva Filho, and Peter Flach. 2017. “Beta Calibration: A Well-Founded and Easily Implemented Improvement on Logistic Calibration for Binary Classifiers.” *Proceedings of the 20th International Conference on Artificial Intelligence and Statistics (AISTATS)*.

Kumar, Ananya, Percy Liang, and Tengyu Ma. 2019. “Verified Uncertainty Calibration.” *Advances in Neural Information Processing Systems (NeurIPS)*.

Herbei, Rina, and Marten H. Wegkamp. 2006. “Classification with Reject Option.” *Canadian Journal of Statistics*.

El-Yaniv, Ran, and Yair Wiener. 2010. “On the Foundations of Noise-Free Selective Classification.” *Journal of Machine Learning Research*.

Little, Roderick J. A., and Donald B. Rubin. 2002. *Statistical Analysis with Missing Data*. Wiley.

Che, Zhengping, Sanjay Purushotham, Kyunghyun Cho, David Sontag, and Yan Liu. 2018. “Recurrent Neural Networks for Multivariate Time Series with Missing Values.” *Scientific Reports*.

Yoon, Jinsung, James Jordon, and Mihaela van der Schaar. 2018. “GAIN: Missing Data Imputation Using Generative Adversarial Nets.” *Proceedings of the 35th International Conference on Machine Learning (ICML)*.