# 七篇论文研究补强组合计划（2026-08-20）

## 1. 目标与边界

本计划面向下列七篇现有论文及其上游研究项目：

| paper_id | 简称 | ARA 上游项目 |
|---|---|---|
| `20260524severification0001` | accepted-answer risk | `projects/conformal-ttc-risk-control-20260521` |
| `20260414aiuncertainty0002` | finite-sample threshold | `projects/entropy-threshold-calibration-20260414` |
| `20260419airesearch0001` | mechanism-filtered failure retrieval | `projects/broadscreen-20260419-01-seed-bank-guided-idea-generation-from-failed-exp` |
| `20260514csblockchain0002` | DeFi provenance repair | `projects/blockchain-incident-readiness-20260514` |
| `20260419aiuncertainty0008` | missingness-conditional calibration | `projects/umbrellascreen-20260419-02-reliability-failure-modes-in-tabular-uncertainty` |
| `20260305aillm0002` | prompt compression | `projects/prompt-compression-tradeoffs` |
| `20260419airesearch0004` | failure-aware research triage | `projects/umbrellascreen-20260419-01-automated-research-pipeline-methodology-using-fa` |

目标是把每个仍成立的研究命题推进到具备“二区可审、一区可冲”的证据强度，而不是保证期刊分区或保证录用。分区会随年份、学科口径和期刊变化；最终目标期刊必须在形成基本新稿后，依据当年的官方范围、分区、费用和格式重新核验。

本轮不把七篇原稿直接做增量润色。六篇需要实质性新研究；accepted-answer risk 可以保留当前稿的审计主线，但仍需新模型、新样本和前瞻复现。

## 2. 仓库职责

### 2.1 ARA：研究与证据生产

`/home/biostar/work/projects/ara` 保存：

- 新研究问题和预注册协议；
- 数据清单、下载脚本和不可变 split manifest；
- 实验、模拟、证明草稿和统计分析代码；
- 运行日志、环境锁、逐行结果的本地位置说明；
- 冻结的 result/evidence bundle 及其 commit、路径和 SHA-256。

七个旧项目中的 `writing/paper/` 只作历史来源，不再作为权威正文修改。

### 2.2 ARA Paper Writing：权威论文与发布

`/home/biostar/work/projects/ara-paper-writing` 保存：

- `registry/papers/<paper_id>.yaml`；
- `papers/<paper_id>/evidence/claim_evidence_map.md`；
- canonical `manuscript/main.tex` 和 `main.pdf`；
- 独立审稿、质量门禁、目标期刊格式；
- Zenodo、预印本和 Manage handoff。

任何新结果必须先在 ARA 冻结为证据包，再按 commit、相对路径和哈希登记；不得手工复制未冻结结果到正文，也不得回写或改造旧 evidence bundle。

## 3. 统一质量标准

每篇进入正式写作前必须同时满足以下条件。

### 3.1 贡献标准

至少满足以下一项，并且不得只靠扩大相同实验网格：

1. 新方法或新定理，并有明确优于最近邻工作的理论或实证理由；
2. 新的、可复用的公开 benchmark/dataset，并揭示此前无法检验的问题；
3. 严格预注册的大规模负结果或机制审计，足以改变领域实践；
4. 新的系统测量结论，并证明常用评价指标会导致决策反转。

冲一区需要在上述基础上再具备至少一项：理论保证、跨域泛化、公开基准的社区价值、明显优于强基线，或能够改变常见评估协议的稳健机制发现。

### 3.2 实验标准

- 先冻结 primary hypothesis、primary metric、confirmatory split 和停止规则；
- 训练、调参和消融只使用 development 数据，confirmatory test 只解锁一次；
- 所有可比较方法使用相同数据、模型输出、预算和随机种子；
- 至少报告效应量、95% 区间和逐样本/逐任务配对分析，不只报告均值或 p 值；
- 多个 primary comparisons 使用 Holm 或预先限定比较族；
- 数据集、模型、任务或 protocol 是自然聚类单位时，使用 cluster bootstrap、分层 bootstrap 或相应混合效应模型；
- 报告失败、缺失、排除和 API/model-version drift，不以静默过滤得到完整表格；
- 所有 headline 图表必须可由一个冻结命令从证据包重建；
- 负结果保留，不因不显著而更换 primary endpoint。

