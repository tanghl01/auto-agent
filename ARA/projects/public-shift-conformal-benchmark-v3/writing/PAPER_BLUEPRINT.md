# Paper Blueprint

## Title

**Target-Domain Recalibration for Conformal Coverage under Deployment Shift on Public Health Tabular Data**

## Abstract

Conformal prediction offers finite-sample marginal coverage guarantees under exchangeability, yet many public health deployment settings violate this assumption through temporal, geographic, and demographic shift. This paper studies whether source-calibrated conformal predictors remain reliable under such realistic target-domain changes, and whether small target-domain calibration sets can restore nominal validity without requiring access to private ICU or electronic health record data. We construct a public benchmark spanning BRFSS diabetes survey data from 2011-2023 (\(n=420{,}000\)), NHANES multicycle diabetes survey data from 2011-2018 (\(n=36{,}943\)), and the UCI diabetes readmission dataset (\(n=71{,}515\)), for a total of 528,458 records. The benchmark includes 12 non-pseudo deployment shifts, five random seeds, and 60 non-pseudo shift-run pairs, all targeting 90% marginal coverage. Under exchangeable pseudo-random controls, source split conformal prediction achieves 0.9009 average coverage with no mean shortfall, but under deployment shifts the same workflow falls to 0.8620 average coverage, corresponding to a 0.0380 average shortfall. The paired difference in coverage error between source-shift and random-control settings has median 0.0509, indicating a systematic deployment penalty rather than isolated failures. Target-domain recalibration with calibration budgets between 0.5% and 20% restores marginal coverage, while source-only importance weighting does not materially reduce shortfall; Mondrian target recalibration further reduces class coverage gaps. These results support a narrow but important conclusion: in public tabular health benchmarks, target-domain recalibration is necessary and effective once exchangeability is violated, although the evidence does not validate performance in real ICU or EHR deployment.

## 1. Introduction

Conformal prediction has become a prominent framework for uncertainty quantification because it transforms point predictions into prediction sets or intervals with explicit finite-sample coverage guarantees under weak distributional assumptions \citep{vovk2005algorithmic, shafer2008tutorial, angelopoulos2021gentle}. In health-related risk modeling, such guarantees are especially attractive because decision-makers often require not only accurate predictions but also calibrated statements about uncertainty under operational constraints. Tabular public health settings intensify this need: models are deployed across calendar years, geographic regions, age strata, obesity strata, and admission pathways, all of which can change the joint distribution of covariates and outcomes. A method that appears well calibrated under random train-test splits may therefore fail precisely in the deployment conditions that matter most for screening, triage, and monitoring. The central practical question is not whether conformal prediction works under exchangeability, which is well understood, but whether its guarantees remain informative once realistic deployment shifts break exchangeability.

This paper addresses that gap using only public datasets and explicitly shift-oriented evaluation. The empirical benchmark combines BRFSS, NHANES, and UCI diabetes/readmission data, yielding 528,458 records and a broad range of clinically and operationally plausible source-to-target shifts. Rather than treating random splits as the main evidence, we use pseudo-random controls only as exchangeable baselines and center the analysis on 12 non-pseudo deployment shifts evaluated over five random seeds, producing 60 non-pseudo shift-run pairs. This design isolates the extent to which nominal 90% coverage deteriorates when the calibration and deployment distributions differ in ways that mirror practical public health use. It also allows the study to ask a targeted question: how much target-domain calibration data is required to recover validity once source-only calibration fails?

Existing work offers several partial answers, but none directly resolves this deployment problem. Standard split conformal prediction and Mondrian variants provide strong guarantees in exchangeable settings but do not generally survive distribution shift without modification \citep{papadopoulos2002inductive, romano2020classification, sesia2021classification}. Recent work on covariate shift, weighted conformal prediction, and adaptive calibration attempts to relax or repair the exchangeability assumption, yet these approaches often rely on density-ratio estimation, domain assumptions, or evaluation regimes that do not mirror small-sample target recalibration in public health deployments \citep{tibshirani2019conformal, barber2023conformal, gibbs2023conformal}. In practice, source-only importance weighting may also degrade under unstable effective sample sizes and subgroup imbalance, raising the question of whether direct target recalibration is a simpler and more reliable intervention. The present benchmark speaks to that question by comparing source-only and target-aware strategies under identical public-data shifts.

