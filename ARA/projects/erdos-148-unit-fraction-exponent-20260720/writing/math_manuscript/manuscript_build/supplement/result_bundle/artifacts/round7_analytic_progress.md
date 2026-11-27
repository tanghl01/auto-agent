# 第七轮解析/数论工作流终报

日期：2026-07-22（Asia/Hong_Kong）

## 总判定

本组已登记满 9,000 秒。#1063 得到并经独立数学 QA 通过的新下界

\[
 \liminf_{k\to\infty}\frac{n_k\log k}{k^2}\ge1,
\]

并通过本轮预设的初步 Q2 停止门；它仍未确定 \(n_k\) 的正确阶，
所以官方开放式原题未闭合。其余五题均为严格部分结果。根据主工作流
优先级，另投入 960 秒独立审查并修复 #950；该时间单列，不冒充为
本组原题攻关。

| 题号 | 登记秒数 | 严格终态 | 本轮最强推进 | 仍缺什么 |
|---:|---:|---|---|---|
| 1063 | 2,100 | `PASS_MATH_Q2_GATE_ORIGINAL_OPEN` | 工作流最终下界 \(n_k\ge(1-o(1))k^2/\log k\)；本代理另独立核过 \(k^{43/30-o(1)}\) 中间版本 | 正确渐近阶、数据库级新颖性与外部同行评审 |
| 301 | 1,260 | `RIGOROUS_REDUCTION_ORIGINAL_OPEN` | 高位带二项表示与近邻因子对精确等价；分数收费与自适应 Hall 归约 | 不同低端点在共同高端点上的全局算术拥塞界 |
| 148 | 1,980 | `STRICT_PARTIAL_REDUCTION_ORIGINAL_OPEN` | 素数分母残余中证明 \(p\nmid t_1t_2,v_p(t_3)=1\)；降阶为 \(mz\equiv P_0\pmod p\) 与二项单位分数；以 \(p^{25/183}\) 节省消去 \(z\le pD^{191/108}\) | 结构化除数在模 \(p\) 剩余类中的大 \(z\) 平均界 |
| 143 | 900 | `STRICT_PARTIAL_RESULT_ORIGINAL_OPEN` | \(L(s/t;z)>1\Rightarrow\log(st)\ge c_\delta z^{e-\delta}\)，且指数 \(e\) 对该触发信息最优 | primitive/GCD 联合 incidence 及独立 weighted-closure 桥 |
| 377 | 900 | `STRICT_PARTIAL_RESULT_ORIGINAL_OPEN` | 短窗 off-diagonal 总数、分数 gap moments 及保留 \(\ell^2\) 范数的 Schur 账本；\(R\le10K\) 无 off-diagonal | 能与账本兼容的高阶导数/双线性估计，以及 Type I 与 deep-radix 缺口 |
| 679 | 900 | `STRICT_PARTIAL_RESULT_METHOD_BARRIER_OPEN` | CRT Chernoff 权的局部 Fourier 精确分解、Parseval 与逐 conductor 能量乘积公式 | 非零频率的不完相位相消，及更强兼容的零频局部条件 |
| 950（跨组 QA） | 960 | `PASS_MATH_STRICT_PARTIAL_BELOW_Q2` | 独立核实 \(\limsup f(n)\ge28/15+1/247\)，并修复控制字符、GM 长度下界、长带等分和参数极限次序 | 有限常数下界不推出原题的无穷 limsup |
| **合计** | **9,000** | **Q2_GATE_ON_1063; ORIGINALS_OPEN** |  |  |

## 本轮最后新节点：#148

在原来唯一的 \(p\mid x_3\) 大松弛残余中，写
\(P=pP_0,t_3=pz\)。唯一最大 \(p\)-进赋值迫使

\[
 p\nmid t_1t_2z,qquad mz\equiv P_0\pmod p.
\]

因此 \(\ell=(mz-P_0)/p\) 是正整数，且

\[
 \frac{\ell}{P_0z}=\frac1{t_1}+\frac1{t_2},qquad
 (\ell t_1-P_0z)(\ell t_2-P_0z)=(P_0z)^2.
\]

固定 \(z\) 只有 \(X^\varepsilon\) 个完成，而 \(z\) 只在模 \(p\) 的一个非零类中。
取平衡截止 \(z\le pD^{191/108}\)，其总数为

\[
 \ll X^\varepsilon D^{191/108}
 =X^\varepsilon D^2p^{-25/183}.
\]

第二松弛还有精确单项式

\[
 rz=P_0t_1t_2,qquad
 r=x_1^2x_2^2h_{12}^3h_{13}h_{23}h_{123}^2d y_{12}^2.
\]

它把最后瓶颈压缩为大 \(z\) 的结构化 divisor-in-progression 平均问题。
\(p=17\) 的 1,559 个与 \(p=19\) 的 1,306 个有限残余实例均通过全部恒等式检查；
有限回放不参与渐近证明。

## 证据入口

- #1063：`work/1063/quadratic_over_log_lower_bound.md`、
  `qa/1063_quadratic_log_qa.md`、`qa/1063_preliminary_novelty_search.md`；
- #301：`work/301/close_divisor_fractional_reduction.md`、
  `work/301/probe_top_band_degrees.py`；
- #148：`work/148/late_prime_residual_reduction.md`、
  `work/148/x3_padic_descent.md`、`work/148/probe_x3_padic_descent.py`；
- #143：`work/143/mertens_extremal_support_cutoff.md`与内部审计/探针；
- #377：`work/377/short_window_overlap_ledger.md`与内部审计/探针；
- #679：`work/679/incomplete_crt_fourier_factorization.md`与内部审计/探针；
- #950：`work/950/almost_all_prime_endpoint_limsup.md`与
  `qa/950_independent_math_qa.md`。

## 声明边界

- 只有 #1063 达到本轮“初步 Q2 候选”停止门；这不等于期刊录用保证。
- 本组没有宣称任一官方开放原题已闭合。
- 所有有限脚本只用于主动证伪和边界回放。

