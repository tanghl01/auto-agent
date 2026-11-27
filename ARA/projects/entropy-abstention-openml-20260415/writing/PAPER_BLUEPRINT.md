# Paper Blueprint

## Title

Calibration-Aware Entropy Abstention for Multiclass Classification on Public OpenML Tabular Benchmarks

## Abstract

Selective classification can reduce the cost of unreliable tabular predictions by abstaining when uncertainty is high, but predictive entropy is useful only when class probabilities support meaningful error ranking and stable thresholds. We study a low-cost intervention that applies post-hoc calibration before entropy-based abstention, explicitly separating improvements in probability calibration from changes in uncertainty ordering. The recorded design compares raw probabilities with temperature and vector scaling, evaluates coverage-indexed and fixed-threshold behavior, and aggregates repetitions, source views, and learners into equally weighted source clusters. The experimental archive contains 480 canonical rows, yet its authority audit produced 0 `odir_index_rows` and 0 convergence rows. Consequently, the temperature-versus-raw and vector-scaling-versus-raw contrasts each contained 0 authoritative sources and were blocked. Although inference was configured with 20,000 bootstrap replicates, a four-contrast Holm family, and an equivalence margin of 0.005, the success criteria were not met and no valid effect estimate was produced. The task-level “success” status therefore denotes execution completion rather than empirical confirmation. The defensible conclusion is that calibration-aware entropy abstention remains unresolved on the recorded OpenML benchmarks, while the audit exposes a decisive provenance requirement for reliable multi-dataset selective-classification claims.

## 1. Introduction

Selective classification augments a predictor with the option to withhold a decision when its output is insufficiently reliable. This capability is particularly relevant to tabular decision systems, where forced predictions can enter consequential operational workflows despite substantial uncertainty. The classical formulation trades coverage, defined as the proportion of accepted cases, against selective risk among those cases \citep{chow1970,elyaniv2010}. In multiclass problems, predictive entropy is attractive because it summarizes the entire class-probability vector rather than only its largest component. Its practical value nevertheless depends on whether the probability vector represents uncertainty faithfully enough to identify likely errors. Post-hoc calibration offers a computationally inexpensive intervention because it leaves the base learner fixed and modifies only its probabilistic output.

The central problem is that miscalibration and uncertainty-ranking failure are distinct mechanisms. A model can rank difficult examples correctly while placing entropy values on an unstable scale, producing unreliable fixed thresholds across repetitions or data sources. Conversely, a model can exhibit acceptable aggregate calibration while assigning lower entropy to errors than to correct predictions, in which case threshold rescaling cannot repair the risk–coverage ordering. Accuracy-centered tabular benchmarks do not reveal this distinction because they evaluate forced predictions rather than the ordering induced by an abstention score. Multiclass calibration summaries can also conceal class-conditional defects or depend materially on their estimators \citep{vaicenavicius2019,widmann2019}. The resulting gap concerns not merely whether calibration improves entropy abstention, but whether any improvement arises from entropy reordering or from stabilizing the numerical threshold scale.

Existing selective-classification methods range from confidence thresholds on pretrained predictors to architectures that learn rejection jointly with prediction. Post-hoc confidence rules are inexpensive but inherit the score defects of the underlying classifier \citep{geifman2017}. Integrated methods such as SelectiveNet directly optimize covered-domain performance but require model retraining and additional design choices \citep{geifman2019}. Temperature scaling supplies a simple scalar correction, whereas vector and Dirichlet-style mappings permit class-specific transformations \citep{guo2017,kull2019}. Calibration gains alone do not establish selective gains because coverage-indexed risk depends primarily on the ordering of examples. Recent decomposition work formalizes this ranking limitation outside the public multiclass tabular setting \citep{rabanser2025}, leaving a domain-specific need for an auditable comparison on heterogeneous tabular sources.