### 3.3 文章进入门禁的最低条件

- 完成独立近期文献优先权审计；
- 所有中心 claim 均映射到冻结证据或可核验文献；
- 通过 bundle、style、support、引用和 clean-build 检查；
- 在新鲜独立上下文完成最终审稿；
- 满足 `ara-paper-writing` 当前的分数和 CAS Zone 1 模拟决定门槛；
- 质量门禁通过后才可选择正式 Zenodo 发布和 Manage handoff。

## 4. 组合优先级

| 优先级 | 论文 | 研究成功机会 | 主要成本 | 当前策略 |
|---|---|---:|---|---|
| P0 | accepted-answer risk | 中高 | 模型推理/API与人工标签 | 保留当前稿主线，补跨模型前瞻证据 |
| P0 | finite-sample threshold | 取决于理论突破 | 理论、CPU 模拟 | 三周理论门槛，过关后全量推进 |
| P1 | missingness calibration | 中 | CPU/轻量 GPU | 用真实缺失与受控机制完全重做 |
| P1 | prompt compression | 中 | 单卡推理 | 重建为端到端成本测量 benchmark |
| P1 | DeFi provenance repair | 中 | 数据工程、人工核对、replay 基础设施 | 合并近邻稿，建设更大 benchmark |
| P2 | failure retrieval | 中但成本高 | 语料、双人标注、LLM/人工评价 | 先做 corpus feasibility gate |
| P2 | research triage | 当前偏低 | 长期真实 outcome 数据 | 先前瞻采集，样本不足不写论文 |

P0/P1 不表示必然发表，只表示优先投入。P2 只有在数据门槛满足后才进入大规模实验。

## 5. 分篇研究计划

## 5.1 Accepted-answer risk

### 中心问题

异质任务队列中，verifier-assisted selective acceptance 的风险改善究竟来自域间路由，还是来自域内更好的候选选择和接受排序？能否在新模型、新样本和前瞻协议下实现非零覆盖且满足预注册风险上限？

### 必须形成的贡献

- 一个显式分解 total gain = domain-allocation gain + within-domain ranking gain 的评估协议；
- 至少一个可部署的 domain-aware routing/acceptance policy；
- 前瞻独立面板上的风险上界和非零覆盖结果，或一个规模足够的稳定负结果；
- 证明 global matched-coverage baseline 为什么不足，并给出 domain-matched、same-selector、specialist-tool 三类强基线。

### 实验设计

1. **任务域**：数学、事实问答、代码、科学推理、结构化信息抽取，至少五域。
2. **模型**：保留现有三个 hosted model；新增至少三个不同模型族，优先选择本机可运行的 1B--7B 量化开放模型。Hosted model 是否执行取决于可用 API 预算，不能以缓存结果冒充新调用。
3. **样本**：每域至少 300 个独立 item；开发/确认/前瞻三段分离。最终样本量在 pilot 后用风险上界精度而非任意整数确认。
4. **动作**：direct、deliberate/self-consistency、domain specialist/tool；代码使用执行测试，数学使用符号或数值检查但不得把工具检查等同于普遍正确证明。
5. **基线**：global score top-k、domain-matched top-k、same-selector top-k、domain router、oracle-domain upper bound、成本匹配 specialist policy。
6. **指标**：accepted risk、coverage、risk upper confidence bound、normalized cost、domain-conditional risk/coverage、最差域风险、跨模型 transfer。
7. **统计**：item-level paired bootstrap；model×domain cell clustered sensitivity；预注册 target-risk operating point；前瞻面板只运行一次。

### Go/No-Go

