# ARA 物理改名兼容与迁移说明

日期：2026-05-18

目标：记录仓库目录与远端 slug 已从 `auto-research-agent` 物理更名为 `ara` 后的本地兼容检查方式。不修改历史 `projects/*` 产物，也不把 Python 包改成旧名或新别名；Python 包继续是 `ara`。

## 命名约束

- 目标仓库 slug：`ara`
- 兼容旧仓库 slug：`auto-research-agent`
- Python 包：`ara`
- CLI：`python3 -m ara`
- 禁止新增 Python 包别名：`auto_research_agent`

## 迁移阶段

1. 当前状态：工作树目录名为 `ara`，远端仓库为 `chainstart/ara`。
2. 兼容窗口：至少一个开发周期内保留旧路径 fallback。优先创建 `auto-research-agent -> ara` 的 symlink；无法创建 symlink 的环境必须在 operator/harness 文档中显式记录新路径。
3. 改名后：新的工程入口、harness `--project-root`、本地 shell alias 和人工文档应指向 `ara`。旧 `projects/*` 历史产物只读保留，不批量改写。

## 本地检查命令

```bash
python3 -m ara migration check-rename --json
```

该命令只读检查：

- `ara/` Python 包存在，且不存在 `auto_research_agent/` 包。
- 当前目录名是 `auto-research-agent` 或 `ara`。
- 旧路径 fallback 已存在，或在尚未改名前无需 symlink。
- 关键 `scripts/` 运维入口仍存在。
- `README.md`、`docs/`、`scripts/`、`ara/` 中的旧名引用被分类为文档兼容引用、registry legacy alias，或需要清理的 runtime/script 引用。

`status: ok` 表示当前仓库可在目标 `ara` 目录运行，并且临时旧路径 fallback 可用。`remote_repository_rename.status` 应报告为 `completed`。

## 建议 symlink

物理改名完成后，如工作区父目录为 `/home/biostar/work/projects`，可保留：

```bash
ln -s ara /home/biostar/work/projects/auto-research-agent
```

如果平台或文件系统不允许 symlink，应把所有 operator 文档、harness 调用和本地脚本入口改为新的 `ara` 路径，并保留本文件作为 documented fallback。