This paper studies calibration-aware entropy abstention on public multiclass OpenML tabular benchmarks. Raw probabilities form the principal baseline, while the available archive explicitly identifies temperature scaling and vector scaling as post-hoc interventions. Calibrated entropy is evaluated both as an ordering over examples and as a score to which fixed numerical thresholds can be applied. The analysis treats source clusters, rather than canonical rows or repeated evaluations, as the independent inferential units. The current evidence establishes a provenance failure rather than a performance advantage: 480 canonical rows could not be linked to any authoritative source family, and the visible primary contrasts therefore contained 0 usable sources. The contributions are: (i) a formal separation of calibration, entropy ranking, and threshold stability; (ii) a source-cluster inference design with explicit multiplicity and equivalence controls; and (iii) an evidence audit that prevents computationally populated but unauthoritative rows from being reported as independent benchmark findings.

## 2. Related Work

Classification with rejection originates in the error–reject trade-off developed by \citet{chow1970} and the risk–coverage formulation analyzed by \citet{elyaniv2010}. \citet{geifman2017} adapted selective guarantees to pretrained deep networks through confidence-based selection, while \citet{geifman2019} introduced an integrated rejection architecture. \citet{franc2023} unified several reject-option formulations through proper uncertainty scores and Bayes selection functions. These works establish that abstention quality depends on the selection score rather than ordinary accuracy alone. They primarily address theoretical settings, vision benchmarks, or jointly trained neural selection mechanisms. The present study instead isolates post-hoc probability transformations for entropy-based selection across public multiclass tabular sources.

Probability calibration provides the second foundation. \citet{guo2017} established temperature scaling as a simple post-hoc correction, and \citet{kull2019} developed a natively multiclass Dirichlet calibration framework encompassing more flexible transformations. Earlier empirical studies by \citet{niculescu2005} and \citet{naeini2015} demonstrated that classifier families exhibit different probability distortions and that nonparametric calibration can improve probabilistic accuracy. Calibration evaluation itself is subtle: \citet{vaicenavicius2019} formalized alternative notions of calibration, while \citet{widmann2019} developed multiclass tests beyond top-label confidence. Most of this literature evaluates probability quality through proper scores or calibration estimators rather than selective risk. \citet{rabanser2025} directly separates ranking error from score rescaling on vision and language tasks; the present work targets the same mechanistic distinction for multiclass entropy on public tabular benchmarks.

The third theme concerns reproducible tabular benchmarking and multi-dataset inference. OpenML links datasets, tasks, splits, and evaluations through machine-readable records \citep{vanschoren2013}, while \citet{bischl2021} formalized curated OpenML benchmarking suites. Broad tabular comparisons by \citet{grinsztajn2022} and \citet{mcelresh2023} demonstrate that model rankings vary across datasets and that benchmark construction materially affects conclusions. \citet{demsar2006} emphasizes that datasets, rather than folds or repeated measurements, constitute the independent units in cross-dataset comparisons. These studies focus mainly on predictive performance and model families, not calibration-aware abstention. The present design extends their source-level logic to risk–coverage contrasts while requiring an authoritative mapping from evaluation rows to independent source clusters.

## 3. Method

### 3.1 Entropy-Based Selective Classification

For an input \(x_i\), the fixed base classifier returns a probability vector \(p_i=(p_{i1},\ldots,p_{iK})\) and a prediction \(\hat y_i=\arg\max_k p_{ik}\). A calibration map \(c_\phi\) produces \(q_i=c_\phi(p_i)\), after which uncertainty is measured by predictive entropy,

\[
H(q_i)=-\sum_{k=1}^{K} q_{ik}\log q_{ik}.
\]

The selection rule accepts an example when \(H(q_i)\leq \tau\) and abstains otherwise. At threshold \(\tau\), coverage and selective risk are

