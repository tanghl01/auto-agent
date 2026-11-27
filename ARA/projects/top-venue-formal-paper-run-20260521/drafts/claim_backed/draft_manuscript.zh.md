# DRAFT: Benchmark artifact boundaries for open-resource AI experiment migration 中文论文初稿

> 本文件是英文 `draft_manuscript.tex` 的中文伴随初稿。它保留 DRAFT 标记、作者决策点、TODO、图表候选和证据边界；中文表述用于审阅、删改和团队讨论，不替代英文正式稿的最终校对。

## 摘要候选

本文描述一个证据绑定的论文草稿生成路径：AIRA 在 `production-open` profile 下执行实验并输出 result bundle，ARA 只读取 manifest、policy trace、provenance、reproduction status 和 claim map 等边界化 artifact，再把允许引用的 claim 组合成带有候选标题、候选摘要、图表备选、编辑批注和作者决策点的论文初稿。

## 译稿范围

- 英文源稿章节数：17
- 允许进入正文的 claim 数：1
- 被阻止或仅可讨论的 claim 数：0
- 候选图表数：6
- 候选参考文献数：22

## 引言

研究自动化系统不仅要能运行实验和生成文本，还必须解释文本中的每一个关键主张从哪里来。如果写作层可以自由读取任意日志、代码或历史状态，那么生成的论文很容易超出实际证据。本初稿采用更窄的接口：领域仓库负责实验，ARA 负责读取经过校验的 result bundle，并在草稿中显式标注哪些内容已经有证据、哪些内容仍需作者选择或补充。

## 系统方法

管线分为四个边界：实验执行边界、bundle 证据边界、claim 检查边界和人工作者决策边界。当前 bundle 记录 profile=`production-open`、network=`true`、external datasets=`true`、GPU=`true`、live model calls=`true`。这些字段会进入草稿正文和图表说明，避免把 fixture、production-local 和 production-open 结果混为一谈。

## 实验与证据

本次 bundle 记录 `2` 个任务：通过 `2` 个、失败 `0` 个、跳过 `0` 个；reproduction status 为 `reproduced`。这些数值在中文稿中只作为 bundle 合同和证据链的描述，不自动扩大为模型质量、数据代表性或科学新颖性的结论。

## 允许引用的 Claim

- `aira-production-runner-c1`：The AIRA production-open runner executed a policy-checked experiment plan with explicit profile gating, resource accounting, failure isolation, and materialized artifacts.（状态：confirmed；复现：reproduced）

## 图表候选

中文稿沿用英文稿的图表候选，供作者选择主图、附录图或删除项：
- `drafts/claim_backed/figures/system_architecture_paperbanana.png`：Architecture candidate A: PaperBanana-generated system view of the AIRA result-bundle boundary consumed by ARA drafting.
- `drafts/claim_backed/figures/experiment_setup_paperbanana.png`：Experiment setup candidate A: PaperBanana-generated execution, validation, and drafting pipeline for the current bundle.
- `drafts/claim_backed/figures/task_status_results.png`：Result figure candidate B: task status counts from the result bundle.
- `drafts/claim_backed/figures/claim_evidence_coverage.png`：Result figure candidate C: allowed claims, blocked claims, and evidence artifact coverage.
- `drafts/claim_backed/figures/artifact_dependency_matrix.png`：Evidence figure candidate D: artifact dependency classes used by the draft claims.
- `drafts/claim_backed/figures/reproduction_boundary.png`：Mechanism figure candidate E: reproduction and release boundary for turning draft claims into final paper claims.

## 作者决策点

- AUTHOR DECISION：选择最终标题、摘要版本和主要贡献角度。
- AUTHOR DECISION：决定保留哪一张系统架构图和哪一组实验结果图。
- TODO：把 fixture 级实验描述替换为真实生产运行中的数据集、模型、硬件、包版本、许可和指标定义。
- TODO：将所有参考文献通过 live reference audit 或人工核查后再进入正式稿。
- OPTION：中文稿可以作为内部讨论稿；正式发表前应按目标会议或期刊语言要求重新校对。

## 参考文献候选

