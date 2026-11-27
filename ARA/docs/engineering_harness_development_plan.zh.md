# ARA 生态重构 Engineering Harness 开发计划

日期：2026-05-18

状态：历史计划（外部 engineering-harness 当前未安装，不作为执行入口）

依据：

- `docs/ara_ecosystem_refactor_spec.zh.md`
- 当前已落地的 ARA 最小接口层：
  - `ara/labs/`
  - `ara/literature/`
  - `ara/reproduction/`
  - `python -m ara labs ...`
  - `python -m ara bundles validate ...`
  - `python -m ara reproduce ...`

## 1. 总体原则

Engineering harness 后续应按任务包实施，不重新决定架构边界。

固定边界：

- ARA 是平台层，负责文献调研、idea gate、领域调度、bundle ingest、公开 drafting 和独立复现。完整论文写作、审稿返修和 target-score paper loop 属于私有 `ara-manuscript-private` 插件。
- AMRA、ABRA、AIRA 是领域仓库，负责真实实验、证明、验证、证据和领域长期记忆。
- ARA 不 import 领域仓库内部模块，只读 `research_lab.yaml`、result bundle 和 reproduction bundle。
- 新项目必须走 manifest / bundle / claim / reproduction gate。
- 旧项目不强制迁移，保留只读兼容和 fallback。
- 历史 `projects/*` 产物必须原地保留；它们作为 legacy project archive 被索引，不作为新 result bundle 强制校验。

## 2. 当前接口基线

已实现的最小接口：

```bash
python3 -m ara labs list --json
python3 -m ara labs inspect amra --json
python3 -m ara labs inspect abra --json
python3 -m ara legacy list --json
python3 -m ara legacy inspect projects/blockchain-static-alert-grouping-20260514 --json
python3 -m ara bundles validate <result_bundle> --json
python3 -m ara reproduce validate <reproduction_bundle> --json
python3 -m ara reproduce run <reproduction_bundle> --json
python3 -m ara literature scout --topic "agentic theorem proving" --json
python3 -m ara ideas evaluate <idea.md> --json
```

已新增的领域 manifest：

```text
/home/biostar/work/projects/amra/research_lab.yaml
/home/biostar/work/projects/abra/research_lab.yaml
```

当前测试基线：

```bash
PYTHONPATH=. pytest -q tests/test_lab_interfaces.py tests/test_cli.py
```

## 3. 任务包 1：ARA Lab Registry 完整化

目标：把当前最小 `ara/labs/` 从骨架升级为稳定平台接口。

修改范围：

- `ara/labs/manifest.py`
- `ara/labs/registry.py`
- `ara/labs/dispatcher.py`
- `ara/labs/bundle_ingest.py`
- `ara/labs/claim_checker.py`
- `ara/cli.py`
- `tests/test_lab_interfaces.py`

要求：

- 支持从 `config.yaml` 读取 `labs:` 配置。
- 支持 `path_candidates`、`legacy_lab_ids`、`legacy_repo_names`。
- `labs list` 能显示 found / missing / invalid 三种状态。
- `labs inspect` 输出 manifest、entrypoints、bundle types、artifact globs、safety。
- `dispatcher` 只构造命令，不默认执行命令。
- 保留 `../amra` 和 `../abra` fallback。

验收命令：

```bash
PYTHONPATH=. pytest -q tests/test_lab_interfaces.py tests/test_cli.py
python3 -m ara labs list --json
python3 -m ara labs inspect amra --json
python3 -m ara labs inspect abra --json
```

不允许：

- 直接 import AMRA / ABRA 内部 Python 包。
- 删除旧 `external_repositories` 逻辑。
- 改写历史 `projects/` artifact。

当前 ARA 侧契约：

- `labs list` / `labs inspect` 的 JSON 输出必须包含 `status`，取值为 `found`、`missing` 或 `invalid`。
- `labs inspect` 必须暴露 `manifest`、`entrypoints`、`bundle_types`、`artifact_globs` 和 `safety`，供 harness 做只读检查。
- registry 同时支持 `labs:` 新配置、旧 `external_repositories` 路径、`path_candidates`、`legacy_lab_ids` 和 `legacy_repo_names`。
- dispatcher 只构造领域 agent 命令，不执行命令。
- result bundle 初始校验要求 claim 至少包含 id、文本、状态、证据或验证状态、支撑 artifact 和 limitations。

