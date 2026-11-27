# ARA 冻结论文投稿可行性二次复核（2026-07-20）

## 结论

本次只复核上一轮质量门禁未通过的 37 篇论文，逐篇检查最终自评、正文结论、现有
实验/证明资产和补证成本。分类标准如下：

- idea 本身无法形成足够贡献、实验已有明确负面结果、必须新增大量真实数据，或所需
  训练/推理明显超过本机单卡预算：`abandon`，同步标记 `submission.status=abandoned`；
- idea 仍有价值，可以使用开放数据和本机 CPU/单卡补齐关键实验：
  `retain_candidate`，继续保持 `submission.status=on_hold`；
- 纯理论论文采用等价标准：核心结果仍有价值，且补全证明、prior-art 核查和 Lean
  验证不需要外部大规模数据或算力，即可保留投稿机会。

最终为 **15 篇保留投稿机会，22 篇放弃投稿**。加上此前已经达到门槛的 Erdős 866
论文，当前 38 篇正式论文为 1 篇可投稿、15 篇待补证、22 篇放弃。

## 保留投稿机会（15 篇）

这些论文尚未达到投稿质量，不能误解为“现在即可投稿”。

| 论文 ID | 项目 | 可行性依据 | 下一项核心证据 |
| --- | --- | --- | --- |
| `20260305aillm0001` | `llm-self-consistency-detection` | TruthfulQA、0.5B/1.1B 模型，单卡可完成 | 盲法标注、留出阈值与同样本强基线 |
| `20260305aillm0002` | `prompt-compression-tradeoffs` | 公开 QA/摘要数据、0.5B 模型，单卡可完成 | 统一压缩网格、逐样本配对统计和成本核算 |
| `20260309aillm0004` | `lora-rank-study` | AG News/Emotion/SST-2 与 DistilBERT，单卡可完成 | 补齐 rank×shot×seed 网格和学习曲线 |
| `20260402aillm0005` | `citation-self-verification-20260402` | 公开科学证据语料与小型开放模型可用 | 独立证据集、双人标注和算力匹配对照 |
| `20260415aiuncertainty0003` | `entropy-abstention-openml-20260415` | OpenML 与表格模型，CPU/单卡可完成 | 冻结任务套件、固定 argmax 和层次分析 |
| `20260506aiuncertainty0009` | `batch20260506-calibration-size-sensitivity` | 已有 652 案例，OpenML 补跑成本低 | 数据集级不确定性、嵌套 LODO 和缺失运行 |
| `20260506aiuncertainty0010` | `batch20260506-selective-interval-ranking` | 合成总体与公开表格数据，主要消耗 CPU | 真总体风险覆盖实验和 adaptive-valid 基线 |
| `20260506aillm0006` | `batch20260506-compression-density-effects` | HotpotQA/TriviaQA 与 FLAN-T5，单卡可完成 | 实际截断输入计数、未压缩参考和多随机种子 |
| `20260506aillm0007` | `batch20260506-lora-rank-reversal` | 小型编码器和公开分类数据，单卡可完成 | 等步数/等算力多 rank 配对实验 |
| `20260522mathgraph0002` | `wowii-local-girth-induced-connected-generalization-20260522` | 主定理和 sharpness 正确，无需 GPU | 定向 prior-art 核查、证明细节和 Lean 归档 |
| `20260525mathgraph0004` | `wowii-local-neighborhood-independence-58-322-20260525` | 显式反例族正确，形式化可在本机修复 | 统一 Lean 映射并核查精确 WOWII 先验结果 |
| `20260527mathgraph0005` | `wowii-conjecture315-well-total-domination-20260527` | pendant-core 策略可行，无需数据/GPU | 补全 K2/核心证明并公开可重建 Lean 源 |
| `20260608mathgraph0006` | `wowii19-formal-paper-20260608` | 纸面证明正确，Lean 可本机复核 | 有限性修正、novelty 核查和传递公理审计 |
| `20260610mathnumber0001` | `a357513-general-supercongruence-20260610` | 定理与奇素数分类正确，无需 GPU | 修正 scope、处理 p=2、核查先验结果 |
| `20260706aihealth0001` | `public-shift-conformal-benchmark-v3` | 三个公开健康数据集，表格流程算力低 | 逐 shift 队列、集合效率和强 shift-aware 基线 |

## 放弃投稿（22 篇）

