# ARA 生态剩余 Spec Harness 路线图

> 历史路线图：本文保留 2026-05-20 的跨仓库任务分解。外部 harness 当前未安装，
> ARA 当前工作不从本文调度。

日期：2026-05-20

本文把 ARA 生态 spec 的剩余工作拆成可交给 `engineering-harness` 执行的任务包。AIRA 已完成本地确定性实验 MVP；原 ARA 生产级 AI/ML 实验能力不再回填到 ARA，而是在 AIRA 仓库继续迁移。

## 当前结论

- `REQ-AIRA-001`：本地确定性 benchmark、agent smoke、ablation、error analysis、bundle-local memory 和 ARA handoff 已完成 MVP。
- `REQ-AIRA-PROD-001`：生产级 AI 实验迁移已在 AIRA 完成 production-local 与 production-open 双 profile；open profile 显式允许下载、外部数据集、GPU、package install 和 live model/API。
- `REQ-ABRA-001`：ABRA agent loop 已完成；剩余是 read-only archive replay、repo 级 memory 和 production ARA contract。
- AMRA canonical migration 已完成；剩余是 proof stability、NL/Lean faithful modeling 和 verified-only library curator。
- ARA 剩余职责：通过 manifest dispatch 和 result bundle 消费 AIRA production-local / production-open 输出，不恢复旧 AI/ML runner。
- 顶刊/顶会正式论文产线新增为跨领域研究质量控制和私有 manuscript handoff：ARA 负责 venue/contribution/deepening/evidence scoring，正式稿和投稿包默认保存在 `ara-manuscript-private`。

## Harness 任务包

| 顺序 | 任务 | 仓库 | 状态 | 交付物 |
| --- | --- | --- | --- | --- |
| 1 | `AIRA-PROD-RUNNER-001` | `aira` | completed | 生产实验 runner，承接旧 ARA `ExperimentAgent`/`CodeExecutor`；含 production-local 与 production-open |
| 2 | `AIRA-PROD-REGISTRY-001` | `aira` | completed | 生产级 dataset/model registry、external/local-cache adapter、fingerprint/resource policy |
| 3 | `AIRA-PROD-EVAL-001` | `aira` | completed | ablation、error analysis、statistical testing 和报告 artifact |
| 4 | `AIRA-PROD-MEMORY-001` | `aira` | completed | 跨 run experiment memory、失败台账、检索接口 |
| 5 | `AIRA-PROD-ARA-001` | `aira` | completed | ARA production-local/open handoff profile、bundle validator、reproduction notes |
| 6 | `ABRA-ARCHIVE-REPLAY-001` | `abra` | pending | 只读 archive RPC / fork replay production-local profile，不允许私钥或广播 |
| 7 | `ABRA-INCIDENT-MEMORY-001` | `abra` | pending | incident、finding、replay、agent run 的 repo 级长期 memory index |
| 8 | `ABRA-ARA-PRODUCTION-CONTRACT-001` | `abra` | pending | ABRA production replay bundle 的公开 ARA validate/drafting/reproduction contract |
| 9 | `AMRA-PROOF-STABILITY-001` | `amra` | pending | bounded proof-loop stability benchmark、resume、失败分类、预算控制 |
| 10 | `AMRA-NL-LEAN-FAITHFULNESS-001` | `amra` | pending | NL proof obligation 到 Lean declaration 的 faithful-modeling audit |
| 11 | `AMRA-LIBRARY-CURATOR-001` | `amra` | pending | verified-only lemma/library promotion gate、curator record 和 rejection reason |
| 12 | `AIRA-PROD-HANDOFF-001` | `ara` | completed | ARA 通过 `research_lab.yaml` 和 bundle contract 消费 AIRA production-local/open 输出 |
| 13 | `MANUSCRIPT-PLUGIN-PACKAGING` | `ara-manuscript-private` | completed | 私有 manuscript writer 的安装、权限、入口和测试封装 |
| 14 | `ARA-TOPVENUE-PROFILES-001` | `ara` | completed | domain profile、venue profile、contribution type schema 和 desk-reject risk schema |
| 15 | `ARA-CONTRIBUTION-MODEL-001` | `ara` | completed | ContributionModelAgent：从 literature/prior art/result bundle 抽取贡献类型、强度、缺口和目标 venue 匹配 |
| 16 | `ARA-DEEPENING-PLANNER-001` | `ara` | completed | ResearchDeepeningPlanner：把贡献缺口转换为 AIRA/AMRA/ABRA/未来领域 lab 可执行任务包 |
| 17 | `ARA-EVIDENCE-SCORING-001` | `ara` | completed | claim/evidence scoring：判断 main claims 是否足以进入顶刊/顶会正式稿，并生成 private manuscript handoff bundle |
| 18 | `MANUSCRIPT-TOPVENUE-WORKSPACE-001` | `ara-manuscript-private` | completed | 私有正式稿 workspace manager、manuscript manifest、pointer-only ARA 回传和默认不写公开 ARA 的存储策略 |
| 19 | `MANUSCRIPT-TOPVENUE-REVIEW-001` | `ara-manuscript-private` | completed | top-venue reviewer simulation、external feedback ingestion、revision/rebuttal strategy 和 submission package builder |

## 执行边界

- ARA 不 import AIRA/ABRA/AMRA 内部模块。
- AIRA production profile 必须显式开启；默认 smoke/local profile 继续保持无网络、无 GPU、无 live model API，production-open 才允许开放资源。
- 顶刊/顶会正式稿默认写入 `ara-manuscript-private/workspaces/<project>`；公开 ARA 只记录 pointer、hash、release metadata，除非 operator 显式 export/release。
- 所有任务完成后必须同步更新对应仓库的 `.engineering/spec_tasks.yaml`、`.engineering/roadmap.yaml` 和实现状态文档。