## 4. 任务包 2：Result Bundle Schema 固化

目标：让 ARA 能稳定消费 AMRA / ABRA / AIRA 的结果包。

修改范围：

- `ara/labs/bundle_ingest.py`
- `ara/labs/claim_checker.py`
- `tests/fixtures/bundles/`
- `tests/test_lab_interfaces.py`

要求：

- 定义通用 bundle 必需文件：
  - `bundle_manifest.json`
  - `artifact_manifest.json`
  - `claims.json`
  - `drafting_brief.md`
  - `limitations.md`
- 支持领域特定 bundle：
  - `amra_result_bundle`
  - `abra_result_bundle`
  - `aira_result_bundle`
- 校验 `claims.json`：
  - claim id
  - claim text
  - status
  - evidence level 或 verification status
  - supported artifacts
  - limitations
- 输出 machine-readable validation report。

验收命令：

```bash
python3 -m ara bundles validate tests/fixtures/bundles/amra_valid --json
python3 -m ara bundles validate tests/fixtures/bundles/abra_valid --json
python3 -m ara bundles validate tests/fixtures/bundles/aira_valid --json
PYTHONPATH=. pytest -q tests/test_lab_interfaces.py
```

不允许：

- 把自然语言 proof sketch 当成 Lean verified。
- 把 ABRA L1 static alert 当成 L4 fork replay。
- 把 AIRA 未复现实验结果当成 confirmed claim。

实现备注（2026-05-18）：

- `validate_result_bundle` 输出 `ara.result_bundle.validation.v1` machine-readable report，包含 `bundle_type`、required file 状态、checks、errors/warnings 和 metadata。
- `tests/fixtures/bundles/` 覆盖 `amra_valid`、`abra_valid`、`aira_valid` 以及 AMRA proof sketch、ABRA L1 fork replay、AIRA unreproduced confirmed claim、missing artifact reference 等 invalid fixture。
- ecosystem bundle 会严格校验 artifact manifest 中的安全相对路径、文件存在性、artifact id 唯一性和 claim artifact reference；非 ecosystem bundle 仍走 legacy-compatible profile，保持旧 CLI 行为兼容。
- AMRA / ABRA / AIRA claim 校验只读取 result bundle metadata，并额外要求 formal verification、fork replay、confirmed reproduction 等强声明引用匹配类型的 artifacts。

## 5. 任务包 3：ARA Literature Gate MVP

目标：让 ARA 在 idea 前后具备真实文献调研和创新度检查入口。

修改范围：

- `ara/literature/scout.py`
- `ara/literature/memory.py`
- `ara/literature/prior_art.py`
- `ara/literature/novelty.py`
- `ara/cli.py`
- `tests/test_literature_gate.py`

要求：

- 支持 topic -> search query seed。
- 支持导入手工 paper metadata JSON。
- 生成：
  - `literature_review.md`
  - `prior_art_table.csv`
  - `paper_claims.jsonl`
  - `idea_seed_bank.json`
  - `literature_memory.json`
  - `novelty_assessment.json`
- novelty decision 必须是：
  - `reject`
  - `revise`
  - `accept`
- `reject` 不进入 `study_plan`。

验收命令：

```bash
python3 -m ara literature scout --topic "DeFi replay reproducibility" --json
python3 -m ara ideas evaluate tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md --json
PYTHONPATH=. pytest -q tests/test_literature_gate.py
```

不允许：

- 只堆参考文献而不抽取 prior-art 对照。
- 让没有创新点或没有验证路径的 idea 进入实验。

LIT-MEM-001 后续状态：

- ARA 已新增 deterministic repo-local `ara/literature/literature_memory.json`。
- scout 会持久化并导出 paper metadata、summary、claims、methods、limitations、open_questions。
- novelty gate 会读取同一 memory 来复用 prior-art matching。
- 当前不包含 live paper retrieval；生产 ingestion 仍需显式导入 metadata。

