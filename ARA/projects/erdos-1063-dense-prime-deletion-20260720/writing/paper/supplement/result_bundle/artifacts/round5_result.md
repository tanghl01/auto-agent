# Erdős #1063 第五轮：精确端点误差将线性指数节省提高到 \(e^{-k/30}\)

日期：2026-07-21（Asia/Hong_Kong）

状态：`strict_global_upper_bound_passed_internal_qa_original_open`

完整解声明：`none`

## 1. 原题与本轮结论

令

\[
L_k=\operatorname{lcm}(1,\ldots,k-1),
\]

并令 \(n_k\) 是满足 \(n\ge2k\)，且

\[
\#\{0\le i<k:n-i\nmid {n\choose k}\}=1
\]

的最小整数。官网原题是开放式的“Estimate \(n_k\)”。因此，除非确定正确
渐近阶或得到相匹配的上下界，本题不能按一个单独上界宣告闭合。

第五轮得到如下候选阶段定理。

> **候选定理。** 对所有充分大的 \(k\)，
> \[
> \boxed{n_k\le L_k\exp(-k/30).}
> \tag{1}
> \]
> 特别地，充分大时
> \[
> n_k\le L_k^{59/60}.
> \tag{2}
> \]

它严格加强第四轮的 \(L_k e^{-k/32000}\)，但仍没有给出匹配下界，因而
没有完成官网原题。

改进的来源不是重新选择一个更小的固定带，而是保留容斥端点误差的阶乘：

\[
e_j(c)\le \frac{C^j}{j!},
\]

而第四轮为简化常数只用了 \(e_j(c)\le C^j\)。同时，本轮直接保留精确
独立模型密度 \(\rho=\prod_p(1-\delta_p)\)，不再以 \(e^{-2\alpha}\)
代替它。

## 2. 改进的 Bonferroni--CRT 引理

令 \(\mathcal P\) 是有限个不同素数。对每个 \(p\in\mathcal P\)，给定非空
坏类集合

\[
\Omega_p\subseteq\mathbb Z/p\mathbb Z,
\qquad c_p=|\Omega_p|<p,
\qquad \delta_p=c_p/p.
\]

记

\[
\alpha=\sum_p\delta_p,
\quad
\rho=\prod_p(1-\delta_p),
\quad
C=\sum_pc_p,
\]

并分别以 \(e_j(\delta)\)、\(e_j(c)\) 表示相应基本对称多项式。取奇数
\(1\le\ell<|\mathcal P|\)，并假设

\[
e_{\ell+1}(\delta)\le\rho/2.
\tag{3}
\]

置

\[
E_\ell=\sum_{j=1}^{\ell}e_j(c),
\qquad
T=\left\lceil\frac{4E_\ell}{\rho}\right\rceil.
\tag{4}
\]

则存在 \(1\le t\le T\)，使得对所有 \(p\in\mathcal P\)，

\[
t\bmod p\notin\Omega_p.
\tag{5}
\]

### 证明

在 \(U_T=\{1,\ldots,T\}\) 上令 \(E_p\) 为落入 \(\Omega_p\) 的事件。
对 \(S\subseteq\mathcal P\)，CRT 给出恰好
\(c_S=\prod_{p\in S}c_p\) 个模 \(d_S=\prod_{p\in S}p\) 的类。因此

\[
\left|\left|\bigcap_{p\in S}E_p\right|
-T\prod_{p\in S}\delta_p\right|\le c_S.
\tag{6}
\]

奇阶 Bonferroni 及 (6) 给好点数 \(G(T)\) 的下界

\[
G(T)\ge
T\sum_{j=0}^{\ell}(-1)^je_j(\delta)-E_\ell.
\tag{7}
\]

在概率为 \(\delta_p\) 的独立 Bernoulli 模型中，奇阶截断与真实无事件概率
之差至多 \(e_{\ell+1}(\delta)\)。由 (3)，

