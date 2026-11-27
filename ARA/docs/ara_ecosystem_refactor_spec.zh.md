# ARA 生态系统与领域仓库重构规格

日期：2026-05-18

状态：历史重构规格（主体已实现；论文流水线边界已由 2026-07-20 ADR 调整）

维护规则：

- 本文只描述稳定目标和架构契约，不直接承载实现进度。
- 每个高层目标使用稳定 requirement ID，供实现状态矩阵和任务清单引用。
- 当前实现状态见 `docs/ara_ecosystem_implementation_status.zh.md`。
- 后续可执行任务见 `.engineering/spec_tasks.yaml`；engineering harness 的历史执行队列仍保留在 `.engineering/roadmap.yaml`。
- 架构边界变化必须补充 `docs/decisions/` 下的决策记录。
- 顶刊/顶会正式论文产线见 `docs/top_venue_private_manuscript_pipeline_spec.zh.md`。

## 0. Requirement ID 注册表

| ID | 目标 |
| --- | --- |
| `REQ-GOV-001` | 建立 spec、状态矩阵、动态任务清单和决策记录的维护机制。 |
| `REQ-NAME-001` | 使用 `ara`、`amra`、`abra`、`aira` 作为平台和领域仓库命名。 |
| `REQ-ARA-LIT-001` | ARA 提供文献调研、prior-art 和 novelty gate。 |
| `REQ-ARA-LAB-001` | ARA 通过 `research_lab.yaml` 发现和调度领域 lab，不 import 领域内部模块。 |
| `REQ-ARA-BUNDLE-001` | ARA 校验领域 result bundle、claim、artifact 和 evidence 边界。 |
| `REQ-ARA-PIPE-001` | ARA 支持 bundle-backed pipeline，从文献、idea、lab、bundle 到 release gate。 |
| `REQ-ARA-DRAFT-001` | 公开 ARA 只生成 human-in-the-loop drafting scaffold，不生成最终投稿式论文。 |
| `REQ-ARA-REPRO-001` | ARA 提供独立复现 gate；复现失败不能标记项目完成。 |
| `REQ-ARA-DASH-001` | ARA 提供统一 dashboard/catalog，展示项目、bundle、claim、复现和 release 状态。 |
| `REQ-COMPAT-001` | 保留旧仓库名、旧项目目录和旧产物的只读兼容路径。 |
| `REQ-ABRA-001` | ABRA 提供区块链安全 lab、evidence level、replay feasibility 和 result bundle。 |
| `REQ-AMRA-001` | AMRA 提供数学 proof search、Lean formalization、proof memory 和 result bundle。 |
| `REQ-AIRA-001` | AIRA 从 ARA 拆出 AI/ML 实验、benchmark、dataset/model registry 和 result bundle。 |
| `REQ-AIRA-PROD-001` | AIRA 承接原 ARA 生产级 AI 实验执行能力：受控 runner、dataset/model registry、ablation、error analysis、统计检验、共享 experiment memory 和 ARA production handoff。 |
| `REQ-MANUSCRIPT-001` | 完整 manuscript writing/revision 拆到私有 `ara-manuscript-private` 插件。 |
| `REQ-ARA-TOPVENUE-001` | ARA 提供跨领域顶刊/顶会研究质量控制：venue profile、contribution model、research deepening plan、claim/evidence scoring 和私有正式稿 handoff。 |
| `REQ-MANUSCRIPT-TOPVENUE-001` | `ara-manuscript-private` 提供正式投稿稿 workspace、top-venue reviewer simulation、revision strategy、submission package 和 pointer-only ARA 回传。 |

范围：

- `ara` 平台重构。
- AI 研究能力从 ARA 主仓库拆分。
- 数学领域仓库接入。
- 区块链安全领域仓库接入。
- 各领域仓库的 lab 层、agent 层、memory 层和 bundle 层标准化。

## 1. 总结

ARA 应从“自带实验能力的论文流水线”重构为“论文生产与跨领域研究编排平台”。

最终系统应由一个平台仓库和多个领域仓库组成：

