# Paper Blueprint

## Title

**Bootstrap and Classical Binomial Bounds for Small-Sample Selective Prediction Risk Control**

## Abstract

Selective prediction improves reliability by abstaining on uncertain cases, but abstention can leave extremely small calibration subsets with boundary observations such as \(0/5\), \(1/8\), or \(0/12\) errors. This study compares bootstrap and classical one-sided binomial bounds for risk-controlled threshold selection in this difficult regime. The adaptive evaluation comprises 396 input–method–cell rows and 11 methods, recording deployment probability, unconditional accepted coverage, prespecified utility, risk-control failure, and simultaneous-failure diagnostics. Bonferroni Clopper–Pearson attained a maximum risk-control failure probability of \(0.00074\), while its maximum simultaneous-failure upper confidence limit was \(0.009648\) below the nominal \(\alpha\). This control coincided with a pooled deployment probability of \(0.19673\) and pooled unconditional accepted coverage of \(0.177706\), equal to its reported prespecified utility. Basic bootstrap attained pooled unconditional accepted coverage of \(0.721650\), exceeding Bonferroni Clopper–Pearson by \(0.543945\), or 54.39 percentage points. Its corresponding risk-failure statistic is not exposed in the available numerical summary, so this utility advantage does not establish valid risk control or overall superiority. Fixed-risk and adaptive-risk figures were successfully produced, although the fixed-risk cell values are unavailable for numerical comparison. The results establish Bonferroni Clopper–Pearson as a strongly controlled but conservative reference and demonstrate that small-sample interval methods must be compared jointly on safety, deployment, and utility rather than coverage alone.

## 1. Introduction

Selective prediction augments a predictive model with the option to abstain when its confidence is insufficient, thereby turning unconditional accuracy into an explicit risk–coverage trade-off. The idea originates in statistical decision rules with rejection \citep{Chow1970} and has subsequently been developed for noise-free selective classification \citep{ElYanivWiener2010} and deep neural networks \citep{GeifmanElYaniv2017,GeifmanElYaniv2019}. In deployment, a confidence threshold determines which examples receive predictions and which are rejected. Raising that threshold generally lowers coverage while concentrating predictions on cases believed to be safer. The final threshold is commonly selected using a held-out calibration sample and a one-sided confidence bound on the error rate among accepted cases. Consequently, the reliability of the deployed selective predictor depends not only on its scoring model but also on the finite-sample behavior of the confidence bound embedded in calibration.

Abstention creates a statistical regime that differs sharply from conventional large-sample proportion estimation. Stringent thresholds can leave only a handful of accepted calibration observations, including boundary outcomes such as \(0/5\), \(1/8\), and \(0/12\) errors. In these cases, discreteness dominates asymptotic approximation, and an observed error rate of zero provides much weaker evidence than its point estimate suggests \citep{BrownCaiDasGupta2001,Cai2005}. The problem becomes more difficult when many thresholds are examined and the most favorable passing threshold is selected on the same data. Marginal coverage for each fixed threshold does not automatically imply simultaneous validity for the adaptively selected threshold. Although selective-prediction and binomial-interval research address the two components separately, their intersection in tiny, boundary-heavy accepted sets remains insufficiently characterized.

Classical approaches include the exact Clopper–Pearson endpoint \citep{ClopperPearson1934}, the Wilson score endpoint \citep{Wilson1927}, and the Jeffreys posterior-quantile endpoint \citep{Jeffreys1946}. Clopper–Pearson provides conservative frequentist coverage, whereas Wilson and Jeffreys bounds often improve tightness while changing the form of the guarantee \citep{AgrestiCoull1998,Newcombe1998}. Bootstrap bounds offer a flexible alternative that avoids deriving a separate analytic interval for every statistic \citep{Efron1979}. However, ordinary bootstrap resampling becomes degenerate at a Bernoulli boundary: when no errors are observed, every resample also contains no errors, and the canonical basic endpoint can collapse to zero. Higher-order bootstrap accuracy results do not remove this finite-sample degeneracy \citep{Hall1988,DiCiccioEfron1996}. Adaptive threshold search adds a distinct multiplicity problem, motivating simultaneous procedures such as Bonferroni adjustment and risk-control frameworks based on calibrated hypothesis testing \citep{AngelopoulosEtAl2021}.