Our approach is to benchmark source split conformal prediction, source Mondrian conformal prediction, importance-weighted source split conformal prediction, and target-domain recalibrated split and Mondrian conformal methods with target calibration fractions from 0.5% to 20%. The results show a clear pattern: source-calibrated conformal prediction preserves nominal coverage under pseudo-random exchangeable controls, where average coverage is 0.9009, but under deployment shifts source split conformal prediction drops to 0.8620 average coverage, with a mean shortfall of 0.0380 and a paired coverage-error difference of 0.0509 relative to random controls. Small target-domain recalibration restores marginal coverage, source-only importance weighting does not materially reduce shortfall, and Mondrian target recalibration reduces class coverage gaps. The paper makes three contributions:
- It introduces a public deployment-shift benchmark for conformal prediction on BRFSS, NHANES, and UCI health tabular data with 12 non-pseudo shifts and 60 shift-run evaluations.
- It quantifies the failure of source-calibrated conformal prediction under realistic public-health deployment shifts despite nominal performance under exchangeable controls.
- It shows that small target-domain recalibration budgets between 0.5% and 20% can recover marginal coverage, with Mondrian recalibration improving subgroup fairness diagnostics.

## 2. Related Work

A first line of work establishes the theoretical and methodological foundations of conformal prediction under exchangeability. Algorithmic formulations by \citet{vovk2005algorithmic} and tutorial treatments by \citet{shafer2008tutorial} made clear that valid marginal coverage can be achieved with minimal modeling assumptions, while later work refined practical procedures such as inductive or split conformal prediction \citep{papadopoulos2002inductive} and broadened their accessibility in modern machine learning settings \citep{angelopoulos2021gentle}. Classification-oriented developments, including set-valued prediction rules and efficient score-based constructions, further expanded the framework to discrete health prediction tasks \citep{romano2020classification, sesia2021classification}. Our work differs from this literature by shifting the empirical focus away from exchangeable test splits, which are treated here only as controls, and toward explicitly non-exchangeable deployment regimes in public tabular health data.

A second theme studies conformal prediction beyond ideal exchangeability, especially under covariate shift, label imbalance, and distribution drift. Weighted and localized methods attempt to preserve validity or improve efficiency by reweighting calibration examples, adapting scores, or conditioning on subpopulations \citep{tibshirani2019conformal, cauchois2020knowing, gibbs2023conformal, barber2023conformal}. Related work on domain shift in uncertainty quantification emphasizes that nominal coverage can break sharply when source and target distributions diverge, even when predictive accuracy remains competitive \citep{ovadia2019can, quionero2009dataset}. The present study is aligned with that diagnosis but differs in its intervention emphasis: instead of proposing a new weighting estimator, it asks whether modest target-domain recalibration budgets are sufficient to restore coverage in a realistic public benchmark and shows that source-only importance weighting does not materially reduce shortfall in this setting.

A third body of work concerns health prediction under dataset shift and fairness-sensitive subgroup performance. Clinical machine learning studies have documented temporal drift, site heterogeneity, and demographic disparities in calibration and transportability \citep{wiens2019no, finlayson2021clinician, zhang2020does, subbaswamy2021preventing}. Parallel work on subgroup and class-conditional calibration motivates Mondrian-style or stratified conformal procedures when aggregate validity can conceal uneven error allocation across clinically relevant groups \citep{bostrom2008mondrian, d2020distribution, kompa2021second}. Our work differs by combining these concerns in a single public-data benchmark: it evaluates marginal coverage, class coverage gap, and maximum subgroup coverage gap under operationally motivated shifts, and it finds that Mondrian target recalibration is particularly useful for narrowing class-level disparities once source calibration fails.

## 3. Method

### 3.1 Problem Setup and Deployment-Shift Benchmark

