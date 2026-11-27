# 跨领域顶刊/顶会正式论文产线 Spec

日期：2026-05-21

状态：已实现的历史规格（私有稿件为可选层；当前默认流水线见 `current_architecture.zh.md`）

相关 requirement：

- `REQ-ARA-TOPVENUE-001`
- `REQ-MANUSCRIPT-TOPVENUE-001`
- `REQ-MANUSCRIPT-001`
- `REQ-ARA-LIT-001`
- `REQ-ARA-LAB-001`
- `REQ-ARA-BUNDLE-001`
- `REQ-ARA-REPRO-001`

## 1. 背景

公开 ARA 已经拆成平台层：文献调研、novelty gate、领域 lab 调度、result bundle ingest、claim checking、公开 drafting、release/reproduction gate。完整投稿式论文写作、自动审阅、target-score revision 和 night-run 已拆到私有 `ara-manuscript-private` 插件。

老管线生成过完整论文，但容易把轻量实验、局部经验现象或窄方法包装成正式稿。面向顶刊/顶会时，问题不只是写作质量，而是研究产线是否能系统性提升贡献强度、证据深度、目标 venue 匹配度和审稿抗压能力。

本 spec 定义一条跨领域正式论文产线。它服务 AI/ML、计算机系统、数学、区块链安全，以及未来经济学、材料、生化等领域。核心原则是：

> ARA 负责跨领域研究质量控制、证据编排和领域任务分发；领域仓库负责真实实验/证明/仿真/案例/数据；`ara-manuscript-private` 负责正式投稿稿、返修和投稿包。正式稿默认保存在私有仓库 workspace，不写入公开 ARA 仓库。

## 2. 非目标

- 不把公开 `DraftingAgent` 升级成自动投稿稿生成器。
- 不让 ARA 恢复领域实验执行能力；AI/ML 由 AIRA，数学由 AMRA，区块链由 ABRA，未来领域由对应 lab 执行。
- 不把 ML 的贡献标准写死为所有领域标准。
- 不把私有 manuscript 源文件、review cache、投稿包默认复制到公开 ARA。
- 不承诺无人类作者审阅即可投稿；顶刊/顶会产线必须保留人工决策和伦理边界。

## 3. 分层架构

```text
ARA platform layer
  - literature / prior art
  - novelty gate
  - target venue profile
  - contribution model
  - research deepening planner
  - domain evidence plan
  - lab dispatch
  - result bundle ingest
  - claim/evidence scoring
  - release/reproduction gate
  - public metadata and status catalog

Domain lab layer
  - AIRA / AMRA / ABRA / future econ / materials / biochem labs
  - real experiments, proofs, simulations, data work, prototypes, case studies
  - domain-specific memory and evidence
  - result bundle export

Private manuscript layer
  - ara-manuscript-private
  - formal manuscript writing
  - top-venue reviewer simulation
  - revision and rebuttal strategy
  - submission package
  - private manuscript workspace and audit cache
```

## 4. 目标管线

顶刊/顶会正式论文产线必须是 bundle-backed，并显式接入私有 manuscript 插件：

```text
research intake
 -> literature scout / prior-art landscape
 -> novelty gate
 -> target venue profile
 -> contribution model
 -> research deepening plan
 -> domain evidence plan
 -> domain lab dispatch
 -> result bundle ingest
 -> claim/evidence scoring
 -> private manuscript handoff
 -> private manuscript writing
 -> private reviewer simulation
 -> revision / rebuttal strategy
 -> private submission package
 -> ARA release/reproduction gate
```

其中 `research deepening plan` 不能直接生成最终稿。它必须输出给领域仓库执行的任务包，例如更多实验、理论推导、形式化证明、系统扩展、案例研究、稳健性分析、反例分析、数据补充或原型实现。

## 5. 跨领域贡献模型

ARA 必须用通用贡献模型描述研究，而不是写死某个领域的标准。

贡献类型至少包括：

- `theoretical`：新理论、新定理、新机制解释。
- `methodological`：新方法、新算法、新流程。
- `systems`：新系统、新架构、新工程原则。
- `empirical`：新现象、新 benchmark、新系统性实验。
- `artifact`：数据集、工具、benchmark、复现包、协议。
- `application`：特定领域应用突破。
- `formalization`：形式化定义、证明、verified library。
- `case_study`：高价值案例、事故复盘、机制分析。
- `negative_result`：反例、复现失败、边界条件。
- `survey_perspective`：综述、框架化整理、观点型贡献。

每个贡献必须有：