```text
ara      # 平台层：文献调研、idea、领域路由、调度、bundle ingest、写作、审稿、复现
amra     # 数学领域：证明搜索、Lean 形式化、数学记忆和证明库
abra     # 区块链领域：安全分析、incident replay、证据评估
aira     # AI 领域：模型、数据集、benchmark、实验和 AI 研究 agent
```

核心原则：

> ARA 不拥有领域真相。领域仓库拥有领域真相。公开 ARA 负责读文献、提出问题、检查创新度、调度领域仓库、读取可信 artifact、组织公开草稿和最终独立复现。完整论文写作、审稿返修和 target-score paper loop 属于私有 manuscript 插件。

ARA 可以提出 AI、数学、区块链研究 idea，但正式推进前必须经过文献调研和创新度检查。真实实验、证明、验证和证据生成应发生在对应领域仓库的工作空间中。

## 2. 命名决策

### 2.1 推荐命名方案

推荐使用“短缩写仓库名 + README 全称 + manifest 关系”的方案：

```text
ara
amra
abra
aira
```

含义：

```text
ARA
  Automated Research Agent / Automated Research Agents

AMRA
  Automated Mathematical Research Agents

ABRA
  Automated Blockchain Research Agents

AIRA
  Artificial Intelligence Research Agents
```

理由：

- 仍然全部是短缩写，适合仓库名、CLI、Python 包和路径。
- `amra`、`abra`、`aira` 更容易读，也更适合作为产品名。
- `ABRA` 能自然表达区块链研究 agent。
- ARA 家族关系可以通过 README、manifest、ecosystem registry 和命名说明表达，不必强行把 `ara` 作为每个仓库的字符串前缀。
- 和之前已经讨论过的 `AMRA`、`ABRA` 命名保持兼容。

命名策略：

- 仓库 slug 和 Python 包优先使用 `ara`、`amra`、`abra`、`aira`。
- README 中使用全称，例如 `ABRA: Automated Blockchain Research Agents`。
- 文档中可称它们为 ARA ecosystem domain labs。
- 如需展示家族关系，可使用 display label：`ARA Math`、`ARA Blockchain`、`ARA AI`。

### 2.2 最终命名表

| 层级 | 仓库名 | 系统名 | Python 包 | CLI | 当前来源 |
| --- | --- | --- | --- | --- | --- |
| 平台 | `ara` | `ARA` | `ara` | `ara` | `auto-research-agent` |
| 数学 | `amra` | `AMRA` | `amra` | `amra` | `ara-math` |
| 区块链 | `abra` | `ABRA` | `abra` | `abra` | `blockchain-security` |
| AI | `aira` | `AIRA` | `aira` | `aira` | 从 ARA 主仓库拆出 |

旧名保留为兼容 alias：

```text
auto-research-agent -> ara
ara-math -> amra
blockchain-security -> abra
```

## 3. 总体架构

目标架构：

```text
ARA Platform
  - research context intake
  - literature scouting and paper reading
  - idea generation
  - novelty and prior-art check
  - domain routing
  - lab/agent orchestration
  - result bundle ingestion
  - claim checking
  - paper writing
  - review and revision
  - independent reproduction gate
  - project dashboard

Domain Repository
  - lab layer
  - agent layer
  - memory layer
  - bundle export layer
  - research_lab.yaml
```

推荐工作区：

```text
work/projects/
  ara/
  amra/
  abra/
  aira/
```

ARA 通过 registry 发现领域仓库：

```yaml
labs:
  amra:
    path_candidates:
      - ../amra
      - ../amra
    manifest: research_lab.yaml
  abra:
    path_candidates:
      - ../abra
      - ../abra
    manifest: research_lab.yaml
  aira:
    path_candidates:
      - ../aira
      - ../ai-research-lab
    manifest: research_lab.yaml
```

## 4. ARA 平台职责

ARA 应保留：

- 文献调研、论文阅读和相关工作图谱维护。
- idea 生成。
- prior-art / 创新度检查。
- 研究问题筛选。
- 领域范围初始化和领域路由。
- 实验或证明计划生成。
- 调用领域 lab / domain agent。
- 读取 artifact manifest。
- 读取 domain result bundle。
- 分析报告生成。
- 公开 drafting。
- 私有 manuscript 插件接入点。
- 最终独立复现门禁。
- 多项目管理和状态监控。