\[
C(\tau)=\frac{1}{n}\sum_{i=1}^{n}\mathbf{1}\{H(q_i)\leq\tau\},
\qquad
R(\tau)=
\frac{\sum_i\mathbf{1}\{H(q_i)\leq\tau\}\mathbf{1}\{\hat y_i\neq y_i\}}
{\sum_i\mathbf{1}\{H(q_i)\leq\tau\}}.
\]

Holding \(\hat y_i\) fixed isolates score quality from changes in ordinary classification accuracy. A coverage-indexed risk–coverage curve depends only on entropy ordering, whereas performance under a fixed numerical threshold depends on both ordering and score scale. This distinction supplies the principal mechanism test: improved calibration without entropy reordering cannot improve coverage-indexed selective risk, although it can stabilize fixed-threshold coverage.

### 3.2 Post-Hoc Calibration and Mechanism Diagnostics

Raw probabilities define \(c_\phi(p)=p\). Given score vectors \(z_i\) satisfying \(p_i=\operatorname{softmax}(z_i)\), temperature scaling uses

\[
q_i^{(T)}=\operatorname{softmax}(z_i/T), \qquad T>0,
\]

while vector scaling uses

\[
q_i^{(V)}=\operatorname{softmax}\!\left(\operatorname{diag}(a)z_i+b\right).
\]

Temperature scaling supplies a single global sharpness parameter, whereas vector scaling permits class-specific slopes and offsets. Calibration parameters are estimated independently of the test outcomes so that abstention evaluation does not reuse labels employed to choose the transformation or threshold. Calibration diagnostics encompass proper probabilistic scores and a clearly specified multiclass calibration estimator, with class-prediction accuracy reported separately. The mechanism analysis compares these diagnostics with entropy-rank concordance between raw and calibrated scores. Fixed-score baselines then determine whether numerical thresholds become more stable even when the risk–coverage ordering changes little. The archive names a four-contrast primary family but exposes only temperature-versus-raw and vector-scaling-versus-raw labels, so the other two contrasts are not named.

### 3.3 Source-Level Aggregation and Inference

The independent unit is the source cluster, not an evaluation row, repetition, learner, or alternate view of the same source. Repetitions are first aggregated within each source-view-by-learner cell, source views are then aggregated within source-cluster-by-learner cells, and learners receive equal weight within each source cluster. Source clusters also receive equal weight in the final contrast. The prespecified primary test is an exact two-sided source-level sign-flip procedure, with exhaustive enumeration permitted for at most 20 sources. Exact floating-point ties use their analytic expectation rather than arbitrary assignment to either sign. The inferential configuration records 20,000 bootstrap replicates with seed 20260724, four Holm-adjusted primary comparisons \citep{holm1979}, and an equivalence margin of 0.005 on the archived metric scale. These choices prevent repeated rows from inflating the effective sample size and keep multiplicity explicit. No source-level effect, interval, significance result, or equivalence conclusion exists when the authoritative source count is zero.

## 4. Experiments

### 4.1 Setup

The study setting is public multiclass tabular classification on OpenML benchmarks, but the available archive does not identify the dataset names, OpenML task identifiers, number of datasets, class counts, sample sizes, or application domains. It likewise omits the learner roster, preprocessing rules, train–calibration–test construction, hyperparameters, software versions, and compute environment. Consequently, no dataset-specific or learner-specific performance statement is included. The explicit baselines are raw entropy, temperature-scaled entropy, and vector-scaled entropy; a four-member Holm family is configured, although two contrast labels are absent from the accessible record. The target endpoints are the risk–coverage relationship, fixed-threshold abstention behavior, classification accuracy, and calibration diagnostics defined in the method. The archive names calibrator-diagnostic, fixed-score-baseline, claims-status, inference, and final-results artifacts, but provides no numerical contents for those files. The only exposed data-volume information is a canonical table containing 480 rows. Implementation-level reproducibility is therefore limited to the recorded source-cluster aggregation, exact sign-flip test, 20,000-replicate bootstrap configuration, seed 20260724, four-comparison Holm correction, 0.005 equivalence margin, and 20-source enumeration cap.

