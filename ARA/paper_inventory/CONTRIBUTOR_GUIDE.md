# 投稿协作者操作指南

本指南供负责投稿、接收外审意见和组织返修的仓库协作者使用。论文档案的唯一标识是
`paper_id`；项目目录或论文标题后来改变时，`paper_id` 不变。

## 1. 开始工作

先同步 `main`，再为一次投稿或一轮返修建立独立分支：

```bash
git switch main
git pull --ff-only
git switch -c submission/<paper_id>-round-<n>
```

不要直接编辑 `paper_inventory/data/inventory.json`。这个文件由扫描命令生成，权威人工
元数据在 `paper_inventory/config.json`，外审正文在 `paper_inventory/reviews/`。

## 2. 找到正确论文和最新版

1. 在 `paper_inventory/config.json` 中用 `paper_id` 搜索论文。
2. 确认 `manuscript_dir`、`latest_source` 和 `latest_pdf` 指向本次投稿的权威版本。
3. 只在该权威主稿目录中改论文；旧期刊模板或历史版本不要覆盖最新版。
4. 标题变化时更新 `title`，并将旧标题、时间和原因追加到 `title_history`。
5. 更新 `version`，例如 `v4-submission-1` 或 `v5-revision-1`。

论文源文件、参考文献、LaTeX 样式/脚本，以及主稿编译必需的图片需要提交。`.aux`、
`.log`、`.synctex.gz` 等编译中间产物不要提交。

## 3. 作者、单位、基金和投稿人

默认作者元数据取自论文 `20260706aihealth0001`，登记在
`paper_inventory/config.json#defaults`：

- 陈智鹏（Zhipeng Chen）
- 詹静怡（Jingyi Zhan）
- 王琪盛（Qisheng Wang）
- 唐浩伦（Haolun Tang）
- 冯岩（Yan Feng）

默认单位中文为“上海电机学院，人工智能与数据科学学院，智能体实验室”，英文为
`AI Agent Lab, School of Artificial Intelligence and Data Science, Shanghai DianJi
University, Shanghai, China`，默认基金为国家自然科学基金项目 `62501380`。

上述作者顺序只对 2026-07-21 起创建的未来论文生效。此前 38 篇论文仍以各自主稿中的
历史作者为准：能读取到实名作者就保留原顺序，匿名稿保持匿名，未声明作者的保持未知。
不要用未来模板回填历史论文。

投稿人规则是：

1. 单篇 `submission.submitted_by` 已明确填写时，以该事实为准；
2. 否则自动取当前作者顺序中的第二作者；
3. 无法识别二作时保持未知，等待人工确认。

如果某篇论文的实际作者、单位、基金或投稿人不同，必须在提交 PR 前确认并更新主稿；
实际投稿人还要在单篇 `submission.submitted_by` 中覆盖，不能为了符合默认值而改动事实。

## 4. 上传数据和支撑材料

Ara 只保存代码、脚本、文本化计划/摘要和论文编译所必需的图片，不保存以下内容：

- 原始或逐行数据、受限数据、隐私数据；
- 模型权重、检查点、缓存和二进制实验产物；
- 大型 CSV/JSONL/Parquet/NPZ/PKL 文件；
- 可重新生成且不被 LaTeX 引用的图、网页和编译结果。

公开数据应记录官方下载地址、版本、许可证和校验值。静态支撑材料、最终实验脚本、
结果表格、附录和数据说明默认直接上传 Zenodo；只有需要安装、持续维护、提交 Issue 或
二次开发的软件才建立或保留 GitHub 仓库，并把固定 release 同步归档到 Zenodo。论文
正式引用具体 Zenodo Version DOI。字段、账号和命令见 `paper_inventory/ZENODO_GUIDE.md`。
禁止提交访问令牌、Cookie、私钥、受限数据下载链接或任何个人敏感信息。

建议在项目现有结构中维护：

```text
projects/<project>/exp/                 实验脚本、配置、紧凑摘要
projects/<project>/writing/<paper>/     权威 LaTeX 主稿、参考文献、必需图片
projects/<project>/REPRODUCE.md         数据来源和复现步骤（如项目已有该文件）
```

上传前执行 `git check-ignore -v <path>`。文件被 `.gitignore` 排除通常意味着它属于本地
数据或中间产物，不要使用 `git add -f` 绕过规则；确需纳入时，应先在 PR 中说明理由。