```json
{
  "claim_id": "contrib-1",
  "contribution_type": "methodological",
  "field": "ai_ml",
  "target_venue_family": "top_ml_conference",
  "novelty_basis": ["prior_art_gap", "new_mechanism"],
  "required_evidence": ["benchmark", "ablation", "statistical_test", "error_analysis"],
  "current_evidence": ["local_bundle:artifacts/metrics_table.csv"],
  "gap_severity": "major",
  "deepening_tasks": ["aira:run_cross_dataset_ablation", "aira:add_baseline_family"]
}
```

## 6. 领域 Profile

领域差异通过 domain profile 表达。ARA 核心只读取 profile，不硬编码领域逻辑。

```yaml
domain_id: ai_ml
display_name: Artificial Intelligence / Machine Learning
evidence_types:
  - benchmark
  - ablation
  - statistical_test
  - error_analysis
  - dataset_model_registry
claim_strength_rules:
  main_claim_requires:
    - reproduced_or_confirmed_result
    - baseline_comparison
    - uncertainty_or_statistical_test
handoff_lab: aira
```

初始领域 profile：

| 领域 | 领域仓库 | 关键证据 |
| --- | --- | --- |
| AI/ML | `aira` | benchmark、dataset/model registry、baseline、ablation、error analysis、statistical testing、resource/license/provenance |
| 计算机系统 | future systems lab 或 AIRA/专用 lab | architecture、throughput、latency、scalability、fault tolerance、cost、deployment trace |
| 数学 | `amra` | theorem statement、proof plan、lemma dependency、Lean/formal verification、library promotion gate |
| 区块链安全 | `abra` | threat model、fork replay、exploit trace、incident corpus、invariant test、patch evaluation、responsible disclosure |
| 经济学 | future economics lab | identification strategy、econometric model、dataset provenance、robustness、placebo/falsification tests |
| 材料 | future materials lab | simulation、synthesis route、characterization、property measurement、replicate/protocol evidence |
| 生化 | future biochem lab | assay design、controls、replicates、mechanism validation、protocol、ethics/compliance |

## 7. Venue Profile

顶刊/顶会目标必须显式建模。Venue profile 不只记录格式要求，还记录贡献门槛和 desk-reject 风险。

```yaml
venue_id: generic_top_tier
field: cross_domain
expects:
  - clear_primary_contribution
  - strong_prior_art_positioning
  - evidence_matching_claim_strength
  - broad_or_deep_insight
  - reviewer_objection_preemption
reject_risks:
  - narrow_empirical_increment
  - insufficient_theory_or_mechanism
  - weak_related_work
  - unsupported_generalization
  - missing_submission_required_forms
required_checks:
  - contribution_information_or_equivalent
  - ethics_or_artifact_statement_if_required
  - reproducibility_or_data_availability_statement
```

每次正式稿生成前必须产出：

```text
venue_profile.json
contribution_alignment.md
desk_reject_risk_report.json
required_submission_items.md
```

编辑意见或拒稿意见进入系统时，必须转换为通用 signals：

```json
{
  "submission_blocker": ["missing_required_form"],
  "venue_mismatch": true,
  "perceived_contribution": "narrow_empirical_increment",
  "missing_elevation": ["generalizable_insight", "field_significance"],
  "recommended_actions": ["revise_contribution_model", "run_deepening_plan", "retarget_venue"]
}
```

## 8. Research Deepening Planner

该 planner 的职责是把“贡献不够强”转化为领域 lab 可执行任务，而不是要求写作层包装。

输出：

```text
research_deepening_plan.json
domain_evidence_tasks.yaml
expected_claim_upgrade.md
go_kill_criteria.md
```

任务类型示例：

- AI/ML：跨数据集验证、强 baseline、消融、统计检验、error analysis、resource/cost analysis。
- 计算机系统：负载模型、规模实验、故障注入、端到端 benchmark、部署约束。
- 数学：关键引理、反例搜索、Lean formalization、proof dependency audit。
- 区块链：fork replay、真实 exploit trace、patch/invariant evaluation、incident comparison。
- 经济学：识别假设、稳健性、替代模型、placebo test、数据清洗审计。
- 材料：仿真与表征对应、合成参数、重复实验、property distribution。
- 生化：controls、replicates、dose response、mechanism validation、protocol completeness。

`research_deepening_plan` 可以阻断正式稿写作：若主贡献证据强度低于目标 venue profile 的阈值，系统应建议继续执行领域任务或更换投稿目标。

## 9. Claim/Evidence Scoring

正式稿只能使用通过 claim/evidence scoring 的主张。

