# 决策记录：ARA 恢复完整论文流水线

日期：2026-07-20

状态：accepted

Supersedes：`2026-05-19-public-drafting-private-manuscript.zh.md`

## 背景

2026-05-19 的决策将公开 ARA 默认流程停在 `drafting`，把正式写作和返修限定在
私有插件中。后续产品目标已经调整：ARA 仓库需要直接管理正式论文、内部返修、
投稿准备以及统一论文台账，代码也已经恢复 `WritingAgent`、`RevisionAgent` 和
`SubmissionAgent`。

继续把旧拆分方案描述为“当前架构”会导致监控、并行脚本和配置继续使用失效的
`drafting` 阶段。

## 决策

ARA 默认流水线统一为：

```text
ideation -> planning -> experiment -> analysis_report -> writing -> revision -> submission
```

`ara-manuscript-private` 可以继续保存私有证据或历史工作区，但不再是正式稿生成的
唯一入口。正式论文可以保存在 ARA 的 `projects/<project>/writing/`，前提是仓库
访问权限、敏感材料隔离和支撑材料发布边界得到遵守。

“投稿准备完成”和“实际已经投稿”继续严格区分。实际期刊、投稿人、日期、稿件号、
外审和决定只能在 `paper_inventory/config.json` 与集中外审档案中人工登记。

## 影响

- 运维工具必须从当前 orchestrator 读取阶段定义。
- 旧 `config.publishable.yaml` 转入历史配置档案。
- 旧 drafting/private split 文档保留，但标记为 superseded。
- LaTeX 必需图片、正式源文件和当前 PDF 可以进入私有 ARA 仓库；大型原始数据和
  可公开支撑材料仍应独立管理。