| 论文 ID | 项目 | 触发类别 | 决定性依据 |
| --- | --- | --- | --- |
| `20260303aiuncertainty0001` | `temperature-diversity` | idea 不可行；超单卡预算 | 模拟器预先写入温度效应；挽救需重做多模型真实生成研究 |
| `20260309aillm0003` | `cot-small-models` | idea 不可行 | 只复现加载失败且疑似 benchmark 误路由，没有有效推理实验 |
| `20260414aiuncertainty0002` | `entropy-threshold-calibration-20260414` | idea 不可行 | 只是经典次序统计现象展示，缺少新方法或新保证 |
| `20260415aiuncertainty0004` | `selective-margin-thresholds-20260415` | idea 不可行；负面结果 | 方法组合直接、差异极小，max-probability 可能更优 |
| `20260416aiuncertainty0005` | `classwise-temperature-openml-20260416` | 负面结果 | 原始置信度同时取得最好 AURC/NLL，classwise 方案总体更差 |
| `20260416aiuncertainty0006` | `margin-ranking-openml-20260416` | 负面结果 | 没有一致优势，且单调性审计暴露实现有效性疑点 |
| `20260416aiuncertainty0007` | `score-normalization-rerun3-20260416` | 负面结果 | normalization 的 selective risk 明确弱于简单基线 |
| `20260419airesearch0001` | `broadscreen-20260419-01-seed-bank-guided-idea-generation-from-failed-exp` | 大量真实数据；大量算力 | 需要规模化失败记忆、研究问题和重复盲法 LLM/人工评审 |
| `20260419airesearch0002` | `broadscreen2-20260419-01-seed-bank-guided-idea-generation-from-failed-exp` | 负面结果 | 结构化失败记忆未改善检索或假设生成 |
| `20260419airesearch0003` | `review-stability-local-self-review-20260419` | 大量真实数据；大量算力 | 中心效应来自单项目/两个阳性，需要跨项目外部真值与重复评审 |
| `20260419airesearch0004` | `umbrellascreen-20260419-01-automated-research-pipeline-methodology-using-fa` | idea 不可行；大量真实数据 | 仅 10 个独立项目，效用计算不成立，无法训练三分类策略 |
| `20260419aiuncertainty0008` | `umbrellascreen-20260419-02-reliability-failure-modes-in-tabular-uncertainty` | 负面结果 | missingness 描述量全为常数，中心干预没有被执行 |
| `20260506airesearch0005` | `batch20260506-review-boundary-instability` | 大量真实数据；大量算力 | 内部轨迹版本冲突，仍需人工扰动验证和大量重复 LLM 评审 |
| `20260513csblockchain0001` | `blockchain-security-pilot` | idea 不可行；大量真实数据 | 12 例仅 1 个 replay-verified，评分和 readiness 高度循环 |
| `20260514csblockchain0002` | `blockchain-incident-readiness-20260514` | idea 不可行；大量真实数据 | 样本连接矛盾，proxy 只有两个阳性且定向依赖结果 |
| `20260514csblockchain0003` | `blockchain-local-alerts-ara-20260514` | idea 不可行；大量真实数据 | 只证明删得多，没有专家真值；多条规则语义不安全 |
| `20260514csblockchain0004` | `blockchain-local-readiness-ara-20260514` | 负面结果；大量真实数据 | 分数不优于“是否有测试”的简单基线，样本仅 12 例 |
| `20260514csblockchain0005` | `blockchain-local-replay-ara-20260514` | 大量真实数据 | 中心结论只有三次 replay，需归档节点和逐案人工取证 |
| `20260514csblockchain0006` | `blockchain-replay-verification-20260514` | idea 不可行；大量真实数据 | gold action 与 taxonomy 同构且标注协议矛盾 |
| `20260514csblockchain0007` | `blockchain-static-alert-grouping-20260514` | 负面结果；大量真实数据 | 完美结果来自标签泄漏，去泄漏后显著弱于简单基线 |
| `20260524severification0001` | `conformal-ttc-risk-control-20260521` | 负面结果；大量真实数据 | 领域匹配后改善消失，简单 top-k 错误相同且成本更低 |
| `20260525mathgraph0003` | `wowii-induced-bipartite-13-17-20260525` | idea 不可行 | 两条界已解决，fixed-vertex 数值结论是既有结果直接推论 |

## 管理规则

- `abandoned` 是投稿追踪终态；除非以后出现完全不同的新命题和新证据，否则不再开启返修轮次。
- `retain_candidate` 不是可投稿状态。只有完成 `next_evidence`、重新执行独立质量门禁并达到
  分数与审稿建议双重门槛后，才能改为 `ready_to_submit`。
- 原有论文、PDF、实验、证明和 LLM 评审记录全部保留，不因放弃投稿而删除。
- 逐篇机器可读依据保存在 `paper_inventory/config.json` 的 `submission_screening` 字段中。
