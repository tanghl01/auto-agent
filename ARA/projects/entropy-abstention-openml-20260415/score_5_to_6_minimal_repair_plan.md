# entropy-abstention-openml-20260415：从 5 分到 6 分的最小修复计划

> **For Hermes/ARA:** 先执行 Task 1 和 Task 2，再决定 Task 3 的论文 framing。不要一上来扩 benchmark 或加新模型；先用最小代价补齐 reviewer 真正缺的证据。

**Goal:** 把当前这篇稳定停留在 5 分的论文，提升为一篇 **证据更硬、scope 更准、可复现性更强** 的稿子，使内部自评达到 **overall >= 6**。

**Architecture:** 复用现有 15 个 OpenML 数据集、4 个基模型、现有 calibration 输出与 paper 草稿，只增加 **一个必须的新 robustness 实验**，外加 **一个复用现有 artifact 的 baseline/context 分析任务**，然后用这些证据重写论文中的方法、实验、讨论和结论。目标不是强行把结论改成“更正面”，而是把论文从“underpowered 的 5 分稿”改造成“well-scoped、statistically supported 的 6 分稿”，哪怕最终定位成一个扎实的负结果/弱正结果。

**Tech Stack:** ARA project pipeline、Python、pandas/scipy/scikit-learn、现有 `exp/` 产物、LaTeX、`/usr/bin/python3`

---

## 一、当前 blocker 的最小集合

根据最新几轮 review，阻止这篇文章从 5 分升到 6 分的最小 blocker 不是“缺更多图”，而是下面四项：

1. **缺 repeated splits / multiple seeds 的 robustness 证据**
2. **缺更完整的 abstention baseline 对照**（尤其是 max probability / margin）
3. **方法细节不够精确**，尤其是非 logit 模型的 calibration 实现
4. **claim scope 过宽**，与 benchmark 代表性不完全匹配

### 关键策略

- **不要先扩 benchmark**：这不是最小修复路径。
- **不要先加新模型家族**：现有 reviewer 并未把“缺新模型”列为首要 blocker。
- **优先做两件事**：
  - 让结论变 robust；
  - 让 entropy 与已有 baseline 的关系说清楚。

---

## 二、已存在、可直接复用的资产

### 可直接复用的 baseline 数据
以下 artifact 已经存在，说明 **max probability** 和 **top-2 margin** 的原始分数并不是没有，只是没有进入主论文叙述：

- `exp/task_02/outputs/*/*/scores/test_scores.csv`
- `exp/task_02/outputs/*/*/scores/calibration_scores.csv`
- 这些 CSV 的列已包含：
  - `entropy`
  - `max_probability`
  - `top2_margin`

### 可直接复用的 calibrated selective metrics
- `exp/task_04/results.json`
- `exp/task_04/outputs/metrics/summary.json`
- `exp/results_summary.json`

这些文件已经包含 raw / calibrated 条件下的 selective metrics，因此 **Task 2 不需要重新训练模型**，只需要做汇总、统计和文稿整合。

### 可直接复用的稿件文件
- `writing/paper/main.tex`
- `writing/paper/sections/method.tex`
- `writing/paper/sections/experiments.tex`
- `writing/paper/sections/discussion.tex`
- `writing/paper/sections/conclusion.tex`
- `writing/paper/generate_figures.py`
- `writing/PAPER_BLUEPRINT.md`

---

## 三、执行原则

### 原则 1：先补 reviewer 最关心的“证据”，再补“叙述”
先做 robustness 和 baseline context，再改 paper。不要反过来。

### 原则 2：如果主效应仍然小，就把论文改造成“扎实负结果”
如果 repeated-split 之后依然显示：
- calibration 明显改善 ECE / error ranking；
- 但 entropy selective-risk 改善仍小且不稳；

那就 **不要继续强推主机制正结论**，而要明确转为：
- calibration 对概率质量很有用；
- 对 entropy abstention 的 selective gain 有限且高度依赖 setting；
- 这是一个 **有价值的 benchmarked negative / weak-positive result**。

### 原则 3：始终用 `/usr/bin/python3`
在这台机器上，ARA 写作/修订相关流程应优先使用 `/usr/bin/python3`，避免 shell 解析到缺 Pillow 的其他解释器。

---

# Task 1：补齐 repeated-split / multiple-seed robustness（必须）

**Objective:** 用最小的新实验成本，解决“当前结果基于单次 split / 单 seed，不够 robust”这一票否决级 blocker。