- **Go-Q2**：至少一个前瞻 operating point 非零覆盖，风险上界达标，并且结论在两个以上模型族成立；或形成大规模、预注册且可复用的稳定负结果。
- **Go-Q1**：在上述基础上出现稳定的域内改进，或形成能够迁移到未见 model×domain cell 的校准/路由方法。
- **Stop**：扩大样本后仍只有域间剔除效应，且负结果不能比现稿提供更强的跨模型证据。

## 5.2 Finite-sample threshold selection

### 中心问题

有限 calibration set、ties、类别比例变化和有限总体抽样下，如何选择 selective-risk threshold，在高概率控制风险的同时最小化覆盖损失？

### 必须形成的贡献

- 一个不是 Wilson/Exact/DKW 拼装的明确新程序或新定理；
- exact 或可证明保守的有限样本风险界；
- 对保守性、覆盖损失和最优阈值误差的理论/数值分解；
- 与 RCPS/LTT、DKW、Clopper--Pearson/Beta、bootstrap 和 naive quantile 的公平比较。

### 理论工作包

1. 有放回 i.i.d.、无放回有限池、score ties 三个设置分别写出 estimand 和采样假设。
2. 推导 threshold-indexed accepted error count 的 simultaneous bound；检查 beta-binomial、hypergeometric inversion 或 martingale/e-process 路线。
3. 证明风险有效性，并给出 coverage regret 或保守性上界。
4. 明确 prevalence/covariate shift 下哪些结论失效；如能成立，加入 importance weighting 或 sensitivity set。

### 实证设计

- 合成机制至少六类，包含已知 posterior、heteroscedasticity、ties、label noise 和 prevalence shift；
- calibration size 至少覆盖 25、50、100、250、500、1000；
- 公开二分类数据至少 12 个，模型至少三类；
- 先保存模型预测，阈值方法共享同一预测，避免重复训练造成比较噪声；
- primary endpoint 为风险违反率与 coverage regret，AURC 只作辅助。

### Go/No-Go

- **三周理论门槛**：必须得到一个形式明确、可独立核查、严格区别于现有方法的 theorem/procedure。没有则停止独立论文，不启动全网格。
- **Go-Q2**：保证成立，且在预注册区域比最强有效基线显著降低保守性。
- **Go-Q1**：进一步覆盖 shift/ties/finite-pool，或给出接近最优的 regret 结果。

## 5.3 Mechanism-filtered failure retrieval

### 中心问题

在控制主题相似度和上下文长度后，按失败机制检索真实负面研究记录，能否减少新研究方案重复触发同一失败机制，并提高后续实验成功率？

### 数据建设

1. 从带明确来源的论文附录、issue、实验报告和 benchmark write-up 中收集真实失败记录；低性能样本不能自动称为失败实验。
2. 第一阶段门槛：至少 500 条可用 failure record、150 个独立 research problem、8 个以上领域。
3. 设计机制 taxonomy，但保留多标签、未知和证据不足；每个标签有正反例和决策规则。
4. 至少 25% 记录双人独立标注，报告 agreement；不能以同一 LLM 既生成标签又作为唯一 evaluator。
5. 固定 source-disjoint 和 problem-disjoint test split，避免同一论文或仓库泄漏。

### 实验设计

- 条件：literature-only、random failure、topic-matched failure、mechanism-matched failure、oracle-mechanism upper bound；
- 所有条件匹配 token 数、记录数量和生成预算；
- 检索评价：mechanism relevance、topic relevance、source leakage、diversity；
- 下游评价：失败机制重复率、方案可执行性、实际小实验成功率、修改成本；
- 至少两个生成模型族；盲法人工评价与独立模型评价并行；
- 对一部分 idea 真正执行小规模实验，不能只用 embedding novelty 作为 utility。

### Go/No-Go

- **Corpus gate**：达不到 500/150/8 和双标注门槛则停止，不训练检索器。
- **Go-Q2**：mechanism-matched 相对严格 topic-matched control 显著降低重复失败，且不降低可行性。
- **Go-Q1**：下游真实实验成功率或资源效率也有稳定改进，并公开高质量 benchmark。

