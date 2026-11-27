# Paper Blueprint

## Title

Realized Token Retention for Predicting Prompt-Compression Regressions in Retrieval-Augmented Question Answering

## Abstract

Prompt-compression evaluations usually index evidence budgets by a requested ratio, although a retrieval-augmented question-answering reader consumes the tokens remaining after compression, prompt assembly, and tokenization. We study realized token retention—the retained reader-token count divided by the uncompressed count—as a predictor of per-example QA regression, comparing it with nominal retention and compressor-native saliency. The protocol uses paired uncompressed controls, a locked cohort, out-of-fold prediction, and a 54-specification model registry under a fixed SHA-256 lineage. The supplied execution record supports only the design and provenance layer: displayed fold counts are 326, 327, 294, and 330 for folds 0–3, covering 1,277 assignments with a 36-row spread. It does not support the central predictive comparison because the downstream regression stage failed after at least three named prompt-corrected inputs—reader rows, token accounting, and prompt-survival audit—were not materialized, even though the upstream stage carried a success status. Accordingly, the record contains no effect estimate, confidence interval, out-of-fold score, calibration statistic, or compressor ranking. The defensible finding is narrower than the motivating hypothesis: cohort locking and model-specification registration were completed, but the predictive advantage of realized retention over nominal ratio or saliency was not estimated. This evidence boundary is substantive because completion labels cannot replace row-level exposure verification. The study contributes a precise retention estimand, a paired predictive-comparison framework, and an auditable criterion for deciding when prompt-compression claims are empirically supported.

## 1. Introduction

Retrieval-augmented generation conditions a reader model on externally retrieved evidence, improving access to information that is absent from or unreliable in model parameters \citep{Lewis2020RAG,Karpukhin2020DPR}. Architectures such as Fusion-in-Decoder demonstrate that multiple passages can be integrated effectively, but the resulting input length increases inference cost and creates competition among evidence spans \citep{Izacard2021FiD}. Prompt compression addresses this burden by pruning, extracting, or rewriting retrieved context before it reaches the reader. Existing evaluations commonly describe this intervention through a requested compression ratio, latency reduction, and downstream QA accuracy. Scientifically meaningful cross-method comparison, however, requires measuring the evidence budget actually presented to the reader after compression and tokenization.

The central measurement problem is that a nominal ratio is an instruction to a compressor rather than an observation of its output. Two compressors receiving the same nominal budget can produce different token counts because of rounding, boundary selection, rewriting, tokenization, and preservation of prompt scaffolding. The discrepancy is especially consequential when an extractive method retains original lexical evidence while an abstractive method paraphrases or consolidates that evidence. A QA regression can therefore reflect reduced evidence exposure, altered wording, or both, while nominal ratio alone cannot distinguish these mechanisms. Compressor-native saliency scores offer another potential predictor, but their scales and meanings need not be comparable across compressor families.

Current prompt-compression methods provide strong evidence that substantial input reduction can coexist with useful downstream performance. LLMLingua applies budgeted token-level pruning, Selective Context removes relatively uninformative content, and LongLLMLingua adapts compression to long-context retrieval settings \citep{Jiang2023LLMLingua,Li2023SelectiveContext,Jiang2024LongLLMLingua}. LLMLingua-2 and RECOMP extend this space through task-agnostic compression and retrieval-conditioned selective augmentation \citep{Pan2024LLMLingua2,Xu2024RECOMP}. These methods differ not only in quality but also in how closely their outputs follow requested budgets, leaving ratio-centric comparisons potentially confounded by realized exposure.

We formulate realized token retention as a reader-facing control variable and evaluate its ability to predict paired QA regressions. Each compressed condition is compared with its uncompressed counterpart, while nominal retention, realized retention, compressor identity, and available native saliency are treated as distinct predictors. A locked cohort and fixed folds support out-of-fold comparison, and the recorded analysis registry contains 54 model specifications. The current evidence establishes this design and its provenance but does not establish the central predictive result because required analysis inputs were absent. The contributions are: (1) an exact token-level definition of realized retention, (2) a paired and fold-locked framework for comparing nominal, realized, and saliency-based predictors, and (3) an explicit evidence audit showing that 1,277 displayed fold assignments and a 54-specification registry do not substitute for completed regression outputs.