ARA 不应继续承担：

- AI 模型训练。
- AI benchmark 实验。
- Solidity 静态分析实现。
- Foundry replay 实现。
- Lean proof search 实现。
- Lean 形式化验证。
- 领域长期记忆维护。

ARA 可以直接运行的内容应限于：

- 轻量 artifact 校验。
- 文献元数据抓取、索引和摘要。
- prior-art / novelty 检查。
- 通用表格 / 图形格式检查。
- 论文编译。
- 写作相关脚本。
- 跨领域 bundle schema 校验。
- 独立复现 agent 的调度和结果判定。

### 4.1 文献、idea 和领域选择的关系

`idea` 和 `domain_routing` 不应被设计成单一固定顺序。真实使用中有两种入口：

```text
用户或系统先指定领域
  -> 在该领域读文献
  -> 生成 idea
  -> prior-art / 创新度检查
  -> 领域确认或细分
  -> study plan
```

以及：

```text
开放式研究
  -> 跨领域文献 scouting
  -> 发现趋势、矛盾、空白或可迁移方法
  -> 生成 idea
  -> 领域路由到 AMRA / ABRA / AIRA
  -> prior-art / 创新度检查
  -> study plan
```

因此更准确的设计不是“先 idea 再选领域”或“先选领域再 idea”，而是：

> 先建立研究上下文，再进行文献 scouting 和 idea 生成，随后做领域路由与创新度检查；必要时回到文献阶段继续补充阅读。

正式进入 lab dispatch 前，必须满足：

- 有明确研究问题。
- 有相关工作摘要。
- 有 prior-art 对照。
- 有预期创新点。
- 有领域路由结果。
- 有继续推进的理由。

### 4.2 文献调研与创新度检查

ARA 应新增 literature scouting 阶段。该阶段不是简单下载论文，而是维护一个可复用的研究记忆：

```text
literature_memory/
  literature_memory.json
    papers[]:
      metadata
      summary
      claims
      methods
      limitations
      open_questions
```

当前 ARA 实现使用 repo-local JSON memory，默认路径为
`ara/literature/literature_memory.json`。该 memory 不访问网络；`literature scout`
会把导入 metadata 或本地 fixture 归一化后写入 memory，`ideas evaluate` 会读取同一
memory 参与 prior-art matching。

literature scouting 的输入可以是：

- 用户给定主题。
- ARA 自己的开放式探索方向。
- 某个领域仓库提出的 blocker 或新问题。
- 论文审稿阶段暴露出的相关工作缺口。

输出应至少包括：

- `literature_review.md`
- `prior_art_table.csv`
- `paper_claims.jsonl`
- `idea_seed_bank.json`
- `literature_memory.json`
- `novelty_assessment.json`

创新度检查应在进入实验前执行。建议判定：

```text
reject
  已有工作基本做过，或者只是微小参数变化。

revise
  有潜力，但需要重新定位贡献、换数据、换任务或换证明目标。

accept
  有清楚差异、可验证目标和合理产出路径。
```

被判为 `reject` 的 idea 不进入领域实验。被判为 `revise` 的 idea 回到 literature scouting 或 idea generation。

## 5. 领域仓库职责

每个领域仓库应同时包含实验环境和领域 agent，但二者要分层。

推荐结构：

```text
domain-repo/
  domain_agent_package/
    cli.py
    agent_loop.py
    tool_registry.py
    command_runner.py
    evidence.py 或 proof_state.py
    memory.py
    agents/
    tools/
    evaluators/
    prompts/

  lab/
    或 tools/
    领域实验工具
    数据处理脚本
    验证器
    报告生成器

  data/
  memory/
  runs/
  reports/
  findings/ 或 theorems/
  research_lab.yaml
  pyproject.toml
  README.md
```

分层含义：

- lab 层：真实实验环境、工具、数据、验证器，可被人、ARA 或本仓库 agent 调用。
- agent 层：领域自动化研究智能体，负责多轮计划、工具调用、观察、反思、评估。
- memory 层：领域长期记忆。
- bundle 层：向 ARA 输出标准结果包。

默认不把 lab 层和 agent 层拆成两个仓库。原因：

