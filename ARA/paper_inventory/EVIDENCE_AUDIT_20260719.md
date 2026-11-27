# ARA 论文作者与研究过程证据复核（2026-07-19）

## 复核范围

本次以 `paper_inventory/config.json` 注册的 38 篇可独立投稿正式论文为基线，逐篇检查当前权威主稿，并搜索以下仓库中的生成、实验/证明和内部返修材料。原 Conjecture 141 独立稿已并入 local-girth，仅作为历史证据来源：

- `ara`
- `aira`
- `amra`
- `abra`
- `ara-manuscript-private`

外部仓库只提供研究过程证据，不新增论文记录，也不复制其文件。

## 作者结论

- 5 篇主稿声明了具名作者，4 篇数学主稿声明为 `Anonymous author(s)`，其余 29 篇没有可读取的具名作者。
- 现有 38 篇按历史主稿显示：具名作者保留原顺序，匿名稿保持匿名，未声明作者的保持未知。从 `20260706aihealth0001` 提取的作者、单位和基金元数据仅供 2026-07-21 起创建的未来论文默认使用。
- 解析器支持多个 `\author`、带可选 affiliation 的 `\author[...]{...}`、Springer 的 `\fnm`/`\sur` 形式以及 `and` 分隔的作者块，不从贡献说明、README、参考文献和目录名猜测新的作者顺序。

## 投稿人结论

- 未人工覆盖的投稿人按已知作者列表中的第二作者自动生成；当前 38 篇中 3 篇为詹静怡，2 篇为王琪盛，其余 33 篇因作者匿名或未知而保持未知。
- 单篇 `submission.submitted_by` 的人工事实优先级最高；自动默认不替代投稿日期、稿件编号和期刊状态的人工确认。

## 研究过程记录结论

自动索引按三类保存文件数量、最近更新时间、来源仓库、仓库内路径和关联类型：

| 记录类型 | 找到记录的论文数 | 说明 |
|---|---:|---|
| 论文生成记录 | 38 / 38 | pipeline 状态/结果/事件、项目或稿件 manifest、计划、proposal、blueprint 等 |
| 实验 / 证明记录 | 38 / 38 | `exp`、`experiments`、`runs`、结果、Lean、formal、proof、result bundle、验证报告等 |
| 内部返修记录 | 38 / 38 | revisions、reviews、自评、repair、action plan、verifier feedback 等 |

前端每类展示最近 10 项和完整计数；`inventory.json` 每类保留最近 40 个文件条目及是否截断的标记。大量中间产物不会全部灌入页面。

## 详情页空白项复核

- 38 篇均已有版本、既有自评、支撑材料完备度、创建日期、领域和主稿/PDF 记录；详情页改为读取这些覆盖完整的统一字段。
- 38 篇当前均未发生实际投稿：34 篇处于 `drafting`，4 篇处于 `ready_to_submit`。因此实际投稿期刊、投稿日期、稿件编号、审稿决定和外审轮次尚未产生，不应显示成“漏填”的空字段。
- 5 篇存在已确认的目标期刊记录，另外 34 篇没有找到可确认的具体期刊。文件中的 “select target venue”、`generic_top_tier`、`top_ml_conference` 等只是待办或泛化档位，未作为正式目标期刊写入台账。
- 10 篇主稿的作者字段非空（6 篇具名、4 篇匿名），另外 29 篇在权威主稿中明确保留空的 `\author{}`；没有从贡献说明或其他文件猜测作者。
- 30 篇有标准 proposal，30 篇有标准 blueprint。其余论文的计划、生成和研究材料已进入统一研究过程索引，详情页不再为缺少固定文件名而显示重复的空白运行组件。
- 38 个外审档案路径均已按论文 ID 配置到中央 `paper_inventory/reviews/` 目录；当前没有外审正文，因为尚无论文进入实际投稿。

## 跨仓库匹配

### AIRA 与私有 TTC 工作区

论文 `20260524severification0001` 关联：

- `aira:runs`：TTC 实验运行包；
- `aira:reports/plans`：TTC 生产实验计划；
- `ara-manuscript-private:ara_manuscript_private/workspaces/conformal-ttc-risk-control-20260521`：原始实验、管线事件和返修工作区；
- `ara-manuscript-private:reports` 中匹配 `conformal-ttc-risk-control-20260521` 的评审归档。

### AMRA 数学研究仓库

- `20260718matherdos0001` → `amra:projects/erdos-866-ai-continuation-20260505`
- `20260527mathgraph0005` → `amra:projects/wowii-conjecture315-paper-20260527`
- `20260525mathgraph0004` → `amra:projects/wowii-conjecture322-paper-20260523`

这些目录补充长期证明搜索、Lean 构建、验证反馈、研究状态和生成记录。

### 私有数学评审归档

local-girth、induced-bipartite 13/17、local-neighborhood 58/322 分别通过论文特定的匹配表达式关联 `ara-manuscript-private:reports` 中的历史自评和返修记录；已合并的 Conjecture 141 历史评审也作为 local-girth 的合并证据来源保留，避免把其他论文的 review 混入。

### ABRA 区块链仓库

7 篇 `cs/blockchain` 论文共同关联 ABRA 的审计报告、实验目录，以及 DeFi 论文的 `exp` 和 `revision` 材料。这里标记为 `shared_domain_evidence`：它们是共享语料和领域证据，不声明为每篇 ARA 论文的独占生成来源。

## 边界与后续维护

- “找到文件”只证明研究记录存在，不证明实验设计或返修质量达标。
- 投稿事实仍只接受 `config.json` 的人工记录。
- 新增跨仓库证据时必须登记明确仓库、路径、关系和标签；共享证据应保持 `shared_domain_evidence` 标记。
- 如果主稿补写或变更作者，重新扫描即可同步前端；不要在前端或派生快照中手工改作者。