\[
\sum_{j=0}^{\ell}(-1)^je_j(\delta)
\ge\rho-e_{\ell+1}(\delta)\ge\rho/2.
\tag{8}
\]

代入 (4)、(7) 得 \(G(T)\ge E_\ell>0\)，所以 (5) 成立。

此外，展开 \(C^j=(\sum c_p)^j\) 时，每个含 \(j\) 个不同指标的乘积出现
\(j!\) 次，故

\[
e_j(c)\le\frac{C^j}{j!}.
\tag{9}
\]

若 \(C\ge\ell\)，右侧在 \(1\le j\le\ell\) 单调不降，于是

\[
E_\ell
\le \ell\frac{C^\ell}{\ell!}
\le \ell\left(\frac{eC}{\ell}\right)^\ell.
\tag{10}
\]

这就是本轮相对第四轮节省一个主阶因子的关键。

## 3. 固定比例素数带

置

\[
x=k/2,
\qquad
\eta=\frac3{20},
\qquad
q=\frac2{25},
\]

并取所有

\[
x<p\le(1+\eta)x
\tag{11}
\]

中的素数组成 \(\mathcal P\)。令

\[
P=\prod_{p\in\mathcal P}p,
\qquad
A=\frac{kL_k}{P}.
\tag{12}
\]

这些素数都位于 \((k/2,k)\)，在 \(L_k\) 中恰出现一次且不整除 \(k\)，
所以 \(A\) 是整数并且模每个所选 \(p\) 都是单位。

要求

\[
tA\bmod p<k-p.
\tag{13}
\]

其坏类数为

\[
c_p=2p-k=2(p-x),
\qquad
\delta_p=\frac{2(p-x)}p.
\tag{14}
\]

在 (11) 上 \(\delta_p\le 2\eta/(1+\eta)=6/23<1\)。固定比例区间
上的素数定理和分部求和给

\[
R:=|\mathcal P|\sim\eta\frac{x}{\log x},
\tag{15}
\]

\[
\alpha
=\left(a+o(1)\right)\frac{x}{\log x},
\qquad
a=2\bigl(\eta-\log(1+\eta)\bigr),
\tag{16}
\]

\[
-\log\rho
=\left(b+o(1)\right)\frac{x}{\log x},
\tag{17}
\]

其中

\[
b=(1+\eta)\log(1+\eta)+(1-\eta)\log(1-\eta),
\tag{18}
\]

以及

\[
C=\left(\eta^2+o(1)\right)\frac{x^2}{\log x},
\qquad
\log P=(\eta+o(1))x.
\tag{19}
\]

式 (16)--(19) 都是把连续函数作用于 \(p/x\) 后的标准 PNT Riemann 和；
例如 (18) 来自

\[
\int_0^\eta\log\frac{1+s}{1-s}\,ds.
\]

## 4. 截断阶与余项

令 \(\ell\) 为满足

\[
\ell=(q+o(1))\frac{x}{\log x}
\tag{20}
\]

的奇整数。因为 \(q=0.08<\eta=0.15\)，由 (15) 有
\(\ell+1\le R\)。由基本对称多项式估计，令 \(m=\ell+1\)，

\[
e_m(\delta)
\le\frac{\alpha^m}{m!}
\le\left(\frac{e\alpha}{m}\right)^m.
\tag{21}
\]

因而

\[
\log e_m(\delta)
\le -\left[q\left(\log\frac qa-1\right)+o(1)\right]
\frac{x}{\log x}.
\tag{22}
\]

精确有理区间计算验证

\[
q\left(\log\frac qa-1\right)-b
>0.0064362593.
\tag{23}
\]

因此 (17)、(22) 给出充分大 \(x\) 时

\[
e_{\ell+1}(\delta)\le\rho/2,
\]

满足改进引理的条件 (3)。

再由 (10)、(19)、(20)，