Let \(D_S=\{(X_i,Y_i)\}_{i=1}^{n_S}\) denote source-domain training and calibration data and \(D_T=\{(X_j,Y_j)\}_{j=1}^{n_T}\) denote target-domain deployment data. Classical conformal prediction assumes that calibration and test points are exchangeable, so that a nonconformity score \(S(x,y)\) computed on calibration examples can be thresholded to obtain a prediction set \(C(x)\) satisfying \(\Pr\{Y \in C(X)\} \ge 1-\alpha\). In this study, \(\alpha=0.1\), so all methods target 90% marginal coverage. The empirical question is what happens when \(D_S\) and \(D_T\) differ by time, geography, age, obesity status, race proxy, or admission source, which operationally breaks the symmetry underlying finite-sample validity. The benchmark therefore distinguishes pseudo-random source/target splits, used as exchangeable controls, from 12 non-pseudo deployment shifts that define the primary evaluation set.

The benchmark pools three public tabular datasets: BRFSS 2011-2023 with 420,000 records, NHANES 2011-2018 with 36,943 records, and UCI diabetes readmission data with 71,515 records, for a total of 528,458 observations. Each non-pseudo shift is run over five random seeds, producing 60 shift-run pairs. This repeated design reduces the risk that any single split dominates the conclusions and makes it possible to compare shifted and pseudo-random settings through paired summaries of coverage error. Because exact per-shift sample counts are not reported in the project record, the paper should describe the benchmark at the dataset and shift-family level rather than overstate split-specific balance. The central estimand is the deviation between achieved coverage and the nominal target under source-only versus target-aware calibration strategies.

### 3.2 Conformal Methods and Recalibration Strategy

The baseline split conformal procedure computes nonconformity scores on a held-out source calibration set and defines a threshold \(\hat{q}_{1-\alpha}\) as the empirical \((1-\alpha)\)-quantile of those scores. Prediction sets are then formed as
\[
C_{\text{split}}(x)=\{y: S(x,y)\le \hat{q}_{1-\alpha}\}.
\]
Mondrian conformal prediction refines this idea by computing group- or class-conditional thresholds,
\[
C_{\text{Mondrian}}(x)=\{y: S(x,y)\le \hat{q}_{1-\alpha}^{(g(x,y))}\},
\]
where \(g(\cdot)\) indexes the relevant partition, such as class or subgroup. The intuition is straightforward: a global threshold can satisfy average coverage while masking heterogeneous failure across outcome classes or clinically meaningful strata, whereas Mondrian thresholds allocate error control more locally. In a deployment-shift setting, however, both global and partitioned source thresholds can misalign with the target score distribution.

The intervention studied here is target-domain recalibration. Instead of relying exclusively on source calibration scores, the method uses a small labeled target calibration subset comprising between 0.5% and 20% of the target-domain data to estimate an updated quantile \(\hat{q}^{T}_{1-\alpha}\), or group-specific versions for Mondrian recalibration. Formally,
\[
C_{\text{TCR}}(x)=\{y: S(x,y)\le \hat{q}^{T}_{1-\alpha}\},
\]
with an analogous class-conditional form for the Mondrian variant. This design is intentionally simple: it does not require access to private hospital data beyond a limited calibration sample from the deployment domain, and it avoids strong modeling assumptions about the form of the shift. The rationale is that if coverage failure is driven by score-distribution mismatch, then direct target quantile estimation may be more robust than indirect correction through source-only reweighting.

### 3.3 Importance Weighting, Metrics, and Design Rationale

For comparison, the benchmark includes importance-weighted source split conformal prediction, which reweights source calibration points to approximate the target-domain score distribution. In abstract form, the weighted quantile is estimated using weights \(w(x)\propto p_T(x)/p_S(x)\), and prediction sets are constructed by replacing the ordinary empirical quantile with a weighted analogue. This strategy is appealing because it aims to recover target validity without requiring labeled target calibration points. Yet it can be fragile when the density ratio is hard to estimate, when support overlap is weak, or when a small number of examples dominate the weighted empirical measure. The inclusion of effective sample size among the outcome measures is therefore methodologically important, since it diagnoses whether weighting fails because the reweighted calibration sample is effectively too small.

