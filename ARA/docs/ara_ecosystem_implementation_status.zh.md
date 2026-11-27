# ARA 生态 Spec 实现状态矩阵

> 历史快照：本文记录 2026-05-21 的实现状态和测试基线，不再作为当前状态表。
> 当前流水线与目录边界见 `docs/current_architecture.zh.md`。

日期：2026-05-21

本文逐项对照 `docs/ara_ecosystem_refactor_spec.zh.md` 的 requirement ID，记录当前实现真相、证据、缺口和后续任务。本文是动态状态表；稳定目标仍以 spec 为准。

## 状态定义

| 状态 | 含义 |
| --- | --- |
| `done` | 目标已按当前定义完整实现，并有测试、CLI 或代码证据。 |
| `mvp_done` | 最小可用版本已完成，可被其他模块调用，但距离生产级目标仍有明显增强空间。 |
| `partial` | 已有重要代码或接口，但目标闭环尚未完成。 |
| `in_progress` | 正在开发或已拆分任务，但尚不能作为可用能力。 |
| `blocked` | 受外部条件或上游任务阻塞。 |
| `not_started` | 还没有实质实现。 |
| `superseded` | 原目标被后续架构决策替代。 |

## 最近验证

```text
ARA:  python3 -m pytest -q                         -> 173 passed, 1 skipped
ABRA: python3 -m pytest -q                         -> 18 passed
AMRA: python3 -m pytest -q                         -> 263 passed
AIRA: python3 -m aira run-local-benchmark --out /tmp/aira_local_check --json -> pass, enriched local benchmark bundle
AIRA: python3 -m aira agent smoke --out /tmp/aira_agent_check --json -> pass, ARA handoff-ready agent bundle
AIRA: python3 -m aira migrate inventory --source ../ara --json -> pass, legacy ARA AI/ML responsibilities inventoried
AIRA: python3 -m aira agent production-smoke --out /tmp/aira_prod_agent_bundle --json -> pass, ara-production handoff bundle
ARA:  python3 -m ara labs list --json              -> abra/aira/amra found valid
ARA:  python3 -m ara pipeline run --bundle-backed --lab aira --dispatch-mode smoke --json -> pending, local AIRA bundle ingested
ARA:  python3 -m ara pipeline run --bundle-backed --lab aira --dispatch-mode production-open --json -> pending, AIRA ara-production-open bundle ingested and draft PDF emitted
ARA:  python3 -m ara pipeline run --bundle-backed --lab amra --dispatch-mode known-problem-smoke --json -> pending, local AMRA bundle ingested
ARA:  python3 -m pytest -q tests/test_manifest_dispatch.py tests/test_orchestrator_bundle_path.py tests/test_lab_interfaces.py tests/test_reproduction_gate.py -> 47 passed
ARA:  python3 -m ara reproduce run tests/fixtures/reproduction_bundle --out /tmp/ara_repro_gate --json -> pass, 5 checks
ARA:  python3 -m pytest -q tests/test_reproduction_gate.py tests/test_release_completion.py -> 13 passed
ARA:  python3 -m ara dashboard build --json --out /tmp/ara_dashboard.md -> domain_runs indexed for AMRA/ABRA/AIRA
ARA:  python3 -m pytest -q tests/test_unified_dashboard.py tests/test_project_status_catalog.py -> 4 passed
ARA:  python3 -m ara top-venue profiles --validate --json -> valid profile catalog
ARA:  python3 -m pytest -q tests/test_top_venue_profiles.py tests/test_cli.py -> 19 passed
ARA:  python3 -m pytest -q tests/test_claim_evidence_scoring.py tests/test_private_manuscript_handoff.py -> 8 passed
```

## 总览

