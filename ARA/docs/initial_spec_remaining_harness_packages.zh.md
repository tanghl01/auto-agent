# ARA 初始 Spec 剩余 12 个 Harness 任务包

> 历史任务拆分：任务实现结果应以代码、测试和当前架构说明为准；本文不再是活跃队列。

日期：2026-05-18

目标：把 `docs/ara_ecosystem_refactor_spec.zh.md` 的初始版本从平台层 MVP 推进到跨领域可运行闭环。任务按仓库分发给 engineering-harness，不把所有工作塞进 ARA 主仓库。

## 分发原则

- ARA 负责平台、论文流水线、调度、复现门禁、改名兼容和 dashboard。
- ABRA 负责区块链安全领域实验室、证据等级、replay/evidence bundle。
- AMRA 负责数学证明领域实验室、proof bundle、Lean verification metadata。
- AIRA 负责 AI 实验领域实验室、benchmark/model/dataset registry、experiment result bundle。
- 旧 `projects/*` 只读保留，不作为重构过程中的写入目标。
- 每个任务必须有 deterministic acceptance；长实验只通过 dry-run、fixture 或 bounded smoke 表达。

## 任务包 1：ARA Roadmap State Reconciliation

仓库：`ara`

目标：修正 harness 报告与 roadmap 状态不一致的问题，并提供后续自动检查入口。

验收重点：

- 已有 passed report 对应的任务不再停留在 `pending`。
- 新增状态核对命令或测试，防止后续 harness 重复执行已完成任务。
- ARA 侧提供 `python3 -m ara catalog harness-status --json` 只读核对入口，按 non-dry-run `passed`
  task report 生成 roadmap status 差异、`proposed_updates` 和 duplicate rerun risk。
- 如需本地修正 roadmap，可运行 `python3 -m ara catalog harness-status --apply --json`；该命令只把已有
  passed report 支撑的 task status 更新为 `completed`，不触碰 `projects/*` 产物。

## 任务包 2：ARA Bundle-Backed Orchestrator Path

仓库：`ara`

目标：把目前的 `pipeline_contract` 推进为真实 orchestrator dry-run 路径。

验收重点：

- `literature -> novelty -> lab dispatch -> result bundle -> claim-backed writing -> reproduction -> release` 可以通过 CLI 串起来。
- 默认旧 pipeline 保持兼容，新路径由 feature flag 打开。

## 任务包 3：ARA Manifest-Driven Lab Dispatch

仓库：`ara`

目标：让 ARA 通过 `research_lab.yaml` 调用外部领域实验室，而不是硬编码仓库内部模块。

验收重点：

- 可以 dry-run 调用 `abra`、`amra`、`aira` 的 smoke command。
- 缺仓库、缺 manifest、命令失败都返回结构化状态。

## 任务包 4：ARA Production Reproduction Gate

仓库：`ara`

目标：把独立复现门禁接入真实项目完成状态。

验收重点：

- release 完成状态必须读取 reproduction bundle 和 reproduction status。
- 失败复现阻止项目完成，并给出可操作原因。

## 任务包 5：ARA Physical Rename Compatibility Pack

仓库：`ara`

目标：为仓库已物理更名为 `ara` 做兼容层和迁移检查。

验收重点：

- Python 包继续为 `ara`。
- 文档、脚本、路径引用能报告旧名兼容和新名目标。
- 不在任务中强制执行远端仓库重命名。

## 任务包 6：ARA Unified Dashboard / Operator View

仓库：`ara`

目标：统一展示 ARA、ABRA、AMRA、AIRA、旧项目、bundle、claim、release、reproduction 状态。

验收重点：

- 可以生成 Markdown/JSON dashboard。
- dashboard 不复制大型实验产物，只索引状态和下一步动作。

## 任务包 7：ABRA Harness And Manifest Hardening

仓库：`abra`

目标：把现有 `abra` 稳定成 ABRA 领域实验室入口。

验收重点：

- harness roadmap、manifest、CLI smoke、测试基线可运行。
- `research_lab.yaml` 与 ARA 期望的 ABRA contract 对齐。

## 任务包 8：ABRA Result Bundle Exporter

仓库：`abra`

目标：从 reports、scanner/replay 输出、artifact manifest 中生成 `abra_result_bundle`。

验收重点：

- bundle 包含 claims、evidence levels、artifact manifest、limitations、writing brief。
- ARA 可以消费该 bundle，不混淆 L1/L4/L6 证据等级。

## 任务包 9：ABRA Replay Evidence Agent MVP

仓库：`abra`

目标：实现 bounded replay/evidence agent MVP，输出可解释证据等级。

验收重点：

- fixture case 可得到 replay feasibility report。
- 失败原因、RPC 缺失、fork replay 状态必须结构化记录。

## 任务包 10：AMRA Result Bundle Contract

仓库：`amra`

目标：把 AMRA proof/Lean 产物稳定导出为 ARA 可消费的 `amra_result_bundle`。

验收重点：

- proof sketch、Lean build、verified declarations、blockers、writing brief 分层清晰。
- ARA 不会把 sketch 误判为 Lean verified。

## 任务包 11：AMRA Known Problem Proof Smoke

仓库：`amra`

目标：用一个已知题目跑通 bounded proof/formalization report，并导出 bundle。

验收重点：

- 输出 proof attempt ledger、Lean report、verified/blocked 状态。
- 不要求解决开放难题，重点是端到端接口可信。

## 任务包 12：AIRA Repository Bootstrap And AI Migration MVP

仓库：`aira`

目标：建立 AIRA 新仓库骨架，并把 ARA 内 AI 实验迁移为领域实验室 contract。

验收重点：

- 新增 `research_lab.yaml`、CLI、dataset/model/benchmark registry 占位。
- 输出 `aira_result_bundle` fixture。
- 形成从旧 ARA AI 实验到 AIRA 的迁移清单和最小 benchmark smoke。