没有 Zenodo 账号时，先完成模式、版本、许可证和材料包清单设计，并运行不联网的预检：

```bash
python3 -m paper_inventory zenodo plan --paper-id <paper_id> --file /absolute/path/paper-support.zip
```

账号访问令牌只能放在被 Git 忽略的 `paper_inventory/.env` 或进程环境中。默认先在 Sandbox
创建草稿；正式发布必须显式确认 production 环境和论文 ID。

## 5. 更新投稿状态

只有真实发生的投稿事实才能写入 `submission`。示例：

```json
"submission": {
  "status": "major_revision",
  "journal": "Actual Submitted Journal",
  "submitted_by": "实际投稿人",
  "submitted_at": "2026-07-01",
  "manuscript_id": "JOURNAL-2026-00123",
  "current_round": 1,
  "decision_at": "2026-07-15",
  "rounds": []
}
```

常用状态依次是 `ready_to_submit`、`submitted`、`under_review`、`major_revision`、
`minor_revision`、`rejected`、`accepted`、`published`。暂缓使用 `on_hold`；主动撤回使用
`withdrawn`；确定不再投稿使用终态 `abandoned`。拒稿不是终态，可以改投其他期刊。

## 6. 登记外审和返修

文字审稿意见统一追加到：

```text
paper_inventory/reviews/<paper_id>.md
```

原始 PDF、图片或编辑信附件放在
`paper_inventory/reviews/attachments/<paper_id>/`。它们是私有投稿材料，不能上传到公开
Zenodo 归档或 GitHub 支撑材料仓库。文件格式见 `paper_inventory/reviews/README.md`。

每一轮同时在 `submission.rounds` 中登记责任人和改动位置：

```json
{
  "round": 1,
  "decision": "major_revision",
  "received_at": "2026-07-15",
  "due_at": "2026-09-15",
  "feedback_files": [
    "paper_inventory/reviews/20260706aihealth0001.md"
  ],
  "response_file": "projects/<project>/writing/submission/response_round1.md",
  "revision_version": "v5-revision-1",
  "revised_by": ["协作者姓名"],
  "changed_files": [
    {
      "path": "projects/<project>/writing/<paper>/main.tex",
      "summary": "补充稳健性实验并收缩结论"
    }
  ],
  "revision_commit": "完整或可唯一识别的 commit SHA",
  "pull_request": 123,
  "resubmitted_at": "2026-08-20",
  "notes": "本轮修改摘要"
}
```

`changed_files` 只登记真正修改并进入返修版本的文件。审稿意见正文、作者逐条回复、修改后
主稿、实验摘要和支撑材料链接应能通过这一轮记录相互追溯。

## 7. 本地检查

从仓库根目录执行：

```bash
python3 -m paper_inventory scan
python3 -m pytest -q tests/test_paper_inventory.py tests/test_api_server.py
cd frontend && npm run build
```

然后运行 `bash frontend/start.sh`，访问 <http://127.0.0.1:8000>，检查论文 ID、作者、
投稿人、期刊、状态、轮次、返修文件和最后更新时间。最后检查：

```bash
git status --short
git diff --check
git diff --stat
```

确认没有数据、密钥、编译中间产物和其他项目的无关修改。

## 8. 提交并创建 PR

论文修改、实验/支撑材料更新、投稿台账更新可按内容拆成清晰的提交，例如：

```bash
git add <本轮明确检查过的文件>
git commit -m "docs: update <paper_id> revision records"
git push -u origin submission/<paper_id>-round-<n>
gh pr create --base main --title "Update <paper_id> submission round <n>" --body-file <说明文件>
```

不要使用 `git add .`。PR 说明至少写明：

- 论文 ID、期刊、稿件编号和投稿/返修轮次；
- 本轮负责人、审稿决定和截止日期；
- 主稿版本及修改文件清单；
- 新增数据的来源、许可、校验值和存放位置，以及 Zenodo Version DOI（如已发布）；
- 本地扫描、测试和 LaTeX/前端构建结果；
- 是否包含私有审稿附件，以及确认未进入公开 Zenodo 归档或 GitHub 支撑仓库。

PR 合并后，投稿人应再次从 `main` 运行台账扫描，确认前端显示与期刊系统中的事实一致。
