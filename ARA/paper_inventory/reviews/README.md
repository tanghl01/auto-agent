# 外审意见集中档案

本目录集中保存正式论文收到的编辑决定、审稿意见和作者回复，不再把纯文字意见分散到各项目目录。

## 文件命名

每篇论文最多使用一个 Markdown 文件，文件名必须是稳定论文 ID：

```text
paper_inventory/reviews/<paper_id>.md
```

例如：

```text
paper_inventory/reviews/20260718matherdos0001.md
```

只有实际收到外审意见时才创建文件，不创建 38 个空占位文件。原始意见如果只有 PDF、图片或带签章的编辑信，放在：

```text
paper_inventory/reviews/attachments/<paper_id>/
```

这些材料属于私有投稿记录，不得复制到公开 Zenodo 归档或 GitHub 支撑材料仓库。

## 内容模板

```markdown
# <paper_id> · <current paper title>

- Project: <project_name>
- Journal: <journal>
- Manuscript ID: <journal manuscript id>

## Submission 1

### Round 1

- Received: YYYY-MM-DD
- Decision: major_revision | minor_revision | rejected | accepted
- Due: YYYY-MM-DD
- Revision version: <version>

#### Editor

编辑意见原文。

#### Reviewer 1

审稿意见原文。

#### Reviewer 2

审稿意见原文。

#### Revision plan

返修计划。

#### Author response

逐条回复。
```

## 元数据关联

- 论文 ID、项目名、当前标题和标题历史统一登记在 `paper_inventory/config.json`。
- `paper_inventory/data/inventory.json` 是扫描生成文件，不直接编辑。
- 缺少投稿必备材料且尚未进入同行评审时，不要记录为 `major_revision` 或 `minor_revision`；补交期限已过且仍拟保留时，当前状态使用 `on_hold`，并在轮次记录中保留材料缺失事实。
- 在 `submission.rounds[].feedback_files` 中引用本目录的 Markdown 文件。
- 如果论文改名，保持 `paper_id` 和本文件名不变；更新 `title`，并把旧标题追加到 `title_history`。
