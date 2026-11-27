# Erdős #148 第五轮：distinct-tail 归并、中心 `d` 窗与 lifting 判别式

日期：2026-07-21（Asia/Hong_Kong）

## 结论

官网原题仍未闭合。本轮没有完整证明或证否；
`full_solution_claim = none`。

本轮对第四轮唯一临界窗取得三条严格推进。

1. 在
   \[
   (u,v)\asymp(X^{10/61},X^{58/61})
   \]
   中，非降三项尾与严格递增三项尾的总数之差只有
   \[
   O_\varepsilon(X^{58/61+\varepsilon}),                \tag{A}
   \]
   而第四轮障碍为 `X^(94/61)`。因此“distinct-tail”不是一条可通过删去
   相等分母层独立实现的路线；任何小于 `36/61` 的幂节省，对严格尾与全尾
   完全等价，必须改善 generic 三项尾的平均计数。
2. Browning--Elsholtz 内部参数 `d` 只有
   \[
   d\asymp X^{18/61}                                   \tag{B}
   \]
   的中心窗仍困难；所有固定幂次距离之外的 `d` 壳由原论文两条引理自动给出
   幂节省。
3. 得到外层两个 lifting 变量的精确二次判别式。若
   \[
   B=n(n+u)w,\qquad v=uw-n(n+u),
   \]
   则
   \[
   n^2T^2+(nv-B)T+nB                                   \tag{C}
   \]
   的根恰为 `n+u,w`，从而
   \[
   (B-nv)^2-4n^3B=n^4(w-n-u)^2.                         \tag{D}
   \]
   把它代入 Browning--Elsholtz 参数化后，对固定两个乘法不变量 `P,L`，
   候选线性不变量 `Q` 只有除数函数多个。这给出一个此前逐点
   `f_3(v,B)` majorant 看不见的联合平均接口。

同时，本轮严格发现判别式路线的退化：沿每个真实外层对和任意 `L`，取
`Q=vL` 时 (D) 恒为平方。因此不能把该判别式当“随机平方”直接套平方筛；
必须把平方分解与 relative-gcd 线性方程联合计数。

本轮没有发现第四轮 `94/61` 候选上界的反例、非一致量词或代数破绽。旧优化
脚本已在规定资源下重新运行，stdout 的 SHA-256 与证书完全一致。第四轮结果
仍只是严格阶段上界和所定义方法类的 barrier，不是原题闭合。

## 一、官网原题与全部量词

[官网 #148](https://www.erdosproblems.com/148) 当前标记 `OPEN`，页面最后编辑于
2025-09-27。精确对象是：对每个正整数 `k`，令

\[
F(k)=\#\left\{(n_1,\ldots,n_k)\in\mathbb Z_{>0}^k:
1\le n_1<\cdots<n_k,\quad
\sum_{i=1}^k\frac1{n_i}=1\right\}.                     \tag{1}
\]

问题要求当 `k -> infinity` 时给出 `F(k)` 的好估计。官网列出的当前范围为

\[
2^{c^{k/\log k}}\le F(k)
\le c_0^{(1/5+o(1))2^k},                               \tag{2}
\]

其中 `c>0` 为绝对常数，`c_0=1.26408...` 为官网所称 Vardi constant。

量词边界如下。

- (1) 只计严格递增、因而分母两两不同的正整数解；
- 目标是随任意趋于无穷的整数 `k` 的渐近估计，不是固定 `k` 的有限枚举；
- 官网原文是开放式的 “Find good estimates”，没有指定一个可机械判真的单一
  等式或阈值。因此改进一个上界常数是有效阶段进展，但不能自动称为“解决”;
- 官网没有 formalised statement，也没有 Lean 闭合证据。

一个完整闭合至少需要社区可接受的、显著接近真实增长的上下界或正确增长尺度，
并覆盖 (1) 的全部 `k` 与严格分母条件。本轮没有达到这一标准。

## 二、承接但不冒充新增的第四轮结果

第四轮内部报告证明了以下候选阶段定理：对非降分母计数函数 `f_j(m,n)`，

\[
f_4(M,N)\ll_\varepsilon N^\varepsilon
\left(
N^{4/3}M^{-2/3}+\left(\frac NM\right)^{28/17}
\right),                                                \tag{3}
\]

以及令 `X=n^2/m`、`rho` 为 `-n mod m` 的最小正代表时，

\[
f_5(m,n)\ll_\varepsilon n^\varepsilon
\left(
\mathbf 1_{\rho\le X^{10/61}}X^{3/2}\rho^{-3/4}
+\frac{X^{94/61}}m+X^{84/61}
\right).                                                \tag{4}
\]

