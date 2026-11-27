# ARA 保留投稿机会稿件三次复核（2026-07-24）

## 结论

本轮重新检查总台账中全部 **20 篇** `retain_candidate`。复核不把“已经真实投稿”
等同于“值得继续投入”：门户状态只记录客观事实，`submission_screening.disposition`
单独决定是否继续使用 ARA、真实数据、人工标注和算力。

复核后：

- **8 篇继续保留**，立即进入目标为 `7/10 + journal accept + conference weak
  accept` 的 ARA 审稿返修循环；
- **12 篇停止投入**。其中 5 篇未处于真实活动投稿状态，已同步为
  `submission.status=abandoned`；其余 7 篇仍在真实投稿流程中，只保留被动门户
  跟踪，不伪造撤稿、拒稿或录用状态。

判定标准比 2026-07-20 更严格：不仅要求“本机理论上能跑”，还要求现有 idea 和
证据基础有合理机会在至多三轮返修内达到 7 分，并同时得到期刊 `accept` 与会议
`weak_accept` 或更好的独立建议。需要重做整项研究、取得新的主定理、进行大规模
人工真值标注或长时间多模型训练网格的稿件不再保留。

## 继续保留并进入返修循环（8 篇）

| ID | 项目 | 当前分数 | 保留依据 | 本轮首要修复 |
| --- | --- | ---: | --- | --- |
| `20260415aiuncertainty0003` | `entropy-abstention-openml-20260415` | 5 | 179 MB 预测资产已覆盖主要 OpenML 运行，核心问题可通过重算而非重训解决 | 固定 argmax，分离排序/预测变化，补层次统计与强校准基线 |
| `20260506aiuncertainty0009` | `batch20260506-calibration-size-sensitivity` | 5 | 已有 652 案例和 289 MB 逐案例结果，低算力即可完成正确统计单位上的重分析 | dataset-cluster bootstrap、nested LODO、直接 selector 基线、23 个缺失案例敏感性 |
| `20260506aiuncertainty0010` | `batch20260506-selective-interval-ranking` | 4 | 合成、OpenML 和文本模型 logits 已落盘；统计问题本身有价值，现有修复计划主要为 CPU 重算 | 真总体风险覆盖、逐方法不确定性、同条件效率曲线、adaptive-valid comparator |
| `20260506aillm0006` | `batch20260506-compression-density-effects` | 5 | 2.1 GB 逐样本上下文与预测可支持精确测量修复，只需少量本机单卡补跑 | reader 实际 token 计数、grouped uncertainty、未压缩参考、多 cap/压缩器/种子 |
| `20260522mathgraph0002` | `wowii-local-girth-induced-connected-generalization-20260522` | 6 | 主定理、sharpness 与边界情形被评为正确；缺口集中在先验工作和证明可审计性 | 定向 prior-art、补隐含证明步骤、固定 Lean 归档 |
| `20260608mathgraph0006` | `wowii19-formal-paper-20260608` | 6 | 纸面证明正确，两分支结构清晰；无需外部数据或 GPU | 有限性范围、WOWII 19/13 novelty、Lean 依赖与传递公理审计 |
| `20260610mathnumber0001` | `a357513-general-supercongruence-20260610` | 7 | 定理和奇素数分类正确，真实审稿意见也以小修为主；已有达到分数门槛的基础 | 统一 scope、处理 `p=2`、补 prior-art 与可重建形式化说明 |
| `20260706aihealth0001` | `public-shift-conformal-benchmark-v3` | 6（最新 gap report） | 三个公开健康数据集、12 个 shift、重复划分和逐亚组结果已经落盘 | 分类/校准/效率指标、逐类覆盖、signed deviation、有效 weighted conformal 与 nested label budget |

这 8 篇都不需要购买私有数据、组织新的大规模人工标注或使用超出本机
RTX 5070 12 GB 的训练资源。返修可以使用已有结果、公开数据和 CPU/单卡中等预算；
任何新数值仍必须由可追溯脚本生成，不能由写作模型补造。

