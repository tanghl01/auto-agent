# 旧项目产物兼容性清点报告

> 历史快照：下列 31 个项目和 29 个 PDF 是 2026-05-18 的盘点结果，不能用于
> 推断当前论文数量。当前底数以 `paper_inventory/config.json` 为准。

日期：2026-05-18

## 结论

旧 `projects/*` 产物必须原地保留。它们和重构后的系统兼容，但兼容方式不是“直接作为新 result bundle 校验”，而是作为 `legacy project archive` 被只读索引。

当前清点结果：

- 识别到旧项目：31 个。
- 兼容状态：31 个全部为 `read_only_compatible`。
- 领域映射：10 个映射到 `abra`，21 个映射到 `aira`。
- 最终论文 PDF：29 个项目存在 `writing/paper/main.pdf`。
- 分析报告 PDF：9 个项目存在 `analysis_reports/*/analysis_report.pdf`。
- 迁移动作：统一为 `preserve_in_place`。

## 兼容规则

旧项目保留以下稳定路径：

- `projects/<project>/idea`
- `projects/<project>/exp`
- `projects/<project>/analysis_reports`
- `projects/<project>/writing`
- `projects/<project>/pipeline_results.json`
- `projects/<project>/pipeline_status.json`
- `projects/<project>/pipeline_run.json`

新系统通过以下命令只读查看：

```bash
python3 -m ara legacy list --json
python3 -m ara legacy inspect projects/blockchain-static-alert-grouping-20260514 --json
```

## 不兼容点

旧项目不是新的领域结果包，因此不能要求旧项目直接通过：

```bash
python3 -m ara bundles validate projects/<project>
```

如果新 ARA 流程要复用旧项目结果，应生成 sidecar result bundle 或 release bundle，只引用旧产物的稳定相对路径，不移动、不删除、不重写旧目录。

## 路径异常检查

工程 harness 曾报告过类似 `ects/...`、`ping-20260514/...`、`m.json` 的路径片段；当前仓库根目录未发现这些独立文件或目录。它们更像是旧 dirty tree 触发的路径截断/归一化报告，不是需要迁移或保留的真实顶层产物路径。