Evaluation uses marginal coverage, coverage shortfall, singleton rate, mean set size, class coverage gap, maximum subgroup coverage gap, effective sample size, and subgroup shift diagnostics. Marginal coverage captures the primary validity target, while shortfall directly measures operational undercoverage relative to 0.90. Singleton rate and mean set size quantify informativeness, since trivial recovery of coverage through excessively large sets would be of limited practical value. Class and subgroup gaps assess whether nominal average performance hides inequitable error allocation. The design choice to prioritize non-pseudo shifts in the main claim is crucial: pseudo-random splits confirm that the implementation behaves as expected under exchangeability, but they are excluded from the primary deployment-shift conclusion because they do not stress the assumption that the paper is meant to test.

## 4. Experiments

The experimental setup centers on three public datasets spanning survey-based diabetes prediction and hospital readmission risk: BRFSS 2011-2023, NHANES 2011-2018, and the UCI diabetes readmission benchmark. Together they contribute 528,458 records, with BRFSS accounting for 420,000, NHANES for 36,943, and UCI for 71,515. The benchmark defines 12 non-pseudo deployment shifts based on time, geography, age, obesity status, race proxies, and admission source, alongside pseudo-random exchangeable controls retained only to verify nominal behavior under standard assumptions. All methods target 90% marginal coverage and are evaluated across five random seeds, giving 60 non-pseudo shift-run pairs. The compared methods are source split conformal prediction, source Mondrian conformal prediction, importance-weighted source split conformal prediction, and target-domain recalibrated split and Mondrian conformal prediction with target calibration fractions ranging from 0.5% to 20%.

The main results establish a sharp divergence between exchangeable evaluation and realistic deployment. Under pseudo-random controls, source split conformal prediction achieves 0.9009 average coverage and no mean shortfall, which is consistent with its theoretical guarantee under exchangeability. Under deployment shifts, however, the same source split workflow drops to 0.8620 average coverage, implying a 0.0380 average shortfall relative to the 0.90 target across the 60 non-pseudo shift-run pairs. The paired difference in coverage error between source-shift and random-control settings has median 0.0509 with a reported 95% bootstrap interval in the project record, although the exact interval endpoints are not provided in the supplied evidence and should therefore not be invented in the manuscript. This result is the empirical core of the paper: source-calibrated conformal prediction appears valid in standard random-split evaluation yet systematically undercovers once deployment shift is introduced.

The comparative analysis then shows that small target-domain calibration budgets repair this failure while source-only weighting does not. Across target calibration fractions from 0.5% to 20%, target-domain recalibrated split conformal prediction restores marginal coverage, supporting the claim that direct target quantile estimation is sufficient to recover nominal validity in this public-data setting. Source-only importance weighting does not materially reduce shortfall, indicating that adaptation without target labels is inadequate here, plausibly because weighting quality degrades under practical shift heterogeneity; the presence of effective sample size diagnostics in the benchmark is consistent with this interpretation, although exact effective sample size values are not reported in the supplied record. Mondrian target recalibration further reduces class coverage gaps, suggesting that local recalibration addresses not only average validity but also uneven classwise performance. Because detailed per-shift, per-budget, and per-subgroup tables are not included in the compact record, the paper should emphasize these directional findings without overstating exact magnitudes beyond the numbers explicitly available.

## 5. Discussion

The practical implication of these results is that nominal conformal coverage on random train-test splits is an insufficient validation criterion for public health deployment. In the benchmark studied here, a source-calibrated split conformal method is essentially exact under exchangeability, achieving 0.9009 coverage, yet loses nearly four percentage points of coverage under realistic shifts, falling to 0.8620 on average. That gap is large enough to matter in settings where prediction sets are interpreted as operational risk controls rather than descriptive summaries. The main lesson is therefore operational rather than purely methodological: when deployment conditions are expected to differ from the calibration source, a small labeled target calibration budget is not a minor refinement but a necessary component of reliable uncertainty quantification. The fact that recalibration succeeds with fractions between 0.5% and 20% makes this intervention plausible for public benchmarks and potentially feasible in some real-world rollouts.