**Files:**
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_01/run.py`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_01/results.json`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_01/robustness_summary.csv`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_01/paired_robustness_tests.csv`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_01/ci_summary.json`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_01/effect_sizes_by_seed.csv`
- Reuse: `projects/entropy-abstention-openml-20260415/exp/task_01/`
- Reuse: `projects/entropy-abstention-openml-20260415/exp/task_02/`
- Reuse: `projects/entropy-abstention-openml-20260415/exp/task_04/`

## Task 1.1：固定 rerun 设计

**Action:**
- 使用与当前论文相同的 15 个数据集和 4 个模型家族；
- 仅新增 repeated stratified split / multiple random seeds；
- 推荐最小配置：`seeds = [11, 22, 33]`；若预算允许，用 5 个 seeds 更稳妥；
- 保持 calibration 方法不变：
  - raw
  - temperature
  - vector_scaling
  - isotonic_ovr

**Hard rule:** 不要在这一 task 中额外改 benchmark，不要加新模型。

## Task 1.2：输出必须包含的指标

每个 dataset-model-seed-method 组合至少输出：
- `delta_ece`
- `delta_nll`
- `delta_aurc`
- `delta_risk_at_cov_0.90`
- `delta_error_auprc`
- `delta_error_auroc`

并且汇总出：
- mean
- median
- 95% CI / bootstrap CI
- paired test（至少 Wilcoxon）
- Holm correction

## Task 1.3：优先回答 reviewer 真正关心的问题

`results.json` 中必须明确回答：

1. vector scaling / temperature 的 `delta_aurc` 在 repeated-split 后是否仍显著？
2. selective-risk 改善的 CI 是否跨 0？
3. error-ranking 改善是否比 selective-risk 更稳定？
4. 哪些 dataset/model 家族贡献了大部分 gain？
5. 结果是否仍然支持“ECE 改善显著，但 entropy selective gain 有限”的更保守结论？

## Task 1.4：执行命令

在仓库根目录执行：

```bash
cd /home/biostar/work/projects/auto-research-agent
/usr/bin/python3 projects/entropy-abstention-openml-20260415/exp/rev02_task_01/run.py
```

## Task 1.5：验收标准

必须同时满足：

- `paired_robustness_tests.csv` 已生成；
- 至少有明确 seed 数、paired unit 和 CI；
- reviewer 不能再说“single split / single seed underpowered”；
- 不要求 selective gain 一定显著，但必须能 **清楚证明其强弱与不确定性**。

### Task 1 的成功定义

**成功不等于“必须跑出更大的正结果”**，而是：

- 要么证明 entropy selective gain 在 repeated-split 下确实稳健；
- 要么证明它就是弱效应/负结果，但这个结论现在是 **统计上可信的**。

---

# Task 2：把已有的 max-probability / margin baseline 正式拉进主分析（必须）

**Objective:** 用现有 artifact 低成本解决“baseline 不足”这一高优先级问题，不重新训练模型。

**Files:**
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_02/run.py`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_02/baseline_comparison.csv`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_02/baseline_tests.csv`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_02/normalized_selective_metrics.csv`
- Create: `projects/entropy-abstention-openml-20260415/exp/rev02_task_02/baseline_summary.json`
- Reuse: `projects/entropy-abstention-openml-20260415/exp/task_02/outputs/*/*/scores/*.csv`
- Reuse: `projects/entropy-abstention-openml-20260415/exp/task_04/results.json`
- Reuse: `projects/entropy-abstention-openml-20260415/exp/results_summary.json`

## Task 2.1：做 score-family comparison，而不是只盯 entropy

必须纳入三类 score：
- `entropy`
- `max_probability`
- `top2_margin`

对 raw / calibrated 都做比较。

## Task 2.2：最少输出这些表

至少输出：

1. **主表**：score family × probability variant 的平均 selective metrics
   - AURC
   - Risk@90
   - error AUPRC

2. **paired 对比表**：
   - entropy vs max_probability
   - entropy vs top2_margin

3. **normalized / context table**：
   - 若实现方便，补 `E-AURC` 或其他归一化 selective 指标；
   - 如果不做 E-AURC，至少明确说明 raw AURC 的 cross-dataset interpretability 限制。

## Task 2.3：把 reviewer 的潜台词说清楚

`baseline_summary.json` 必须明确回答：