## 5.4 DeFi provenance repair and replayability

### 中心问题

公开 DeFi incident benchmark 中，标签、身份连接、artifact completeness 和 executable replay 状态有多大偏差？经过 provenance repair 后，哪些安全结论仍然成立？

### 合并原则

现有 replay grading、readiness rubric、archive-backed replay、failure taxonomy 不再拆成多个独立论文。它们作为同一 benchmark-validity 主稿的 measurement、case study 和 blocker taxonomy。Static-alert filtering/grouping 只有形成独立外部 gold benchmark 时才考虑第二篇论文。

### 数据和 replay 设计

1. 从至少两个独立公开 incident corpus 建立稳定 case identity；目标不少于 150 个 reconciled incidents。
2. 预先定义 canonical key、duplicate rule、chain/block/transaction anchor 和 label provenance。
3. 至少 20% case 双人核对；报告 label-change rate、join failure、missing component 和 agreement。
4. 构造冻结的开发集和外部测试集，规则不能根据测试结果反向修改。
5. 对至少 30 个 EVM-scope case 实现或复核 harness；每次 replay 记录 chain state、provider/archive 假设、依赖版本、assertion 和最新可审计 outcome。
6. 明确分开 not implemented、out of harness scope、archive unavailable、execution divergence、verified success。
7. 与现有大型 DeFi attack/tool artifact 做交叉覆盖和差异审计。

### Primary outcomes

- provenance repair 前后的 label 和结论变化；
- exact join/heuristic join 的误差；
- artifact completeness 与真实 executability 的区别；
- replay success/non-success 的分层原因；
- benchmark 上下游工具评价是否因修复而反转。

### Go/No-Go

- **Data gate**：少于 100 个可复核 case 或少于 20 个有意义 replay attempt，不进入正式写作。
- **Go-Q2**：形成公开、可审计、多来源 benchmark，证明修复会实质改变至少一类既有安全结论。
- **Go-Q1**：达到更大规模、跨链外部验证，并提供可复用 replay tooling 或社区基准。

## 5.5 Missingness-conditional calibration

### 中心问题

当缺失机制和缺失模式影响预测误差时，层次化 missingness-conditional calibration 能否改善总体与最差缺失子群的校准/选择性风险，同时避免小子群过拟合？

### 方法要求

- 用真实 missingness descriptor，而不是全零占位字段；
- 提出层次收缩或 empirical-Bayes conditional calibrator；
- 在局部样本不足时自动退回 global calibrator；
- 明确区分校准改进、ranking 改进和接受比例重新分配。

### 实验设计

1. 至少 12 个表格数据集，其中不少于 4 个含自然缺失；其余数据使用冻结的 MCAR、MAR、MNAR/structured missingness 注入。
2. 缺失率和机制组合预先定义；train/calibration/test 各自独立注入或保持真实时间顺序。
3. 模型至少包括线性、tree boosting、随机森林和一种神经/深度表格模型。
4. 基线包括 global TS/isotonic/beta、pattern-specific unpooled、简单 missingness feature、clustered/hierarchical calibration、multiaccuracy 类方法。
5. 指标包括 NLL/Brier/ECE、最差模式 calibration error、risk-coverage、fixed-coverage selective risk、子群 coverage、平均/最差 utility。
6. 消融 shrinkage、cluster definition、最小样本数、未见 missingness pattern 和分布漂移。

### Go/No-Go

- **Pilot gate**：三个以上数据集确认 descriptor 非退化，且方法相对 global baseline 出现可解释的局部优势，才运行全网格。
- **Go-Q2**：在多数非退化设置改善最差子群且总体性能不明显下降。
- **Go-Q1**：再提供有限样本收缩保证、未见模式泛化或医疗/高风险真实应用验证。

## 5.6 End-to-end prompt compression

### 中心问题

输入压缩率是否会误导系统效率判断？在计入输出扩张、压缩器开销、延迟、显存和质量后，不同任务的最优压缩策略如何变化？