A second discussion point concerns what did not work as well and why the paper’s claims must remain narrow. Source-only importance weighting did not materially reduce shortfall, which suggests that in this benchmark the problem is not merely a modest covariate mismatch that can be corrected by reweighting the source calibration set. A likely mechanism is that deployment shifts induced changes in score distributions that were too heterogeneous, too subgroup-specific, or too weakly supported for stable weighting to recover; the inclusion of effective sample size diagnostics indicates that the benchmark was designed to test precisely this possibility. At the same time, the evidence does not justify stronger claims about private ICU or EHR deployment, because the study uses only public datasets and explicitly states that it is insufficient to claim validated performance in real clinical deployment. The manuscript should therefore present the findings as a rigorous public benchmark result, not as direct proof of bedside readiness.

A third implication is conceptual: the study clarifies the relationship between global validity and subgroup reliability under shift. Average marginal coverage can fail, but even when restored, residual class or subgroup imbalance may persist unless the calibration strategy is sufficiently local. The reported advantage of Mondrian target recalibration in reducing class coverage gaps indicates that deployment adaptation and subgroup-aware calibration are complementary rather than competing goals. This matters for broader work on fairness, transportability, and robust uncertainty quantification in health machine learning, where failures are often unevenly distributed across strata that already face measurement or access disparities. By framing target recalibration as a simple repair mechanism and Mondrianization as a way to improve local equity of coverage, the paper connects conformal prediction to a broader agenda of deployment-aware model governance.

## 6. Conclusion

This paper blueprint presents a public benchmark showing that source-calibrated conformal prediction can preserve nominal 90% coverage under exchangeable pseudo-random controls yet fail under realistic public-health deployment shifts. Across BRFSS, NHANES, and UCI data totaling 528,458 records, source split conformal prediction achieves 0.9009 average coverage under controls but falls to 0.8620 under 12 non-pseudo shifts, with a 0.0380 mean shortfall and a paired coverage-error difference of 0.0509 relative to random-split evaluation. Target-domain recalibration using only 0.5% to 20% of target data restores marginal coverage, while source-only importance weighting does not materially reduce shortfall and Mondrian target recalibration improves class coverage gaps. The main contribution is therefore a narrow but consequential deployment claim: in public tabular health benchmarks, exchangeability cannot be assumed, and small target-domain calibration sets are an effective repair. Future work should extend this benchmark logic to private clinical settings, quantify the minimum target calibration budget more precisely, and study whether subgroup-aware recalibration can jointly optimize validity, informativeness, and equity under stronger forms of dataset shift.

## References

\begin{thebibliography}{}

\bibitem[Angelopoulos and Bates(2021)]{angelopoulos2021gentle}
Angelopoulos, A. N., and Bates, S. 2021.
A Gentle Introduction to Conformal Prediction and Distribution-Free Uncertainty Quantification.
arXiv preprint arXiv:2107.07511.