- 领域 agent 与实验环境高度耦合。
- 早期拆仓库会制造路径、依赖和 artifact 同步成本。
- lab 层还在演化时，agent 需要快速调用和包装工具。

只有满足以下条件时才拆成两个仓库：

- lab 工具已经稳定。
- agent 需要调度多个同类 lab。
- agent 层和 lab 层发布节奏明显冲突。
- 依赖体积或安全边界要求强制拆分。

## 6. 调用模式

ARA 调用领域仓库有两种模式。

### 6.1 直接调用 lab 工具

适用于简单、确定、单轮任务：

```text
ARA
  -> read research_lab.yaml
  -> run allowed lab command
  -> collect artifact_manifest.json
  -> write paper section
```

例子：

- 跑一次 scanner。
- 运行一个固定 benchmark。
- 编译一个 Lean 文件。
- 生成已有数据的汇总表。

### 6.2 调用领域 agent

适用于多轮、不确定、需要动态调整策略的任务：

```text
ARA
  -> submit research goal
  -> domain agent runs plan/act/observe/reflect loop
  -> domain agent exports result bundle
  -> ARA ingests bundle
  -> ARA writes and revises paper
```

例子：

- AMRA 多轮证明搜索和 Lean 形式化。
- ABRA 多轮 incident replay feasibility。
- AIRA 多模型 benchmark、ablation 和错误分析。

原则：

> ARA 可以提出目标，但领域 agent 决定如何在本领域环境中执行和验证。

## 7. 标准 Manifest

每个领域仓库根目录必须提供 `research_lab.yaml`。

通用字段：

```yaml
lab_id: amra
system_name: AMRA
full_name: "Automated Mathematical Research Agents"
domain: mathematics

legacy:
  repo_names:
    - ara-math
  lab_ids:
    - ara_math

entrypoints:
  agent_cli:
    - python3 -m amra
    - amra
  direct_tools: []

commands:
  allow_prefixes: []
  deny_patterns:
    - rm -rf
    - git reset --hard

environment:
  required: []
  optional: []

artifacts:
  include: []
  exclude: []

bundles:
  produced:
    - proof_bundle

safety:
  max_wall_time_minutes: 240
  network_policy: restricted
  destructive_commands: false
```

ARA 只通过 manifest 和 bundle 了解领域仓库，不 import 领域仓库内部模块。

## 8. 标准 Bundle

每个领域仓库必须输出领域结果包。

通用字段：

```text
result_bundle/
  bundle_manifest.json
  artifact_manifest.json
  drafting_brief.md
  limitations.md
  run_summary.md
  claims.json
```

`claims.json` 应包含：

```json
{
  "claims": [
    {
      "claim_id": "string",
      "claim": "string",
      "status": "supported",
      "evidence_level": "string",
      "supported_by": ["artifact-id"],
      "limitations": []
    }
  ]
}
```

ARA 写论文时只能使用 bundle 中被支持的 claim。

## 9. AMRA 领域规范

AMRA 负责数学证明和 Lean 形式化。

职责：

- 题目库。
- theorem ledger。
- lemma ledger。
- proof attempt ledger。
- natural language proof search。
- Lean formalization。
- focused attack。
- proof critic。
- difficulty evaluator。
- library curator。

AMRA 输出：

```text
amra_result_bundle/
  theorem_statement.md
  proof_summary.md
  lean_build_report.json
  verified_declarations.json
  unresolved_blockers.md
  proof_attempt_ledger.jsonl
  artifact_manifest.json
  drafting_brief.md
```

ARA 使用规则：

- 只有 `verified_declarations.json` 中的声明可写成 Lean verified。
- 自然语言证明不能写成形式化完成。
- blocker 必须进入 limitations。
- conjecture、partial lemma、failed route 必须明确标注。

AMRA 可支持的论文类型：

- 竞赛题自动证明与形式化。
- 已知定理的自动形式化。
- 开放问题的前置引理或特殊情形。
- 数学 proof agent 系统论文。
- theorem library 自动构建论文。

## 10. ABRA 领域规范

ABRA 负责区块链安全研究。

职责：

- Solidity 静态分析。
- DeFi incident 数据管线。
- Foundry replay。
- evidence reviewer。
- exploit reproduction status。
- audit-ready report。