\[
\begin{aligned}
\log E_\ell
&\le \log\ell+
\ell\log\frac{eC}{\ell}\\
&=(q+o(1))x.
\end{aligned}
\tag{24}
\]

而 \(-\log\rho=o(x)\)，所以引理给出的共同乘子满足

\[
\log t\le(q+o(1))x.
\tag{25}
\]

## 5. 构造、整除和最终指数

取上述 \(t\)，令

\[
n=tA=\frac{tkL_k}{P}.
\tag{26}
\]

条件 (13) 说明，对每个被删除素数 \(p\)，分子块中恰有两个 \(p\)-倍数；
因 \(p^2>k\)，其中至多一个有更高赋值。分子赋值减去
\(v_p(k!)=1\) 后仍等于块内最大赋值，所以所有项的 \(p\)-部分均被覆盖。

未删除且不整除 \(k\) 的素数，其所有 \(q^j\le k\) 层由于
\(q^j\mid n\)、\(q^j\nmid k\) 而各净多一次；高于 \(k\) 的层在块中唯一。
若 \(q\mid k\)，则

\[
v_q{n\choose k}=v_q(n)-v_q(k),
\]

它覆盖每个 \(n-i\)（\(1\le i<k\)），但严格小于 \(v_q(n)\)。大于
\(k\) 的素数不出现在分母。故失败集合精确为 \(\{0\}\)。这与第四轮的
四类赋值证明相同，本轮只改变共同乘子的计数。

由 \(\log L_k\sim k=2x\) 和 \(\log P\sim\eta x\)，充分大时
\(L_k/P>2\)，从而 \(n\ge2k\)。最后由 (19)、(25)，

\[
\begin{aligned}
\log\frac n{L_k}
&=\log t+\log k-\log P\\
&\le(q-\eta+o(1))x\\
&=(-7/200+o(1))k.
\end{aligned}
\tag{27}
\]

因为

\[
\frac7{200}-\frac1{30}=\frac1{600}>0,
\]

(1) 对充分大的 \(k\) 成立。再用充分大时 \(\log L_k\le2k\)，得到

\[
e^{-k/30}\le L_k^{-1/60},
\]

即 (2)。

## 6. 原题为何仍未闭合

本轮只把统一上界从

\[
\log n_k\le (1-1/64000)\log L_k
\]

加强到安全形式

\[
\log n_k\le(59/60)\log L_k.
\]

已知下界仍只在特殊 \(k\) 上达到

\[
\log n_k\gg\frac{(\log k)^2}{\log\log k},
\]

与 (1) 的线性指数尺度相距巨大。因此：

- 没有确定 \(n_k\) 的正确阶；
- 没有匹配的指数型下界；
- 也没有证明更强的 \(n_k=\exp(o(k))\)；
- 官网原题仍不能标记为已解决。

若主目标是闭合原题，下一条真正关键的命题不是继续优化 \(1/30\)，而是二者
之一：

1. 构造满足全部局部数位条件的 \(n\le\exp(o(k))\)；或
2. 证明某个无限 \(k\) 子序列上 \(n_k\ge\exp(c k)\)，并进一步寻找与上界
   匹配的指数率。

目前两条都没有完成。

## 7. 复现与证据边界

常数核验脚本：

`work/1063/verify_band_constants.py`

它使用有理数 atanh 级数及显式尾界，而不是浮点数决定 (23) 的符号。复现：

```bash
cd /home/biostar/work/projects/amra
taskset -c 6 nice -n 10 env \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  NUMEXPR_NUM_THREADS=1 \
  python3 artifacts/erdos_campaign_20260721_round5/work/1063/verify_band_constants.py
```

存档输出为 `work/1063/band_constants.json`。有限计算只核验固定常数；全称结论
依赖第 2--5 节的渐近证明。

本结果已通过[第五轮独立敌对 QA](../qa/1063.md)，内部状态为
`PASS_INTERNAL`；它仍未经过外部同行评审或全面优先权检索，且没有闭合原题。