- `peng2011reproducible`：Peng, R. D. 2011. Reproducible research in computational science. Science 334(6060):1226--1227.
- `stodden2010enabling`：Stodden, V. 2010. Enabling reproducible research: open licensing for scientific innovation. International Journal of Communications Law and Policy 13:1--25.
- `sandve2013ten`：Sandve, G. K., Nekrutenko, A., Taylor, J., and Hovig, E. 2013. Ten simple rules for reproducible computational research. PLoS Computational Biology 9(10):e1003285.
- `rule2019ten`：Rule, A., Birmingham, A., Zuniga, C., Altintas, I., Huang, S.-C., Knight, R., Moshiri, N., Nguyen, M. H., Rosenthal, S. B., Perez, F., and Rose, P. W. 2019. Ten simple rules for writing and sharing computational analyses in Jupyter Notebooks. PLoS Computational Biology 15(7):e1007007.
- `wilkinson2016fair`：Wilkinson, M. D. et al. 2016. The FAIR Guiding Principles for scientific data management and stewardship. Scientific Data 3:160018.
- `goble2020fair`：Goble, C., Cohen-Boulakia, S., Soiland-Reyes, S., Garijo, D., Gil, Y., Crusoe, M. R., Peters, K., and Schober, D. 2020. FAIR computational workflows. Data Intelligence 2(1--2):108--121.
- `gil2007workflows`：Gil, Y., Deelman, E., Ellisman, M., Fahringer, T., Fox, G., Gannon, D., Goble, C., Livny, M., Moreau, L., and Myers, J. 2007. Examining the challenges of scientific workflows. Computer 40(12):24--32.
- `moreau2011opm`：Moreau, L. et al. 2011. The Open Provenance Model core specification. Future Generation Computer Systems 27(6):743--756.
- `boettiger2015docker`：Boettiger, C. 2015. An introduction to Docker for reproducible research. ACM SIGOPS Operating Systems Review 49(1):71--79.
- `davison2012automated`：Davison, A. P. 2012. Automated capture of experiment context for easier reproducibility in computational research. Computing in Science and Engineering 14(4):48--56.
- `zaharia2018mlflow`：Zaharia, M., Chen, A., Davidson, A., Ghodsi, A., Hong, S. A., Konwinski, A., Murching, S., Nykodym, T., Ogilvie, P., Parkhe, M., Xie, F., and Zumar, C. 2018. Accelerating the machine learning lifecycle with MLflow. IEEE Data Engineering Bulletin 41(4):39--45.
- `greff2017sacred`：Greff, K., Klein, A., Chovanec, M., Hutter, F., and Schmidhuber, J. 2017. The Sacred infrastructure for computational research. Proceedings of the Python in Science Conference.
- `sculley2015hidden`：Sculley, D. et al. 2015. Hidden technical debt in machine learning systems. Advances in Neural Information Processing Systems 28.
- `mitchell2019modelcards`：Mitchell, M. et al. 2019. Model cards for model reporting. Proceedings of the Conference on Fairness, Accountability, and Transparency.
- `gebru2021datasheets`：Gebru, T. et al. 2021. Datasheets for datasets. Communications of the ACM 64(12):86--92.
- `bender2018datastatements`：Bender, E. M., and Friedman, B. 2018. Data statements for natural language processing. Transactions of the Association for Computational Linguistics 6:587--604.
- `pineau2021improving`：Pineau, J. et al. 2021. Improving reproducibility in machine learning research: a report from the NeurIPS 2019 reproducibility program. Journal of Machine Learning Research 22(164):1--20.
- `collberg2016repeatability`：Collberg, C., and Proebsting, T. A. 2016. Repeatability in computer systems research. Communications of the ACM 59(3):62--69.
- `vanschoren2014openml`：Vanschoren, J., van Rijn, J. N., Bischl, B., and Torgo, L. 2014. OpenML: networked science in machine learning. ACM SIGKDD Explorations Newsletter 15(2):49--60.
- `amershi2019software`：Amershi, S. et al. 2019. Software engineering for machine learning: a case study. Proceedings of the International Conference on Software Engineering: Software Engineering in Practice.
- `henderson2018deep`：Henderson, P., Islam, R., Bachman, P., Pineau, J., Precup, D., and Meger, D. 2018. Deep reinforcement learning that matters. Proceedings of the AAAI Conference on Artificial Intelligence.
- `joelle2019reproducibility`：Dodge, J., Gururangan, S., Card, D., Schwartz, R., and Smith, N. A. 2019. Show your work: improved reporting of experimental results. Proceedings of EMNLP-IJCNLP.

## 英译中说明

本模块在 claim-backed drafting 阶段自动生成中文伴随稿。它不是把参考文献标题和专有名词强行本地化，而是在保留 key、artifact path、profile、bundle 字段和图表文件名的基础上，把正文叙述、编辑意见和作者决策点译写成中文，方便作者审阅和删改。