## 6. 任务包 4：Independent Reproduction Gate MVP

目标：把论文最终复现门禁做成真实 pipeline gate。

修改范围：

- `ara/reproduction/bundle.py`
- `ara/reproduction/checker.py`
- `ara/reproduction/agent.py`
- `ara/cli.py`
- `tests/test_reproduction_gate.py`

要求：

- 定义 reproduction bundle 必需文件：
  - `paper.pdf` 或 `paper.tex`
  - `README_REPRODUCE.md`
  - `artifact_manifest.json`
  - `claims.json`
  - `expected_results.json`
  - `tolerance.json`
- 实现 isolated reproduction workspace。
- 复现 agent 只能读 reproduction bundle。
- 支持只读调用领域 manifest 中声明的 reproduction commands。
- 输出：
  - `independent_reproduction_report.md`
  - `reproduction_status.json`
- 状态：
  - `pass`
  - `conditional_pass`
  - `fail`
- `fail` 必须阻止项目完成。

验收命令：

```bash
python3 -m ara reproduce validate tests/fixtures/reproduction_bundle --json
python3 -m ara reproduce run tests/fixtures/reproduction_bundle --json
PYTHONPATH=. pytest -q tests/test_reproduction_gate.py
```

不允许：

- 读取 ARA 内部 planning。
- 读取领域 agent 隐藏上下文。
- 用人工解释绕过复现失败。

## 7. 任务包 5：ABRA 接入

目标：让区块链安全仓库从 manifest 被 ARA 稳定发现，并能输出 ABRA bundle。

修改范围：

- `/home/biostar/work/projects/abra/research_lab.yaml`
- `/home/biostar/work/projects/abra/abra/`
- `/home/biostar/work/projects/abra/tools/replay_runner.py`
- ARA fixture tests

要求：

- 新增 ABRA agent package skeleton。
- 包装 replay runner 为注册工具。
- 输出 `abra_result_bundle/`。
- `claims.json` 必须包含 evidence level。
- `drafting_brief.md` 必须标明哪些 claim 可进入公开草稿，哪些不可写成确定结论。旧 `writing_brief.md` 只作为 legacy alias 接受。

验收命令：

```bash
cd /home/biostar/work/projects/abra
python3 -m abra --help
python3 -m abra tools list
python3 -m abra run --mode replay-feasibility --max-rounds 2 --out runs/smoke

cd /home/biostar/work/projects/ara
python3 -m ara labs inspect abra --json
python3 -m ara bundles validate ../abra/runs/smoke/abra_result_bundle --json
```

不允许：

- 执行链上写操作。
- 使用私钥。
- 把 static alert 写成 replay verified。

## 8. 任务包 6：AMRA 接入

目标：让 AMRA 输出可被 ARA 消费的数学 proof bundle。

修改范围：

- `/home/biostar/work/projects/amra/research_lab.yaml`
- `/home/biostar/work/projects/amra/src/ara_math/` 或改名后的 `/src/amra/`
- ARA fixture tests

要求：

- 输出 `amra_result_bundle/`。
- 包含：
  - `theorem_statement.md`
  - `proof_summary.md`
  - `lean_build_report.json`
  - `verified_declarations.json`
  - `unresolved_blockers.md`
  - `claims.json`
  - `drafting_brief.md`
- ARA 只把 `verified_declarations.json` 中的内容写成 Lean verified。

验收命令：

```bash
cd /home/biostar/work/projects/amra
python3 run.py --help

cd /home/biostar/work/projects/ara
python3 -m ara labs inspect amra --json
python3 -m ara bundles validate ../amra/path/to/amra_result_bundle --json
```

不允许：

- 把 proof sketch 当成形式化证明。
- 忽略 theorem statement 和 Lean statement 的 faithful modeling 差异。

## 9. 任务包 7：AIRA 拆分

目标：从 ARA 中拆出 AI 实验仓库。

修改范围：

- 新仓库 `/home/biostar/work/projects/aira`
- ARA 中 AI-specific experiment templates
- ARA config fallback