ABRA 输出：

```text
abra_result_bundle/
  evidence_bundle.json
  artifact_manifest.json
  replay_summary.json
  findings.json
  final_report.md
  limitations.md
  drafting_brief.md
```

证据等级：

```text
L0 hypothesis
L1 static_alert
L2 source_confirmed
L3 local_reproduced
L4 fork_replayed
L5 externally_correlated
L6 audit_ready
```

ARA 使用规则：

- L1 不能写成真实漏洞。
- L4 才能写成 fork replay reproduced。
- 缺 RPC、缺 archive state、缺交易数据必须写入 limitations。
- 每个安全 claim 都要追溯到 artifact。

## 11. AIRA 领域规范

AIRA 负责 AI / ML 研究实验。

从 ARA 主仓库拆出的内容应包括：

- AI 实验模板。
- 数据集加载和缓存。
- OpenML / benchmark 配置。
- 模型训练和评估脚本。
- ablation。
- 统计检验。
- 领域图表生成。
- AI 实验 agent。
- AI 实验 memory。

AIRA 推荐结构：

```text
aira/
  aira/
    cli.py
    agent_loop.py
    tool_registry.py
    experiment_runner.py
    dataset_registry.py
    model_registry.py
    metrics.py
    memory.py
    agents/
      experiment_planner.py
      benchmark_agent.py
      ablation_agent.py
      error_analysis_agent.py
      result_reviewer.py
      report_agent.py
  lab/
    datasets/
    models/
    benchmarks/
    scripts/
  data/
  runs/
  memory/
  reports/
  research_lab.yaml
```

AIRA 输出：

```text
aira_result_bundle/
  experiment_manifest.json
  results_summary.json
  metrics_tables/
  figures/
  statistical_tests.json
  reproducibility_report.md
  limitations.md
  drafting_brief.md
  artifact_manifest.json
```

ARA 使用规则：

- ARA 不直接训练模型。
- ARA 不直接维护 AI 数据集。
- ARA 可以要求 AIRA 运行 benchmark 或 ablation。
- ARA 写论文时必须追溯到 AIRA bundle。

## 12. ARA 内部重构

当前 ARA pipeline 可保留整体阶段，但 experiment 阶段需要重新定义。

建议新阶段：

```text
research_context
  -> literature_scouting
  -> idea_generation
  -> novelty_check
  -> domain_routing
  -> study_plan
  -> lab_dispatch
  -> bundle_ingest
  -> analysis_report
  -> drafting
  -> independent_reproduction
  -> release_bundle
```

其中：

- `literature_scouting` 维护论文阅读记忆、相关工作表和 idea seeds。
- `novelty_check` 拒绝平庸、重复或不可验证的 idea。
- `domain_routing` 可以发生在 idea 前后，但正式计划前必须确定由哪个领域仓库负责验证。
- `lab_dispatch` 替代当前“在 ARA 内部执行实验”的默认模式。
- `bundle_ingest` 验证领域仓库输出。
- `analysis_report` 基于 bundle，而不是基于 ARA 自己的本地实验脚本。
- `writing` 只能引用已验证 claim。
- `independent_reproduction` 在论文多轮写作完成后启动独立复现 agent。
- `release_bundle` 打包论文、数据、代码、环境说明和复现报告。

ARA 需要新增模块：

```text
ara/labs/
  registry.py
  manifest.py
  dispatcher.py
  bundle_ingest.py
  claim_checker.py
  compatibility.py

ara/literature/
  scout.py
  paper_store.py
  prior_art.py
  novelty.py

ara/reproduction/
  bundle.py
  agent.py
  checker.py
  report.py
```

ARA 需要弱化或迁移：

- AI-specific experiment code。
- 内嵌 benchmark 脚本。
- 领域特定数据处理逻辑。
- 和区块链安全强绑定的 domain code。

但保留：

- 通用 LLM client。
- 项目 workspace。
- pipeline state。
- paper writing。
- review and revision。
- artifact validation。

### 12.1 最终独立复现门禁

论文几轮写作、审稿和返修完成后，ARA 必须启动一次独立复现流程。

该流程的目的不是再优化论文，而是判断：