| Requirement ID | 状态 | 当前证据 | 主要缺口 | 下一任务 |
| --- | --- | --- | --- | --- |
| `REQ-GOV-001` | `done` | 本文件；`.engineering/spec_tasks.yaml`；`docs/decisions/2026-05-19-public-drafting-private-manuscript.zh.md` | 需要后续开发每次同步维护 | `SPEC-GOV-KEEPALIVE` |
| `REQ-NAME-001` | `done` | 本地仓库 `ara`、`amra`、`abra`、`aira`；旧路径 symlink | 远端/公开仓库设置仍需按发布节奏确认 | `RELEASE-NAMING-AUDIT` |
| `REQ-ARA-LIT-001` | `done` | `ara/literature/memory.py`、`ara/literature/literature_memory.json`、`ara/literature/scout.py`、`ara/literature/novelty.py`；`python3 -m ara literature scout --topic "agentic theorem proving" --json`；`python3 -m pytest -q tests/test_literature_gate.py tests/test_cli.py` | 仍是本地 deterministic memory，不做 live paper retrieval；记忆质量依赖导入 metadata 或内置 fixture | 后续按具体领域扩展 paper ingestion |
| `REQ-ARA-LAB-001` | `mvp_done` | `ara/labs/registry.py`、`manifest.py`、`dispatcher.py`；`python3 -m ara labs list --json` 能发现三个 lab；`python3 -m ara pipeline run --bundle-backed --lab aira --dispatch-mode smoke --json`、`--dispatch-mode production-local`、`--dispatch-mode production-open` 和 `--lab amra --dispatch-mode known-problem-smoke` 会执行 manifest-allowed 本地 bundle producer | 非 dry-run profile 目前覆盖 AIRA smoke/local/production-local/production-open 和 AMRA known-problem smoke；ABRA production bundle producer 仍待接入 | `ABRA-AGENT-001` |
| `REQ-ARA-BUNDLE-001` | `mvp_done` | `ara/labs/bundle_ingest.py`、`claim_checker.py`；三类 fixture bundle 已使用 canonical `drafting_brief.md`；`writing_brief.md` 仅作为 legacy alias 保留；AIRA ara-production handoff 会检查 manifest dispatch metadata 和 required reproduction gate input files | 外部领域 producer 仍需按各自发布节奏迁移到 canonical brief；ARA 会继续兼容旧字段 | 后续按领域 producer 硬化 |
| `REQ-ARA-PIPE-001` | `mvp_done` | `ara/pipeline_contract.py`；orchestrator dry-run；non-dry-run AIRA smoke、AIRA production-local/open handoff 和 AMRA known-problem smoke 会本地执行 manifest-approved bundle producer、等待 result bundle、ingest bundle、写 `pipeline_run/status/events/results`，并在 claim-backed drafting 通过后产出 `drafts/claim_backed/*` 草稿包 | 尚未自动构建 release bundle，ABRA profile 和失败恢复监控需扩展；AI/ML 实验运行在 AIRA repo 内完成，ARA 只消费 manifest 和 bundle | `ABRA-AGENT-001` |
| `REQ-ARA-DRAFT-001` | `done` | `ara/agents/drafting.py`；公开 pipeline stage 为 `drafting`；bundle-backed path 会从 allowed claim context 写出 `drafts/claim_backed/draft_manuscript.pdf`、`draft_manuscript.tex`、中文伴随稿 `draft_manuscript.zh.md` / `.tex` / `.pdf`、`figures/*`、`figure_manifest.json`、`references.bib`、`reference_audit.json`、`citation_coverage.md`、`manuscript_scaffold.md`、claim/evidence matrix、figure options、author decisions、context JSON 和 metadata；PDF 标题/页眉/页脚标记 DRAFT，状态标记为 paper draft，含候选标题、摘要变体、充实论文正文、候选参考文献、PaperBanana 系统架构/实验流程图、结果图、证据覆盖图、机制诊断图、证据表、编辑批注、审稿人初评和作者决策点；live reference validator 支持 Crossref / OpenAlex / DBLP / arXiv / Semantic Scholar / curated fallback 多源核对 | 草稿 PDF 仍是 human-in-the-loop 初稿，不替代私有正式 manuscript writer；默认配置面向生产目标，参考文献 live lookup 和 require live verification 打开，并记录来源、匹配标题、DOI 和 URL；离线测试显式使用 `config.test.yaml` 或内联测试配置；不把页数作为固定约束；后续可扩展更多领域模板 | 后续按领域模板扩展 |
| `REQ-ARA-REPRO-001` | `done` | `ara/reproduction/*`、`ara/release/*`；release completion tests；独立 workspace 复现 fixture；`expected_results.json` 支持 ABRA replay/evidence、AMRA Lean/proof、AIRA benchmark 三类本地 deterministic domain templates；`python3 -m ara reproduce run tests/fixtures/reproduction_bundle --out /tmp/ara_repro_gate --json` 产出 5 个 passing checks | 公开 gate 仍刻意只做静态本地证据检查，不执行 live RPC、live model API 或长 Lean campaign；生产级长任务应留在领域仓库自己的 release 节奏中 | 后续按 dashboard/release 需求展示 template 结果 |
| `REQ-ARA-DASH-001` | `done` | `ara/catalog/*`、`ara/dashboard/*`；dashboard/catalog tests；`python3 -m ara dashboard build --json --out /tmp/ara_dashboard.md` 现在输出 `domain_runs`，覆盖 AMRA proof、ABRA replay/evidence、AIRA benchmark/experiment 的本地状态表 | 状态来源仍限本地 reports/bundles/manifests/fixtures，不执行 live RPC、live model API 或长 Lean campaign | 后续按 operator 需求扩展展示 |
| `REQ-COMPAT-001` | `done` | `ara/migration/rename.py`；旧路径 symlink；legacy inspect/export sidecar | 旧项目 sidecar/release 的持续清点仍需维护 | `LEGACY-SIDECAR-AUDIT` |
| `REQ-ABRA-001` | `mvp_done` | `/home/biostar/work/projects/abra/research_lab.yaml`；`python3 -m abra --help`；bundle/replay/evidence modules；`python3 -m abra agent run`；agent memory/evidence review/ARA sidecars | 多轮 agent loop 已完成；剩余缺口是真实只读 archive replay、repo 级 incident/finding memory 和 production ARA contract regression | ABRA repo 内 `ABRA-ARCHIVE-REPLAY-001`、`ABRA-INCIDENT-MEMORY-001`、`ABRA-ARA-PRODUCTION-CONTRACT-001` |
| `REQ-AMRA-001` | `mvp_done` | `/home/biostar/work/projects/amra/research_lab.yaml`；AMRA CLI proof/formalization commands；263 tests pass；ARA `known-problem-smoke` 会触发 AMRA 本地 smoke、materialize ARA handoff、validate/ingest `amra_result_bundle`；统一 dashboard 已索引 AMRA `lean_verified` proof status | 完整多问题 campaign、长运行恢复仍需扩展 | 后续按 AMRA release 节奏扩展 |
| `REQ-AIRA-001` | `mvp_done` | `/home/biostar/work/projects/aira/research_lab.yaml`；`python3 -m aira run-local-benchmark --out <dir> --json`；`python3 -m aira agent smoke --out <dir> --json`；dataset/model/benchmark registry；ablation report；error analysis；bundle-local run ledger 和 experiment memory；ARA handoff metadata | 当前是本地确定性实验 MVP，不含外部数据集、GPU/训练作业、live model API 或跨 run 共享 memory service；生产级本地 profile 由 `REQ-AIRA-PROD-001` 跟踪 | 后续按 AIRA 新 profile 扩展 |
| `REQ-AIRA-PROD-001` | `done` | AIRA 已提供 `production-local` 和 `production-open` runner/registry/ARA validation profile；`production-open` 显式允许下载、外部数据集、package install、GPU、external command 和 live model/API；ARA 通过 `python3 -m ara pipeline run --bundle-backed --lab aira --dispatch-mode production-open --json` 只按 manifest 和 bundle contract 消费 | production-open 非确定性，发布级论文仍需 operator 记录外部数据、模型/API、GPU、package、license 和 credential attestation；ARA release 完成还需要显式 paper/reproduction/release inputs | 后续按真实 provider adapter 和 release build 需求扩展 |
| `REQ-MANUSCRIPT-001` | `done` | `/home/biostar/work/projects/ara-manuscript-private`；`ManuscriptOrchestrator`；private tests pass | 私有插件安装/发布方式和权限策略仍可加强 | `MANUSCRIPT-PLUGIN-PACKAGING` |
| `REQ-ARA-TOPVENUE-001` | `done` | `ara/top_venue_profiles.py` 定义 ARA-owned domain profile、venue profile、contribution type、desk-reject risk、required submission item schema 和 deterministic defaults；`ara/contribution_model.py` 与 `ContributionModelAgent` 从 literature/prior art 和 validated result bundle 输出 contribution/evidence/risk artifacts；`ara/research_deepening.py` 把 weak main claim 和 evidence gaps 转换为 AIRA/AMRA/ABRA/future-lab task packages，并通过 writing gate 阻断或 retarget 正式写作；AIRA 顶刊证据补强默认走 `production-open`/`production-local` profile；`ara/claim_evidence_scoring.py` 对 main claims 执行 venue sufficiency、field evidence、prior-art risk、reference audit、release/reproduction readiness 评分；`ara/private_manuscript_handoff.py` 写出 pointer-only `ara-manuscript-private` handoff bundle；`ara/top_venue_improvement_loop.py` 和 `python3 -m ara top-venue improve-loop ...` 将 score、deepening plan、manifest-approved domain-lab dispatch、bundle validation、rescore 和 private handoff 连接成预算受限闭环；`python3 -m pytest -q tests/test_claim_evidence_scoring.py tests/test_private_manuscript_handoff.py`；`PYTHONPATH=. pytest -q tests/test_research_deepening_planner.py tests/test_top_venue_improvement_loop.py tests/test_manifest_dispatch.py tests/test_lab_interfaces.py` | ARA 仍只做公开控制层和 pointer-only handoff，不生成正式 manuscript；私有正式稿和 submission package 由 `ara-manuscript-private` 负责；闭环能执行/验证 follow-up bundle，但不能替代真实研究问题设计、真实 reference audit 和 release bundle | completed |
| `REQ-MANUSCRIPT-TOPVENUE-001` | `done` | `ara-manuscript-private` commits `156bb4c`、`6d8788c`；`ara_manuscript_private/orchestrator.py` 强制 private workspace-only output boundary；`ara_manuscript_private/workspace.py`、`tools/chinese_companion.py`、`topvenue_review.py`、`tools/topvenue_review.py`、`tools/external_feedback.py`；workspace manifest/hash/version records；pointer-only ARA return metadata；top-venue reviewer simulation with score metadata；external feedback ingestion；revision/rebuttal strategy；required forms；submission package builder；英文正式稿和中文伴随稿归档；`python3 -m pytest -q tests/test_orchestrator.py tests/test_topvenue_workspace.py tests/test_topvenue_review.py tests/test_chinese_companion.py` | 正式稿、中文正式伴随稿、review cache、revision plan 和 submission package 默认保存在 `ara-manuscript-private/workspaces/<project>`；私有 orchestrator 会把 formal writing/revision 的项目根目录切到该私有 workspace；公开 ARA 只记录 pointer/hash/status/release metadata，公开正文产物只保留 draft | completed |