This study directly benchmarks bootstrap and classical one-sided binomial bounds in fixed-risk and adaptively selected selective-prediction settings. The evaluation emphasizes the small accepted samples and boundary outcomes that make interval choice consequential rather than treating them as negligible corner cases. Its adaptive component contains 396 input–method–cell rows spanning 11 methods. Among the fully exposed results, Bonferroni Clopper–Pearson limits maximum risk-control failure to \(0.00074\) while deploying with probability \(0.19673\), whereas basic bootstrap reaches substantially greater accepted coverage without an accompanying exposed failure statistic. The resulting comparison separates empirical utility from evidence of safety and avoids interpreting coverage alone as method superiority. The paper makes three focused contributions:

- It formulates fixed-threshold and adaptive selective-risk calibration as one-sided binomial inference in boundary-dominated samples.
- It evaluates 11 adaptive methods over 396 input–method–cell rows using risk, deployment, coverage, utility, and simultaneous-failure diagnostics.
- It quantifies the strong control and utility cost of Bonferroni Clopper–Pearson while identifying the missing safety evidence required to interpret basic bootstrap’s 54.39-percentage-point coverage advantage.

## 2. Related Work

Selective classification studies the optimal and algorithmic trade-off between rejection and predictive error. \citet{Chow1970} established the decision-theoretic error–reject formulation, while \citet{ElYanivWiener2010} developed foundational learning results for selective classification. Deep-learning approaches subsequently calibrated confidence thresholds post hoc \citep{GeifmanElYaniv2017} or learned prediction and rejection jointly through SelectiveNet \citep{GeifmanElYaniv2019}. \citet{GangradeEtAl2021} considered one-sided selective classification, and \citet{FengEtAl2023} studied prediction-set selection with coverage guarantees. These works principally develop predictive or selective mechanisms, whereas the present study isolates the confidence-bound choice used after a threshold has produced a tiny accepted calibration subset.

Distribution-free risk calibration provides a second foundation for the adaptive component. Risk-controlling prediction sets formalize finite-sample guarantees for set-valued predictions \citep{BatesEtAl2021}, while Learn-Then-Test converts candidate predictive rules into a multiple-testing problem \citep{AngelopoulosEtAl2021}. Post-hoc threshold calibration for deep selective classifiers likewise demonstrates that a learned score and its deployment guarantee are separate components \citep{GeifmanElYaniv2017}. These frameworks clarify how candidate rules can be certified, but they do not by themselves determine which binomial endpoint is dependable when only five, eight, or twelve examples survive selection. The present work therefore holds the selective-risk question fixed and examines the interval estimator as the principal experimental factor. It also distinguishes marginal fixed-threshold coverage from simultaneous validity after searching over thresholds.

Binomial interval estimation has documented substantial differences among exact, score-based, and Bayesian intervals. The foundational constructions of \citet{Wilson1927}, \citet{ClopperPearson1934}, and \citet{Jeffreys1946} were compared systematically by \citet{AgrestiCoull1998}, \citet{Newcombe1998}, and \citet{BrownCaiDasGupta2001}, while \citet{Cai2005} focused specifically on one-sided intervals for discrete distributions. Bootstrap confidence intervals originate with \citet{Efron1979}, with theoretical comparisons developed by \citet{Hall1988} and \citet{DiCiccioEfron1996} and practical limitations synthesized by \citet{CarpenterBithell2000}. This literature evaluates interval coverage and length as statistical objects, generally outside an abstaining system that adaptively chooses among nested accepted sets. The present study connects endpoint behavior to deployment probability and accepted predictive coverage, making conservatism and undercoverage operational rather than purely inferential concerns.

## 3. Method

### 3.1 Selective risk and one-sided endpoints

Let a calibration sample contain confidence scores \(S_i\) and binary error indicators \(E_i\in\{0,1\}\) for \(i=1,\ldots,N\). For threshold \(t\), define the acceptance indicator \(A_i(t)=\mathbb{1}\{S_i\ge t\}\), accepted sample size \(n_t=\sum_i A_i(t)\), and accepted error count \(k_t=\sum_i A_i(t)E_i\). The empirical selective risk is \(\widehat p_t=k_t/n_t\) when \(n_t>0\), and the population quantity of interest is the error probability \(p_t\) among examples accepted at \(t\). Under the fixed-threshold Bernoulli model, \(K_t\sim\operatorname{Binomial}(n_t,p_t)\). A method \(m\) returns a one-sided upper endpoint \(U_m(k_t,n_t;\delta)\) satisfying the intended coverage statement \(\Pr_{p_t}\{p_t\le U_m\}\ge 1-\delta\). Although the project is motivated partly in terms of lower accuracy bounds, the two directions are equivalent through \(L_{\mathrm{acc}}=1-U_{\mathrm{err}}\), so the analysis uses upper error-risk bounds consistently.

