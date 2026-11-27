# 决策记录：公开 ARA Drafting 与私有 Manuscript 插件拆分

日期：2026-05-19

状态：superseded（由 `2026-07-20-restore-full-paper-pipeline.zh.md` 取代）

相关 requirement：

- `REQ-ARA-DRAFT-001`
- `REQ-MANUSCRIPT-001`
- `REQ-ARA-PIPE-001`

## 背景

ARA 准备公开发布，但完整论文自动写作、自动审阅、target-score 返修和夜间 paper improvement loop 涉及学术写作伦理边界。公开仓库如果默认生成投稿式最终论文，容易让系统定位和使用方式变得不清晰。

同时，原有 `WritingAgent`、`RevisionAgent`、paper reviewer、paper artifact validator 和 unattended night-run 已经能服务私有研究流程，不应该简单删除。

## 决策

公开 ARA 默认管线改为：

```text
ideation -> planning -> experiment -> analysis_report -> drafting
```

公开 `DraftingAgent` 只生成 human-in-the-loop composable manuscript draft，目标是接近完整论文形态、可组合、可编辑的论文初稿包。它应当接近一篇完整论文，而不是 2-3 页说明文档，但必须保留：

- `AUTHOR DECISION`
- `TODO`
- `OPTION`
- claim/evidence mapping
- figure/table options
- limitation prompts
- architecture/result figure candidates
- optional paragraphs and author-fill gaps
- PaperBanana framework/experiment figures with provenance sidecars when the backend is available
- enough surplus draft material to exceed the final paper length before author deletion

完整 manuscript writing/revision 能力拆到私有仓库：

```text
ara-manuscript-private
```

该私有仓库提供 `ManuscriptOrchestrator`，可在受信任私有环境中显式恢复：

```text
ideation -> planning -> experiment -> analysis_report -> writing -> revision
```

公开 ARA 不默认 import 私有插件。

## 影响

正面影响：

- 公开仓库的伦理边界更清晰。
- ARA 仍保留研究编排、证据门禁、草稿和复现能力。
- 私有 manuscript 能力没有丢失，可由私有插件显式接回。
- 公开草稿现在要求生成接近论文初稿的 PDF/TeX 包，并且篇幅和图表丰富度要高于最终稿，供作者删减后回到常规正式论文长度；它仍以显式 DRAFT、作者决策点、候选段落和证据边界区分于最终投稿论文。

代价：

- 文档、roadmap 和测试中所有 `writing/revision` 表述必须区分公开默认管线和私有插件。
- bundle 字段需要从 `writing_brief.md` 逐步迁移到 `drafting_brief.md`，并保留 legacy alias。
- bundle-backed pipeline 需要额外任务把 claim-backed context 接入 `DraftingAgent` 产物生成。

## 当前实现证据

- `ara/agents/drafting.py`
- `ara/agents/reporting_support.py`
- `ara/drafting/context.py`
- `ara/orchestrator.py`
- `docs/public_drafting_private_manuscript_split.zh.md`
- `/home/biostar/work/projects/ara-manuscript-private/ara_manuscript_private/orchestrator.py`

## 后续任务

- `PIPE-DRAFT-001`：bundle-backed path 自动调用 `DraftingAgent` 生成 `drafts/*`。
- `BUNDLE-DRAFTING-BRIEF-001`：领域仓库主字段统一为 `drafting_brief.md`。
- `MANUSCRIPT-PLUGIN-PACKAGING`：补齐私有插件安装、入口和权限策略。