### 必须形成的贡献

- 一个 realized end-to-end cost protocol，而非只比较 input tokens；
- 证明至少一类常用输入压缩排名在端到端成本下发生反转；
- 给出 task/model/budget 条件化的 Pareto frontier 或可执行选择规则。

### 实验设计

1. 至少四种压缩方法：truncation/extractive、LLMLingua 类、query-aware、摘要/生成式压缩；另加 no-compression control。
2. 本机顺序运行 0.5B、1.5B、3B、7B 量化模型；若显存或软件不兼容，按预注册规则降级，不静默换模型。
3. 至少六类任务：短 QA、长 QA、摘要、RAG、多文档事实抽取、长上下文推理。
4. 压缩目标至少四档；所有方法共享原始 prompt 和评测样本。
5. 记录 input/output/total tokens、compressor tokens、wall-clock、峰值显存、energy proxy、任务质量和失败率。
6. 三个独立种子或确定性重复；用 paired interval 比较质量和成本。
7. 测试 compressor 和 target model 同源/异源、短输出/长输出、缓存开启/关闭。

### Go/No-Go

- **Pilot gate**：至少两个任务和两个模型观察到稳定的输出扩张或成本排名反转，才扩到全矩阵。
- **Go-Q2**：形成可复用 benchmark/protocol，结论跨模型成立。
- **Go-Q1**：进一步提出预算选择算法，并在未见任务上优于静态压缩率规则。

## 5.7 Failure-aware research triage

### 中心问题

只使用决策时点可见的信息，能否在不系统性错杀高风险高收益项目的前提下，预测 continue/repair/stop 并节约研究预算？

### 数据先行

当前 10 个项目不足以训练或验证三分类策略。第一阶段只建设前瞻 trace dataset，不写新模型结论。

1. 预先定义 decision time、可见 feature、后续 horizon、outcome 和 utility；
2. 标签由未来证据或独立 adjudication 得到，不能由同一早期 review score循环定义；
3. 目标至少 100 个独立项目轨迹，来自多个领域和多个时间批次；至少 30 个 fresh prospective projects；
4. 至少两位独立 adjudicator 处理有争议 outcome；
5. 特征严格截断在 decision time，自动扫描 post-decision leakage；
6. 保存被停止项目的反事实不确定性，避免只看到继续项目的 outcome。

### 模型与评价

- 强基线：continue-all、score threshold、blocker rule、uncertainty-band escalation、survival/early-stopping rule；
- 方法：calibrated ordinal/multinomial model、survival model、budgeted contextual policy；
- group/time/project-level split，不允许同项目行跨训练测试；
- 指标：macro-F1 只作辅助，primary 为预注册 utility、missed-upside、wasted-effort、最坏域损失和 calibration；
- 进行 policy simulation，但不把 retrospective simulation 称为真实节省。

### Go/No-Go

- **Data gate**：未达到 100 个独立项目或 prospective 子集不足 30 个时，只保留内部治理研究。
- **Go-Q2**：在时间外测试与前瞻项目上优于简单 uncertainty-band rule，且 missed-upside 在预定上限内。
- **Go-Q1**：跨机构/跨系统数据，或有正式的 off-policy/sequential decision 保证。

## 6. 执行波次与日历

计划按一张 RTX 5070 12GB 的约束安排。CPU/理论工作可并行准备，但同一时间只运行一个主要 GPU 网格。

### Phase 0：协议冻结（2026-08-20 至 2026-09-03）

- 对七篇分别完成最新文献矩阵和重叠/优先权审计；
- 为每篇建立 `deepening_20260820` 工作区，不改旧结果；
- 冻结 hypothesis、primary endpoints、split、排除规则、预算和停止条件；
- 建立统一 environment、run ledger、failure ledger 和 artifact manifest；
- 对现有大目录执行只读数据盘点，不复制 24GB 旧项目数据。

### Wave 1：低成本关键门槛（2026-09-04 至 2026-10-15）