For \(k<n\), the Clopper–Pearson upper endpoint is

\[
U_{\mathrm{CP}}(k,n;\delta)
 = \operatorname{Beta}^{-1}(1-\delta;k+1,n-k),
\]

with \(U_{\mathrm{CP}}(n,n;\delta)=1\). The corresponding Wilson score endpoint, with \(z=\Phi^{-1}(1-\delta)\) and \(\widehat p=k/n\), is

\[
U_{\mathrm W}
=
\frac{
\widehat p+\frac{z^2}{2n}
+z\sqrt{\frac{\widehat p(1-\widehat p)}{n}+\frac{z^2}{4n^2}}
}{
1+\frac{z^2}{n}
},
\]

while the Jeffreys endpoint is \(U_{\mathrm J}=\operatorname{Beta}^{-1}(1-\delta;k+\tfrac12,n-k+\tfrac12)\). For the canonical basic bootstrap, Bernoulli resamples produce \(\widehat p^{*}=K^{*}/n\), where \(K^{*}\sim\operatorname{Binomial}(n,\widehat p)\), and the upper endpoint is

\[
U_{\mathrm{basic}}
=
\Pi_{[0,1]}
\left(
2\widehat p-Q_{\delta}(\widehat p^{*})
\right),
\]

where \(Q_{\delta}\) is the lower bootstrap quantile and \(\Pi_{[0,1]}\) clips the endpoint to the parameter space. At \(k=0\), this canonical bootstrap distribution is degenerate at zero, whereas the Clopper–Pearson endpoint remains \(1-\delta^{1/n}>0\). The supplied experiment summary labels a method `bootstrap_basic` but does not report its resample count, quantile interpolation, or clipping convention, so those implementation details cannot be assigned numerical values.

### 3.2 Adaptive threshold selection and simultaneous control

Let \(\mathcal T\) contain \(M\) candidate thresholds and let \(r_0\) denote the maximum permitted selective risk. For method \(m\), calibration selects the highest-coverage threshold whose endpoint does not exceed \(r_0\):

\[
\widehat t_m
=
\arg\max_{t\in\mathcal T}
\frac{n_t}{N}
\quad\text{subject to}\quad
U_m(k_t,n_t;\delta_t)\le r_0.
\]

The system abstains globally when no threshold passes. A marginal procedure uses a threshold-level error probability, while Bonferroni Clopper–Pearson uses \(\delta_t=\alpha/M\), giving familywise control by the union bound without requiring independence across the nested thresholds. Define deployment as \(D_m=\mathbb{1}\{\widehat t_m\text{ exists}\}\), unconditional accepted coverage as \(C_m=D_m n_{\widehat t_m}/N\), and risk-control failure as \(F_m=\mathbb{1}\{D_m=1,\ p_{\widehat t_m}>r_0\}\). The experiment reports pooled deployment probability, pooled unconditional accepted coverage, prespecified utility, and the maximum cellwise probability of \(F_m=1\). It also reports the maximum one-sided upper confidence limit for simultaneous failure minus nominal \(\alpha\); a negative value means even the largest reported upper limit remains below the target. The exact nominal \(\alpha\), threshold count \(M\), and Monte Carlo confidence construction are not exposed, preventing reconstruction of the absolute simultaneous-failure upper limit.

### 3.3 Evaluation design

The evaluation separates fixed-risk behavior from adaptive threshold calibration. The fixed-risk arm examines coverage across binomial conditions, while the adaptive arm measures the operational consequences of using an endpoint to authorize deployment and select accepted coverage. The motivating regimes include extremely sparse outcomes such as \(0/5\), \(1/8\), and \(0/12\), for which asymptotic agreement among intervals is not assumed. The adaptive data contain 396 input–method–cell rows and 11 methods, including the explicitly reported `bonferroni_clopper_pearson` and `bootstrap_basic` variants and the classical Wilson, Jeffreys, and Clopper–Pearson families specified by the research question. Validation covered fixed-risk cells, endpoint arrays, strata, adaptive cells, paired effects, packed trials, schemas, and provenance hashes. Paired comparisons are methodologically important because applying alternative bounds to common trials isolates endpoint-induced differences from simulation noise \citep{MorrisEtAl2019}. The supplied record does not expose the complete method list, factor levels, trial counts, random seeds, target risk, or bootstrap resample count, so the blueprint makes no claims about those quantities.