在明确限定的“已发表逐点 majorant、dyadic 分块、单剩余类计数、约分和正
插值”方法类中，其精确指数包络为

\[
C_{\rm method}(r)=\max(3/2,94/61-r),\qquad m=X^r.       \tag{5}
\]

对 `m=1`，五项之后反复 lifting 并用 Curtiss 前缀，(4) 对官网所用
`c_0=1.26408...` 给出阶段系数

\[
\frac{94/61}{8}=\frac{47}{244}<\frac15.                \tag{6}
\]

(3)--(6) 尚未发表或外部同行评审；本报告只把它们当作经过仓库内部 QA 的
候选严格阶段结果。本轮没有把它们重新包装成新增结论。

## 三、第四轮候选界的敌对复核

本轮完整重读了第四轮结果、QA、精确有理数优化脚本和 JSON 证书，并回到三篇
一手论文的相关证明段落。复核结果如下。

| 接口 | 本轮检查 | 结果 |
|---|---|---|
| 四到三 lifting | `v≡-N (mod M)`、`B=N(N+v)/M`、`0<v<=3N` | PASS |
| BE 直接壳 | `B/v` 的 `2/3` 次幂与单剩余类点数 `1+V/M` | PASS |
| 高 `v` 参数界 | 2020 论文 (27)--(33) 中把 `n^delta` 保留为任意阈值 `V` | PASS；没有发现依赖输入的隐含常数 |
| 插值 | `G^(12/17)H^(5/17)=(N/M)^(28/17)`，`V` 次数为 0 | PASS |
| 临界指数 | `s=10/61,t=58/61` 时点界 `84/61`，外层加 `10/61` | PASS |
| 约分子壳 | `n` 素数、`(w,N)=1` 时 `(v,B)=1`，子壳仍有 `X^(48/61-o(1))` 点 | PASS |
| 严格阈值 | `a_2>a_1` 与 `a_3>a_2` 在临界窗自动成立 | PASS；见第四节 |
| 官网基底换算 | 直接按官网 `c_0=1.26408...` 重算 (6) | PASS |

旧证书重跑时 `load1=1.98<3.2`，使用单线程、core 1、nice 10 和 4 GiB
虚拟内存上限。stdout 哈希为

`ce45d514cb9b2ae583fd3b02a6df757855bcb8fe4881632b329b4300731a1ced`，

与存档证书哈希一致。脚本哈希仍为

`c79e05c8a9e200d2e13f39eab44db39ce79e2dae9356dd6e27b9d4b5037e8e7d`。

### Vardi constant 的索引陷阱

一手论文存在两种常见归一化：从 `u_1=1` 开始时极限约为 `1.264...`，从
`u_0=1` 开始时相应极限约为 `1.5979...=(1.264...)^2`。若直接复制指数而不
同时换基底，会产生因子 2。第四轮 (6) 是从 `f_5` 的 `n` 次数和 Curtiss
前缀重新推导，并固定使用官网基底，不依赖不同论文显示公式之间的索引换算。
本轮没有在这一处发现 (6) 的错误。

### 复核边界

上述 `PASS` 只表示没有发现内部断点；它不是外部同行评审，也不证明 (3) 的
文献新颖性，更不把方法类最优性提升为真实 `f_5` 下界。

## 四、临界窗与严格分母：两条路线实际归并

取第四轮最坏情形 `m=1`、`X=n^2`。写

\[
a_1=n+u,\qquad N=n(n+u),\qquad
a_2=w=\frac{N+v}{u},\qquad B=Nw.                        \tag{7}
\]

最后三项满足

\[
\frac vB=\frac1{a_3}+\frac1{a_4}+\frac1{a_5}.          \tag{8}
\]

临界尺度为

\[
u\asymp X^{10/61},\quad v\asymp X^{58/61},\quad
w\asymp X^{51/61},\quad B\asymp X^{112/61},
\quad \frac Bv\asymp X^{54/61}.                        \tag{9}
\]

直接计算

\[
a_2-a_1=\frac{n^2-u^2+v}{u}>0                           \tag{10}
\]

因为 `u<n`。又由 (8)

\[
a_3>\frac Bv=\frac{Na_2}{v}>a_2,                       \tag{11}
\]

因为 `1/a_3 < v/B`，而最后一个不等式使用 `v<N`。

因此前两次 lifting 没有制造相等分母；只需检查最后三项中的 `a_3=a_4` 或
`a_4=a_5`。