- finite-sample threshold：完成三周理论 gate；
- missingness：完成 3 数据集 pilot；
- prompt compression：完成 2 模型×2 任务 pilot；
- accepted-answer risk：完成新协议和开放模型小面板。

到 10 月 15 日做第一次 portfolio kill review。未过 pilot/theory gate 的项目停止，不以更换指标救项目。

### Wave 2：确认性实验（2026-10-16 至 2026-12-31）

- 对 Wave 1 过关项目运行完整矩阵；
- accepted-answer risk 解锁一次 confirmatory test，并准备独立 prospective panel；
- prompt compression 与 missingness 错峰使用 GPU；
- finite-sample threshold 以保存预测复用模型训练，主要运行 CPU 阈值模拟。

### Wave 3：数据重项目（2026-11-01 至 2027-02-28）

- DeFi：先 identity/provenance benchmark，再做 replay subset；
- failure retrieval：先过 corpus gate，再做标注和 generation；
- research triage：只持续前瞻收集，不因论文日程降低样本门槛。

### Wave 4：冻结、写作与独立审稿（2027-01-01 起滚动进行）

每篇只有在自己的 Go 条件满足后才能进入：

1. 冻结 ARA result bundle；
2. 提交上游 commit；
3. 在 `ara-paper-writing` registry 登记 commit/path/hash；
4. 更新 claim--evidence map；
5. 重写 canonical manuscript，不修补旧结论；
6. 选择并核验当年的 Tier 1/Tier 2、费用和模板；
7. 编译、形式检查、独立审稿、返修和质量门禁；
8. 按规则发布支撑材料并 handoff 到 Manage。

## 7. 运行产物规范

每篇的新研究目录建议统一为：

```text
projects/<upstream-project>/exp/deepening_20260820/
  protocol.md
  hypotheses.yaml
  dataset_manifest.json
  split_manifest.json
  environment/
  src/
  runs/
  failures.jsonl
  summaries/
  figures/
  result_bundle/
    manifest.json
    claims.json
    drafting_brief.md
    reproduction/
```

原始数据、模型、checkpoint、缓存和逐行大表不提交 Git；代码、compact manifest、汇总结果、论文使用的图和冻结 bundle 按 ARA 规则处理。任何公开材料在进入 Zenodo 前需再次做输入卫生、身份、许可证和敏感信息检查。

## 8. 组合级决策规则

- 不允许七篇同时进入全文重写；只有通过各自 Go gate 的论文才占用写作资源。
- 不以内部 LLM 自评提升作为研究进展；进展只由新数据、新定理、新实验或更强审计证据定义。
- 区块链近邻稿必须合并，不能用同一 12-case corpus 继续拆稿。
- failure retrieval 和 research triage 的人工/真实数据缺口优先于模型调参；数据 gate 不过即停止。
- 如果两个项目最终回答同一问题，保留证据更强的一篇，另一篇标记 `merge_into` 或作为负结果附录。
- 每六周做一次 portfolio review：继续、缩小、合并或停止；已经失败的 primary hypothesis 不通过换标题继续消耗资源。

## 9. 第一批可执行任务

1. 为七个项目创建只含协议和 manifest 的 `deepening_20260820` 工作区。
2. 完成 finite-sample threshold 的三条候选定理路线比较，选一条进入证明。
3. 给 missingness pilot 选择三个含真实/可控缺失的数据集并验证 descriptor 非退化。
4. 给 prompt compression 固定两个模型、两个任务、四个压缩档和端到端计费函数。
5. 给 accepted-answer risk 冻结五域标签、开放模型清单和 prospective operating point。
6. 对 DeFi 的公开来源和现有 25/12 case 做 identity-only 盘点，不先构造 readiness score。
7. 对 failure retrieval 做 100 条来源严格的 corpus feasibility sample。
8. 从现在开始按预注册字段采集 research-triage prospective traces，旧 10 项目只作 pilot。

第一批任务完成后再估算真实 API、人工标注、RPC/archive 和 GPU 时间成本；在成本未确认前不启动不可控外部调用。
