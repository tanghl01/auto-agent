# ARA 论文资产台账

这个目录负责盘点**当前 Ara 仓库**中的正式论文，不扫描依赖目录和缓存目录。它把稳定论文 ID、项目名、论文全名及名称历史、主稿作者、版本证据、自评和支撑材料，与必须人工确认的投稿事实合并为一个本地只读看板。正式论文底数仍以 Ara 为准；`aira`、`amra`、`abra` 和 `ara-manuscript-private` 只作为研究过程证据来源，不会被重复计为论文。

`paper_inventory/config.json` 是统一、权威的论文元数据注册表；`paper_inventory/data/inventory.json` 是扫描生成的派生快照，不直接编辑。

正式论文登记只表示已经形成主稿和 PDF，不等于可以立即投稿。最近一次逐篇投稿准备度
复核见 `paper_inventory/STATUS_AUDIT_20260720.md`。质量门禁未通过时先使用
`on_hold`；随后再按研究命题、现有负面结果、真实数据缺口和本机算力可行性进行
投稿可行性复核。2026-07-20 的二次分类见
`paper_inventory/SUBMISSION_VIABILITY_AUDIT_20260720.md`，明确不再投入的论文使用
终态 `abandoned`，仍可用开放数据和有限算力补证的论文保留 `on_hold`。

## 快速开始

在 Ara 仓库根目录运行：

```bash
python3 -m paper_inventory scan
bash frontend/start.sh
```

然后打开 <http://127.0.0.1:8000>。台账扫描本身只使用 Python 标准库；
React/FastAPI 页面使用 `frontend/` 中声明的本地依赖，不需要云服务器。

参与投稿、上传支撑材料、登记外审和组织返修时，请按
[`CONTRIBUTOR_GUIDE.md`](CONTRIBUTOR_GUIDE.md) 操作并通过 PR 合并。
Zenodo-only 与 GitHub + Zenodo 的选择、账号配置和发布命令见
[`ZENODO_GUIDE.md`](ZENODO_GUIDE.md)。

## 台账边界

- 一条记录对应一篇已经形成正式主稿源文件和编译 PDF 的独立论文。
- smoke、fixture、bundle 测试、`claim_backed` 中间草稿和没有正式论文主稿的研究目录不进入看板。
- 正式论文必须在 `config.json` 中登记 `record_status: "final_manuscript"`；仅靠目录名不会进入正式台账。
- 中文伴随稿、期刊格式变体和历史返修轮次显示为版本/材料，不重复计数。
- 自动扫描可以判定“撰写中”或依据已有 readiness 文件判定“可投稿”。
- “已投稿、审稿中、大修、小修、拒稿、接收、发表”只能在 `config.json` 人工登记。
- `cover_letter`、期刊模板或目录名只能推断**目标期刊**，不能证明已经投稿。
- 支撑材料评分是文件完备度，不是论文质量评分；既有自评也明确不是外部同行评审。
- 既有论文默认读取权威主稿中的作者；经核实后可在单篇配置中用字符串数组 `authors` 登记看板作者，匿名主稿本身不会被改写。`defaults.authors` 仅从 `authors_effective_from` 起用于未来论文，不自动回填旧论文。
- 投稿人优先使用单篇人工事实；未填写时按 `defaults.submitter_policy` 自动取已知作者列表中的二作，无法识别二作时保持未知。实际投稿人不同时必须在单篇 `submission.submitted_by` 覆盖。

## 研究过程证据

快照为每篇论文建立三类文件级索引：论文生成记录、实验/证明记录、内部返修记录。Ara 当前论文目录和已合并的上游项目会自动扫描；跨仓库来源通过 `evidence_repositories`、`domain_evidence_sources` 和单篇 `evidence_sources` 登记。

每条证据保留来源仓库、仓库内路径、关联类型和文件更新时间。跨仓库文件只显示路径，不复制到 Ara，也不把共享领域材料误称为该论文的独占实验。当前已登记 TTC 的 AIRA/私有工作区证据、部分图论与 Erdős 论文的 AMRA 证据，以及区块链论文共享的 ABRA 领域证据。