1. 现有 benchmark 上，entropy 是否是最强 abstention score？
2. calibration 是否让 entropy 缩小了与 max-probability / margin 的差距？
3. 如果 entropy 仍不占优，paper 应该如何重新定位贡献？

## Task 2.4：执行命令

```bash
cd /home/biostar/work/projects/auto-research-agent
/usr/bin/python3 projects/entropy-abstention-openml-20260415/exp/rev02_task_02/run.py
```

## Task 2.5：验收标准

- `baseline_comparison.csv` 已生成；
- entropy、margin、max_probability 三者的关系有清楚表格；
- reviewer 不能再说“paper 缺 stronger abstention baseline”。

### Task 2 的特别价值

这是 **最便宜但收益极高** 的修复项，因为：
- baseline 数据本来就有；
- 当前 paper 只是没有把它写进主结论；
- 这一步几乎不需要新训练，只需要严谨汇总和写作整合。

---

# Task 3：重写 manuscript，把论文从“underpowered claim”改成“6 分级可接受论证”

**Objective:** 利用 Task 1 和 Task 2 的结果，解决方法不清、claim 过宽、baseline/context 不足的问题。

**Files:**
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/main.tex`
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/sections/introduction.tex`
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/sections/method.tex`
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/sections/experiments.tex`
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/sections/discussion.tex`
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/sections/conclusion.tex`
- Modify: `projects/entropy-abstention-openml-20260415/writing/paper/generate_figures.py`
- Modify: `projects/entropy-abstention-openml-20260415/writing/PAPER_BLUEPRINT.md`
- Create: `projects/entropy-abstention-openml-20260415/writing/paper/figures/rev02_robustness_summary.png`
- Create: `projects/entropy-abstention-openml-20260415/writing/paper/figures/rev02_score_family_comparison.png`
- Create: `projects/entropy-abstention-openml-20260415/writing/paper/tables/rev02_robustness_table.tex`
- Create: `projects/entropy-abstention-openml-20260415/writing/paper/tables/rev02_baseline_table.tex`

## Task 3.1：Method 部分必须补齐的细节

在 `sections/method.tex` 中显式补上：

1. 对四个模型家族分别说明：
   - pre-calibration 输入是什么；
   - random forest / HGB 如何进入 temperature/vector scaling；
   - calibration objective 是什么；
   - isotonic OVR 如何 renormalize。

2. 明确说明：
   - preprocessing
   - missing value handling
   - categorical feature handling
   - stratification
   - hyperparameter 选择逻辑
   - ECE 的定义与 binning
   - AURC / Risk@90 / tie handling
   - paired statistical test 与 Holm correction

**目标：** reviewer 不能再用“non-logit calibration 不清楚”否决 soundness。

## Task 3.2：Experiments 部分必须新增的内容

在 `sections/experiments.tex` 中新增两个小节：

### (A) Robustness under repeated splits / seeds
必须包含：
- seed 数量；
- paired unit；
- 关键 selective metrics 的 CI；
- 是否显著；
- 如果不显著，也明确写出“effect is small relative to uncertainty”。

### (B) Entropy vs alternative abstention scores
必须包含：
- entropy / max_probability / margin 的主表；
- calibrated 与 raw 的对照；
- 若 entropy 不是最优，不要隐藏，而要解释这件事为何对论文贡献仍重要。

## Task 3.3：重写 abstract / discussion / conclusion 的 framing

如果 Task 1 证明主效应仍弱：

### 不要继续强写成：
- calibration 识别了 entropy 失败的主机制；
- ranking-driven 机制已经被 cleanly separated；
- calibration 显著提升 entropy abstention quality。

### 应改写成：
- calibration **稳定提升概率质量**；
- error ranking 改善比 selective-risk 改善更稳定；
- 在本 benchmark 和协议下，entropy selective gain **有限且异质**；
- 本文贡献在于：
  - 给出一个更扎实的 benchmarked diagnosis；
  - 证明“better calibration != large entropy selective gain”；
  - 为后续更强 abstention methods 提供明确比较基线。

**目标：** 把论文定位从“过强机制主张”改成“可信、有限但有价值的 empirical result”。

## Task 3.4：范围收缩优先于 benchmark 扩张

这是“最小修复计划”，所以在当前 revision 中：

- **优先收窄 claim**，而不是扩 benchmark；
- 只要论文明确写清：
  - 这是 selected OpenML multiclass tasks；
  - 主要覆盖 lightweight baselines；
  - 结果不应外推到所有 tabular deployment settings；