每个 claim 应输出：

```json
{
  "claim_id": "claim-001",
  "claim_text": "...",
  "role": "main_contribution",
  "domain": "ai_ml",
  "evidence_refs": ["result_bundle:artifacts/metrics_table.csv"],
  "evidence_level": "confirmed_with_reproduction",
  "venue_sufficiency": "insufficient|borderline|sufficient|strong",
  "allowed_in_private_manuscript": true,
  "allowed_in_public_draft": true,
  "required_author_decisions": ["scope wording", "target venue"]
}
```

对顶刊/顶会，`main_contribution` 至少应达到 `sufficient`。低于阈值的 claim 只能进入 limitations、future work、appendix 或 reviewer-risk section。

## 10. 私有正式稿 Workspace 和存储策略

正式稿默认保存在 `ara-manuscript-private`，不保存在公开 ARA。私有 orchestrator 必须在 formal `writing` / `revision` 启动前把 `output.projects_dir` 切到 `ara-manuscript-private/workspaces` 边界；如果输入来自公开 ARA 项目，只能把 `idea/`、`exp/`、`analysis_reports/`、`ara_outputs/` 等非 manuscript handoff 输入镜像到私有 workspace，不能把正式稿 source/PDF 写回公开 ARA。

推荐目录：

```text
ara-manuscript-private/workspaces/<project>/
  manuscript/
    main.tex
    main.pdf
    main.zh.md
    main.zh.tex
    main.zh.pdf
    figures/
    tables/
  reviews/
    synthetic_review_round_01.json
    external_review_imports/
  revisions/
    revision_plan_01.md
    response_draft.md
  submission_package/
    cover_letter.md
    required_forms/
    artifact_statement.md
  manuscript_manifest.json
```

公开 ARA 只保存或索引：

```text
projects/<project>/
  manuscript_handoff/
    manuscript_manifest_pointer.json
    contribution_alignment.json
    evidence_score_summary.json
  release/
    release_manifest.json
```

`manuscript_manifest_pointer.json` 只能记录路径、hash、版本、状态和 release eligibility，不复制私有正文。

```json
{
  "schema": "ara.private_manuscript_pointer.v1",
  "project": "project-id",
  "private_workspace": "../ara-manuscript-private/workspaces/project-id",
  "manifest_path": "../ara-manuscript-private/workspaces/project-id/manuscript_manifest.json",
  "paper_pdf_sha256": "...",
  "paper_tex_sha256": "...",
  "status": "ready_for_release",
  "export_policy": "pointer_only_by_default"
}
```

只有用户显式执行 export/release 命令时，ARA 才能把最终稿作为 release bundle 成员复制到指定发布目录；公开仓库默认不追踪这些文件。

正式稿和公开草稿都必须同步生成中文伴随稿。公开 ARA 的中文产物只能随 `drafts/` 下的 paper draft 一起出现；正式稿中文伴随稿只能随私有正式稿一起写入 `ara-manuscript-private/workspaces/<project>`，并按 pointer-only contract 对公开 ARA 暴露 hash、版本和路径元数据。

## 11. 私有 Manuscript 插件职责

`ara-manuscript-private` 需要扩展为顶刊/顶会正式稿引擎，至少包含：

- `ManuscriptWorkspaceManager`：管理私有 workspace、manifest、hash、版本。
- `FormalManuscriptWriter`：从 evidence-scored bundle 写正式稿。
- `FormalChineseCompanionBuilder`：为英文正式稿输出中文伴随 `main.zh.md` / `main.zh.tex` / best-effort `main.zh.pdf`。
- `VenueStyleAdapter`：按目标 venue 适配结构、篇幅、格式、submission checklist。
- `TopVenueReviewerSimulator`：模拟编辑 desk reject 和多 reviewer objections。
- `RevisionStrategyAgent`：把模拟/真实 review 转化为重写和补实验任务。
- `ExternalFeedbackIngestor`：解析编辑/审稿意见，输出通用 revision signals。
- `SubmissionPackageBuilder`：生成 cover letter、required forms、artifact/data statement。

私有插件不得把这些模块复制回公开 ARA。公开 ARA 只通过 plugin manifest 和 handoff contract 调用。

`TopVenueReviewerSimulator` 的分数是管线自评/预审启发式分数，必须带 `score_metadata` 标明 `score_kind=deterministic_pipeline_self_review_preflight`，不得被 UI 或报告描述成外部审稿人分数、人工专家评分或接收概率。

## 12. ARA 与私有插件 Handoff Contract

ARA 传给私有插件：