要求：

- 建立 `aira` package。
- 迁移 AI benchmark、dataset、model、metrics、figures 生成代码。
- AIRA 输出 `aira_result_bundle/`。
- ARA 保留旧 AI 项目只读兼容。

验收命令：

```bash
cd /home/biostar/work/projects/aira
python3 -m aira --help
python3 -m aira tools list
python3 -m aira run --mode benchmark-smoke --max-rounds 1 --out runs/smoke

cd /home/biostar/work/projects/ara
python3 -m ara labs inspect aira --json
python3 -m ara bundles validate ../aira/runs/smoke/aira_result_bundle --json
```

不允许：

- 把 AI 模型训练继续留在 ARA 新项目路径中。
- 破坏旧 ARA 项目的读取能力。

## 10. 任务包 8：Pipeline Integration

目标：让 ARA 主 pipeline 使用新阶段。

修改范围：

- `ara/orchestrator.py`
- `ara/agents/ideation.py`
- `ara/agents/planning.py`
- `ara/agents/experiment.py`
- `ara/agents/analysis_report.py`
- `ara/agents/writing.py`
- `ara/agents/revision.py`
- 新增 literature/reproduction stage state tests

目标阶段：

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

验收：

- 公开默认路径为 `ideation -> planning -> experiment -> analysis_report -> drafting`。
- 旧 `writing -> revision` 只在私有插件中显式接回。
- `novelty_check=reject` 时不会进入 lab dispatch。
- `independent_reproduction=fail` 时项目状态为 failed。

## 11. 任务包 9：物理改名与兼容

目标：完成仓库名迁移。

顺序：

1. `auto-research-agent` -> `ara`
2. `ara-math` -> `amra`
3. `blockchain-security` -> `abra`
4. 新建或迁移 `aira`

要求：

- 保留旧路径 symlink 或 documented fallback 至少一个开发周期。
- ARA registry 支持旧路径。
- 历史 project artifact 不强制改写。
- `ara legacy ...` 必须能只读清点旧项目路径，输出领域映射、关键 artifact 路径和 `preserve_in_place` 迁移动作。

验收：

```bash
python3 -m ara labs list --json
python3 -m ara labs inspect amra --json
python3 -m ara labs inspect abra --json
python3 -m ara labs inspect aira --json
python3 -m ara legacy list --json
```

## 12. 总体验收标准

最终完成时必须满足：

- ARA 可以发现 AMRA、ABRA、AIRA。
- 每个领域仓库都有有效 `research_lab.yaml`。
- 每个领域仓库能输出 result bundle。
- ARA 能校验 result bundle。
- ARA 能生成 reproduction bundle。
- 独立复现 gate 能阻止不可复现论文。
- 旧项目仍可读取。
- 新项目不再在 ARA 主仓库内直接运行领域实验。

## 13. 下一轮 Harness 连续开发包

这一轮任务一次性写入 `.engineering/roadmap.yaml`，但由 engineering harness 逐个执行。执行入口固定为：

```bash
PYTHONPATH=/home/biostar/work/projects/engineering-harness/src \
python3 -m engineering_harness.cli <command> --project-root /home/biostar/work/projects/ara
```

原则：

- 每个任务必须有本地 deterministic acceptance。
- 不移动、不删除、不改写 `projects/*` 历史产物。
- ARA 只通过 manifest、result bundle、release bundle、reproduction bundle 和 legacy archive index 消费外部或历史产物。
- 领域仓库接入只做 ARA 侧契约和 smoke plan，不在 ARA 内 import 领域仓库内部模块。

### 13.1 任务包 10：Legacy Artifact Compatibility

目标：把旧 `projects/*` 产物正式纳入重构后的兼容层。

实施内容：

- 保留 `ara legacy list` 和 `ara legacy inspect`。
- 输出 `schema_version`、领域映射、关键 artifact 路径、兼容状态和迁移动作。
- 区分 legacy project archive 和新 result bundle。
- 记录当前清点报告。

验收：

```bash
python3 -m ara legacy list --json
python3 -m ara legacy inspect projects/blockchain-static-alert-grouping-20260514 --json
python3 -m pytest -q tests/test_legacy_projects.py
```