### 重复三项尾引理

对任意正整数 `M,Q`，若

\[
\frac MQ=\frac1x+\frac1y+\frac1z,\qquad x\le y\le z,
\]

且 `x=y`，则

\[
(Mx-2Q)(Mz-Q)=2Q^2.                                     \tag{13}
\]

若 `y=z`，则

\[
(Mx-Q)(My-2Q)=2Q^2.                                     \tag{14}
\]

两个因子分解各给至多 `tau(2Q^2)` 个解，所以

\[
0\le f_3(M,Q)-f_3^<(M,Q)\le2\tau(2Q^2).                \tag{15}
\]

这里不要求 `(M,Q)=1`。临界盒中的合法 `(u,v)` 对数为

\[
\sum_{u\asymp X^{10/61}}
O\left(1+\frac{X^{58/61}}u\right)
\ll X^{58/61}.                                         \tag{16}
\]

由 `B\ll X^(112/61)` 和除数界，(15)--(16) 推出新增结论 (A)：

\[
\sum_{u,v}\left(f_3(v,B)-f_3^<(v,B)\right)
\ll_\varepsilon X^{58/61+\varepsilon}.                \tag{17}
\]

因此，只要目标节省 `eta<36/61`，严格尾的 `X^(94/61-eta)` 上界与全尾的
同一上界等价。distinct-tail 信息若真能突破障碍，必须控制占主体的严格解，
而不能来自重复层的剔除。

## 五、只剩 Browning--Elsholtz 的中心 `d` 窗

令 `R=B/v`。2011 论文把 relative-gcd 参数 `d` 放入 `D<=d<2D`，两条引理
分别给

\[
F(v,B;D)\ll_\varepsilon B^\varepsilon\frac RD,
\qquad
F(v,B;D)\ll_\varepsilon B^\varepsilon\sqrt{RD}.        \tag{18}
\]

若写 `D=R^(1/3)X^lambda`，则两界的最小值为

\[
R^{2/3}\times
\begin{cases}
X^{-\lambda},&\lambda\ge0,\\
X^{-|\lambda|/2},&\lambda\le0.
\end{cases}                                             \tag{19}
\]

故离中心固定幂次距离的壳已经自动节省。真正困难的唯一尺度为

\[
D\asymp R^{1/3}\asymp X^{18/61}.                       \tag{20}
\]

在 (20)，每对 `(u,v)` 的两条界都为
`R^(2/3)=X^(36/61)`。2011 Lemma 2 中这正对应枚举 `d` 与 `y_12` 各约
`D` 个、再用除数函数补全其余变量。乘以 (16) 即

\[
X^{58/61}D^2=X^{94/61}.                                \tag{21}
\]

这把第四轮笼统的“需要平均节省”压缩到了一个 `d` 中心窗。

## 六、lifting quadratic 与判别式接口

由 (7) 置 `z=n+u`。Vieta 公式直接给

\[
n^2T^2+(nv-B)T+nB=n^2(T-z)(T-w).                       \tag{22}
\]

所以根为 `z,w`，并得到 (D)。反向也成立：若 (22) 有正整数根，其中尺度为
`n` 的根 `z>n`，则 `u=z-n`，另一个根恢复 `w`，随后恢复 (7)。在临界窗
`z\asymp X^(1/2)`、`w\asymp X^(51/61)`，不会交换标签。

在第四轮明确构造的互素子壳中，Browning--Elsholtz 参数满足

\[
P=x_1x_2x_3h_{12}h_{13}h_{23}h_{123}=B,                \tag{23}
\]

\[
L=d y_{12}y_{13}y_{23},                                \tag{24}
\]

\[
Q=x_1x_2h_{12}y_{12}+x_1x_3h_{13}y_{13}
+x_2x_3h_{23}y_{23}=vL.                                \tag{25}
\]

(D) 变成

\[
(LP-nQ)^2-4n^3PL^2=\square.                            \tag{26}
\]

固定 `n,P,L`，令 `A=LP-nQ`、平方根为 `S`，则

\[
(A-S)(A+S)=4n^3PL^2.                                   \tag{27}
\]

因此候选 `Q` 至多

\[
2\tau(4n^3PL^2).                                       \tag{28}
\]

这是严格的联合变量约束；逐点先固定 `(v,B)` 再使用 `f_3(v,B)` 时，它会被
完全隐藏。

### 一个必须避免的错误平方筛

对任何真实 `(v,P)` 与任意正整数 `L`，(25) 的 `Q=vL` 使 (26) 等于

