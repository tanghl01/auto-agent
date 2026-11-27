# Erdős Problem 866 manuscript handoff

本项目由 ARA 的 `manuscript math-from-bundle` 模块从 AMRA 的 Erdős 866
实验包生成。论文标题为 *New Bounds and Algebraic Obstructions for an Erdős
Pairwise-Sum Problem*。

## 主要交付物

- 英文论文 PDF：`writing/math_manuscript/manuscript_build/main.pdf`
- 英文 LaTeX：`writing/math_manuscript/manuscript_build/main.tex`
- 分节源文件：`writing/math_manuscript/manuscript_build/sections/`
- BibTeX：`writing/math_manuscript/manuscript_build/references.bib`
- 可复现源码压缩包：`writing/math_manuscript/formal_manuscripts/source_archive.v1.zip`
- Lean 完整支持包：`writing/math_manuscript/formal_manuscripts/erdos866_lean_support.v1.zip`
- 形式化证据清单：`writing/math_manuscript/manuscript_build/formal_proof_support_manifest.json`
- ARA 校验报告：`writing/math_manuscript/manuscript_build/paper_validation_report.json`
- 最终三次自评汇总：`writing/math_manuscript/reviews/llm_self_review_triple_gpt56_revision3_20260719/aggregate.json`
- 输入证据包：`result_bundle/`

英文论文共 14 页，PDF 文本约 6676 词。最终 PDF 的 SHA-256 为：

```text
8e155bea15e2ffb7ec9bfb7e2354a8bce11ab650d1ec475996ee34570a51c7fc
```

## 证据边界

| 结果 | 当前证据 |
|---|---|
| `g_7(N) \gg N^(2/3)` | 完整自然语言证明，尚未 Lean 化 |
| `g_7(N) = O(N^(7/8))` | 完整自然语言证明及端到端 Lean 验证 |
| 二次多项式图的 `2/3` 障碍 | 完整自然语言证明，尚未 Lean 化 |
| Lean 前沿 `N^(5/9) < 288 g_7(N) = O(N^(7/8))` | Lean 验证，fresh build 和 axioms audit 均已记录 |

论文明确说明上下界指数尚未匹配，因而没有宣称解决原始问题。

## 重新生成

在 ARA 仓库根目录运行：

```bash
source .ara_venv/bin/activate
python -m ara manuscript math-from-bundle \
  projects/erdos-866-new-bounds-20260718/result_bundle \
  --project erdos-866-new-bounds-20260718 \
  --projects-dir projects \
  --topic 'Erdos Problem 866: new bounds and algebraic obstructions' \
  --no-chinese \
  --json
```

本次最终生成结果：bundle 校验零错误、零警告；PDF、参考文献和 LaTeX 日志
校验通过；无未解析引用、无 overfull box。ARA 数学结构预检为 7.7/10；这只是
确定性的内部完整性检查，不是外部同行评审。

## GPT-5.6 独立自评

最终冻结稿采用三个全新临时会话、同一评审提示和同一 PDF 顺序独立评审。
三次总评均为 8/10，严谨性均为 9/10，科学内容就绪票为 3/3。该结果是
ARA RevisionAgent 的 LLM 自评，不是外部同行评审。完整返修记录见
`REVISION_REPORT_20260719.zh.md`。

## 中文伴随稿

本轮以 `--no-chinese` 生成，未输出不完整的中文伴随稿；结果包仅保留已校订的
中文标题和摘要翻译素材。