### 13.2 任务包 11：Harness Local Runner

目标：解决 harness 没有全局安装时的可重复调用问题。

实施内容：

- 新增一个 ARA 本地 helper，例如 `scripts/run_engineering_harness.sh`。
- 默认使用 `/home/biostar/work/projects/engineering-harness`。
- 支持 `ENGINEERING_HARNESS_ROOT` 覆盖。
- 文档中写清楚本地调用、validate、run、drive 的标准方式。

实现备注（2026-05-18）：

- ARA 本地 helper 固定为 `scripts/run_engineering_harness.sh`。
- helper 从自身位置解析当前 ARA 仓库根目录，并在调用方未提供 `--project-root` 或 `--project-root=...` 时，为项目级 harness 命令自动补充当前 ARA 仓库作为 `--project-root`。
- helper 默认从 `/home/biostar/work/projects/engineering-harness/src` 加载 `engineering_harness.cli`；如需使用其他本地 checkout，可设置 `ENGINEERING_HARNESS_ROOT`。
- helper 只负责设置 `PYTHONPATH`、补齐默认项目根目录并转发参数，不替代 harness 自身的命令策略、file scope 和 acceptance 检查。

标准调用：

```bash
bash scripts/run_engineering_harness.sh validate --json
bash scripts/run_engineering_harness.sh run --task ara-harness-local-runner --dry-run --json
bash scripts/run_engineering_harness.sh drive --max-tasks 1 --stop-after-each --json
ENGINEERING_HARNESS_ROOT=/home/biostar/work/projects/engineering-harness bash scripts/run_engineering_harness.sh validate --json
```

验收：

```bash
bash scripts/run_engineering_harness.sh validate --json
PYTHONPATH=/home/biostar/work/projects/engineering-harness/src python3 -m engineering_harness.cli validate --project-root . --json
```

### 13.3 任务包 12：Release Bundle Layer

目标：补齐论文最终交付包，使论文、领域结果、复现说明和复现状态成为一个可校验 release。

推荐结构：

```text
release_bundle/
  release_manifest.json
  paper/
  domain_result_bundle/
  reproduction_bundle/
  independent_reproduction_report.md
  reproduction_status.json
```

实施内容：

- 新增 `ara/release/`。
- 新增 `python3 -m ara release validate <release_bundle> --json`。
- 新增 `python3 -m ara release build ... --out <release_bundle> --json` 的最小可用版本。
- 校验 release bundle 中 paper、domain result bundle、reproduction bundle、reproduction status 的一致性。
- 不允许没有独立复现状态的项目被标记为完成。

验收：

```bash
python3 -m ara release validate tests/fixtures/release_bundle --json
python3 -m ara release build --paper tests/fixtures/reproduction_bundle/paper.tex --result-bundle tests/fixtures/bundles/aira_valid --reproduction-bundle tests/fixtures/reproduction_bundle --out /tmp/ara_release_bundle --json
python3 -m ara release validate /tmp/ara_release_bundle --json
python3 -m pytest -q tests/test_release_bundle.py tests/test_cli.py
```

### 13.4 任务包 13：Bundle-Backed Pipeline MVP

目标：让 ARA 主 pipeline 的新路径以 bundle 和 claim 为中心，而不是直接信任实验目录。

实施内容：

- 新增 feature-flagged pipeline contract，保留旧 pipeline。
- 新路径包含 literature scout、novelty gate、lab dispatch、bundle ingest、claim-backed writing、release bundle 和 reproduction gate。
- `novelty=reject` 时不进入 lab dispatch。
- result bundle 校验失败时不进入写作。
- reproduction gate 失败时 release 不允许完成。
- 写作阶段只能引用 bundle 中 supported / verified / reproduced 的 claim。

验收：

```bash
python3 -m pytest -q tests/test_pipeline_contract.py tests/test_lab_interfaces.py tests/test_reproduction_gate.py
python3 -m ara bundles validate tests/fixtures/bundles/aira_valid --json
python3 -m ara ideas evaluate tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md --json
```