## 停止投入（12 篇）

| ID | 项目 | 当前分数 | 决定性原因 | 真实投稿状态处理 |
| --- | --- | ---: | --- | --- |
| `20260305aillm0001` | `llm-self-consistency-detection` | 3 | 标签、阈值、指标和实现同时失效；需盲法双人标注、多 K/种子/模型、强基线和新聚合机制，等同重做研究 | 非活动投稿；标记 `abandoned` |
| `20260305aillm0002` | `prompt-compression-tradeoffs` | 3 | 约四分之一调用无法计分；需多任务/多模型全量重跑、统一实现、成本测量和配对推断 | 非活动投稿；标记 `abandoned` |
| `20260309aillm0004` | `lora-rank-study` | 3 | 只有单个恢复切片，六 rank×三数据集×四 shot×多种子主网格基本缺失，且还缺匹配基线 | ICONIP 107 保持 `under_review`，仅跟踪决定 |
| `20260402aillm0005` | `citation-self-verification-20260402` | 4 | 需独立双人标注、外部核验基线、开放检索、多生成/验证模型与算力匹配控制 | 非活动投稿；标记 `abandoned` |
| `20260415aiuncertainty0004` | `selective-margin-thresholds-20260415` | 4 | idea 是现有组件直接组合，差异极小且简单 max-probability 可能更优 | PRICAI 23 保持 `under_review`，仅跟踪决定 |
| `20260416aiuncertainty0005` | `classwise-temperature-openml-20260416` | 3 | 原始置信度在保留切片上同时取得最好 AURC/NLL，中心方法被负面结果否定 | ICONIP 109 保持 `under_review`，仅跟踪决定 |
| `20260416aiuncertainty0006` | `margin-ranking-openml-20260416` | 4 | 没有稳定优势，且单调性审计发现实现有效性风险 | ICONIP 108 保持 `under_review`，仅跟踪决定 |
| `20260419aiuncertainty0008` | `umbrellascreen-20260419-02-reliability-failure-modes-in-tabular-uncertainty` | 3 | missingness 变量全为常数，中心干预未执行；修复会变成全新论文 | PRICAI 25 保持 `under_review`，仅跟踪决定 |
| `20260506aillm0007` | `batch20260506-lora-rank-reversal` | 4 | rank、seed、scaling、更新预算混杂；可信修复需额外骨干和大规模因子训练网格 | Scientific Reports 活动投稿保持 `submitted` |
| `20260506airesearch0005` | `batch20260506-review-boundary-instability` | 4 | 证据版本冲突；需盲法人工验证扰动、独立真值和大量重复 LLM 评审 | IJDSA 活动投稿保持 `submitted` |
| `20260525mathgraph0004` | `wowii-local-neighborhood-independence-58-322-20260525` | 6 | 数学基本正确但贡献过于初等和狭窄；达到 accept 需要新的统一结构定理，EJC 已以读者面不足初筛拒稿 | 非活动投稿；标记 `abandoned` |
| `20260527mathgraph0005` | `wowii-conjecture315-well-total-domination-20260527` | 4 | 核心证明不完整、Lean 不可审计、novelty 未建立；补边界情况仍不足以形成期刊贡献 | 非活动投稿；标记 `abandoned` |

## 门禁与执行规则

本轮 ARA 质量门禁为：

1. 独立目标自评分数 `overall >= 7.0/10`；
2. 会议七档建议至少为 `weak_accept`；
3. 期刊五档建议必须为 `accept`，`minor_revision` 不再视为通过；
4. `scientific_ready` 不得为 false，且评审来源必须满足自动接收资格；
5. 最多三轮返修并进行最终独立复评；失败稿件保留最佳 checkpoint，但标记
   `frozen`，不冒充达到目标。

真实活动投稿的门户状态受保护：返修循环只更新本地未来版本和质量记录，不会把
`submitted`、`under_review` 或 `pending_editor_decision` 自动改写为
`ready_to_submit`、`abandoned` 或任何虚构决定。