## 2. Related Work

Budgeted prompt pruning treats compression as the selection of a smaller textual input under an inference constraint. \citet{Jiang2023LLMLingua} introduced token-level prompt compression guided by language-model perplexity, while \citet{Li2023SelectiveContext} demonstrated that relatively simple informativeness-based pruning can reduce context length. \citet{Jiang2024LongLLMLingua} incorporated retrieval reordering and question-aware compression for long-context tasks, and \citet{Pan2024LLMLingua2} pursued faithful task-agnostic compression through data distillation. RECOMP further connected compression with selective retrieval augmentation by learning both extractive and abstractive compressors \citep{Xu2024RECOMP}. The present study differs from these method-development papers by treating reader-token exposure as the target measurement and asking whether it predicts regressions across compressor families.

A second research line replaces discarded text with learned compact representations. Gist tokens encode prompt information into a small learned token set \citep{Mu2023Gist}, while AutoCompressor recursively summarizes long contexts into model-consumable representations \citep{Chevalier2023AutoCompressor}. In-context autoencoding similarly maps extensive context into compact memory slots \citep{Ge2024ICAE}, and Compressive Transformers preserve older sequence information through compressed memory \citep{Rae2020Compressive}. These approaches can change both representational capacity and the meaning of a “retained token,” making direct comparison with extractive pruning difficult. Our scope remains textual prompt compression reaching a QA reader, with native saliency retained as a method-specific comparator rather than treated as a universally calibrated quantity.

Retrieval-augmented QA provides the downstream setting in which compression errors become observable answer regressions. Foundational RAG and dense passage retrieval work established the value of non-parametric evidence for knowledge-intensive generation \citep{Lewis2020RAG,Karpukhin2020DPR}, while Fusion-in-Decoder showed how readers can aggregate many retrieved passages \citep{Izacard2021FiD}. Self-RAG later integrated retrieval and self-critique into the generation process \citep{Asai2024SelfRAG}. Long-context evaluations nevertheless show that models do not use evidence uniformly across input positions, even when nominal context capacity is sufficient \citep{Liu2024LostMiddle}. Our work complements these studies by measuring the evidence exposure of every compressed reader input and relating it to paired outcome deterioration rather than treating input length as a condition-level label.

## 3. Method

### 3.1 Realized Retention and QA Regression

The observational unit is a question–compressor–budget condition paired with an uncompressed reader condition for the same question. For row \(i\), let \(O_i>0\) denote the token count of the uncompressed evidence span and \(K_i\) the corresponding post-compression count, both computed with the tokenizer used by the reader. Let \(a_i\) denote the requested retained fraction after normalizing compressor-specific ratio conventions. Realized retention \(r_i\), realized compression \(c_i\), and budget deviation \(d_i\) are

\[
r_i=\frac{K_i}{O_i}, \qquad c_i=1-r_i, \qquad d_i=r_i-a_i.
\]

For a QA score oriented so that larger values are better, the paired change is \(\Delta_i=Y_i^{\mathrm{comp}}-Y_i^{\mathrm{full}}\), and the regression indicator is \(L_i=\mathbb{1}(\Delta_i<0)\). Binary correctness makes \(L_i\) equivalent to a transition from a correct uncompressed answer to an incorrect compressed answer, while score-valued metrics retain the magnitude \(\Delta_i\) as a secondary outcome. Fixed instructions and question text are audited separately so that lost prompt scaffolding is not misclassified as evidence compression. Counting after final prompt construction is essential because pre-tokenization character or word ratios do not equal the reader-facing budget.

### 3.2 Predictive Models and Comparisons

The primary comparison separates a compressor-only reference model, a nominal-retention model, a realized-retention model, a saliency model where native scores exist, and a combined model. A general mixed-effects specification is

\[
\operatorname{logit}\Pr(L_i=1)
 =\beta_0+f(r_i)+\beta_a a_i+\beta_s\widetilde{s}_i
 +\alpha_{\mathrm{compressor}(i)}+u_{\mathrm{question}(i)},
\]

