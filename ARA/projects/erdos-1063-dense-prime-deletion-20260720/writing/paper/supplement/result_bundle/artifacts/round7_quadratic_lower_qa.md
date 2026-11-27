# Erdős #1063：二次除以对数下界的独立敌对核验

日期：2026-07-22（Asia/Hong_Kong）

核验对象：由高素数唯一失败引理、`q=floor(n/p)` 单元分解与短区间素数
渐近组合而成的新路线。核验时不把主线程尚未落盘的推导当作前提。

## 结论

判定：**PASS_MATH**。

可严格声称的结论比任务要求的“存在某个绝对常数 `c>0`”更强。令
`log` 表示自然对数。对每个固定的 `epsilon>0`，当 `k` 充分大时，任意
`n>=2k` 若在

\[
 n,n-1,\ldots,n-k+1
\]

中恰有一个数不整除 `binom(n,k)`，则

\[
 \boxed{
 n>(1-\varepsilon)\frac{k^2}{\log k}.
 }                                                        \tag{1}
\]

特别地，官网定义的最小值 `n_k` 满足

\[
 \boxed{
 \liminf_{k\to\infty}\frac{n_k\log k}{k^2}\geq1.
 }                                                        \tag{2}
\]

因此任取绝对常数 `c<1`（例如 `c=1/2`），都有
`n_k>c k^2/log k` 对充分大的 `k` 成立。

这仍然没有闭合官网原题“Estimate `n_k`”：已知统一上界仍远大于 (1)。
`PASS_MATH` 也不代表已经完成新颖性、优先权或期刊级外部同行评审。

## 1. 两个解析输入的原文核实

### 1.1 Guth--Maynard：主证明所用的常数 1 渐近

Guth--Maynard, *New large value estimates for Dirichlet polynomials*,
Annals of Mathematics **203** (2026), 623--675,
doi:10.4007/annals.2026.203.2.6。其 Corollary 1.3（刊印页
624--625；arXiv v2 PDF 第 2--3 页）对固定的 `eta>0` 和

\[
 x^{17/30+\eta}\leq y\leq x^{0.99}
\]

给出逐区间而非 almost-all 的公式

\[
 \pi(x+y)-\pi(x)
 =\frac{y}{\log x}
  +O_\eta\!\left(y\exp[-(\log x)^{1/4}]\right).          \tag{GM}
\]

取 `y=x^(3/5)` 完全落在允许范围内，例如可固定
`eta=1/60`。误差相对于主项是
`O(log(x) exp(-(log x)^(1/4)))=o(1)`。Corollary 1.4 才是 almost-all
版本；本证明没有混用二者。

一手来源：

- 出版社页面：<https://annals.math.princeton.edu/2026/203-2/p06>；
- 作者 arXiv v2（2026-04-07）：<https://arxiv.org/pdf/2405.20552v2>。

### 1.2 Baker--Harman--Pintz：独立后备常数 `9/100`

Baker--Harman--Pintz, *The Difference Between Consecutive Primes, II*,
Proc. London Math. Soc. (3) **83** (2001), 532--562,
doi:10.1112/plms/83.3.532。除刊印页 532 的 Theorem 1 外，论文在
刊印页 561 的最终计算明确给出，对所有充分大的 `x`，

\[
 \pi(x+x^{21/40})-\pi(x)
 >\frac9{100}\frac{x^{21/40}}{\log x}.                  \tag{BHP}
\]

所以旧路线并非只能引用“至少一个素数”。单独使用 (BHP)，完全相同的
主计数可给出

\[
 \liminf_{k\to\infty}\frac{n_k\log k}{k^2}\geq\frac9{100}.
                                                                    \tag{3}
\]

这为 (2) 提供了一条不依赖 Guth--Maynard 常数 1 渐近的交叉检查，但
(2) 本身使用较新的 (GM)。一手 PDF：
<https://www.cs.umd.edu/~gasarch/BLOGPAPERS/BakerHarmanPintz.pdf>。

## 2. 高素数锁定同一个失败项

设 `e` 是唯一失败下标，`0<=e<k`。固定素数

\[
 \frac{k}{2}<p<k,
\]

写 `a=n mod p`，`0<=a<p`。若

\[
 a\geq k-p,                                             \tag{4}
\]

则下标区间 `0<=i<k` 中唯一满足 `p | n-i` 的下标是 `i=a`。设
`M=v_p(n-a)`。充分大 `k` 时 `p^2>k`，而 `k/2<p<k`，所以

\[
 v_p(k!)=1,
 \qquad
 v_p\binom nk=M-1<v_p(n-a).                             \tag{5}
\]

于是 `n-a` 不整除 `binom(n,k)`。失败下标唯一，故 `a=e`，从而