> 一个只阅读论文和配套复现包的独立 agent，是否能够复现论文中声称的主要实验结果、证明结果或证据结论。

独立复现 agent 的输入只能包括：

```text
reproduction_bundle/
  paper.pdf 或 paper.tex
  README_REPRODUCE.md
  artifact_manifest.json
  claims.json
  data/
  code/ 或 scripts/
  environment/
  expected_results.json
  tolerance.json
```

它不应读取：

- ARA 内部 planning 记录。
- 写作 agent 的草稿推理。
- 领域 agent 的隐藏 prompt。
- 未进入 reproduction bundle 的临时文件。
- 人工口头解释。

复现 agent 可以：

- 按 `README_REPRODUCE.md` 建环境。
- 调用领域仓库 manifest 中声明的只读复现命令。
- 重新生成关键表格、图形、Lean build report、evidence summary。
- 对比 `expected_results.json` 和论文 claim。
- 输出独立复现报告。

复现结果：

```text
pass
  关键 claim 在声明容差内复现。

conditional_pass
  主结果复现，但存在环境、RPC、随机性或数据访问限制，论文必须明示。

fail
  关键 claim 无法复现，或配套数据/脚本不足以支撑论文结果。
```

如果结果为 `fail`，论文项目必须判为失败，不能进入最终发布。它应回到以下任一阶段：

- `lab_dispatch`
- `bundle_ingest`
- `analysis_report`
- `writing`

复现门禁适用于所有领域：

- AMRA：独立复现 Lean build、verified declarations 和 theorem statement 对齐。
- ABRA：独立复现 evidence bundle、replay summary 和 evidence level。
- AIRA：独立复现实验指标、统计检验、表格和图形。

### 12.2 产出物要求

ARA 最终产出不应只有论文，还必须有配套复现材料：

```text
release_bundle/
  paper/
  reproduction_bundle/
  domain_result_bundle/
  independent_reproduction_report.md
  final_claims.json
  limitations.md
```

没有 `independent_reproduction_report.md` 的论文不能被标记为完成。

## 13. 兼容策略

### 13.1 仓库路径兼容

ARA registry 需要支持旧路径：

```yaml
labs:
  amra:
    path_candidates:
      - ../amra
      - ../amra
  abra:
    path_candidates:
      - ../abra
      - ../abra
  aira:
    path_candidates:
      - ../aira
      - .
```

`aira` 的 `.` fallback 只用于迁移期，表示旧 AI 实验仍在 ARA 内。

### 13.2 旧项目兼容

旧 ARA 项目不强制迁移：

- `projects/blockchain-*` 保留历史 artifact。
- 旧 AI 项目保留。
- 旧 config 可继续运行或只读查看。

旧产物目录的兼容原则：

- 旧 `projects/<project>/idea`、`projects/<project>/exp`、`projects/<project>/analysis_reports`、`projects/<project>/writing` 路径必须原地保留。
- 旧项目不是新的 result bundle，不能强行要求通过 `ara bundles validate`。
- ARA 通过 `python -m ara legacy list --json` 和 `python -m ara legacy inspect <project> --json` 建立只读目录索引。
- 旧项目索引只做发现、分类和引用，不移动、不删除、不重写历史 artifact。
- 新系统如需复用旧项目，应生成 sidecar result bundle 或 release bundle，引用旧 artifact 的稳定相对路径。
- `projects/blockchain-*` 默认映射到 `abra`，旧 AI 项目默认映射到 `aira`，数学或 Lean 相关旧项目映射到 `amra`。

新项目必须使用 lab manifest 和 bundle。

### 13.3 旧配置兼容

支持旧 domain 名：

```text
blockchain_security -> abra
ara_math -> amra
ai -> aira
```

迁移期允许旧配置映射到新 lab id。

## 14. 实施路线

### 阶段 0：冻结命名和契约

任务：

- 确定仓库名：`ara`、`amra`、`abra`、`aira`。
- 为每个领域定义 `research_lab.yaml` schema。
- 定义通用 result bundle schema。
- 在 ARA 中新增 lab registry 草案。

验收：

- 本 spec 合入。
- 命名稳定为 `ara`、`amra`、`abra`、`aira`。

### 阶段 1：ARA 平台补齐文献和 idea gate