where \(f(\cdot)\) is linear in the primary analysis and may use a low-complexity nonlinear sensitivity specification, \(\widetilde{s}_i\) is a training-fold-standardized native saliency summary, and \(u_{\mathrm{question}(i)}\) accounts for repeated conditions. Grouping every condition for a question within one fold prevents question-level leakage. The recorded artifact `model_specifications_54.csv` indicates 54 specifications, but the compact record does not expose their individual formulas, so no unverified mapping from those specifications to particular covariate combinations is asserted. The primary predictive contrast uses out-of-fold log loss,

\[
G_{R,N}=\ell_{\mathrm{OOF}}(M_N)-\ell_{\mathrm{OOF}}(M_R),
\]

for which \(G_{R,N}>0\) indicates lower predictive loss for realized retention than for nominal retention. Calibration intercepts and slopes, discrimination, and paired score differences provide secondary evidence following established prediction-model guidance \citep{Harrell1996Prediction,Steyerberg2010Prediction,VanCalster2019Calibration}. The record specifies no non-inferiority margin for the comparison with saliency, so it cannot support a formal claim that realized retention performs “at least as well” as saliency.

### 3.3 Cohort Locking and Provenance Controls

The analysis boundary is defined by the locked cohort, identifier split manifest, authoritative data-model specification, artifact crosswalk, prompt audit, and recorded checksums. The authoritative lineage identifier is `fixed-hash-sha256:9d07ec5853ce08999d7c7a5f5a11bf0374bb1cd0c9e2843eb9515ac578557272`. An admissible analysis requires one-to-one identifier alignment among corrected reader rows, token accounting, reader outcomes, and prompt-survival records under this lineage. Missing token or survival records are not imputed because doing so would reconstruct the central exposure from assumptions rather than measurements. The current downstream stage fails this admissibility condition because several required inputs were not materialized. The record reports no raw scanner-alert total, deduplicated code-location count, root-cause-family count, sampled or plausible finding count, or replay-validated finding count. Execution statuses are consequently treated as provenance metadata rather than evidence of repair efficacy or scientific validity.

## 4. Experiments

### 4.1 Setup

The recorded experiment begins from `locked_cohort.csv` and an identifier-level split manifest produced by the completed provenance stage. Four displayed analysis-fold counts are 326 for fold 0, 327 for fold 1, 294 for fold 2, and 330 for fold 3. These displayed entries sum to 1,277 and have a maximum-to-minimum spread of 36, but the ellipsis following fold 3 prevents treating 1,277 as the complete sample size. The model registry filename records 54 specifications under the authoritative lineage. The compact record does not identify the QA dataset, reader model, compressor roster, nominal budgets, tokenizer, hardware, random seeds, or answer metric, so no dataset- or implementation-specific claim is defensible. The conceptual baselines are the compressor-only, nominal-retention, realized-retention, saliency, and combined predictors defined above. Experimental reporting is therefore restricted to cohort provenance and execution completeness rather than presented as a finished benchmark.

### 4.2 Main Results

The first supported result is that the initial provenance stage completed and produced at least eight visible named artifacts, including the locked cohort, split manifest, prompt audit, data-model specification, model registry, crosswalk, checksum file, and research seed. Seven of these artifacts have fully displayed SHA-256 checksums in the compact record. The second supported result is the partial fold distribution: counts of 326, 327, 294, and 330 establish 1,277 visible assignments across folds 0–3. The third result is an execution failure at the regression boundary: the explicit error names at least `corrected_reader_rows.csv`, `token_accounting.csv`, and `prompt_survival_audit.csv` as absent prompt-corrected inputs. Although the detailed wrapper labels the downstream stage successful and the preceding stage also carries a success status, the run summary marks the downstream stage failed and its payload contains an error rather than estimates. The explicit error and failed summary take precedence over wrapper-level completion metadata. No coefficient, effect size, confidence interval, log-loss contrast, calibration statistic, \(p\)-value, or saliency comparison is reported, so the central predictive hypothesis remains untested in the supplied evidence.

### 4.3 Analysis