\[
 p\mid n-e.                                             \tag{6}
\]

把满足 (4) 的高素数称为坏素数。所有坏素数均整除同一个正整数
`n-e`；由于它们互异，

\[
 \prod_{p\ \mathrm{bad}}p\mid n-e,
 \qquad
 \sum_{p\ \mathrm{bad}}\log p\leq\log(n-e)<\log n.   \tag{7}
\]

这里 `n-e>0` 来自 `n>=2k`、`e<k`。

## 3. `q` 单元中的 good/bad 精确分解

置

\[
 \lambda=\frac nk\geq2,
 \qquad q=\left\lfloor\frac np\right\rfloor.
\]

`q` 单元精确为

\[
 C_q=\left(\frac n{q+1},\frac nq\right].               \tag{8}
\]

在该单元中，`n mod p=n-qp`，所以 (4) 等价于

\[
 p\leq T_q:=\frac{n-k}{q-1}.                            \tag{9}
\]

- 若 `q<=lambda`，则 `T_q>=n/q`，整个单元都是坏的。
- 若 `lambda<q<2lambda-1`，则
  `n/(q+1)<T_q<n/q`；此时唯一可能的好部分为

\[
 G_q=\left(T_q,\frac nq\right],
 \qquad
 |G_q|=\frac{k(q-\lambda)}{q(q-1)}.                    \tag{10}
\]

式 (10) 的左右开闭与 (9) 一致：等号 `p=T_q` 仍是坏素数，没有端点
漏失。

## 4. 先排除过小的 `lambda`

主计数需要把 (10) 的连续长度误差做成小量。这里给出一个独立、够用的
桥接引理，而不把此前的 `43/30-o(1)` 文件当黑箱：对所有充分大的合法
候选，

\[
 \lambda>\frac12 k^{2/5}.                              \tag{11}
\]

反设 `n<=k^(7/5)/2`，即 `lambda<=k^(2/5)/2`。

若 `lambda` 落在某个固定有界区间，写
`m=floor(lambda)`、`delta=lambda-m`。`q=m` 单元中的坏段和
`q=m+1` 单元中的坏段长度分别为

\[
 L_m=k\frac{1-\delta}{m+1},\qquad
 L_{m+1}=k\frac{m+2\delta-2}{m(m+2)},                 \tag{12}
\]

且

\[
 L_m+L_{m+1}\geq\frac{k}{m+2}.                        \tag{13}
\]

它们位于 `(k/2,k)` 的不同单元。固定比例区间的素数定理于是给出
`gg k` 的素数对数质量，全都由 (6) 整除 `n-e`，与
`log n=O(log k)` 矛盾。

若 `lambda` 趋于无穷，取

\[
 q_1=\lceil\lambda\rceil+1,\qquad
 q_2=\lceil\lambda\rceil+2.
\]

对充分大的 `lambda`，二者均满足 `lambda<q_i<2lambda-1`，相应坏区间

\[
 J_q=\left(\frac n{q+1},\frac{n-k}{q-1}\right]
 \subset(k/2,k)                                        \tag{14}
\]

位于不同单元，且

\[
 |J_{q_i}|
 =k\frac{2\lambda-q_i-1}{q_i^2-1}
 \geq\frac{k}{\lambda}
       \frac{1-4/\lambda}{(1+3/\lambda)^2}
 >k^{3/5}.                                             \tag{15}
\]

最后一个严格不等式使用 `lambda<=k^(2/5)/2` 和括号因子趋于 1。
在每个 `J_q=(L_q,R_q]` 中取长度 `L_q^(3/5)` 的左端子区间。
由 (15) 它严格包含在 `J_q` 中，而 (GM) 保证其中有素数。两个素数
互异、均大于 `k/2`，并由 (6) 同时整除 `n-e`。故

\[
 n\geq n-e\geq p_1p_2>\frac{k^2}{4},                 \tag{16}
\]

这与 `n<=k^(7/5)/2` 对充分大的 `k` 矛盾。桥接引理 (11) 得证。

## 5. 顶部短带中好素数的严格上界

现在固定任意常数 `0<c<1`，反设有任意大的 `k` 及合法候选满足

\[
 n\leq c\frac{k^2}{\log k}.                            \tag{17}
\]

令

\[
 H=k^{3/5},\qquad x=k-H,qquad y=x^{3/5},
 \qquad I=(x,x+y].                                      \tag{18}
\]

因为 `y<H`，对充分大的 `k` 有

\[
 I\subset(k-H,k)\subset(k/2,k).                        \tag{19}
\]

由 (GM)，

\[
 \#\{p\in I:p\text{ prime}\}
 =(1+o(1))\frac{H}{\log k}.                            \tag{20}
\]