## 4. Experiments

### 4.1 Setup

The empirical domain is a controlled binomial calibration study rather than a named real-world dataset. Fixed-risk outputs characterize statistical coverage, and adaptive outputs characterize risk and utility after threshold selection. The primary adaptive metrics are maximum risk-control failure probability, deployment probability pooled across cells, pooled unconditional accepted coverage, prespecified utility, and the simultaneous-failure upper confidence limit relative to \(\alpha\). Classical analytic bounds and bootstrap bounds form the principal baseline families, with Bonferroni Clopper–Pearson providing the fully exposed simultaneous-control reference. The adaptive study includes 11 methods and 396 method-cell rows, but the excerpt identifies only two methods numerically. Publication artifacts include `figure_fixed_risk_coverage` and `figure_adaptive_risk_utility` in both PDF and PNG formats, and the generating task completed successfully. Because no fixed-risk cell values or complete adaptive table are present in the supplied evidence, numerical ranking is restricted to the reported Bonferroni Clopper–Pearson and basic-bootstrap metrics.

### 4.2 Main Results

Bonferroni Clopper–Pearson provides the strongest available evidence of adaptive risk control. Its maximum risk-control failure probability is \(0.00074\), equivalent to \(0.074\%\). Its maximum simultaneous-failure upper confidence limit minus nominal \(\alpha\) is \(-0.009648376\), placing that upper limit 0.9648 percentage points below the target. The negative maximum indicates that the simultaneous diagnostic remains below \(\alpha\) throughout the reported adaptive evaluation. Because the numerical value of \(\alpha\) is absent, the absolute upper confidence limit cannot be reconstructed from this difference.

The same method exhibits substantial conservatism in deployment and utility. Its pooled deployment probability is \(0.19673\), so it deploys in 19.673% of the pooled evaluation. Its pooled unconditional accepted coverage is \(0.177705728\), or 17.771%, and its reported prespecified utility is numerically identical. Deployment probability exceeds unconditional accepted coverage by \(0.019024272\), or 1.902 percentage points, confirming that the two metrics capture distinct operational quantities. These values quantify the practical cost accompanying the method’s strong simultaneous-control evidence.

Basic bootstrap attains pooled unconditional accepted coverage of \(0.721650246\), or 72.165%. This exceeds Bonferroni Clopper–Pearson by \(0.543944518\), corresponding to 54.394 percentage points and approximately \(4.06\) times the accepted coverage. The comparison demonstrates a large descriptive utility gap between the two exposed configurations. However, the basic-bootstrap maximum risk-control failure probability and simultaneous-failure diagnostic are absent from the supplied numerical summary. Its higher coverage therefore supplies no evidence that the additional accepted predictions satisfy the target risk.

### 4.3 Analysis

The boundary behavior of the endpoints gives a direct mechanism for divergent performance. When \(k=0\), ordinary Bernoulli bootstrap resampling reproduces only zero-error samples, and the canonical basic upper endpoint collapses to zero. Clopper–Pearson instead returns \(1-\delta^{1/n}\), preserving uncertainty that remains substantial for \(n=5\), \(8\), or \(12\). Wilson and Jeffreys endpoints likewise remain nonzero at the boundary, although their coverage properties differ from the exact construction. This distinction explains why bootstrap tightness can translate into greater deployment while simultaneously making risk-failure reporting indispensable. It is a mathematical mechanism rather than evidence that the unreported bootstrap failure rate took any particular value.

The exposed comparison also combines endpoint choice with multiplicity correction. The 54.394-percentage-point coverage gap contrasts basic bootstrap with Bonferroni-adjusted Clopper–Pearson, so it cannot isolate the cost of exactness from the cost of simultaneous correction. The validation output confirms that paired effects and fixed-risk cells exist, but their numerical estimates are not included. Consequently, the record cannot support an ablation ranking uncorrected Clopper–Pearson, Bonferroni Clopper–Pearson, Wilson, Jeffreys, and multiplicity-adjusted bootstrap on common trials. Nor can it determine whether bootstrap’s utility gain is concentrated in boundary cells or persists across interior error counts. The defensible mechanism claim is therefore limited to the known endpoint geometry and the known conservatism of Bonferroni familywise calibration.

