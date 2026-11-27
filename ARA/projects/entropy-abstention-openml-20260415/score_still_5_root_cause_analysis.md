# entropy-abstention-openml-20260415：补实验后仍停留在 5 分的原因分析

## 结论摘要

这篇论文在最近一轮内部自评中仍然维持 **5 分**，核心原因不是“没有补实验”，而是：

1. **这轮补的实验没有击中决定升到 6 分的主 blocker**；
2. **新实验本身没有把核心主张变强，反而进一步显示主效应很小**；
3. **新增实验产物没有充分转化为 manuscript 中 reviewer 真正关心的论证**；
4. **reviewer 之前持续指出的高优先级问题（多 seed / repeated split、更强 baseline、方法细节、benchmark scope）仍未被系统性解决**。

从系统角度看，这是一个 **revision planner 任务选择偏移** 的问题：ARA 优先做了“低成本、短时间、可复用现有产物”的补充分析，但没有优先做最能提高 reviewer 信念的证据补充。

---

## 关键证据来源

本分析主要基于以下文件：

### 内部自评结果
- `review_batches/20260417_201126/review_scores_summary.json`
- `review_batches/20260417_201126/entropy-abstention-openml-20260415/review.json`
- `review_batches/20260418_125357/review_scores_summary.json`
- `review_batches/20260418_125357/entropy-abstention-openml-20260415/review.json`
- `review_batches/20260418_161000_entropy_only/review_scores_summary.json`
- `review_batches/20260418_161000_entropy_only/entropy-abstention-openml-20260415/review.json`

### revision 规划与执行产物
- `writing/revisions/pre_revision_review_20260416.json`
- `writing/revisions/round_1/target_self_review.json`
- `writing/revisions/round_1/action_plan.json`
- `writing/revisions/round_1/remediation_proposal.md`
- `writing/revisions/status.json`

### 新补实验产物
- `exp/rev01_task_01/results.json`
- `exp/rev01_task_02/results.json`
- `exp/rev01_task_03/results.json`
- `exp/rev01_task_03/final_statistical_tests.csv`

### 当前论文稿件
- `writing/paper/main.tex`
- `writing/paper/sections/method.tex`
- `writing/paper/sections/experiments.tex`
- `writing/paper/sections/discussion.tex`
- `writing/paper/sections/conclusion.tex`

---

## 分数时间线

### 2026-04-17 20:27 左右
来自：`review_batches/20260417_201126/...`

- overall = **5**
- soundness = 4
- significance = 5
- novelty = 4
- 核心 blocker：
  - 机制主张缺乏足够支撑；
  - 证据不够 robust；
  - 看起来依赖有限 split / seed；
  - baseline 不足。

### 2026-04-18 13:00 左右
来自：`review_batches/20260418_125357/...`

- overall = **5**
- soundness = 5
- clarity = 8
- 核心 blocker 更新为：
  - calibration-versus-ranking 的机制结论仍不够稳；
  - 主要 selective-performance 证据仍弱；
  - 机制测试仍是 heuristic；
  - 仍缺更强 baseline 和更强 robustness 分析。

### 2026-04-18 16:11 左右（最新）
来自：`review_batches/20260418_161000_entropy_only/...`

- overall = **5**
- soundness = 5
- clarity = 7
- significance = 4
- novelty = 3
- 最新 blocker：
  - 证据不足以支撑 paper 的 general claims；
  - benchmark scope 仍有限；
  - calibration implementation 对某些模型说明仍不足；
  - evaluation 仍缺 repeated runs、更强 baseline、以及更合适的 selective-analysis reporting。

**结论：最新 5 分并不是偶然波动，而是 reviewer 的核心担忧在多轮评审中持续稳定存在。**

---

## 这轮 revision 实际补了什么

从 revision 产物和新增实验文件看，这次主要补了三类内容：

### 1. 机制分析补强
来自：`exp/rev01_task_02/results.json`

主要新增：
- fixed-ranking 分析
- threshold sensitivity 分析
- calibration-only / ranking-driven 风格的机制诊断
- `fixed_ranking_variant_summary.csv`
- `threshold_sensitivity.csv`
- `per_dataset_summary.csv`