### 4.2 Main Results

The first finding is that 480 canonical rows entered schema inspection, demonstrating that the canonical result table was populated. This row count does not represent 480 datasets, independent experiments, or validated findings. The accompanying authority index contained 0 rows, and the convergence table likewise contained 0 rows. Without an authoritative source index, none of the canonical rows could contribute to the specified source-cluster estimand. The upstream audit accordingly reported `blocked_no_authoritative_family`. Canonical-table population and evidentiary admissibility therefore diverged completely.

The second finding is that both visible primary contrasts were non-estimable. `temperature_vs_raw` had status `blocked` with 0 sources, and `vector_scaling_vs_raw` had the same status with 0 sources. The third finding is that the inference task completed computationally while reporting `all_success_criteria_met: false`. Its “success” label records task execution, not a successful hypothesis test or a positive calibration result. The configured four-comparison correction, 20,000 bootstrap replicates, and 0.005 equivalence margin yielded no reportable estimate because the independent-unit count was zero. No numerical change in risk, coverage, calibration error, threshold stability, or entropy ranking is available. Hypothesis 3 is therefore unresolved rather than confirmed, refuted, or shown equivalent.

### 4.3 Analysis and Visual Exposition

The proposed mechanism analysis requires paired source-level observations of calibration change and entropy-ranking change, which the current authority audit does not provide. It is consequently impossible to determine whether temperature scaling merely rescales entropy, whether vector scaling reorders cases, or whether either intervention improves abstention. The 480-row count is only a canonical ingestion total and cannot be reinterpreted as a deduplicated source count or root-cause-family count. The archive also supplies no counts for scanner alerts, deduplicated code locations, sampled or plausible findings, or replay-validated findings, so none are inferred from the canonical total. A two-panel figure can communicate the method and evidentiary boundary without implying unavailable effects. Panel A traces base probabilities through post-hoc calibration, entropy computation, and the accept–abstain threshold, with a small ordering example showing the distinction between scale change and rank change. Panel B shows the observed provenance flow from 480 canonical rows to 0 authority-index rows, 0 convergence rows, and 0 sources in each visible contrast. Colorblind-safe hues, distinct grayscale-compatible line styles, and direct annotations are appropriate, while confidence bands and significance markers are omitted because no authoritative inference exists.

## 5. Discussion

Practically, the results do not justify selecting temperature scaling, vector scaling, or raw entropy for deployment. The recorded pipeline demonstrates a low-compute evaluation design, but its output cannot establish that calibration improves selective risk or stabilizes thresholds. This distinction matters because a polished result table can appear comprehensive even when its rows lack an admissible mapping to independent data sources. Operational recommendations require source identities, task definitions, split provenance, calibration partitions, and usable source-level contrasts. Until those elements are established, abstention thresholds derived from the archive have no demonstrated external meaning. The responsible practical conclusion is therefore procedural: provenance validation precedes calibration comparison.

The most striking finding is the contrast between 480 canonical records and 0 authoritative sources. Neither the 20,000 configured bootstrap replicates nor exact sign-flip inference can compensate for the absence of independent units. The same limitation prevents interpretation of the 0.005 equivalence margin, because equivalence requires estimable source-level differences rather than an empty contrast. Several additional omissions constrain interpretation, including the benchmark roster, learner identities, split design, calibration estimators, and artifact values. These omissions prevent assessment of dataset heterogeneity, class imbalance, calibration-set size, or model-specific probability distortions. The result is not evidence of no calibration effect; it is evidence that the effect was not identified by the available authoritative data structure.