### 4.4 Visual Exposition Plan

Use `figure_fixed_risk_coverage` as a multi-panel display of one-sided coverage across sample sizes and true risks, with a horizontal nominal-coverage reference and distinct line types that remain separable in grayscale. Use `figure_adaptive_risk_utility` to juxtapose risk-control failure and unconditional accepted coverage, preventing utility from visually substituting for validity. Highlight Bonferroni Clopper–Pearson at failure \(0.00074\), deployment \(0.19673\), and coverage \(0.177706\), and label basic bootstrap’s coverage \(0.721650\) without implying an unreported failure value. A compact boundary inset can plot analytic upper endpoints against \(k\) for \(n\in\{5,8,12\}\), making the bootstrap degeneracy at \(k=0\) visible. Apply a colorblind-safe palette, consistent method ordering, direct panel labels, and vector PDF export, reserving significance or uncertainty annotations for quantities actually present in the experiment tables.

## 5. Discussion

Practically, the results show that the confidence-bound choice is part of the deployed selective-prediction policy rather than a minor reporting decision. Bonferroni Clopper–Pearson supplies unusually strong exposed control evidence, with maximum failure \(0.00074\) and a simultaneous-failure upper limit remaining below nominal \(\alpha\). That guarantee is accompanied by deployment in only 19.673% of pooled cases and unconditional accepted coverage of 17.771%. In settings where a violation of the risk target is costly, this method provides a defensible conservative reference. In settings that value coverage more heavily, the 72.165% coverage of basic bootstrap is attractive only after its risk-failure behavior is reported on the same cells. Operational selection therefore requires a joint risk–deployment–utility table rather than a coverage ranking.

The magnitude of the observed coverage gap is striking, but its interpretation is constrained by the exposed evidence. Basic bootstrap exceeds Bonferroni Clopper–Pearson by 54.394 percentage points, yet the comparison changes both endpoint construction and multiplicity correction. The record omits bootstrap’s failure probability, the complete identities of the 11 methods, fixed-risk cell estimates, nominal \(\alpha\), target risk, trial counts, and resampling details. These omissions prevent conclusions about bootstrap validity, pairwise method dominance, or the separate contribution of Bonferroni adjustment. The binomial formulation also presumes that accepted errors are adequately represented as Bernoulli outcomes for a fixed rule; dependence, distribution shift, or heterogeneous risks can invalidate that model even when the interval calculation is exact. Thus the present evidence establishes a conservative benchmark and a large utility contrast, not a universal ordering of interval methods.

More broadly, the study links classical discrete inference to modern adaptive prediction systems. A thresholding algorithm can be sophisticated while its guarantee remains vulnerable to a boundary-degenerate interval or an uncorrected search over many candidates. This connection complements general risk-calibration frameworks \citep{BatesEtAl2021,AngelopoulosEtAl2021} by identifying the low-level interval choice as an important determinant of deployment. A minimum reporting standard includes fixed-risk coverage, adaptive failure, simultaneous-failure uncertainty, deployment probability, and unconditional accepted utility for every method. Evaluations on dependent observations, overdispersed errors, and real selective-classification scores form natural extensions beyond the binomial setting. The central implication is that interval validity and predictive utility must be evaluated as coupled system properties.

## 6. Conclusion

This study frames small-sample selective-prediction calibration as a comparison of one-sided binomial bounds under fixed and adaptive selection. The adaptive evaluation contains 396 input–method–cell rows and 11 methods, directly targeting sparse and boundary-heavy accepted samples. Bonferroni Clopper–Pearson achieves maximum risk-control failure of \(0.00074\) and a simultaneous-failure upper confidence limit \(0.009648\) below nominal \(\alpha\), but its pooled unconditional accepted coverage is only \(0.177706\). Basic bootstrap reaches \(0.721650\) coverage, a 54.394-percentage-point increase, without an exposed corresponding failure statistic. The evidence therefore supports Bonferroni Clopper–Pearson as a conservative control reference while leaving bootstrap reliability unresolved. Future work centers on complete paired reporting for all 11 methods, separation of interval and multiplicity effects, explicit analysis of boundary cells, and evaluation under dependence and real selective-prediction scores.