### 2. 汇总统计与图表
来自：`exp/rev01_task_03/results.json`

主要新增：
- per-dataset / per-model 汇总表
- `final_statistical_tests.csv`
- 机制图、任务异质性图、汇总图
- 统计检验与图形化呈现

### 3. 论文文本更新
来自：
- `writing/paper/main.tex`
- `writing/paper/sections/*.tex`

更新后论文更强调：
- calibration 大幅提升 ECE；
- AURC 只小幅提升；
- error AUPRC 改善更明显；
- calibration 不是 selective classification gain 的完整解释。

---

## 为什么补实验后分数还是没上去

## 原因 1：补的是“辅助论证”，不是 reviewer 最想要的“决定性证据”

这一轮 revision 虽然做了新实验，但主要集中在：

- 机制分析补充；
- threshold sensitivity；
- per-dataset / per-model breakdown；
- 图表和统计表的补强。

这些内容能让论文 **更完整、更像一篇完成度更高的稿子**，但 reviewer 反复强调的高优先级问题其实是：

1. **多 random seeds / repeated splits**；
2. **更强 selective-classification baseline**；
3. **非 logit 模型的 calibration 实现解释**；
4. **benchmark representativeness / scope 对齐**。

也就是说，ARA 这轮做的是“补充分析型任务”，而 reviewer 真正在等待的是“改变结论可信度的任务”。

### 系统层面的原因
在 `writing/revisions/round_1/remediation_proposal.md` 中，revision 任务有很强约束：

- 最多 1–3 个任务；
- 总 runtime 不超过 90 分钟；
- 优先复用已有 artifact；
- 不做昂贵训练。

这会使 planner 倾向于选择：

- 低成本分析；
- 现有结果重汇总；
- 新图表；
- 新统计检验；

而不会优先选择：

- repeated-split / multi-seed robustness；
- 更强 baseline 补充；
- 更广 benchmark 扩展；
- 更彻底的方法复现实验。

**因此，这轮任务选择从一开始就偏向“便宜的可做项”，而不是“最可能涨分的关键项”。**

---

## 原因 2：新实验本身并没有把主 claim 变强，反而显示主效应很小

最关键的新增证据来自：

- `exp/rev01_task_03/final_statistical_tests.csv`
- `exp/rev01_task_03/results.json`

### 核心结果
对于 reviewer 最在意的 selective-performance 主张，结果仍然很弱。

#### method_vs_raw, vector_scaling, delta_aurc
- mean delta AURC = **-0.0012201054656149665**
- p-value = **0.8742405288497767**
- Holm 修正后仍不显著

#### method_vs_raw, temperature, delta_aurc
- mean delta AURC = **-0.00043197778275192393**
- p-value = **0.5633411988523375**
- 同样不显著

### 与不确定性范围相比，效应量太小
在 `exp/rev01_task_03/results.json` 中：

对于 vector scaling：
- mean delta AURC = **-0.0012201054656149665**
- ci95_half_width_delta_aurc = **0.002297384302219574**

这意味着：

- 主效应本身比置信区间半宽还小；
- 新实验没有把结论从“可能有点改善”推进到“有稳健 selective gain”；
- 它更像是在说：
  - **ECE 改善是真的**；
  - **error ranking 改善有一定迹象**；
  - **但 AURC / selective risk 的改进小、异质、且统计上不稳。**

### 这对 reviewer 的意义
如果 paper 的核心科学主张是：

> calibration 使 entropy abstention 更可靠，且关键机制可以被识别

那么这些新结果并没有增强这个主张；反而更支持一种更保守的结论：

> calibration 明显改善概率质量，但 selective-risk 提升有限，且机制解释仍不稳固。

这足以让 reviewer 维持 5 分，而不是上调到 6 分。

---

## 原因 3：新实验产物并没有充分进入 manuscript 的主论证

虽然 exp 目录下新增了不少分析产物，但当前论文正文并没有把 reviewer 想看到的那些“稳健性证据”真正写进去。

在当前稿件中可以看到：

### 已经写进去的内容
- 15 个 OpenML 数据集；
- 4 个模型；
- 60/20/20 split；
- ECE 大幅改善；
- AURC 改善很小；
- `p = 0.24` 的 paired AURC 结果；
- error AUPRC 上升；
- calibration 不是完整解释。