The available record supports an operational failure analysis but not a substantive mechanism analysis of QA regressions. The immediate failure mechanism is a broken handoff between the nominally completed prompt-correction stage and the regression stage, specifically at corrected reader rows, token accounting, and prompt-survival data. Their absence prevents calculation of \(r_i\), \(d_i\), prompt-preservation indicators, and paired reader outcomes under a shared row identifier. Consequently, ablations comparing nominal-only, realized-only, saliency-only, and combined models remain uncomputed, as do compressor interactions and nonlinear retention effects. The relatively narrow 36-row spread among the four displayed folds does not validate identifier joins, outcome balance, or complete cohort coverage. No raw-versus-deduplicated repair counts or replay-validated findings are present, and absence of such counts is not evidence of zero defects. A final result figure is defensible only after complete outputs exist; its publication design consists of a colorblind-safe realized-versus-nominal retention panel, paired out-of-fold score contrasts with confidence intervals, and calibration curves that remain legible in grayscale.

## 5. Discussion

Practically, realized retention remains a well-defined and relevant control variable, but the present record does not demonstrate that it predicts QA regressions better than nominal ratio. Measuring the final reader-token budget separates the compressor’s requested target from the exposure delivered to the reader. This distinction allows comparisons to control for budget deviations before attributing accuracy differences to superior evidence selection or rewriting. It also prevents a compressor from appearing favorable merely because it retains more tokens than another method assigned the same nominal ratio. Until the registered models produce out-of-fold estimates, no compressor choice or retention threshold follows from these results.

The most consequential limitation is the conflict between execution labels and materialized evidence. A stage marked successful did not provide at least three named files required by its dependent regression analysis, while the downstream detailed wrapper also reported success despite returning an error. The four displayed folds are moderately balanced, but the truncated count listing leaves the complete cohort size unknown. More fundamentally, the record omits dataset identity, reader architecture, compressor conditions, tokenizer, metric definition, and the contents of the 54 model specifications. These omissions prevent evaluation of generalizability, statistical power, calibration, and whether the saliency comparison is commensurate across methods.

The broader implication is that prompt-compression evaluation benefits from treating evidence exposure as a measured variable rather than a configuration label. This framing parallels prediction-model research, in which discrimination alone is insufficient without calibration and transparent validation \citep{Steyerberg2010Prediction,VanCalster2019Calibration}. Reader-facing accounting also separates two mechanisms that ratio-centric studies conflate: the quantity of retained evidence and the linguistic transformation applied to that evidence. A common token-accounting schema can support cross-method analyses spanning extractive pruning, abstractive compression, and learned representations, provided their units are reported explicitly. Cross-dataset replication, tokenizer sensitivity, position-aware survival analysis, and decomposition of lexical alteration from token reduction form the natural continuation after the locked analysis is successfully executed.

## 6. Conclusion

We formulate realized token retention as an exact reader-facing exposure variable for predicting regressions in retrieval-augmented QA under prompt compression. The framework combines paired uncompressed controls, nominal-budget deviations, compressor-native saliency, grouped out-of-fold evaluation, and fixed artifact lineage. The supplied record verifies a 54-specification registry and 1,277 assignments across four displayed folds, but it does not verify any predictive advantage because at least three required analysis inputs were absent. The central empirical claim therefore remains unresolved, and no effect size, uncertainty interval, or compressor ranking is defensible. Empirical completion begins with materializing and checksum-validating the corrected reader rows, token accounting, and prompt-survival audit, followed by execution of the locked specifications and transparent reporting of calibration, predictive loss, and paired uncertainty.

## References

**Asai2024SelfRAG.** Asai, Akari, Zeqiu Wu, Yizhong Wang, Avirup Sil, and Hannaneh Hajishirzi. 2024. “Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection.” *International Conference on Learning Representations (ICLR)*.

**Chevalier2023AutoCompressor.** Chevalier, Alexis, Alexander Wettig, Anirudh Ajith, and Danqi Chen. 2023. “Adapting Language Models to Compress Contexts.” *Proceedings of EMNLP*.

**Ge2024ICAE.** Ge, Tao, Jing Hu, Lei Wang, Xun Wang, Si-Qing Chen, and Furu Wei. 2024. “In-Context Autoencoder for Context Compression in a Large Language Model.” *International Conference on Learning Representations (ICLR)*.