## References

**AgrestiCoull1998.** Agresti, A., and Coull, B. A. (1998). “Approximate Is Better than ‘Exact’ for Interval Estimation of Binomial Proportions.” *The American Statistician*, 52(2), 119–126.

**AngelopoulosEtAl2021.** Angelopoulos, A. N., Bates, S., Candès, E. J., Jordan, M. I., and Lei, L. (2021). “Learn Then Test: Calibrating Predictive Algorithms to Achieve Risk Control.” *arXiv preprint arXiv:2110.01052*.

**BatesEtAl2021.** Bates, S., Angelopoulos, A. N., Lei, L., Malik, J., and Jordan, M. I. (2021). “Distribution-Free, Risk-Controlling Prediction Sets.” *Journal of the ACM*, 68(6), Article 43.

**BrownCaiDasGupta2001.** Brown, L. D., Cai, T. T., and DasGupta, A. (2001). “Interval Estimation for a Binomial Proportion.” *Statistical Science*, 16(2), 101–133.

**Cai2005.** Cai, T. T. (2005). “One-Sided Confidence Intervals in Discrete Distributions.” *Journal of Statistical Planning and Inference*, 131(1), 63–88.

**CarpenterBithell2000.** Carpenter, J., and Bithell, J. (2000). “Bootstrap Confidence Intervals: When, Which, What? A Practical Guide for Medical Statisticians.” *Statistics in Medicine*, 19(9), 1141–1164.

**Chow1970.** Chow, C. K. (1970). “On Optimum Recognition Error and Reject Tradeoff.” *IEEE Transactions on Information Theory*, 16(1), 41–46.

**ClopperPearson1934.** Clopper, C. J., and Pearson, E. S. (1934). “The Use of Confidence or Fiducial Limits Illustrated in the Case of the Binomial.” *Biometrika*, 26(4), 404–413.

**DiCiccioEfron1996.** DiCiccio, T. J., and Efron, B. (1996). “Bootstrap Confidence Intervals.” *Statistical Science*, 11(3), 189–228.

**Efron1979.** Efron, B. (1979). “Bootstrap Methods: Another Look at the Jackknife.” *The Annals of Statistics*, 7(1), 1–26.

**ElYanivWiener2010.** El-Yaniv, R., and Wiener, Y. (2010). “On the Foundations of Noise-Free Selective Classification.” *Journal of Machine Learning Research*, 11, 1605–1641.

**FengEtAl2023.** Feng, J., Sondhi, A., Perry, J., and Simon, N. (2023). “Selective Prediction-Set Models with Coverage Guarantees.” *Journal of Machine Learning Research*, 24(196), 1–35.

**GangradeEtAl2021.** Gangrade, A., Kag, A., and Saligrama, V. (2021). “Selective Classification via One-Sided Prediction.” *Proceedings of the 24th International Conference on Artificial Intelligence and Statistics*.

**GeifmanElYaniv2017.** Geifman, Y., and El-Yaniv, R. (2017). “Selective Classification for Deep Neural Networks.” *Advances in Neural Information Processing Systems 30*.

**GeifmanElYaniv2019.** Geifman, Y., and El-Yaniv, R. (2019). “SelectiveNet: A Deep Neural Network with an Integrated Reject Option.” *Proceedings of the 36th International Conference on Machine Learning*.

**Hall1988.** Hall, P. (1988). “Theoretical Comparison of Bootstrap Confidence Intervals.” *The Annals of Statistics*, 16(3), 927–953.

**Jeffreys1946.** Jeffreys, H. (1946). “An Invariant Form for the Prior Probability in Estimation Problems.” *Proceedings of the Royal Society of London, Series A*, 186(1007), 453–461.

**MorrisEtAl2019.** Morris, T. P., White, I. R., and Crowther, M. J. (2019). “Using Simulation Studies to Evaluate Statistical Methods.” *Statistics in Medicine*, 38(11), 2074–2102.

**Newcombe1998.** Newcombe, R. G. (1998). “Two-Sided Confidence Intervals for the Single Proportion: Comparison of Seven Methods.” *Statistics in Medicine*, 17(8), 857–872.

**Wilson1927.** Wilson, E. B. (1927). “Probable Inference, the Law of Succession, and Statistical Inference.” *Journal of the American Statistical Association*, 22(158), 209–212.