### 但明显缺失的内容
我对当前论文全文做了检索，以下关键词基本没有进入正文：

- `Holm`
- `confidence interval`
- `bootstrap`
- `repeated split`
- `multiple random seeds`
- `margin`
- `max probability`
- `E-AURC`
- `normalized selective metric`
- `adaptive calibration error`

这说明：

**即便新增分析文件已经生成，当前 manuscript 仍然没有把这些内容转化为 reviewer 关心的主证据。**

换句话说：

- exp 层面变强了；
- 但 paper 的可见论证结构并没有同步变强；
- reviewer 读到的仍然像是一篇“单次 split、主效应很小、机制分析偏 heuristic”的论文。

---

## 原因 4：方法部分仍然没有彻底解决可复现性和 soundness 问题

当前 `writing/paper/sections/method.tex` 比早期稿件更清楚，但 reviewer 持续质疑的关键点依然没有完全解除：

### 仍然模糊的地方
1. **非 logit 模型如何进行 temperature / vector scaling**
   - 文本中写了 logistic regression / MLP 的 logit 形式；
   - 也提到 random forest / histogram gradient boosting 使用 native score/probability outputs；
   - 但 reviewer 仍然会问：
     - 具体输入 scaling 的是什么？
     - score vector 的定义是什么？
     - 对非 logit 模型是否与 logit 模型可比？

2. **preprocessing / missing / categorical / hyperparameter 细节不足**
   - reviewer 多轮都点到这一点；
   - 当前 method 仍偏高层描述，不够 conference-level reproducibility precision。

3. **ECE / AURC / ties / stats protocol 不够细**
   - 当前 method 里写了 ECE 定义和 AURC 定义；
   - 但 reviewer 还在要求：
     - bins 怎么设；
     - ties 怎么处理；
     - paired test 的单位是什么；
     - 多重比较怎么处理。

### 影响
这类问题直接打在 **soundness** 上。即使实验结果没变，方法解释更严谨有时也能帮助从 5 往 6 走；但当前版本还不足以让 reviewer放心。

---

## 原因 5：benchmark scope 问题根本没有变化

从 `exp/rev01_task_01/results.json` 可以看到，本项目当前选取的数据集仍包括：

- `letter`
- `optdigits`
- `pendigits`
- `mfeat-*`
- `mnist`
- 以及部分更接近经典 OpenML tabular 任务的数据集

这会导致 reviewer 持续提出相同质疑：

> 论文标题和动机强调的是 tabular deployment setting，
> 但 benchmark 里有不少经典 dense numeric recognition-style 数据集，
> 外推到一般 tabular deployment 的说服力有限。

本轮 revision 并没有：

- 扩大 benchmark；
- 更换 benchmark；
- 更系统地解释为什么当前 benchmark 足以代表论文声称的范围。

因此 reviewer 对 external validity / scope mismatch 的担忧自然不会消失。

---

## 原因 6：缺少更强 abstention baseline，导致 entropy-focused 论证不够站得住

在 reviewer 的多轮意见里，一个反复出现的问题是：

- 论文把 **entropy** 作为核心对象；
- 但缺少更强或至少更完整的 abstention baseline 对照。

尤其 reviewer 明确提过：

- `max predicted probability`
- `margin`
- 乃至更强 uncertainty/selective baselines

当前 paper 正文中并没有把这些 baseline 提升到主分析层面。检索 manuscript 后也没有看到 `margin` / `max probability` 进入核心论证结构。

因此 reviewer 会认为：

> 你证明的也许不是“calibrated entropy 有科学价值”，
> 而只是“某些 calibration 对 confidence ordering 有帮助”；
> 但如果 entropy 本来就不是 strongest baseline，那么 paper 的 scientific significance 会被打折。

这也是它很难从 5 分上到 6 分的原因之一。

---

## 原因 7：revision 流程本身并没有干净完成闭环

从：

- `writing/revisions/status.json`

可以看到 revision 状态为：

- `state = error`
- `message = Figure script violates real-data requirement: ['projects/']`

说明 revision agent 本轮执行中曾经失败。