**Harrell1996Prediction.** Harrell, Frank E., Kerry L. Lee, and Daniel B. Mark. 1996. “Multivariable Prognostic Models: Issues in Developing Models, Evaluating Assumptions and Adequacy, and Measuring and Reducing Errors.” *Statistics in Medicine* 15(4): 361–387.

**Izacard2021FiD.** Izacard, Gautier, and Edouard Grave. 2021. “Leveraging Passage Retrieval with Generative Models for Open Domain Question Answering.” *Proceedings of EACL*.

**Jiang2023LLMLingua.** Jiang, Huiqiang, Qianhui Wu, Chin-Yew Lin, Yuqing Yang, and Lili Qiu. 2023. “LLMLingua: Compressing Prompts for Accelerated Inference of Large Language Models.” *Proceedings of EMNLP*.

**Jiang2024LongLLMLingua.** Jiang, Huiqiang, Qianhui Wu, Chin-Yew Lin, Yuqing Yang, and Lili Qiu. 2024. “LongLLMLingua: Accelerating and Enhancing LLMs in Long Context Scenarios via Prompt Compression.” *Proceedings of ACL*.

**Karpukhin2020DPR.** Karpukhin, Vladimir, Barlas Oğuz, Sewon Min, Patrick Lewis, Ledell Wu, Sergey Edunov, Danqi Chen, and Wen-tau Yih. 2020. “Dense Passage Retrieval for Open-Domain Question Answering.” *Proceedings of EMNLP*.

**Lewis2020RAG.** Lewis, Patrick, Ethan Perez, Aleksandra Piktus, Fabio Petroni, Vladimir Karpukhin, Naman Goyal, Heinrich Küttler, et al. 2020. “Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.” *Advances in Neural Information Processing Systems 33*.

**Li2023SelectiveContext.** Li, Yucheng, Bo Dong, Chenghua Lin, and Frank Guerin. 2023. “Compressing Context to Enhance Inference Efficiency of Large Language Models.” *Proceedings of EMNLP*.

**Liu2024LostMiddle.** Liu, Nelson F., Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, Fabio Petroni, and Percy Liang. 2024. “Lost in the Middle: How Language Models Use Long Contexts.” *Transactions of the Association for Computational Linguistics* 12.

**Mu2023Gist.** Mu, Jesse, Xiang Lisa Li, and Noah Goodman. 2023. “Learning to Compress Prompts with Gist Tokens.” *Advances in Neural Information Processing Systems 36*.

**Pan2024LLMLingua2.** Pan, Zhuoshi, Qianhui Wu, Huiqiang Jiang, Menglin Xia, Xufang Luo, Jue Zhang, Qingwei Lin, et al. 2024. “LLMLingua-2: Data Distillation for Efficient and Faithful Task-Agnostic Prompt Compression.” *Findings of ACL*.

**Rae2020Compressive.** Rae, Jack W., Anna Potapenko, Siddhant M. Jayakumar, Chloe Hillier, and Timothy P. Lillicrap. 2020. “Compressive Transformers for Long-Range Sequence Modelling.” *International Conference on Learning Representations (ICLR)*.

**Steyerberg2010Prediction.** Steyerberg, Ewout W., Andrew J. Vickers, Nancy R. Cook, Thomas Gerds, Mithat Gonen, Nancy Obuchowski, Michael J. Pencina, and Michael W. Kattan. 2010. “Assessing the Performance of Prediction Models: A Framework for Traditional and Novel Measures.” *Epidemiology* 21(1): 128–138.

**VanCalster2019Calibration.** Van Calster, Ben, David J. McLernon, Maarten van Smeden, Laure Wynants, and Ewout W. Steyerberg. 2019. “Calibration: The Achilles Heel of Predictive Analytics.” *BMC Medicine* 17: 230.

**Xu2024RECOMP.** Xu, Fangyuan, Weijia Shi, and Eunsol Choi. 2024. “RECOMP: Improving Retrieval-Augmented LMs with Compression and Selective Augmentation.” *International Conference on Learning Representations (ICLR)*.