More broadly, this case connects selective prediction to the reproducibility requirements of multi-dataset tabular benchmarking. OpenML task definitions can encode datasets, splits, and evaluation procedures \citep{vanschoren2013,bischl2021}, but downstream result rows retain scientific value only when those identifiers survive aggregation. Equal source weighting and source-level sign-flip inference address dependence after source provenance has been established; they cannot reconstruct missing provenance. The audit also illustrates why raw row totals must remain separate from deduplicated independent units and validated findings. Restoring the authoritative source index enables the planned decomposition between calibration quality, entropy ordering, and threshold stability. The broader contribution is thus an evidentiary standard for abstention benchmarks: computational completion, statistical configuration, and empirical identification are separate conditions.

## 6. Conclusion

This paper blueprint formalizes calibration-aware entropy abstention as a low-cost intervention for multiclass classification on public OpenML tabular benchmarks. It separates probability calibration from entropy ranking and distinguishes coverage-indexed selective risk from fixed-threshold stability. The recorded experiment contains 480 canonical rows and a rigorous source-level inference configuration, including 20,000 bootstrap replicates, four Holm-adjusted contrasts, and a 0.005 equivalence margin. Nevertheless, 0 authority-index rows, 0 convergence rows, and 0 sources for both visible contrasts leave the central hypothesis unresolved. The current contribution is therefore a transparent method and provenance audit, not a claim that calibration improves abstention. Future work consists of restoring authoritative task-to-source mappings, exposing the dataset and learner roster, validating calibration partitions, rerunning source-cluster inference, and reporting risk–coverage and ranking diagnostics only from replay-validated evidence.

## References