## 最新版判定

优先级如下：

1. `config.json` 的 `manuscript_dir`、`latest_source`、`latest_pdf`、`version`；
2. 期刊格式主稿目录（例如 `writing/paper_jbi`），然后是 `writing/paper`、`latex`、`manuscript_build`；
3. 目录中的 `main.tex` / `main.pdf`、版本化 `main.vN.*` 或 `draft_manuscript.*`；
4. 已被 Git 跟踪时显示最后修改该主稿的 commit 和日期；未跟踪时显示工作区修改时间。

当自动选择不符合实际情况时，请人工指定，不要依赖文件修改时间猜测。

## 人工维护投稿记录

以论文根目录为键编辑 `config.json`。稳定 ID、标题和历史等注册字段不可省略；实际未发生的投稿字段不要预填。投稿人默认取二作，只有实际负责人不同时才在单篇覆盖：

```json
{
  "papers": {
    "projects/example-paper": {
      "paper_id": "20260719aillm0008",
      "project_name": "example-paper",
      "created_at": "2026-07-19",
      "domain": "ai",
      "subdomain": "llm",
      "record_status": "final_manuscript",
      "title": "Current Full Paper Title",
      "authors": ["Author One", "Author Two"],
      "title_history": [
        {
          "title": "Previous Paper Title",
          "changed_at": "2026-07-18",
          "reason": "根据返修后的研究范围调整标题"
        }
      ],
      "manuscript_dir": "projects/example-paper/writing/paper",
      "latest_source": "projects/example-paper/writing/paper/main.tex",
      "latest_pdf": "projects/example-paper/writing/paper/main.pdf",
      "version": "v3-revision-1",
      "target_journal": "Target Journal",
      "self_review": {
        "score": 7.2,
        "scale": 10,
        "label": "作者组自评",
        "blocking_reason": "仍需补充稳健性实验"
      },
      "submission": {
        "status": "major_revision",
        "journal": "Actual Submitted Journal",
        "submitted_by": "提交人姓名",
        "submitted_at": "2026-07-01",
        "manuscript_id": "JOURNAL-2026-00123",
        "current_round": 1,
        "decision_at": "2026-07-15",
        "rounds": [
          {
            "round": 1,
            "decision": "major_revision",
            "received_at": "2026-07-15",
            "feedback_files": [
              "projects/example-paper/writing/submission/reviewer_comments_round1.pdf"
            ],
            "response_file": "projects/example-paper/writing/submission/response_round1.md",
            "revision_version": "v3-revision-1",
            "due_at": "2026-09-15",
            "notes": "主要补实验和消融"
          }
        ]
      },
      "support": {
        "publication": {
          "mode": "zenodo_only",
          "status": "published",
          "zenodo": {
            "environment": "production",
            "concept_doi": "10.5281/zenodo.1234567",
            "version_doi": "10.5281/zenodo.1234568",
            "version": "1.0.0",
            "record_url": "https://zenodo.org/records/1234568"
          }
        },
        "items": {
          "data_or_results": {
            "status": "not_applicable",
            "note": "纯理论论文，无实验数据"
          },
          "reproduction_guide": {
            "status": "complete",
            "evidence": ["projects/example-paper/REPRODUCE.md"]
          }
        }
      },
      "notes": ["自由备注"]
    }
  }
}
```

## 稳定论文 ID

ID 格式为：

```text
YYYYMMDD + domain + subdomain + NNNN
```

例如 `20260718matherdos0001`、`20260305aillm0001`。日期是论文项目创建日期；领域和子领域使用 `config.json` 顶部的 `domain_taxonomy`；四位编号在同一领域/子领域中按创建顺序递增。