实现备注（2026-05-18）：

- 新增 `ara/pipeline_contract.py`，作为 deterministic contract evaluator，而不是主 orchestrator 重写。
- 公开默认路径已经改为 `ideation -> planning -> experiment -> analysis_report -> drafting`。
- 可通过 config、`ARA_BUNDLE_BACKED_PIPELINE` 或 `python3 -m ara pipeline contract --enable-bundle-backed ... --json` 检查新路径。
- contract 明确表达 `literature_scout -> novelty_gate -> lab_dispatch -> result_bundle_ingest -> claim_backed_drafting -> independent_reproduction -> release_bundle`。
- `novelty_gate` 非 accept 会阻止 lab dispatch；result bundle invalid 会阻止 claim-backed drafting；independent reproduction fail 会阻止 release completion。
- claim-backed drafting context 只暴露 supported、verified、reproduced、confirmed-with-reproduction 等可引用 claims。

### 13.5 任务包 14：Domain Lab Onboarding Plan

目标：把 ABRA、AMRA、AIRA 的接入顺序和 smoke contract 固化为 ARA 可检查的计划。

实施内容：

- 新增 ARA 侧 onboarding plan，不改动领域仓库内部实现。
- 每个领域输出 `lab_id`、旧仓库名、路径候选、manifest 要求、bundle 类型、smoke 命令和接入状态。
- 接入顺序固定为 ABRA -> AMRA -> AIRA。
- 对不存在的领域仓库输出 missing / blocked，而不是失败崩溃。

验收：

```bash
python3 -m ara labs onboarding-plan --json
python3 -m ara labs inspect abra --json
python3 -m ara labs inspect amra --json
python3 -m ara labs inspect aira --json
python3 -m pytest -q tests/test_lab_onboarding.py tests/test_lab_interfaces.py
```

## 14. 下一轮 Harness 连续开发包

本批任务接在提交 `f74d1e4` 之后继续推进。原则是先让 ARA 平台闭环变硬：公开草稿只能使用可追踪 claim，最终 release 必须通过独立复现，旧项目产物只能只读适配或 sidecar 导出，领域仓库通过 smoke contract 接入，最后形成一个可以给操作员和后续 agent 复用的项目状态目录。

这些任务应由 engineering-harness 连续执行；每个任务都要保留旧 pipeline 和旧 `projects/*` 产物，不允许重排、覆盖或删除历史运行目录。

### 14.1 任务包 15：Claim-Backed Drafting MVP

目标：把公开 drafting 阶段从“读取实验目录后自由撰写”推进到“只能消费 result bundle 中可证明支持的 claims”。

实施内容：

- 新增 claim-backed drafting context 构建器。
- 输入为一个已经验证过的 domain result bundle。
- 输出包含 `allowed_claims`、`blocked_claims`、`citation_map`、`artifact_dependencies`、`limitations` 和 `drafting_brief`。
- 只有 `supported`、`verified`、`reproduced`、`confirmed-with-reproduction` 等状态的 claim 可以进入正文候选。
- drafting 上下文必须保留 claim id 到 artifact path 的映射，供后续草稿、私有 manuscript 插件和复现 agent 检查。
- 提供 CLI，例如 `python3 -m ara drafting context <bundle> --json`。
- 不重写私有 manuscript agent，只添加可被公开 drafting 和私有插件调用的安全输入层。

验收：

```bash
python3 -m ara drafting context tests/fixtures/bundles/aira_valid --json
python3 -m ara drafting context tests/fixtures/bundles/aira_invalid_unreproduced --json
python3 -m pytest -q tests/test_claim_backed_drafting.py tests/test_pipeline_contract.py tests/test_cli.py
```

### 14.2 任务包 16：Release Completion Enforcement

目标：把“项目完成”改成 release 层面的硬状态，而不是只看论文文件是否生成。

实施内容：