下面上界其中可能为好的素数数目。若 `p in I` 且
`q=floor(n/p)>lambda`，由 `p>x`，

\[
 0<q-\lambda<\rho,
 \qquad
 \rho:=\frac n{x}-\lambda
       =\frac{\lambda H}{k-H}.                         \tag{21}
\]

桥接引理给出 `lambda->infinity`，而 `H/k->0`；所以这些 `q` 对充分大
`k` 都满足 `q<2lambda-1`，可使用 (10)。这样的整数 `q` 的个数 `N`
满足

\[
 N\leq\rho+1.                                          \tag{22}
\]

所有可能好段的总连续长度 `S` 满足

\[
\begin{aligned}
 S
 &\leq \sum_{\substack{q\in\mathbb Z\\
                         0<q-\lambda<\rho}}
       \frac{k(q-\lambda)}{q(q-1)} \\
 &\leq \frac{k(\rho+1)\rho}{\lambda(\lambda-1)} \\
 &=O\!\left(\frac{H^2}{k}+\frac{H}{\lambda}\right)
  =O(k^{1/5}).                                         \tag{23}
\end{aligned}
\]

最后一步使用 (11)。一个长度为 `ell` 的实区间最多含 `ell+1` 个整数；
因此这里必须支付、而且已经支付每个 `q` 分支的 `+1`：

\[
 \#\{p\in I:p\text{ 为好素数}\}\leq S+N.             \tag{24}
\]

由 (17)、(21)，

\[
 \frac{\rho}{H/\log k}
 =\frac{n\log k}{k(k-H)}
 \leq c\frac{k}{k-H}=c+o(1).                          \tag{25}
\]

又由 (23)，`S=o(H/log k)`，且 `1=o(H/log k)`。故

\[
 \#\{p\in I:p\text{ 为好素数}\}
 \leq(c+o(1))\frac{H}{\log k}.                         \tag{26}
\]

注意 `q<=lambda` 的单元已在第 3 节证明为全坏，因此 (26) 没有漏掉
另一个好分支。

## 6. 乘积整除矛盾

从 (20) 减去 (26)，短带 `I` 中至少有

\[
 (1-c-o(1))\frac{H}{\log k}                            \tag{27}
\]

个坏素数。固定 `c<1` 后，该数为正且趋于无穷。每个这样的素数都大于
`k/2`，并由 (7) 整除同一个 `n-e`，所以

\[
 \log(n-e)
 \geq(1-c-o(1))\frac{H}{\log k}\log(k/2)
 \gg_c H=k^{3/5}.                                     \tag{28}
\]

另一方面，(17) 给出 `log(n-e)<log n=O(log k)`，与 (28) 矛盾。
于是对每个固定 `c<1`，(17) 对充分大的 `k` 不可能发生，这正是
(1)--(2)。

## 7. 敌对审计清单

- **区间方向：** 主证明用的是 (GM) 的前向区间 `(x,x+y]`，且
  `x+y<k`；没有把前向定理误当后向定理。
- **GM 量词：** Corollary 1.3 是 every-interval 结论，`3/5` 严格高于
  `17/30+eta`（取 `eta=1/60`），也严格低于 `0.99`。
- **单元端点：** cell 左开右闭；坏条件含等号；好段正是
  `(T_q,n/q]`。素数等于 `T_q` 时仍被计入坏集合。
- **初始单元：** `q<=lambda` 时整个 cell 坏，不存在遗漏的好段。
- **组件误差：** 从连续长度变成整数点时的每组件 `+1` 产生
  `(c+o(1))H/log k` 主项；这正是最终常数 1 的来源，未被忽略。
- **连续长度误差：** (23) 是 `O(k^(1/5))`，相对于
  `H/log k=k^(3/5)/log k` 为小量。
- **小 `lambda`：** 已用第 4 节独立桥接；没有在 `H/lambda` 项中暗中
  假设 `lambda` 足够大。
- **整除乘积：** 唯一失败性把所有坏素数锁到同一 `e`；互异素数的
  乘积才可用于 (7)，这里没有把单独整除错误地提升为非互素乘积整除。
- **有限检查：** 本证明不依赖有限枚举；有限实验不能替代 (GM)、
  单元计数或乘积矛盾。

## 8. 与现有稿件的关系和声明边界

1. `work/1063/prime_gap_polynomial_lower_bound.md` 中的
   `liminf n_k/k^(59/40)>=1` 路线即使成立，也已被 (2) 大幅超越。
2. 只采用 2001 年 BHP 定量式时，独立得到后备结论 (3)；采用 2026 年
   已发表的 Guth--Maynard Corollary 1.3，得到最强结论 (2)。