- ID 一经注册永久不变，论文改名、改投或移动主稿目录都不改 ID。
- `title` 保存当前论文全名。
- 改名时先把旧名称和变更日期追加到 `title_history`，再更新 `title`。
- 扫描器会检查 ID 唯一性、格式以及 ID 前缀是否与创建日期/领域一致。

## 外审意见

文字版编辑决定、外审意见和作者回复集中存放在：

```text
paper_inventory/reviews/<paper_id>.md
```

同一篇论文的多次投稿和多轮外审追加到同一个文件。PDF、图片或带签章的原始决定信放到 `paper_inventory/reviews/attachments/<paper_id>/`。具体模板见 `paper_inventory/reviews/README.md`。

合法投稿状态：`drafting`、`ready_to_submit`、`submitted`、`under_review`、`pending_editor_decision`、`major_revision`、`minor_revision`、`rejected`、`accepted`、`published`、`on_hold`、`withdrawn`、`abandoned`。

其中 `accepted`、`published` 和 `abandoned` 是投稿追踪的终态。`rejected`、`withdrawn` 仍允许更换期刊后继续投稿；只有确定不再投稿时才使用 `abandoned`。

## 投稿可行性复核

`submission_screening` 记录质量门禁之后的组合判断，不替代真实投稿状态：

- `disposition: "retain_candidate"`：idea 仍有价值，补证可在本机 CPU/单卡完成，且有开放数据或现有证明材料；保持 `submission.status: "on_hold"`，直到新证据达到投稿门槛。
- `disposition: "abandon"`：idea 缺乏可行贡献、已有明确负面结果、需要大量真实数据，或算力超过本机单卡预算；同步使用终态 `submission.status: "abandoned"`。
- `reason_codes` 保存结构化原因；`rationale`、`open_data_basis` 和 `next_evidence` 保存逐篇判断依据。
- 纯理论论文不强求开放数据；只要核心结果有价值，且补全证明、先验工作核查和形式化验证能在本机完成，也可保留投稿机会。

如果同一篇论文同时保留了上游研究项目和独立论文项目，在上游记录中用 `merge_into` 指向权威论文项目根目录。它会保留为关联来源，但不会重复计入论文总数。`merge_into` 通常应单独使用。

```json
{
  "papers": {
    "projects/upstream-research-project": {
      "merge_into": "projects/canonical-paper-project"
    }
  }
}
```

支撑材料状态：`complete`、`partial`、`missing`、`not_applicable`。理论论文应把确实不适用的数据或实验项标为 `not_applicable`，避免被通用规则误扣分。

支撑材料发布方式：`zenodo_only`、`github_zenodo`、`not_required`；归档状态：`planned`、`prepared`、`draft`、`published`、`update_required`、`not_required`。静态材料默认直接进入 Zenodo；只有需要安装、持续维护、Issue 或二次开发的软件才同时保留 GitHub。`published` 必须登记具体 `version_doi`。

## 建议协作流程

1. 拉取仓库后运行 `python3 -m paper_inventory scan`，查看底数和待补项。
2. 论文负责人确认主版本、自评分、目标期刊和材料适用性，更新 `config.json`。
3. 实际投稿或收到决定的当天，补齐投稿人、日期、稿件编号和轮次材料路径。
4. 论文改名时同步维护 `title` 和 `title_history`；收到外审时维护 `reviews/<paper_id>.md`。
5. 将 `config.json`、审稿记录与生成的 `data/inventory.json` 一起提交，代码评审时即可核对台账变化。
6. 支撑材料公开后记录 Zenodo Concept DOI 和具体 Version DOI；GitHub + Zenodo 模式还要记录固定 release/commit，不只记录会漂移的仓库首页。

## 扫描范围扩展

默认识别：

- `projects/<project>/writing/paper*`；
- `projects/<project>/writing/math_manuscript/manuscript_build`；
- `projects/<project>/drafts/claim_backed`。

其他布局可加入 `config.json` 的 `include_paths`。如果同一项目有多个主稿候选，用 `manuscript_dir` 指定当前权威版本。
