# ARA 仓库资料与产物治理

本文件规定 ARA 主仓库中论文、实验产物和历史材料的边界。它不改变 ARA
业务管线，只约束什么内容进入 Git。

## 权威位置

- 正式论文元数据：`paper_inventory/config.json`。
- 派生论文快照：`paper_inventory/data/inventory.json`，由扫描命令生成。
- 当前论文源文件、参考文献和 LaTeX 必需图片：对应项目的 `writing/paper/`。
- 外审文字与回复：`paper_inventory/reviews/<paper_id>.md`。
- 历史批量自评：`reports/paper_revision_archive/`。
- 静态公开支撑材料与完整复现实验：Zenodo 版本归档；需要持续维护的软件可同时使用 GitHub。

## 主仓库保留内容

主仓库保留代码、脚本、计划、紧凑清单、论文所用小型汇总、正式稿源文件、
权威 PDF 和 LaTeX 实际引用的图片。论文使用 PDF 图片时，必须把图片复制到
稿件目录；`.gitignore` 已为稿件中的 PDF 图片设置例外。

## 主仓库排除内容

以下内容在本机可以保留，但不进入 Git：下载数据、逐行 CSV/JSONL、模型、
checkpoint、NPZ/PT/PKL、实验输出图片、缓存、日志、LaTeX 中间文件和重复的
投稿压缩包。

从 Git 索引移除并不删除本机被忽略的实验文件，也不会缩小既有 Git 历史。
若将来需要重写历史，必须另行备份并协调全部协作者，不能与普通资料清理混在
同一轮执行。

## 历史恢复

旧版源码树和合并前快照不再常驻 `main`。需要恢复时，可从引入归档的提交
`e6b12929` 或对应历史提交检出。旧的 `reports/root_artifacts_archive/` 路径
保持忽略状态；其历史版本仍可由 Git 恢复。