3. 本次判定只覆盖数学推导及关键一手来源。尚未完成 MathSciNet、
   zbMATH、Google Scholar 全量优先权检索，也没有外部领域专家审稿；
   因而不在本文声称“首次发表”或具体 SCI 分区。
4. (2) 是明显实质性的阶段性下界，但与当前指数级上界之间仍有巨大缺口，
   不能标记 Erdős #1063 已闭合。

## 9. 对主线程完整候选稿的逐项复核

在上述独立重建完成后，又逐行核对了
`work/1063/quadratic_over_log_lower_bound.md`。结论仍为 `PASS_MATH`，具体如下。

### 候选稿 Section 3：`lambda<=log^2 k` 的多端点 PNT

该段有效。冻结的坏区间族总长度至少 `k/40`，组件数
`O(1+lambda)`；故在 `lambda<=log^2 k` 时端点数为 `O(log^2 k)`。
所有端点均在 `[k/2,k]`，Vinogradov--Korobov 型估计在该范围给出统一的

\[
 O\!\left(k\exp\left[-A
 \frac{(\log k)^{3/5}}{(\log\log k)^{1/5}}\right]\right)
\]

单端点误差。乘以 `O(log^2 k)` 后仍为 `o(k)`，而主项是区间总长度
`>=k/40`。所以稿中把坏素数 Chebyshev 质量降到 `k/80` 有充分余量。
反证假设 `n<=c k^2/log k<=k^2` 确为固定次数多项式上界，故
`log n=O(log k)` 与该质量矛盾。这里没有把普通的非定量 PNT 错误地对
增长端点族逐项使用。

### 候选稿 (15)：`Q` 的个数

若 cell 与 `B=(k-H,k)` 相交，可取其中 `p>k-H`，于是

\[
 q\leq\frac np<\frac n{k-H}
 =\lambda+\frac{\lambda H}{k-H}.
\]

对稿中只计的 `q>lambda`，这给 `0<q-lambda<R`；稿件写成较弱的
`<=R` 无害。长度为 `R` 的实区间内整数数目不超过 `R+1`，故 (15)
正确。它不要求 `lambda` 或 `R` 为整数。

### 候选稿 (16)：good 连续总长度

对 `q>lambda`，即便阈值 `R_q` 落到 cell 左端以下，所有 good 点仍包含
在较大的区间 `(R_q,n/q]` 内，所以使用

\[
 g_q=\frac{k(q-\lambda)}{q(q-1)}
\]

仍是合法上界，不需要额外假设 `q<2lambda-1`。又因
`q(q-1)>=lambda(lambda-1)`、候选 `q` 至多 `R+1` 个且每个
`q-lambda<=R`，总和不超过

\[
 \frac{kR(R+1)}{\lambda(\lambda-1)}.
\]

代入 `R=lambda H/(k-H)` 后恰得到稿中 (16) 的两项。结合 Section 3
给出的 `lambda>log^2 k`，第二项是 `O(H/log^2 k)`；第一项是
`O(H^2/k)=O(k^(1/5))`，二者均为 `o(H/log k)`。从长度转整数点的
`+#Q` 已在稿中 (18) 单独支付。

### 候选稿 Section 5：GM 参数和区间方向

`eta=1/60` 时

\[
 17/30+1/60=7/12<3/5<0.99.
\]

因此 `y=x^(3/5)` 满足 Corollary 1.3 的全部长度条件。取
`x=k-H`、`H=k^(3/5)` 时，`y<H`，故前向区间 `(x,x+y]` 严格包含在
`(k-H,k)`；不会计入 `p=k`。GM 误差除以主项后的相对误差是
`O(log x exp(-(log x)^(1/4)))=o(1)`，所以稿中 (22) 的系数 1 正确。

### 候选稿 Section 6：常数 1 与 liminf

若沿某无界序列有 `n_k<=c k^2/log k`，其中固定 `c<1`，则

\[
 R\leq(c+o(1))H/\log k.
\]

good 连续长度为小量，而每组件整数损耗的主系数至多 `c`；GM 给出的
全部素数主系数为 1。因此坏素数数目的主系数确为 `1-c`，乘积整除给出
`log(n-e) gg_c H`，与 `log n=O(log k)` 矛盾。此论证对每个**先固定的**
`c<1` 成立，阈值可依赖 `c`；这恰好推出

\[
 \liminf n_k\log k/k^2\geq1,
\]

并没有非法地令 `c=c(k)` 趋于 1。

候选稿唯一建议是文字性澄清：其 (13) 在 `R_q` 低于 cell 左端时是
good 集的外包区间，而不一定是 cell 内 good 段的精确长度。稿中已有
“possibly further clipped”一语，数学上已足够，不构成漏洞。