则 benchmark representativeness 的问题可能就能从“致命 blocker”降为“已承认 limitation”。

## Task 3.5：编译与验证

```bash
cd /home/biostar/work/projects/auto-research-agent/projects/entropy-abstention-openml-20260415/writing/paper
latexmk -pdf -interaction=nonstopmode main.tex
```

**Expected:** `main.pdf` 成功生成，且新增表格/图均进入正文引用。

---

# Task 4：单项目自评 gate（必须）

**Objective:** 不凭主观感觉判断是否“像 6 分稿”，而是重新跑单项目内部 review 验证。

**Files:**
- Create: `review_batches/<timestamp>_entropy_rev02/entropy-abstention-openml-20260415/review.json`
- Create: `review_batches/<timestamp>_entropy_rev02/review_scores_summary.json`
- Optionally create: `projects/entropy-abstention-openml-20260415/rev02_self_review_delta.md`

## Task 4.1：运行单项目 review

```bash
cd /home/biostar/work/projects/auto-research-agent
/usr/bin/python3 scripts/batch_review_papers.py \
  --projects entropy-abstention-openml-20260415 \
  --output-dir review_batches/entropy_rev02_single_review
```

## Task 4.2：验收标准

### 通过条件
至少满足以下之一：
- `overall >= 6`
- 或 `overall = 5` 但 blocker 已显著收缩，仅剩 benchmark 扩展级问题

### 不通过条件
若仍为 5 分，且 blocker 仍聚焦在以下任一项：
- repeated splits / seeds
- stronger baselines
- method ambiguity

则说明 Task 1–3 没有真正完成，不要进入下一轮大修。

---

# 四、任务之间的决策门

## Gate A：Task 1 结束后

如果 repeated-split 结果显示：
- entropy selective gain 仍然微弱；
- CI 跨 0；
- 但 ECE / error ranking 改善稳定；

则 **不要强推更正面的机制主张**，直接进入“可信负结果” framing。

## Gate B：Task 2 结束后

如果 max probability / margin 明显优于 entropy：
- 不要试图淡化；
- 应在 paper 中显式承认，
- 并将论文贡献重写为：
  - “calibration 改善 entropy，但 entropy 并非最强 abstention score；
  - 这揭示了 probability calibration 与 abstention utility 之间的重要错位。”

## Gate C：Task 3 结束后

如果 manuscript 仍然没有：
- repeated-split CI
- baseline comparison 主表
- calibration implementation precision

则不要跑自评，先补齐这些内容。

---

# 五、最小修复版本的目标成品长什么样

完成后，这篇论文应该变成下面这种形态：

## 不是：
“我们证明 calibration 识别了 entropy abstention 的主失败机制。”

## 而是：
“我们在一个明确限定的 OpenML multiclass benchmark 上，使用 repeated-split / seed analysis 和已有 baseline 对照表明：post-hoc calibration 稳定改善概率质量，并常改善 error ranking，但对 entropy-based selective risk 的提升有限且异质。这个结果对校准与 abstention 关系提供了更可信的经验诊断。”

这样的稿子虽然不一定更“惊艳”，但更有机会从 5 分升到 6 分，因为：
- 结论变得可信；
- reviewer 最硬的 blocker 被正面解决；
- 论文不再因为 overclaim 被扣死。

---

# 六、执行顺序（严格）

1. **Task 1：robustness rerun**
2. **Task 2：baseline/context analysis**
3. **Task 3：rewrite manuscript**
4. **Task 4：single-project self-review**

不要跳步，不要先改词再补证据。

---

# 七、最小成功标准

若本计划执行成功，reviewer 应该不再能用下面这些理由维持 5 分：

- “single split / single seed，证据不 robust”
- “entropy 缺少更强 baseline 对照”
- “non-logit calibration 说不清楚”
- “claim 比 evidence 更大”

即使最终 selective gain 仍小，只要论文把这个小效应写成一个 **rigorous, scoped, reproducible result**，就有现实机会到 6 分。

---

# 八、备注：这份计划为什么是“最小修复”

它没有要求：
- 扩 benchmark；
- 引入新模型家族；
- 重做完整 ideation/planning；
- 追求更大的正结果。

它只要求做三件最必要的事：
- 把结果变 robust；
- 把 baseline 说完整；
- 把 claim 写准确。

这就是当前从 5 到 6 最短、最可执行的路径。
