# ARA 当前架构说明

日期：2026-07-20

本文描述当前代码和仓库布局。2026-05-19 的“公开 drafting / 私有 manuscript”
边界已经被后续实现调整；历史方案仍保留在 `docs/` 和 ADR 中供追溯，但不再
代表默认执行行为。

## 1. 当前定位

ARA 是跨领域研究与论文生产控制面，当前默认串行流水线为：

```text
ideation
  -> planning
  -> experiment
  -> analysis_report
  -> writing
  -> revision
  -> submission
```

其中：

- `writing` 生成正式论文源文件、PDF、图表和中文伴随稿；
- `revision` 记录内部评审、科学证据缺口和文本返修；
- `submission` 生成期刊/会议建议、模板检查和投稿包；
- 实际投稿、编辑决定和外审状态仍由人员在论文台账中登记，系统不会根据文件名
  自动声称“已经投稿”。

## 2. 仓库职责

| 仓库 | 职责 |
| --- | --- |
| `ara` | 研究编排、论文生成、返修、投稿准备、复现/发布门禁、论文台账和本地前端。 |
| `aira` | AI/ML 数据、模型、benchmark 和实验执行。 |
| `amra` | 数学问题、证明搜索、形式化和 Lean 证据。 |
| `abra` | 区块链安全分析、incident/replay 和领域实验。 |
| `ara-manuscript-private` | 可选的私有研究证据与历史正式稿工作区；不是当前默认流水线的唯一写作入口。 |

ARA 可以通过 `research_lab.yaml` 和 result bundle 调用领域仓库，也可以运行自身
保留的兼容项目。ARA 不应复制领域仓库的长期数据和大型运行环境。

## 3. 当前主要目录

```text
ara/                    Python 包与流水线实现
projects/               论文项目、上游研究项目和少量兼容 fixture
paper_inventory/        正式论文注册表、投稿状态、审稿记录和派生快照
frontend/               localhost 论文进展看板
research_seed_bank/     研究种子
reports/                精选历史评审和审计档案
scripts/                运维、审计、批量评审和并行运行工具
tests/                  自动化测试
third_party/            固定版本的科研技能依赖
```

正式论文的权威元数据位于 `paper_inventory/config.json`。存在 `main.tex` 和
`main.pdf` 只代表形成了完整稿件形态，不代表已经达到投稿质量；可投稿、返修中、
暂停和终态必须由 readiness 证据或人工状态支持。

## 4. 论文与支撑材料边界

- 当前正式主稿保存在 `projects/<project>/writing/...`。
- LaTeX 编译所需图片、源文件和当前主 PDF 应由 Git 追踪。
- 原始数据、逐行预测、模型、缓存和构建中间产物不进入主仓库。
- 静态公开支撑材料默认进入 Zenodo 并登记具体 Version DOI；需要安装、持续维护或二次开发的软件使用 GitHub + Zenodo，并同时记录固定 release/commit。
- 外审文字统一保存在 `paper_inventory/reviews/<paper_id>.md`；原始附件位于
  `paper_inventory/reviews/attachments/<paper_id>/`。

## 5. 运行配置

- `config.yaml`：当前生产配置。
- `config.test.yaml`：离线测试配置。
- 历史批次配置位于 `docs/archive/configs/`，不得再作为当前默认入口。

## 6. 兼容与历史文档

旧 `drafting` 流水线、旧仓库名、旧顶层 `paper/` 路径和私有稿件拆分方案只作为
历史证据保留。新的实现或运维脚本必须以 `ara.orchestrator.PIPELINE_STAGES` 为准，
避免再次复制阶段列表形成漂移。

当前架构决策见：

- `docs/decisions/2026-05-19-public-drafting-private-manuscript.zh.md`（已 superseded）；
- `docs/decisions/2026-07-20-restore-full-paper-pipeline.zh.md`（当前）。