\citet{bischl2021}: Bernd Bischl, Giuseppe Casalicchio, Matthias Feurer, Pieter Gijsbers, Frank Hutter, Michel Lang, Rafael G. Mantovani, Jan N. van Rijn, and Joaquin Vanschoren. 2021. “[OpenML Benchmarking Suites](https://datasets-benchmarks-proceedings.neurips.cc/paper/2021/hash/c7e1249ffc03eb9ded908c236bd1996d-Abstract-round2.html).” *Advances in Neural Information Processing Systems 34, Datasets and Benchmarks Track*.

\citet{chow1970}: C. K. Chow. 1970. “[On Optimum Recognition Error and Reject Tradeoff](https://doi.org/10.1109/TIT.1970.1054406).” *IEEE Transactions on Information Theory*, 16(1):41–46.

\citet{demsar2006}: Janez Demšar. 2006. “[Statistical Comparisons of Classifiers over Multiple Data Sets](https://www.jmlr.org/papers/v7/demsar06a.html).” *Journal of Machine Learning Research*, 7:1–30.

\citet{elyaniv2010}: Ran El-Yaniv and Yair Wiener. 2010. “[On the Foundations of Noise-Free Selective Classification](https://jmlr.org/papers/v11/el-yaniv10a.html).” *Journal of Machine Learning Research*, 11:1605–1641.

\citet{franc2023}: Vojtěch Franc, Daniel Průša, and Václav Voráček. 2023. “[Optimal Strategies for Reject Option Classifiers](https://www.jmlr.org/papers/v24/21-0048.html).” *Journal of Machine Learning Research*, 24(11):1–49.

\citet{geifman2017}: Yonatan Geifman and Ran El-Yaniv. 2017. “[Selective Classification for Deep Neural Networks](https://papers.nips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html).” *Advances in Neural Information Processing Systems 30*.

\citet{geifman2019}: Yonatan Geifman and Ran El-Yaniv. 2019. “[SelectiveNet: A Deep Neural Network with an Integrated Reject Option](https://proceedings.mlr.press/v97/geifman19a.html).” *Proceedings of the 36th International Conference on Machine Learning*, PMLR 97:2151–2159.

\citet{grinsztajn2022}: Léo Grinsztajn, Édouard Oyallon, and Gaël Varoquaux. 2022. “[Why Do Tree-Based Models Still Outperform Deep Learning on Typical Tabular Data?](https://proceedings.neurips.cc/paper_files/paper/2022/hash/0378c7692da36807bdec87ab043cdadc-Abstract-Datasets_and_Benchmarks.html)” *Advances in Neural Information Processing Systems 35, Datasets and Benchmarks Track*.

\citet{guo2017}: Chuan Guo, Geoff Pleiss, Yu Sun, and Kilian Q. Weinberger. 2017. “[On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html).” *Proceedings of the 34th International Conference on Machine Learning*, PMLR 70:1321–1330.

\citet{holm1979}: Sture Holm. 1979. “[A Simple Sequentially Rejective Multiple Test Procedure](https://www.jstor.org/stable/4615733).” *Scandinavian Journal of Statistics*, 6(2):65–70.

\citet{kull2019}: Meelis Kull, Miquel Perello-Nieto, Markus Kängsepp, Telmo Silva Filho, Hao Song, and Peter Flach. 2019. “[Beyond Temperature Scaling: Obtaining Well-Calibrated Multiclass Probabilities with Dirichlet Calibration](https://papers.nips.cc/paper/2019/hash/8ca01ea920679a0fe3728441494041b9-Abstract.html).” *Advances in Neural Information Processing Systems 32*.

\citet{mcelresh2023}: Duncan McElfresh, Sujay Khandagale, Jonathan Valverde, Vishak Prasad C., Ganesh Ramakrishnan, Micah Goldblum, and Colin White. 2023. “[When Do Neural Nets Outperform Boosted Trees on Tabular Data?](https://proceedings.neurips.cc/paper_files/paper/2023/hash/f06d5ebd4ff40b40dd97e30cee632123-Abstract-Datasets_and_Benchmarks.html)” *Advances in Neural Information Processing Systems 36, Datasets and Benchmarks Track*.

\citet{naeini2015}: Mahdi Pakdaman Naeini, Gregory F. Cooper, and Milos Hauskrecht. 2015. “[Obtaining Well Calibrated Probabilities Using Bayesian Binning](https://ojs.aaai.org/index.php/AAAI/article/view/9602).” *Proceedings of the Twenty-Ninth AAAI Conference on Artificial Intelligence*:2901–2907.

\citet{niculescu2005}: Alexandru Niculescu-Mizil and Rich Caruana. 2005. “[Predicting Good Probabilities with Supervised Learning](https://doi.org/10.1145/1102351.1102430).” *Proceedings of the 22nd International Conference on Machine Learning*:625–632.

\citet{rabanser2025}: Stephan Rabanser and Nicolas Papernot. 2025. “[What Does It Take to Build a Performant Selective Classifier?](https://papers.nips.cc/paper_files/paper/2025/hash/71460926102fade443ea7ec89ae8a73a-Abstract-Conference.html)” *Advances in Neural Information Processing Systems 38*.

\citet{vaicenavicius2019}: Juozas Vaicenavicius, David Widmann, Carl Andersson, Fredrik Lindsten, Jacob Roll, and Thomas B. Schön. 2019. “[Evaluating Model Calibration in Classification](https://proceedings.mlr.press/v89/vaicenavicius19a.html).” *Proceedings of the Twenty-Second International Conference on Artificial Intelligence and Statistics*, PMLR 89:3459–3467.

\citet{vanschoren2013}: Joaquin Vanschoren, Jan N. van Rijn, Bernd Bischl, and Luis Torgo. 2013. “[OpenML: Networked Science in Machine Learning](https://doi.org/10.1145/2641190.2641198).” *ACM SIGKDD Explorations Newsletter*, 15(2):49–60.

\citet{widmann2019}: David Widmann, Fredrik Lindsten, and Dave Zachariah. 2019. “[Calibration Tests in Multi-Class Classification: A Unifying Framework](https://proceedings.neurips.cc/paper/2019/hash/1c336b8080f82bcc2cd2499b4c57261d-Abstract.html).” *Advances in Neural Information Processing Systems 32*.