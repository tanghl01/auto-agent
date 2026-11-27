# ARA 公开草稿管线与私有论文插件拆分方案

> 历史方案：本文已被 `docs/decisions/2026-07-20-restore-full-paper-pipeline.zh.md`
> 取代，不再描述当前默认流水线。

## 1. 目标

ARA 准备公开后，默认系统不再包含投稿式论文自动写作和自动返修能力。公开版 ARA 只负责：

- 研究 idea、实验计划和实验执行。
- 不可变实验分析报告。
- 人类参与的 composable manuscript first draft。
- result bundle、reproduction bundle 和 release bundle 的证据门禁。

完整论文写作、审阅、target-score 修订、外部 review 导入、夜间 paper improvement loop 拆到私有仓库：

```text
ara-manuscript-private
```

该仓库可作为插件显式接入 ARA，但不属于公开默认 pipeline。

## 2. 公开 ARA Pipeline

```text
ideation
  -> planning
  -> experiment
  -> analysis_report
  -> drafting
```

`drafting` 的输出不是最终论文，而是研究助理提交给作者的可组合论文初稿工作包：

```text
projects/<project>/drafts/
  claim_backed/draft_manuscript.pdf
  claim_backed/draft_manuscript.tex
  claim_backed/draft_manuscript.zh.pdf
  claim_backed/draft_manuscript.zh.tex
  claim_backed/draft_manuscript.zh.md
  claim_backed/figures/
  claim_backed/figure_manifest.json
  claim_backed/references.bib
  claim_backed/reference_audit.json
  claim_backed/citation_coverage.md
  manuscript_scaffold.md
  claim_evidence_matrix.md
  figure_options.md
  author_decisions.md
  draft_metadata.json
  status.json
```

草稿目标是形成接近完整论文形态、可组合、可编辑的 paper draft。它应该像一篇完整论文初稿，而不是说明文档：必须包含摘要、引言、相关工作、方法、实验设置、结果、讨论、局限、结论、候选参考文献、系统架构图候选、实验结果图候选、证据矩阵和图表选择，同时保留作者决策点。候选参考文献必须同步写入 `references.bib`，并生成 `reference_audit.json` / `citation_coverage.md`；默认生产配置通过 `reference_validation.live_lookup: true` 打开 Crossref / OpenAlex / DBLP / arXiv / Semantic Scholar / curated fallback 多源交叉核对。claim-backed 草稿包还必须输出中文伴随稿 `draft_manuscript.zh.md` / `.tex` / `.pdf`，用于中文审阅、删改和团队讨论。因为初稿还包含候选标题、候选摘要、可选段落、编辑意见、审稿人初评和删除计划，所以篇幅可以明显长于最终稿，但系统不应把页数写成固定约束；最终长度由目标会议、期刊或内部报告格式决定。

默认仓库配置面向生产目标：API backends 不被禁用，参考文献 live lookup 和 require live verification 默认打开，中文伴随稿默认生成。离线测试必须显式使用 `config.test.yaml` 或测试内联配置关闭 live lookup；测试配置不能作为生产默认值。

## 3. 草稿文本形态

草稿必须显式包含：

- `AUTHOR DECISION`：需要人类作者决定的问题。
- `TODO`：必须人工核对或补充的内容。
- `OPTION A/B/C`：多种写法、图表或叙事策略。
- claim-evidence mapping：每个候选 claim 对应的证据来源。
- citation gaps：缺失文献、未确认引用、相关工作空白；生产默认执行 cite key / bibliography 双向覆盖和 live 多源核对，离线测试必须显式关闭 live lookup。
- limitation prompts：提醒作者保守表述。
- architecture/result figure candidates：系统架构图和实验流程图优先使用 PaperBanana 生成并保留 `.paperbanana.json` provenance；实验结果、证据覆盖和机制诊断图也必须生成，供作者选择或合并。
- paper-body alternatives：关键章节可以给出候选段落或留白，供作者定夺。

草稿不应：

- 伪装成可直接投稿的最终论文。
- 把可组合初稿伪装成已经定稿的作者叙事。
- 隐藏 AI 参与。
- 把未验证或失败 claim 写成确定结论。

## 4. 私有插件边界

`ara-manuscript-private` 保存原有能力：

- `WritingAgent`
- `RevisionAgent`
- `NightRunController`
- paperreview.ai 外部 review 导入
- target-score revision scripts
- paper artifact validator
- manuscript audit scripts

私有插件依赖公开 ARA 的 runtime primitives：

- `BaseAgent`
- `ProjectFS`
- `LLMClient`
- `ExperimentAgent`
- `PlanningAgent`
- `LaTeXCompiler`

接入方式应是显式的，不应成为公开 ARA 默认行为。

面向顶刊/顶会的正式论文产线由 `docs/top_venue_private_manuscript_pipeline_spec.zh.md` 约束：ARA 负责 venue profile、contribution model、research deepening plan、claim/evidence scoring 和 private handoff；`ara-manuscript-private` 负责正式稿 workspace、review/revision loop 和投稿包。正式稿、中文正式伴随稿、review cache、revision plan 和 submission package 默认写入 `ara-manuscript-private/workspaces/<project>`，私有 orchestrator 会把 formal writing/revision 的 `output.projects_dir` 强制切到该私有 workspace 边界；公开 ARA 默认只保存 pointer、hash、状态和 release metadata，公开 ARA 的论文正文产物仅限 `drafts/` 下的 human-in-the-loop paper draft 及其中文伴随稿。

## 5. 兼容策略

历史项目中的 `projects/<project>/writing/` 目录继续只读保留，供 legacy catalog、dashboard 和 sidecar exporter 索引。公开 ARA 不再向这些目录写入新论文。

新项目默认写入：

```text
projects/<project>/analysis_reports/
projects/<project>/drafts/
```

历史论文 PDF、TeX、review cache 等属于 legacy artifacts，不迁移、不删除。

## 6. 实施状态

本次改造已经完成第一阶段：

- 新增 `ara/agents/drafting.py`。
- 新增 `ara/agents/reporting_support.py`。
- 新增 `ara/drafting/context.py`。
- 公开 orchestrator stage 从 `writing -> revision` 改为 `drafting`。
- 配置文件改为 `drafting` 配置。
- 原 `writing.py`、`revision.py`、night-run 和论文脚本已复制到 `ara-manuscript-private` 并从公开 ARA 删除。

后续可以继续做：

- 为私有插件增加正式安装和 entrypoint。
- 为 ARA 增加插件发现接口。
- 领域 result bundle 的主字段升级为 `drafting_brief.md`，旧 `writing_brief.md` 作为 legacy alias 兼容。