任务：

- 新增 `ara/literature/`。
- 支持论文元数据抓取、索引、摘要和 claim 抽取。
- 新增 prior-art table。
- 新增 novelty assessment。
- 新增 idea seed bank。
- 在进入 `study_plan` 前强制执行创新度检查。

验收：

```bash
python -m ara literature scout --topic "agentic theorem proving"
python -m ara ideas evaluate path/to/idea.md
```

输出：

```text
literature_review.md
prior_art_table.csv
novelty_assessment.json
idea_seed_bank.json
```

### 阶段 2：ARA 平台支持外部 lab

任务：

- 新增 `ara/labs/registry.py`。
- 新增 manifest parser。
- 新增 bundle ingester。
- 新增 claim checker。
- 让 ARA 优先通过 manifest 调用外部仓库。
- 当前 config 中的 external repositories 改成 manifest 驱动。

验收：

```bash
python -m ara labs list
python -m ara labs inspect abra
python -m ara bundles validate path/to/result_bundle
```

### 阶段 3：ABRA 接入

任务：

- `abra` 内新增 `research_lab.yaml`。
- 按 ABRA spec 新增 agent 层。
- 输出 `evidence_bundle.json`。
- ARA 读取 ABRA bundle 写论文。
- 已完成物理仓库更名为 `abra`，旧名只作为 legacy alias 保留。

验收：

- ARA 能通过 manifest 找到 ABRA。
- ABRA 能运行 replay feasibility MVP。
- ARA 能正确区分 L1/L4/L6 evidence。

### 阶段 4：AMRA 接入

任务：

- `amra` 作为数学领域仓库继续重构。
- 新增 `research_lab.yaml`。
- 输出 `amra_result_bundle`。
- ARA 可以提出数学 idea 并调用 AMRA proof campaign。
- ARA 写数学论文时读取 Lean verification metadata。

验收：

- AMRA 输出 proof bundle。
- ARA 不把 proof sketch 写成 Lean verified。
- 至少跑通一个已知题目的 proof / formalization report。

### 阶段 5：AIRA 拆分

任务：

- 新建 `aira` 仓库。
- 从 ARA 迁移 AI 实验代码、benchmark、数据配置和模型配置。
- ARA 内保留 shim 或迁移说明。
- AIRA 新增 agent loop、tool registry、dataset registry、model registry。
- AIRA 输出 experiment result bundle。
- 将原 ARA 的生产级 AI 实验执行能力拆成 AIRA 后续任务包：受控脚本 runner、外部/缓存数据适配、模型版本策略、ablation/error-analysis/statistical testing、跨 run memory 和 ARA production handoff profile。默认 smoke 仍必须保持本地确定性，生产 profile 必须显式开启并记录资源策略。

验收：

- 新 AI 论文项目不再在 ARA 内部运行实验。
- AIRA 可以独立运行 benchmark。
- ARA 可以消费 AIRA bundle 写 AI 论文。
- AIRA 生产级 profile 完成后，ARA 只通过 `research_lab.yaml` 和 result bundle 消费其输出，不 import AIRA 内部实验代码。

### 阶段 6：独立复现门禁

任务：

- 新增 `ara/reproduction/`。
- 定义 `reproduction_bundle` schema。
- 实现独立复现 agent。
- 支持只读论文和配套复现包的复现流程。
- 把复现结果接入 pipeline status。

验收：

```bash
python -m ara reproduce run path/to/reproduction_bundle
```

输出：

```text
independent_reproduction_report.md
reproduction_status.json
```

如果复现状态为 `fail`，项目不能标记为完成。

### 阶段 7：ARA 主仓库物理改名

任务：

- `auto-research-agent` 改名为 `ara`。
- Python 包保留 `ara`。
- README 更新为 ARA 平台说明。
- 旧路径保留 symlink 或迁移说明。

验收：

```bash
python -m ara --help
python -m ara labs list
python -m ara bundles validate examples/sample_bundle
```

### 阶段 8：统一 dashboard

任务：

- ARA dashboard 读取各领域 manifest。
- 展示各领域 runs。
- 展示 paper projects。
- 展示 claim/evidence/proof 状态。

验收：