```text
validated_result_bundle/
claim_evidence_scores.json
venue_profile.json
contribution_alignment.json
research_deepening_plan.json
reference_audit.json
release_gate_requirements.json
```

私有插件返回给 ARA：

```text
manuscript_manifest_pointer.json
private_manuscript_status.json
submission_readiness.json
release_candidate_metadata.json
```

ARA 不 import 私有写作模块；只读取 manifest/pointer/status。

## 13. 质量门禁

正式稿进入 submission package 前必须通过：

- `venue_fit_gate`：目标 venue 与贡献类型匹配。
- `contribution_strength_gate`：主贡献强度达到 venue profile 阈值。
- `evidence_sufficiency_gate`：main claims 有足够领域证据。
- `prior_art_gate`：相关工作和 prior art 风险已记录。
- `reference_integrity_gate`：参考文献 live audit 或人工核查完成。
- `reviewer_objection_gate`：主要 reviewer objections 有回答或风险记录。
- `reproduction_release_gate`：release/reproduction bundle 可校验。
- `submission_checklist_gate`：CIS、artifact statement、ethics statement 等目标 venue 要求项齐全。

## 14. 最小实现阶段

### 阶段 A：Spec 和只读 Handoff

- 新增 domain profile / venue profile schema。
- 新增 contribution model schema。
- 新增 private manuscript pointer schema。
- 公开 ARA 能生成 handoff bundle，但不调用正式 writer。

实现状态（2026-05-21）：

- ARA 已新增 `ara/top_venue_profiles.py`，提供 data-only domain profile、venue profile、contribution type、desk-reject risk 和 required submission item schema/default catalog。
- ARA CLI 已支持 `python3 -m ara top-venue profiles --validate --json` 与 `python3 -m ara top-venue export --domain <domain> --venue <venue> --out <dir> --json`，用于生成公开 handoff seed files：`domain_profile.json`、`venue_profile.json`、`contribution_types.json`、`desk_reject_risks.json`、`required_submission_items.json`。
- ARA 已新增 `ara/contribution_model.py` 与 `ContributionModelAgent`，从 literature/prior art 和 validated result bundle 生成 `contribution_alignment.md`、`evidence_gaps.md`、`venue_mismatch_risks.md`、`desk_reject_risk_report.json`、`required_submission_items.md`，并通过 `python3 -m ara top-venue contribution-model ...` 暴露 CLI；venue fit alignment 当前在 ContributionModelAgent 中实现。
- ARA 已新增 `ara/research_deepening.py`，把 contribution/evidence gaps 转换为 AIRA、AMRA、ABRA 或 future-lab task packages，并通过 `python3 -m ara top-venue deepening-plan ...` 输出 writing gate；当 main claim 低于 venue threshold 时，正式写作会被标记为 blocked 或 retarget，而不是由写作层放大。
- ARA 已新增 `ara/claim_evidence_scoring.py` 和 `ara/private_manuscript_handoff.py`，通过 `python3 -m ara top-venue evidence-score ...` 对 main claims 执行 venue sufficiency、field evidence、prior-art risk、reference audit、release/reproduction readiness 评分，并通过 `python3 -m ara top-venue private-handoff ...` 写出 `claim_evidence_scores.json`、`evidence_score_summary.json`、`venue_profile.json`、`contribution_alignment.json`、`research_deepening_plan.json`、`reference_audit.json`、`release_gate_requirements.json` 和 `manuscript_manifest_pointer.json`。
- ARA 已新增 `ara/top_venue_improvement_loop.py` 和 `python3 -m ara top-venue improve-loop ...`：该入口按预算循环执行 claim/evidence scoring、research deepening plan、manifest-approved domain-lab bundle dispatch、follow-up bundle validation、rescore 和 pointer-only private handoff。循环现在显式记录每轮 evidence signal、evidence score、缺失证据数量、核心 gate 失败数量和相对上一轮/初始轮的进展；可通过 `--evidence-goal private-handoff|release-ready|gap-closure|evidence-progress` 设置停止目标，并通过 `--max-stagnant-iterations` 在连续无证据进展时停止，避免盲目跑满轮次。AIRA 的顶刊证据补强任务现在默认走真实 `production-open` / `production-local` profile，ARA 会把 deepening task package 和 source bundle 作为绝对路径传给 AIRA `experiments deepen`，bundle 输出路径在跨仓库 cwd 下解析为绝对路径，避免 AIRA 成功执行但 ARA 找不到产物。
- 当前 ARA 实现仍不导入 `ara-manuscript-private`，也不导入 AIRA/ABRA/AMRA 内部代码；正式 manuscript source/PDF、review cache 和 submission package 由私有插件 workspace 管理，公开 ARA 只保留 pointer/status/evidence metadata。
- `ara-manuscript-private` 已在 commits `156bb4c` 和 `6d8788c` 完成 `MANUSCRIPT-TOPVENUE-WORKSPACE-001` 与 `MANUSCRIPT-TOPVENUE-REVIEW-001`：私有 workspace manager、manifest/hash/version records、pointer-only return metadata、top-venue reviewer simulation、external feedback ingestion、revision/rebuttal strategy、required forms 和 submission package builder 已接入私有插件。

