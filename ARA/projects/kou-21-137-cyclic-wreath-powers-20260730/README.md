# KOU-21.137：循环 wreath 积中的幂值闭包

本项目把 AMRA 中 KOU-21.137 的最新研究整理为一篇证据约束的数学论文，并通过
ARA 的确定性 `math-from-bundle` 管线完成证据门控、编译和结构预检。正式英文稿
位于 `writing/paper/`。

## 主要结论

1. 对任意群 \(A\) 和素数 \(p\)，给出
   \(V_p(A\wr C_p)\) 成为子群的充要条件及其纤维积描述。
2. 对有限种子群得到五个结构分支；当 \(A\) 是有限非阿贝尔
   \(2\)-群时，闭包条件等价于 \(A\) 为 semi-extraspecial。
3. 对这类 \(A\)，证明
   \[
   V_2(A\wr C_2)=(A\wr C_2)'=\Phi(A\wr C_2)
   \cong A\times Z(A),
   \]
   该子群非阿贝尔且不 powerful。
4. 完整检查阶不超过 \(128\) 的 2669 个 SmallGroups 类型，证明指数为
   \(8\) 的最小反例阶为 \(128\)，恰为
   \(\operatorname{SmallGroup}(128,i)\), \(928\le i\le937\)。
5. 十个最小群共享商 \([64,138]\)，并分成 \(6+4\) 个中心提升参数轨道。

## 交付物

- `writing/paper/main.pdf`：最终英文论文 PDF。
- `writing/paper/main.tex`：主 LaTeX 源文件。
- `writing/paper/supplement_manifest.md`：计算补充材料、哈希和复现命令。
- `result_bundle/`：经 ARA 验证的 21 项 AMRA 证据工件。
- `researchwrite/qa_logs/ara_math_review_round11/`：最终数学自评；总分 8/10。
- `researchwrite/qa_logs/final_self_review.md`：返修闭环摘要。
- `researchwrite/qa_logs/final_validation.md`：最终构建与证据验证记录。

## 证据边界

自然语言主定理由文内证明支持；最小阶、公共商和中心提升分类明确标为
computer-assisted。两个谓词实现共享 GAP SmallGroups 目录，因此不是独立目录
复现。本文没有声称 proof-assistant 形式化，也没有声称外部同行评审。

投稿前仍须把未改动的补充材料存入持久公共或期刊认可仓库，并加入 DOI/稳定链接。
Mann (2005) 和 Bennett (2012) 的受限全文也应通过合法馆际互借或作者副本完成
定理级优先权核查。奇素数情形仍为开放问题。