- 可看到 AMRA proof status。
- 可看到 ABRA evidence status。
- 可看到 AIRA experiment status。
- 可看到 ARA writing/revision status。

## 15. 测试计划

ARA 单元测试：

- literature scout。
- prior-art table generation。
- novelty assessment。
- manifest parser。
- lab path fallback。
- bundle schema validation。
- claim checker。
- reproduction bundle validation。
- independent reproduction checker。
- old domain alias mapping。

ARA 集成测试：

```bash
python -m ara labs list
python -m ara labs inspect amra
python -m ara labs inspect abra
python -m ara labs inspect aira
python -m ara bundles validate tests/fixtures/amra_bundle
python -m ara bundles validate tests/fixtures/abra_bundle
python -m ara bundles validate tests/fixtures/aira_bundle
python -m ara reproduce run tests/fixtures/reproduction_bundle
```

领域仓库测试：

- CLI help。
- tool registry list。
- one short agent run。
- artifact manifest generated。
- result bundle generated。
- ARA bundle validation passed。
- reproduction bundle generated。

## 16. 风险

### 16.1 ARA 过度空心化

ARA 不应退化为简单 LaTeX 写作器。公开 ARA 仍然要负责文献调研、研究 idea、领域路由、计划、调度、claim 检查、公开草稿和最终复现门禁；完整 manuscript writing/revision 通过私有插件显式接入。

### 16.2 文献阶段变成形式主义

如果 literature scouting 只是堆参考文献，不抽取 claim、方法、限制和开放问题，就无法真正支持 idea 生成。文献阶段必须产出 prior-art table 和 novelty assessment。

### 16.3 领域仓库重复造轮子

各领域仓库可能重复实现 LLM client、command runner、artifact manifest helper。短期允许重复，等契约稳定后再考虑抽取薄的 shared core。

### 16.4 名字过度抽象

`amra`、`abra`、`aira` 都是短名，必须在 README 和 manifest 中写清全称、领域和能力，否则外部不容易理解。

### 16.5 证据语义混淆

ARA 写论文时必须尊重领域 bundle：

- AMRA 的 Lean verified。
- ABRA 的 evidence level。
- AIRA 的 reproducibility report。

不同领域的“验证”不能混用。

### 16.6 迁移破坏旧项目

旧 ARA 项目很多，不能一次性改路径。必须保留 alias、fallback 和历史 artifact。

### 16.7 复现门禁被弱化

独立复现 agent 如果能读取内部运行日志，就会失去意义。复现输入必须限制为论文和 reproduction bundle。复现失败时，项目状态必须是失败或退回修复，不能用人工解释绕过。

## 17. 不做事项

本轮重构不做：

- 把所有领域仓库放进 ARA 主仓库。
- 把所有领域 agent 抽成一个通用大框架。
- 删除旧项目 artifact。
- 一次性改写所有历史论文。
- 让 ARA 直接 import AMRA / ABRA / AIRA 内部模块。
- 把 AI、数学、区块链的环境依赖装进同一个 ARA venv。

## 18. 最终建议

命名：

- 使用 `ara`、`amra`、`abra`、`aira`。
- 如需强调 ARA 家族关系，在文档和 UI 中使用 `ARA Math`、`ARA Blockchain`、`ARA AI` 作为 display label。

架构：

- ARA 是平台，不是领域实验室。
- 每个领域仓库内部同时包含 lab 层和 agent 层。
- lab 层可被人、ARA 和本仓库 agent 调用。
- agent 层负责多轮自主研究。
- memory 层保留领域长期经验。
- bundle 层向 ARA 输出可写论文的可信产物。
- ARA 在写完论文后必须用独立复现 agent 验证论文和配套复现包。

实施：

- 先稳定 manifest 和 bundle 契约。
- 同时补齐文献调研和创新度检查。
- 再接入 ABRA 和 AMRA。
- 再拆出 AIRA。
- 再增加最终独立复现门禁。
- 最后才做物理仓库改名和 shared core 抽取。

一句话目标：

> ARA 负责从文献中形成值得推进的研究问题，把领域仓库产生的可信研究产物写成论文，并用独立复现门禁证明论文结果可复现；AMRA、ABRA、AIRA 负责在各自真实环境中产生可信研究产物。