\[
L^2n^4(w-n-u)^2,                                       \tag{29}
\]

恒为平方。因此，若不同时保留 (23)--(25) 的线性式与因子结构，(26) 对 `L`
没有任何随机平方密度。这是对“直接平方筛就能省半次幂”启发式的精确反例。

## 七、最小剩余断点

令 `n` 为素数、`X=n^2`，并设

\[
U=X^{10/61},\qquad V=X^{58/61},\qquad D=X^{18/61}.
\]

对 `u in (U,2U]` 置 `N_u=n(n+u)`；对
`v in (V,2V]` 且 `v≡-N_u (mod u)`，置
`B_{u,v}=N_u(N_u+v)/u`。令 `F_D(v,B)` 计数 BE 参数
`d in [D,2D)` 的三项尾。

当前足以突破第四轮障碍、又不含非临界冗余的精确未证命题是：存在绝对常数
`delta>0`，使

\[
\boxed{
\sum_{u\asymp U}
\sum_{\substack{v\asymp V\\v\equiv-N_u\pmod u}}
F_D(v,B_{u,v})
\ll_\varepsilon X^\varepsilon V D^{2-\delta}.}         \tag{30}
\]

因为 `VD^2=X^(94/61)`，(30) 会给

\[
\eta=\frac{18\delta}{61}>0                              \tag{31}
\]

的平均幂节省。结合 (17)--(20)，它同时处理全尾和严格尾，并会把五项指数
严格降到 `94/61` 以下。

本轮没有证明 (30)。当前最具体的可行路径是：在 2011 Lemma 2 的
relative-gcd 参数中选择不完整 defining set，先保留 `P,L,Q`，用 (27) 把
`Q` 压成除数函数多个，再对剩余 `(d,y_12)` 证明 `D^(2-delta)` incidence
界。缺少的是最后这个对全部允许因子分解一致的 incidence 定理。

## 八、有限实验及其证据边界

新增脚本

`artifacts/erdos_campaign_20260721_round5/work/148/verify_critical_window.py`

用精确整数/有理数完成：

- 临界指数恒等式；
- 570 组整数输入上的 (22) 与 (D)；
- `n=17` 的一个取整临界盒中全部三项尾，以及 (13)--(14) 和 2011 参数方程。

该盒有 172 个 `(u,v)` 对、72,293 个非降三项尾，其中 71,634 个严格递增，
659 个含重复分母。样本与 (17) 的“重复层很薄”一致，但不参与渐近证明，不能
支持 (30) 的真伪结论。

运行前 `load1=2.09<3.2`；使用单线程、core 1、nice 10、4 GiB 上限，墙钟约
6.5 秒。脚本哈希为

`3b2f269a2e7788f667f15fff90fe06a0a8c1dac95faf91ce4e12f2d883ef783f`。

完整证明和复现命令见
`work/148/critical_window_lemmas.md`。

## 九、可发表性与 closure 边界

### 本轮严格新增

- 临界盒的重复尾总贡献界 (A)；
- distinct-tail 与 generic average 在目标幂次下的等价归并；
- `d` 参数只剩中心窗 (B) 的严格定位；
- lifting quadratic、判别式 (D) 及固定 `P,L` 的候选 `Q` 除数界；
- 对朴素平方筛路线的恒平方退化反例。

这些内容可形成一份技术路线注或后续论文的预备节；单独发表价值偏低。若能证明
(30)，则会给出真正新的五项统一指数和官网上界系数，具有实质发表价值。

### 本轮没有证明

- (30) 或任何 `eta>0` 的真实平均幂节省；
- `f_5(1,n)\ll X^(94/61-eta)`；
- `F(k)` 的正确增长阶、匹配上下界或官网原题闭合；
- 第四轮 (3)--(6) 的外部同行评审或文献优先权；
- 有限样本可外推到任意 `n` 或 `k`。

因此状态是
`critical_window_reduced_to_central_incidence_no_closure`，而不是
`candidate_full_proof`。

## 一手来源

- [Erdős Problems #148](https://www.erdosproblems.com/148)
- [Browning--Elsholtz 2011 作者终稿](https://www.math.tugraz.at/~elsholtz/WWW/papers/papers33es-FINAL.pdf)
- [Elsholtz--Planitzer 2020](https://arxiv.org/abs/1805.02945)
- [Elsholtz--Planitzer 2021](https://arxiv.org/abs/2012.05984)
- [Bloom--Elsholtz 2022 survey](https://arxiv.org/abs/2210.04496)