虽然之后 paper 又在 16:09 左右重新编译更新了，但这强烈暗示：

- 新 experiment artifact 已生成；
- 但 revision pipeline 没有完整、干净地把所有新增证据吸收到文稿里；
- 部分整合可能是中途补入，而不是经过一个完整稳定的“review -> plan -> experiment -> rewrite -> compile -> self-review”闭环。

这会造成一种典型现象：

> 产物变多了，但论文主论证没有成比例变强。

---

## 根因总结

## 直接原因
这次从 5 分冲击 6 分失败，直接原因是：

1. **补的实验不是 reviewer 最重视的实验**；
2. **新实验没有提供更强的 selective-performance 证据**；
3. **主张最关键的 AURC / selective-risk 改进仍然小且不显著**；
4. **更硬的 blocker 仍未解决**：
   - repeated splits / multiple seeds
   - stronger baselines
   - method precision
   - benchmark scope

## 系统根因
更深层的系统根因是：

### ARA revision planner 的优化目标和 reviewer 升分目标不一致
当前 planner 倾向：
- 少任务；
- 低成本；
- 复用旧结果；
- 快速补图表和分析；
- 避免昂贵重跑。

但 reviewer 升分真正依赖的是：
- 更 robust 的证据；
- 更强 baseline；
- 更严谨的方法解释；
- 更匹配 claim scope 的 benchmark 或 claim 收缩。

因此，**ARA 这轮更像是在做“性价比最高的补丁”，而不是“最可能提升 publishability posterior 的 intervention”。**

---

## 对“为什么之前也是 5 分，这次补完还是 5 分”的最终回答

可以概括为一句话：

> **因为这轮补实验只是把论文从“有明显漏洞的 5 分稿”推进成了“更完整但主证据仍不够硬的 5 分稿”，并没有跨过 reviewer 对 6 分的证据门槛。**

更具体地说：

- 分数没有提升，不是因为完全没改进；
- 而是因为改进主要落在“完成度”和“补充解释”上；
- 但 reviewer 最关心的“稳健性、baseline、机制识别、scope”四个决定性问题仍在；
- 且新增统计结果本身又没有显著强化主结论。

因此 5 分维持是合理且可预期的。

---

## 若要真正从 5 分冲到 6 分，下一步最关键的三件事

### 1. 重做 robustness：multiple seeds / repeated splits
这是最重要的单项。

需要至少补：
- repeated stratified splits 或 multiple random seeds；
- AURC / Risk@90 / error AUPRC 的均值、方差、区间；
- 明确 paired statistical unit 与 uncertainty reporting。

这是 reviewer 最明显的高优先级需求。

### 2. 补 stronger abstention baselines
至少补：
- max probability
- margin

最好再有一个更强 selective / uncertainty baseline。

否则 reviewer 会持续质疑：
- entropy-focused claim 是否足够有意义；
- paper 是否只是在描述 generic confidence ordering effect。

### 3. 方法写到 reviewer 挑不出 reproducibility / soundness 漏洞
必须明确写清：
- 非 logit 模型如何 calibration；
- preprocessing / missing / categorical / hyperparameter；
- ECE / AURC / tie handling / stats protocol；
- benchmark selection 与 representativeness。

---

## 对 ARA 系统本身的启示

如果目标是提高自动论文修订成功率，ARA 的 revision planner 应该调整以下策略：

1. 不要只按 runtime / task budget 选 remediation task；
2. 需要对 reviewer issue 做“升分权重排序”；
3. 对以下 issue 提高优先级：
   - robustness
   - baseline coverage
   - method reproducibility
   - benchmark/claim alignment
4. 当 reviewer 的核心问题指向“需要重证据”时，不能只用图表/汇总分析替代；
5. 必须确保新产物真正进入 manuscript，而不是只停留在 exp 目录。

---

## 最终结论

**这篇文章目前卡在 5 分的根本原因，是“论证完成度提高了，但核心科学说服力没有跨过阈值”。**

- 新实验做了；
- 论文也更新了；
- 但主 claim 仍缺足够强的 robust evidence；
- 且新增结果本身还显示主 selective gain 很小。

所以 reviewer 的判断保持在 5 分，是符合现有证据结构的。
