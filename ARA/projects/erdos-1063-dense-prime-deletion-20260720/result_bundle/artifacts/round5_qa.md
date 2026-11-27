# Erdős #1063 第五轮独立敌对 QA

日期：2026-07-21（Asia/Hong_Kong）

判定：**PASS_INTERNAL**

本次独立重建了第五轮候选上界

\[
\boxed{n_k\leq L_k e^{-k/30}}
\]

及其推论

\[
n_k\leq L_k^{59/60}
\]

的全部接口。没有发现会推翻候选定理的 Bonferroni 方向错误、CRT 端点漏项、
PNT 常数错误、\(p\)-进漏类或最终指数换算错误。

这只是仓库内部数学 QA，不是外部同行评审、优先权审查或形式化证明。
[官网 #1063](https://www.erdosproblems.com/1063) 当前仍为 OPEN，题目是开放式
的 “Estimate \(n_k\)”。本结果只有一个加强的全局上界，没有匹配下界或正确
渐近阶，因此原题没有闭合，主报告的 full_solution_claim = none 正确。

审计发现一处不影响数学内容的排版错误：主报告公式 (22) 的
\(\verb|\le-left[\cdots]|\) 应为
\(\verb|\le -\left[\cdots\right]|\)。后续公式 (23) 和论证均按正确负号
使用，故本 QA 不把它升级为 NEEDS_REVISION。

## 1. 冻结的待审命题

令

\[
L_k=\operatorname{lcm}(1,\ldots,k-1),
\]

并令 \(n_k\geq2k\) 是使

\[
\#\{0\leq i<k:n-i\nmid {n\choose k}\}=1
\]

的最小整数。第五轮声称：对所有充分大的 \(k\)，

\[
n_k\leq L_k e^{-k/30}.
\tag{1}
\]

本 QA 完整读取了：

- 第五轮 results/1063.md、results/1063.json；
- work/1063/verify_band_constants.py、band_constants.json；
- 第四轮 results/1063.md、qa/1063.md 及其 JSON。

第四轮已经通过的四类素数赋值证明在本轮没有改变；本次仍从头重建，而不是
仅引用旧 QA。

## 2. 奇阶 Bonferroni 与独立模型余项

令一个样本点落入恰好 \(M\) 个坏事件。对奇数 \(\ell\)，

\[
\sum_{j=0}^{\ell}(-1)^j{M\choose j}
=
\begin{cases}
1,&M=0,\\
-{M-1\choose\ell},&M\geq1.
\end{cases}
\]

因此逐点有

\[
\mathbf1_{\{M=0\}}
\geq
\sum_{j=0}^{\ell}(-1)^j{M\choose j}.
\]

对真实有限样本空间 \(U_T=\{1,\ldots,T\}\) 求和，得到

\[
G(T)\geq\sum_{j=0}^{\ell}(-1)^j I_j(T).
\tag{2}
\]

方向确为“好点数的下界”，没有把奇偶阶写反。

在独立 Bernoulli 模型中，真实无事件指标与奇阶部分和之差为

\[
{M-1\choose\ell}.
\]

当 \(M\geq\ell+1\) 时，

\[
{M-1\choose\ell}
\leq {M\choose\ell+1},
\]

其余情形左端为零。取期望便有

\[
\sum_{j=0}^{\ell}(-1)^j e_j(\delta)
\geq \rho-e_{\ell+1}(\delta),
\qquad
\rho=\prod_p(1-\delta_p).
\tag{3}
\]

所以第五轮使用的余项恰为 \(e_{\ell+1}\)，方向正确，也不要求
\(e_j(\delta)\) 单调。

## 3. CRT 端点误差和改进引理

对 \(S\subseteq\mathcal P\)，从每个 \(\Omega_p\) 各取一个类。CRT 将
每个坐标组唯一映为模

\[
d_S=\prod_{p\in S}p
\]

的一条剩余类；逐个模 \(p\) 约化可恢复坐标，所以共有且仅有

\[
c_S=\prod_{p\in S}c_p
\]

条不同剩余类。每条类在 \([1,T]\) 中的点数与 \(T/d_S\) 相差至多 1，
从而

\[
\left|N_S(T)-T\prod_{p\in S}\delta_p\right|\leq c_S.
\tag{4}
\]

误差中没有遗漏的 \(d_S\)、\(P/d_S\) 或其他剩余类因子。对所有
\(|S|=j\) 求和并给交错符号最坏误差，(2) 变为

\[
G(T)\geq
T\sum_{j=0}^{\ell}(-1)^j e_j(\delta)
-E_\ell,
\qquad
E_\ell=\sum_{j=1}^{\ell}e_j(c).
\tag{5}
\]

若

\[
e_{\ell+1}(\delta)\leq\rho/2,
\]

则 (3)--(5) 给

\[
G(T)\geq T\rho/2-E_\ell.
\]

取

\[
T=\left\lceil\frac{4E_\ell}{\rho}\right\rceil
\]

便有 \(G(T)\geq E_\ell>0\)。主应用中每个 \(c_p\geq1\)，所以
\(E_\ell>0\)；不存在全空事件边界。

## 4. 阶乘端点改进及其使用条件

展开

\[
C^j=\left(\sum_pc_p\right)^j
\]

时，每个由 \(j\) 个不同指标组成的乘积至少以全部 \(j!\) 个排列出现。
所有项非负，故

\[
e_j(c)\leq\frac{C^j}{j!}.
\tag{6}
\]

序列 \(C^j/j!\) 的相邻比为 \(C/(j+1)\)。因此只有在

\[
C\geq\ell
\tag{7}
\]

时，才可以写

\[
E_\ell\leq
\ell\frac{C^\ell}{\ell!}
\leq
\ell\left(\frac{eC}{\ell}\right)^\ell.
\tag{8}
\]

第五轮引理明确写出了 (7)，应用部分没有再次单列检查，但由后面的渐近式

\[
C\sim\eta^2\frac{x^2}{\log x},
\qquad
\ell\sim q\frac{x}{\log x}
\]

可得

\[
\frac C\ell\sim\frac{\eta^2}{q}x\longrightarrow\infty.
\]

所以 (7) 对充分大 \(x\) 自动成立；这里没有量词漏洞。

## 5. 固定比例素数带的四个 PNT Riemann 和

令 \(x=k/2\)、\(\eta=3/20\)，并取全部

\[
x<p\leq(1+\eta)x
\]

中的素数。对固定连续函数 \(F\)，素数定理和分部求和给

\[
\sum_{x<p\leq(1+\eta)x}
F\!\left(\frac{p-x}{x}\right)
=\left(\int_0^\eta F(s)\,ds+o(1)\right)
\frac{x}{\log x}.
\tag{9}
\]

逐项代入可独立得到主报告的全部常数。

### 5.1 素数数目

取 \(F=1\)，

\[
R\sim\eta\frac{x}{\log x}.
\tag{10}
\]

### 5.2 坏密度总和

写 \(p=x(1+s)\)，则

\[
\delta_p=\frac{2(p-x)}p=\frac{2s}{1+s}.
\]

所以

\[
\alpha
=\left(a+o(1)\right)\frac{x}{\log x},
\qquad
a=\int_0^\eta\frac{2s}{1+s}\,ds
=2(\eta-\log(1+\eta)).
\tag{11}
\]

### 5.3 精确独立模型密度

\[
1-\delta_p=\frac{1-s}{1+s},
\]

故

\[
-\log\rho
=\left(b+o(1)\right)\frac{x}{\log x},
\]

其中

\[
\begin{aligned}
b
&=\int_0^\eta\log\frac{1+s}{1-s}\,ds\\
&=(1+\eta)\log(1+\eta)+(1-\eta)\log(1-\eta).
\end{aligned}
\tag{12}
\]

符号和积分端点均正确。

### 5.4 \(C\) 和删去素数乘积

由于 \(c_p=2(p-x)=2xs\)，

\[
C=\left(\int_0^\eta2s\,ds+o(1)\right)
\frac{x^2}{\log x}
=\left(\eta^2+o(1)\right)\frac{x^2}{\log x}.
\tag{13}
\]

而 Chebyshev 函数形式的 PNT 给

\[
\log P
=\vartheta((1+\eta)x)-\vartheta(x)
=(\eta+o(1))x.
\tag{14}
\]

四个系数与主报告一致。

## 6. \(\eta=3/20\)、\(q=2/25\) 的严格余量

取奇数

\[
\ell=(q+o(1))\frac{x}{\log x},
\qquad q=\frac2{25}.
\]

由 \(q<\eta\) 和 (10)，最终有 \(\ell+1\leq R\)。置
\(m=\ell+1\)。由

\[
e_m(\delta)
\leq\frac{\alpha^m}{m!}
\leq\left(\frac{e\alpha}{m}\right)^m
\]

以及 (11)，

\[
\log e_m(\delta)
\leq
-\left[
q\left(\log\frac qa-1\right)+o(1)
\right]\frac{x}{\log x}.
\tag{15}
\]

独立高精度重算得到

\[
\begin{aligned}
a&=0.0204761152496826052569\ldots,\\
b&=0.0225851436583238257694\ldots,\\
q\left(\log(q/a)-1\right)-b
&=0.0064362593472085814705\ldots>0.
\end{aligned}
\tag{16}
\]

因此

\[
\log\frac{e_{\ell+1}(\delta)}{\rho}
\leq
-(0.006436\ldots+o(1))\frac{x}{\log x}
\longrightarrow-\infty,
\]

特别地最终有 \(e_{\ell+1}(\delta)\leq\rho/2\)。

再由 (8)、(13) 和 \(\ell\sim qx/\log x\)，

\[
\begin{aligned}
\log E_\ell
&\leq\log\ell+
\ell\log\frac{eC}{\ell}\\
&=(q+o(1))x.
\end{aligned}
\tag{17}
\]

由于 \(-\log\rho=O(x/\log x)=o(x)\)，取整只贡献 \(O(1)\)，于是

\[
\log t\leq(q+o(1))x.
\tag{18}
\]

常数脚本的 80 项 atanh 级数尾界也正确：余项绝对值至多

\[
\frac{2|z|^{2M+1}}{(2M+1)(1-z^2)}.
\]

脚本中的断言全部使用 Fraction；浮点数只用于输出摘要。

## 7. 四类素数的 \(p\)-进覆盖

令

\[
P=\prod_{x<p\leq(1+\eta)x}p,\qquad
A=\frac{kL_k}{P},\qquad n=tA.
\]

所选 \(p\) 均位于 \((k/2,k)\)，在 \(L_k\) 中恰出现一次且不整除
\(k\)，所以 \(P\mid L_k\)，且 \(A\bmod p\) 是单位。

### 7.1 被删除素数

条件

\[
r=n\bmod p=tA\bmod p<k-p
\]

使长度 \(k\) 的分子块中恰有两个 \(p\)-倍数，下标为

\[
r,\qquad r+p.
\]

因为 \(2p>k\)，没有第三项；因为 \(p^2>k\)，两项至多一项含
\(p^2\)。若两项的最大 \(p\)-进赋值为 \(M\)，分子总赋值为
\(M+1\)，减去 \(v_p(k!)=1\) 后恰为 \(M\)。因此每个目标项的全部
\(p\)-部分都被覆盖，包括 \(r=0\) 和 \(p\mid t\) 的边界。

### 7.2 未删除且不整除 \(k\) 的素数

若素数 \(q\leq k\)、\(q\nmid k\) 且未删除，则每个 \(q^j\leq k\)
实际满足 \(q^j\leq k-1\)，因而整除 \(L_k\) 和 \(n\)。分子块中的
\(q^j\)-倍数比分母 \(k!\) 净多一个。

若目标 \(n-i\) 还有 \(q^j>k\) 的层，该层在长度 \(k\) 的块中至多命中
一次，且目标本身就是该唯一命中；分母没有该层。因此

\[
v_q{n\choose k}\geq v_q(n-i)
\]

对所有 \(i\) 成立。

### 7.3 整除 \(k\) 的素数

若 \(q\mid k\)，写

\[
s=v_q(k),\qquad e=v_q(L_k),\qquad v=v_q(n).
\]

该素数未被删除，故 \(v\geq s+e\)。对 \(1\leq i<k\)，

\[
v_q(n-i)=v_q(i)\leq e.
\]

逐层计数时，\(j\leq s\) 的分子、分母倍数数目相同；
\(s<j\leq v\) 每层净多一个；\(j>v\) 时
\(n\bmod q^j\geq q^v\geq k\)，不会命中块。因此

\[
v_q{n\choose k}=v-s.
\tag{19}
\]

它覆盖所有 \(i\geq1\)，但严格小于 \(v_q(n)=v\)，所以 \(i=0\)
失败。

### 7.4 大于 \(k\) 的素数

若 \(q>k\)，则 \(v_q(k!)=0\)，分子单项中的全部 \(q\)-因子都保留。

四类穷尽所有素数。故失败集合严格为

\[
\{0\leq i<k:n-i\nmid {n\choose k}\}=\{0\}.
\tag{20}
\]

## 8. 整数性、\(n\geq2k\) 与最终两个指数

\(P\mid L_k\)，所以 \(n=tkL_k/P\) 是整数。由

\[
\log L_k=\psi(k-1)\sim k=2x,
\qquad
\log P\sim\eta x,
\]

有 \(L_k/P>2\) 对充分大 \(k\) 成立。结合 \(t\geq1\)，

\[
n\geq2k.
\]

再由 (14)、(18)，

\[
\begin{aligned}
\log\frac n{L_k}
&=\log t+\log k-\log P\\
&\leq(q-\eta+o(1))x\\
&=\left(-\frac7{200}+o(1)\right)k.
\end{aligned}
\tag{21}
\]

这里

\[
\frac7{200}-\frac1{30}=\frac1{600}>0,
\]

所以充分大时 (1) 成立。独立重算也得到每 \(k\) 的未用余量正好为
\(1/600\)。

最后，充分大时 \(\log L_k\leq2k\)，于是

\[
e^{-k/30}
\leq e^{-(\log L_k)/60}
=L_k^{-1/60}.
\]

将其乘以 \(L_k\) 得

\[
n_k\leq L_k^{59/60}.
\]

方向和 \(x=k/2\) 的换算均正确。

## 9. 独立有限伪证检查

新增脚本 work/1063/qa_verify_round5.py 未调用作者的验证函数，完成：

1. 对一个四模坏类系统、奇阶 \(1,3\) 和 \(1\leq T\leq100\)，独立检查
   200 次 Bonferroni 计数方向及独立模型余项；
2. 用 80 位 Decimal 独立重算 \(a,b\)、余项余量和最终指数余量；
3. 对 \(20\leq k\leq160\) 的 126 个实际比例带构造直接计算
   \(\binom nk\bmod(n-i)\)，失败集均严格为 \(\{0\}\)。

作者的 verify_band_constants.py 也在规定的单核、低优先级、4 GiB 限制下
重放得到 PASS。独立结果存于
work/1063/qa_round5_checks.json。

这些有限检查只用于主动寻找反例；PASS_INTERNAL 依赖第 2--8 节的全称推导，
不依赖有限样本。

## 10. 审计边界与最终状态

- 主候选上界：PASS_INTERNAL。
- \(L_k^{59/60}\) 推论：PASS_INTERNAL。
- 公式 (22) 的 “\(\le-left\)”：仅排版错误，不改变证明。
- 新颖性、可发表性和最优常数：未审计。
- 正确渐近阶、匹配下界、\(n_k=\exp(o(k))\)：均未证明。
- Erdős #1063：仍为 OPEN，original_problem_closed = false。

被审计文件 SHA-256：

- results/1063.md：
  8006560e228292eca33b302f197aaa6b9ccac13644feacf86dd0b5fc5f30b193
- results/1063.json：
  94b0a542ecc255dc4aaa0170bbb953195add94c8a8a5db52545830e42c16d419
- work/1063/verify_band_constants.py：
  79b0e5a61d2c1c16306913fe281f4a556631443a29e6ef03034e459b4caf49e1
- work/1063/band_constants.json：
  9b7b1ebcb277c97045fdd3afc4c95aed1cae46e78d43b79a8f9aa4acf11f2201
- work/1063/qa_verify_round5.py：
  8b337f05da2c1fd1728b25174fb0bc5fb2d99f94141c7dc26e2bb71e3759e27d
- work/1063/qa_round5_checks.json：
  cadbebe9f57fd80045e5eb87b7d072c5207f03edac3de780d46c18847c9980fd