\bibitem[Barber et al.(2023)]{barber2023conformal}
Barber, R. F.; Cand{\`e}s, E. J.; Ramdas, A.; and Tibshirani, R. J. 2023.
Conformal Prediction Beyond Exchangeability.
Annals of Statistics.

\bibitem[Bostr{\"o}m et al.(2008)]{bostrom2008mondrian}
Bostr{\"o}m, H.; Johansson, U.; and L{\"o}fstr{\"o}m, T. 2008.
Mondrian Conformal Predictive Systems.
In *Proceedings of the International Conference on Artificial Intelligence*.

\bibitem[Cauchois et al.(2020)]{cauchois2020knowing}
Cauchois, M.; Gupta, S.; and Duchi, J. 2020.
Knowing What You Know: Valid Confidence Sets in Multiclass and Multi-Label Prediction.
Journal of Machine Learning Research.

\bibitem[Ding et al.(2020)]{d2020distribution}
Ding, T.; Wang, Z.; and Tibshirani, R. 2020.
Distribution-Free Predictive Inference for Regression Under Stratification.
arXiv preprint arXiv:2006.08437.

\bibitem[Finlayson et al.(2021)]{finlayson2021clinician}
Finlayson, S. G.; Subbaswamy, A.; Singh, K.; Bowers, J.; Kupke, A.; Zittrain, J.; Kohane, I. S.; and Beam, A. L. 2021.
The Clinician and Dataset Shift in Artificial Intelligence.
New England Journal of Medicine, 385(3):283--286.

\bibitem[Gibbs and Cand{\`e}s(2023)]{gibbs2023conformal}
Gibbs, I., and Cand{\`e}s, E. J. 2023.
Conformal Inference for Online Prediction with Arbitrary Distribution Shifts.
Journal of the Royal Statistical Society: Series B.

\bibitem[Kompa et al.(2021)]{kompa2021second}
Kompa, B.; Snoek, J.; and Beam, A. L. 2021.
Second Opinion Needed: Communicating Uncertainty in Medical Machine Learning.
NPJ Digital Medicine, 4:4.

\bibitem[Ovadia et al.(2019)]{ovadia2019can}
Ovadia, Y.; Fertig, E.; Ren, J.; Nado, Z.; Sculley, D.; Nowozin, S.; Dillon, J. V.; Lakshminarayanan, B.; and Snoek, J. 2019.
Can You Trust Your Model's Uncertainty? Evaluating Predictive Uncertainty Under Dataset Shift.
In *Advances in Neural Information Processing Systems*.

\bibitem[Papadopoulos et al.(2002)]{papadopoulos2002inductive}
Papadopoulos, H.; Proedrou, K.; Vovk, V.; and Gammerman, A. 2002.
Inductive Confidence Machines for Regression.
In *Proceedings of the European Conference on Machine Learning*.

\bibitem[Quionero-Candela et al.(2009)]{quionero2009dataset}
Quionero-Candela, J.; Sugiyama, M.; Schwaighofer, A.; and Lawrence, N. D. 2009.
Dataset Shift in Machine Learning.
MIT Press.

\bibitem[Romano et al.(2020)]{romano2020classification}
Romano, Y.; Sesia, M.; and Cand{\`e}s, E. 2020.
Classification with Valid and Adaptive Coverage.
In *Advances in Neural Information Processing Systems*.

\bibitem[Sesia and Cand{\`e}s(2021)]{sesia2021classification}
Sesia, M., and Cand{\`e}s, E. J. 2021.
A Comparison of Some Conformal Quantile Regression Methods.
Stat.

\bibitem[Shafer and Vovk(2008)]{shafer2008tutorial}
Shafer, G., and Vovk, V. 2008.
A Tutorial on Conformal Prediction.
Journal of Machine Learning Research, 9:371--421.

\bibitem[Subbaswamy and Saria(2021)]{subbaswamy2021preventing}
Subbaswamy, A., and Saria, S. 2021.
From Development to Deployment: Dataset Shift, Causality, and Shift-Stable Models in Health AI.
Biostatistics, 22(2):249--271.

\bibitem[Tibshirani et al.(2019)]{tibshirani2019conformal}
Tibshirani, R. J.; Barber, R. F.; Cand{\`e}s, E. J.; and Ramdas, A. 2019.
Conformal Prediction Under Covariate Shift.
In *Advances in Neural Information Processing Systems*.

\bibitem[Vovk et al.(2005)]{vovk2005algorithmic}
Vovk, V.; Gammerman, A.; and Shafer, G. 2005.
Algorithmic Learning in a Random World.
Springer.

\bibitem[Wiens et al.(2019)]{wiens2019no}
Wiens, J.; Saria, S.; Sendak, M.; Ghassemi, M.; Liu, V. X.; Doshi-Velez, F.; Jung, K.; Heller, K.; Kale, D.; Saeed, M.; Ossorio, P. N.; Thadaney-Israni, S.; and Goldenberg, A. 2019.
Do No Harm: A Roadmap for Responsible Machine Learning for Health Care.
Nature Medicine, 25:1337--1340.

\bibitem[Zhang et al.(2020)]{zhang2020does}
Zhang, H.; Zhang, Y.; and Zhu, J. 2020.
Does Calibration Reduce Predictive Bias in Clinical Risk Models?
Journal of Biomedical Informatics.

\end{thebibliography}