## 关键判断

- 当前 ARA 公开默认 pipeline 已经从完整写作改为 `drafting`，符合公开发布边界。
- 新 bundle-backed pipeline 已具备 AIRA smoke、AIRA production-local/open handoff 与 AMRA known-problem smoke 的非 dry-run 本地执行闭环：manifest allowlist/safety 校验、命令执行、bundle 等待、ingest、durable pipeline state。独立 reproduction gate 现在还能在 release 前对 ABRA replay/evidence、AMRA Lean/proof、AIRA benchmark 三类静态本地证据模板做 deterministic 检查；统一 dashboard/catalog 会把这些本地 domain run 状态汇总到 `domain_runs`。它仍不是完整自动研究闭环，因为 release build、ABRA production profile 和长运行恢复还需要后续任务。
- 领域仓库都已经具备 manifest 和基础 CLI，但实现深度不均：AMRA 最成熟，ABRA 是安全研究 MVP，AIRA 已具备 production-local 和 production-open 实验 handoff；ARA 侧只消费 manifest 和 bundle，不恢复旧 AI/ML runner。
- 面向顶刊/顶会的正式论文质量跃迁已经完成本轮 6 个任务包并补上公开侧闭环控制器：ARA 具备 venue profile、contribution model、research deepening plan、claim/evidence scoring、bounded improvement loop 和 pointer-only private handoff；`ara-manuscript-private` 具备 workspace manager、review/revision loop、external feedback ingestion 和 submission package builder。
- 后续开发优先级应集中在 ABRA 的 archive replay/memory/ARA production contract、AMRA 的 proof/Lean/library partial requirement、release build/恢复监控，以及新增的 top-venue private manuscript handoff；ARA 侧不再把旧 AI 实验代码留在平台主线中扩展。

## 更新规则

每次完成开发任务后，必须同步更新：

1. 本状态矩阵中的状态、证据、缺口和下一任务。
2. `.engineering/spec_tasks.yaml` 中对应任务状态和验收命令。
3. 如改变架构边界，在 `docs/decisions/` 新增决策记录。
4. 如改变稳定目标，在 `docs/ara_ecosystem_refactor_spec.zh.md` 更新 requirement ID 或新增 ID。