### 阶段 B：贡献和 Venue Fit

- 实现 `ContributionModelAgent`。
- 实现 venue fit alignment；可以由 `ContributionModelAgent` 内聚实现，也可以后续拆为独立 `VenueFitAgent`。
- 输出 `contribution_alignment`、`desk_reject_risk_report`、`required_submission_items`。

### 阶段 C：研究深化任务包

- 实现 `ResearchDeepeningPlanner`。
- 把缺口转换为领域 lab 任务。
- 支持阻断正式稿写作或建议 retarget。

### 阶段 D：私有正式稿 Workspace

- 在 `ara-manuscript-private` 中实现 workspace manager。
- 正式稿、review cache、submission package 默认写入私有 workspace。
- ARA 只保存 pointer 和 release metadata。

实现状态（2026-05-21）：`ara-manuscript-private` commit `156bb4c` 已完成。

### 阶段 E：Review / Revision Loop

- 私有插件实现 reviewer simulation、external feedback ingestion、revision strategy。
- 私有正式稿默认启用旧 ARA `RevisionAgent` 本地自评闭环：`target_self_review_score=7.0`、`acceptance_venue_type=both`、`max_rounds=3`、`review_after_final_revision=true`、`enable_scientific_repair=true`、`reviewer_role=auto`。每份 LLM 自评同时输出 1--10 诊断分、会议七级结论和期刊五级处理意见；会议与期刊下限分别由 `conference_minimum_decision` 和 `journal_minimum_decision` 配置，当前公开仓库要求总分 7、会议至少 `weak_accept`、期刊必须 `accept`。任一条件未达标都继续返修，默认最多返修 3 次，并在第三次返修后执行一次只评不改的终评。若 reviewer 标出 scientific/evidence gap，则通过 bounded repair task 补实验、补分析、补证明或补 artifact，再重写并重新自评。
- revision 可以回流到 ARA 的 deepening planner，再调度领域 lab 生成新 evidence bundle。

实现状态（2026-05-21）：`ara-manuscript-private` commit `6d8788c` 已完成私有稿件 review/revision；公开 ARA 侧新增 `top-venue improve-loop`，把 evidence score、deepening task、domain-lab dispatch、bundle validation、rescore 和 private handoff 连接成有预算上限、目标驱动、可检测停滞的闭环控制器。

## 15. 验收标准

- 对一个 AIRA bundle，ARA 能生成 contribution/venue/deepening handoff，私有插件能生成 formal manuscript pointer。
- 对一个弱 AIRA bundle，ARA 能通过 `top-venue improve-loop` 选择 `production-open`/`production-local` 任务，执行 manifest-approved AIRA bundle producer，校验 follow-up bundle，并在仍不满足顶刊 gate 时继续阻断正式稿；若 follow-up bundle 连续没有降低缺失证据、没有打开核心 gate、没有增加私有稿件可用 claim，则以 `no_evidence_progress` 停止并保留下一轮深化任务。
- 对一个 AMRA bundle，系统能识别数学贡献类型，要求 theorem/proof/formalization evidence，而不是实验表格。
- 对一个 ABRA bundle，系统能识别 threat model、replay、patch evaluation 和 disclosure 风险。
- 对一个模拟编辑意见，系统能输出 submission blocker、venue mismatch、missing elevation 和 next research tasks。
- 正式稿文件默认只存在 `ara-manuscript-private/workspaces/<project>`，公开 ARA 只记录 pointer。
- release bundle 只能在显式 export/release 命令下复制最终稿。

## 16. 待定问题

- 顶刊/顶会 venue profile 是否由公开 ARA 内置基础模板，还是完全由私有插件维护。
- 未来经济学、材料、生化领域仓库命名和 manifest schema。
- 私有 workspace 是否按项目版本入 git，还是默认全部 `.gitignore`，只保留 manifest/hash。
- 外部付费文献库、专利库、审稿服务和机构内部数据的权限模型。