- 新增 release completion status evaluator。
- `release validate` 继续负责结构校验，completion evaluator 负责判断 `completed`、`blocked`、`failed`、`needs_reproduction` 等状态。
- 没有 `reproduction_status.json`、独立复现失败、claim 与 result bundle 不一致、release manifest 不完整时，项目不能被标记为 completed。
- 在 bundle-backed pipeline contract 中显式暴露 release completion reason。
- 提供 CLI，例如 `python3 -m ara release status <release_bundle> --json`。

验收：

```bash
python3 -m ara release status tests/fixtures/release_bundle --json
python3 -m ara pipeline contract --enable-bundle-backed --idea tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md --result-bundle tests/fixtures/bundles/aira_valid --release-bundle tests/fixtures/release_bundle --json
python3 -m pytest -q tests/test_release_completion.py tests/test_release_bundle.py tests/test_pipeline_contract.py
```

### 14.3 任务包 17：Legacy Sidecar Bundle Export

目标：把旧 `projects/*` 产物以只读方式导出为新 bundle 兼容层，解决历史成果继续复用的问题。

实施内容：

- 新增 `python3 -m ara legacy export-sidecar <project_dir> --out <bundle_dir> --json`。
- 只读取旧项目，不修改、不移动、不删除源目录。
- sidecar 输出可包含 `bundle_manifest.json`、`claims.json`、`artifact_manifest.json`、`drafting_brief.md`、`limitations.md`；legacy sidecar 可继续输出 `writing_brief.md`。
- 对信息不足的旧项目，生成 `compatibility_status=partial`，并把缺口写入 manifest。
- 区块链旧项目应默认映射为 ABRA/ARAB 方向，数学旧项目映射为 AMRA/ARAM，AI 旧项目映射为 AIRA/ARAA。
- sidecar bundle 至少要能通过宽松模式校验，严格模式下指出缺失项。

验收：

```bash
python3 -m ara legacy export-sidecar projects/blockchain-static-alert-grouping-20260514 --out /tmp/ara_legacy_sidecar_blockchain --json
python3 -m ara bundles validate /tmp/ara_legacy_sidecar_blockchain --json
python3 -m pytest -q tests/test_legacy_sidecar_export.py tests/test_legacy_projects.py tests/test_lab_interfaces.py
```

### 14.4 任务包 18：Domain Smoke Contract Runner

目标：让 ARA 能对 ABRA、AMRA、AIRA 的接入状态做稳定 smoke 检查，而不是只在文档里列路径。

实施内容：

- 新增 domain smoke contract 数据结构。
- 从 onboarding plan 读取每个领域的 repo path、manifest path、bundle type 和 smoke commands。
- 对缺失仓库输出 `missing`，对缺少 manifest 输出 `blocked`，对命令失败输出 `failed`，对通过输出 `passed`。
- 默认只运行无副作用、短时的 smoke 检查；不自动启动长实验。
- 提供 CLI，例如 `python3 -m ara labs smoke --json` 和 `python3 -m ara labs smoke abra --json`。
- 不修改外部领域仓库。

验收：

```bash
python3 -m ara labs smoke --json
python3 -m ara labs smoke abra --json
python3 -m ara labs smoke amra --json
python3 -m pytest -q tests/test_domain_smoke_contracts.py tests/test_lab_onboarding.py tests/test_lab_interfaces.py
```

### 14.5 任务包 19：Project Status Catalog

目标：把 ARA、旧项目、bundle、release、领域实验室状态汇总为一个可查询、可继续工作的状态目录。

实施内容：

- 新增 project status catalog builder。
- 输出 machine-readable catalog，包含 legacy projects、known result bundles、release bundles、lab onboarding state、smoke state、pipeline readiness。
- 对每个项目给出 `next_recommended_action`，例如 `preserve_legacy_artifacts`、`export_sidecar`、`run_reproduction`、`ready_for_release`、`needs_domain_lab`。
- 提供 CLI，例如 `python3 -m ara catalog build --json`。
- catalog 只记录索引和状态，不复制大型论文、PDF、实验数据。

验收：

```bash
python3 -m ara catalog build --json
python3 -m ara catalog build --json --out /tmp/ara_project_catalog.json
python3 -m pytest -q tests/test_project_status_catalog.py tests/test_legacy_projects.py tests/test_lab_onboarding.py
```
