# ARA Frontend

This frontend is adapted to the current ARA repository structure.

Features:
- 中文项目台账，项目名称、文件名和目录路径保持英文
- 只展示 `paper_inventory/config.json` 注册为 `final_manuscript` 的正式论文，不把测试项目和未成稿目录计为论文
- 按最近状态更新时间倒序排列，并展示稳定论文 ID、完整论文名称和项目路径
- 列表直接展示主稿作者、投稿人和投稿与返修状态，不重复显示全部相同的论文生成管线
- 详情索引论文生成、实验/证明、内部返修记录，并标明 ARA/AIRA/AMRA/ABRA/私有仓库等证据来源
- 投稿事实来自 `paper_inventory/data/inventory.json`，人工记录维护在 `paper_inventory/config.json`
- 打开生成的 PDF、研究提案、论文蓝图和项目文件
- 通过 `python -m ara` 启动主 ARA 管线，并通过 WebSocket 实时显示阶段和日志

投稿管线以 `accepted` / `published`（投中）或 `abandoned`（放弃投稿）为终态。
`rejected` 和 `withdrawn` 不是终态，仍可更换期刊继续投稿。

## Start

```bash
cd frontend
bash start.sh
```

Then open:
- http://127.0.0.1:8000
- API 文档 http://127.0.0.1:8000/docs

恢复任务和共享部署详见 [ARA 使用说明](../README.md#runtime-and-recovery)。
