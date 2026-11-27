# Erdős #1063 第四轮：高阶 Bonferroni–CRT 候选线性指数节省

日期：2026-07-20（Asia/Hong_Kong）

状态：candidate_theorem_passed_internal_QA

## 0. 结论与分级

令

\[
L_k=\operatorname{lcm}(1,2,\ldots,k-1),
\]

并令 \(n_k\) 表示满足 \(n\ge 2k\)，且

\[
\#\{0\le i<k:n-i\nmid {n\choose k}\}=1
\]

的最小整数 \(n\)。

本轮得到如下候选定理。

> **候选定理。** 对所有充分大的 \(k\)，
> \[
> \boxed{\displaystyle n_k\le L_k\exp(-k/32000).}
> \tag{1}
> \]

特别地，由 \(\log L_k\le 2k\)（充分大时）可推出

\[
n_k\le L_k^{\,1-1/64000}.
\tag{2}
\]

这远强于第三轮已经内部复核的

\[
n_k\le L_k\exp(-c k^{19/40}\log k).
\]

证明的新核心是一个对任意不同素数模、任意坏剩余类集合都成立的有限
Bonferroni–CRT 引理。它把所有交集逐个按 CRT 计数，并将每个交集的端点误差
限制为坏类笛卡尔积的大小；误差中没有额外的 \(P/d\) 因子。

本报告把以下内容严格分开：

| 分类 | 本轮内容 |
|---|---|
| 候选全称证明 | (1)、(2) 及下文高阶 Bonferroni–CRT 推导 |
| 严格结构引理 | 任意 \(p\)-进深度的一份 \(p\) 因子删除准则 |
| 保守设计规则 | 若把每枚素数都按 BHP 窗口的最坏坏密度包络收费，第一层的账面收益最高；这不是 barrier |
| 有限计算 | Bonferroni 交集和、一般 \(p\)-进删除和直接二项式反例搜索 |
| 未证明 | \(n_k\) 的正确渐近阶、原开放问题的闭合、真正的多项式短乘子 |

在独立反方 QA 完成之前，(1) 只称为候选定理，不称为已证新定理，更不称为
Erdős #1063 已闭合。

## 1. 高阶 Bonferroni–CRT 引理

### 1.1 精确陈述

令 \(\mathcal P\) 是 \(R\) 个不同素数。对每个 \(p\in\mathcal P\)，令

\[
\Omega_p\subseteq\mathbb Z/p\mathbb Z,\qquad
c_p=|\Omega_p|\ge1,
\]

并置

\[
\delta_p=\frac{c_p}{p},\qquad
\alpha=\sum_{p\in\mathcal P}\delta_p,\qquad
C=\sum_{p\in\mathcal P}c_p.
\tag{3}
\]

假设所有 \(\delta_p\le1/2\)。令 \(\ell\) 是不小于
\(8(\alpha+1)\) 的最小奇整数，并假设 \(\ell\le R\)。则存在整数

\[
1\le t\le T,\qquad
T=\left\lceil4e^{2\alpha}\ell C^\ell\right\rceil,
\tag{4}
\]

使

\[
t\bmod p\notin\Omega_p
\qquad(p\in\mathcal P).
\tag{5}
\]

而且

\[
\log T\le
\log 8+2\alpha+\log\ell+\ell\log C.
\tag{6}
\]

若原系统含 \(c_p=0\) 的模数，先删除这些空事件；若所有事件都为空，则
\(t=1\)。所以 \(C=0\) 边界不需要使用 (4)。在非空情形 \(C\ge1\)。

### 1.2 有限样本空间和坏事件

固定

\[
U_T=\{1,2,\ldots,T\}.
\]

对 \(p\in\mathcal P\)，定义有限事件

\[
E_p=\{t\in U_T:t\bmod p\in\Omega_p\}.
\]

对子集 \(S\subseteq\mathcal P\)，写

\[
d_S=\prod_{p\in S}p,\qquad
c_S=\prod_{p\in S}c_p,\qquad
\delta_S=\prod_{p\in S}\delta_p,
\]

并令

\[
N_S(T)=\left|\bigcap_{p\in S}E_p\right|.
\]

空集约定为 \(d_\varnothing=c_\varnothing=1\) 和
\(N_\varnothing(T)=T\)。

### 1.3 CRT 交集计数及端点误差

对固定非空 \(S\)，从每个 \(\Omega_p\) 各选一个剩余类。由于模数是不同素数，
中国剩余定理给出模 \(d_S\) 的唯一剩余类。两个不同的剩余类选择不可能给出
同一个模 \(d_S\) 的类：若给出同一个类，把它分别模每个 \(p\) 约化就会恢复
相同的坐标。因此这里恰有 \(c_S\) 个不同的 CRT 剩余类，不存在重复计数问题。

任意一个模 \(d_S\) 的剩余类在 \(\{1,\ldots,T\}\) 中出现次数与
\(T/d_S\) 相差至多 \(1\)。逐个对这 \(c_S\) 条等差数列计数，得到

\[
\boxed{\displaystyle
\left|N_S(T)-T\delta_S\right|\le c_S.}
\tag{7}
\]

这里的误差来自 \(c_S\) 个端点，每个端点至多贡献 \(1\)。没有把模
\(d_S\) 的所有剩余类枚举一遍，因而没有额外的 \(d_S\)、\(P/d_S\) 或
\(\prod p/d_S\) 因子。

令

\[
I_j(T)=\sum_{\substack{S\subseteq\mathcal P\\|S|=j}}N_S(T),
\quad
e_j(\delta)=\sum_{|S|=j}\delta_S,
\quad
e_j(c)=\sum_{|S|=j}c_S.
\]

由 (7)，对 \(1\le j\le\ell\)，

\[
\left|I_j(T)-T e_j(\delta)\right|\le e_j(c).
\tag{8}
\]

### 1.4 Bonferroni 的方向

令

\[
G(T)=\left|U_T\setminus\bigcup_{p\in\mathcal P}E_p\right|.
\]

对一个固定 \(t\)，设它落入恰好 \(M\) 个坏事件。若 \(M=0\)，则

\[
\sum_{j=0}^{\ell}(-1)^j{M\choose j}=1.
\]

若 \(M\ge1\)，组合恒等式给出

\[
\sum_{j=0}^{\ell}(-1)^j{M\choose j}
=(-1)^\ell {M-1\choose\ell}
=-{M-1\choose\ell}\le0,
\]

其中 \(\ell\) 是奇数，且当 \(\ell>M\) 时右端按零解释。逐点求和得到正确的
奇阶 Bonferroni 下界

\[
G(T)\ge
\sum_{j=0}^{\ell}(-1)^j I_j(T).
\tag{9}
\]

将 (8) 代入，并对误差采用最不利符号，

\[
G(T)\ge
T\sum_{j=0}^{\ell}(-1)^j e_j(\delta)
-\sum_{j=1}^{\ell}e_j(c).
\tag{10}
\]

### 1.5 独立模型主项

考虑相互独立、发生概率分别为 \(\delta_p\) 的 Bernoulli 事件。无事件发生的
概率为

\[
\rho=\prod_{p\in\mathcal P}(1-\delta_p).
\]

由于 \(0\le\delta_p\le1/2\) 时
\(\log(1-\delta_p)\ge-2\delta_p\)，

\[
\rho\ge e^{-2\alpha}.
\tag{11}
\]

在这个有限概率空间中再次使用 Bonferroni，并使用下一项余项界，

\[
\sum_{j=0}^{\ell}(-1)^j e_j(\delta)
\ge \rho-e_{\ell+1}(\delta).
\tag{12}
\]

为明确余项方向：若一次 Bernoulli 试验中恰有 \(M\ge1\) 个事件发生，则真实
无事件指标与奇阶部分和之差为
\({M-1\choose\ell}\)，而

\[
{M-1\choose\ell}\le {M\choose\ell+1}.
\]

取期望后右端正是 \(e_{\ell+1}(\delta)\)。所以 (12) 不需要假设
\(e_j(\delta)\) 随 \(j\) 单调。

令 \(m=\ell+1\)。由基本对称多项式的标准估计

\[
e_m(\delta)\le\frac{\alpha^m}{m!}
\le\left(\frac{e\alpha}{m}\right)^m.
\]

因为 \(m>8(\alpha+1)\)，

\[
e_m(\delta)\le(e/8)^m
\le e^{-m}
\le\frac12e^{-2\alpha}.
\tag{13}
\]

最后一个不等式甚至有很大余量，因为
\(m>8(\alpha+1)\)。
由 (11)--(13)，

\[
\boxed{\displaystyle
\sum_{j=0}^{\ell}(-1)^j e_j(\delta)
\ge\frac12e^{-2\alpha}.}
\tag{14}
\]

### 1.6 累积 CRT 误差和存在性

因为 \(C\ge1\)，且 \(e_j(c)\le C^j\)，

\[
\sum_{j=1}^{\ell}e_j(c)
\le\ell C^\ell.
\tag{15}
\]

结合 (4)、(10)、(14)、(15)，

\[
G(T)
\ge\frac T2e^{-2\alpha}-\ell C^\ell
\ge 2\ell C^\ell-\ell C^\ell
>0.
\]

因此所需 \(t\) 存在。又因
\(4e^{2\alpha}\ell C^\ell\ge4\)，向上取整至多把它乘以 \(2\)，故
(6) 成立。引理证毕。

注意：这一论证只在有限集合 \(U_T\) 上计数；没有使用“随机整数存在”之类的
极限交换，也没有假设不同模事件在 \([1,T]\) 上独立。独立模型只用于估计
完全显式的对称多项式主项，真实交集由 (7) 的 CRT 计数控制。

## 2. 固定比例素数带的参数

本节把引理应用于 Erdős #1063。

固定

\[
\eta=\frac1{1000},\qquad x=\frac k2.
\tag{16}
\]

### 2.1 素数的存在、数量和范围

素数定理对固定 \(\eta>0\) 给出

\[
\pi((1+\eta)x)-\pi(x)
\sim\frac{\eta x}{\log x}.
\]

所以对所有充分大的 \(x\)，

\[
\pi((1+\eta)x)-\pi(x)
\ge\frac{\eta x}{2\log x}.
\tag{17}
\]

令

\[
R=\left\lfloor\frac{\eta x}{4\log x}\right\rfloor.
\tag{18}
\]

从 \((x,(1+\eta)x]\) 中任取 \(R\) 枚不同素数，组成
\(\mathcal P\)。由 (17) 确有足够多的素数。充分大时

\[
\frac{\eta x}{8\log x}\le R
\le\frac{\eta x}{4\log x}.
\tag{19}
\]

由于

\[
\frac k2=x<p\le(1+\eta)x<k,
\]

每个所选 \(p\)：

1. 位于 \((k/2,k)\)；
2. 在 \(L_k\) 中恰出现一次，因为 \(p^2>k-1\)；
3. 不整除 \(k\)，因为 \(k/p\) 严格位于 \(1\) 与 \(2\) 之间。

令

\[
P=\prod_{p\in\mathcal P}p,\qquad
A=\frac{kL_k}{P}.
\tag{20}
\]

于是 \(A\) 是整数，并且对每个所选 \(p\)，\(A\bmod p\) 是单位。

### 2.2 坏类的精确大小

对所选 \(p\)，要求

\[
tA\bmod p<k-p.
\tag{21}
\]

定义坏集合

\[
\Omega_p=
\{t\bmod p:tA\bmod p\ge k-p\}.
\tag{22}
\]

乘以单位 \(A\bmod p\) 只是模 \(p\) 剩余类的置换，所以

\[
c_p=|\Omega_p|
=p-(k-p)=2p-k.
\tag{23}
\]

因为 \(p>x=k/2\)，\(c_p\ge1\)；因为
\(p\le(1+\eta)x\)，

\[
c_p\le2\eta x,\qquad
\delta_p=\frac{c_p}{p}\le2\eta<\frac12.
\tag{24}
\]

不同素数可以有相同的整数值 \(c_p\)，这不造成重复事件：它们是不同模数上的
集合。CRT 中的坐标仍由模数标签区分。

由 (18)、(24)，

\[
\alpha=\sum_p\delta_p
\le2\eta R
\le\frac{\eta^2x}{2\log x},
\tag{25}
\]

以及

\[
C=\sum_pc_p
\le2\eta xR
\le\frac{\eta^2x^2}{2\log x}
<x^2
\tag{26}
\]

（最后一个不等式对充分大 \(x\) 成立）。

### 2.3 截断阶确实不超过事件数

令 \(\ell\) 是不小于 \(8(\alpha+1)\) 的最小奇整数。相邻奇整数相差 \(2\)，
故

\[
\ell<8(\alpha+1)+2
\le\frac{4\eta^2x}{\log x}+10.
\tag{27}
\]

结合 (19)，

\[
\frac{\ell}{R}
\le32\eta+
\frac{80\log x}{\eta x}
=\frac4{125}+o(1)<1.
\tag{28}
\]

因此对所有充分大的 \(x\)，\(\ell\le R\)，高阶引理的所有假设都满足。

### 2.4 共同乘子的显式渐近上界

由 (6)、(25)--(27) 和 \(\log C\le2\log x\)，

\[
\begin{aligned}
\log t
&\le\log8+2\alpha+\log\ell+\ell\log C\\
&\le
8\eta^2x+\frac{\eta^2x}{\log x}+O(\log x)\\
&\le10\eta^2x
\end{aligned}
\tag{29}
\]

对所有充分大的 \(x\) 成立。

这里的 \(t\) 不是声称多项式大小；(29) 是指数型上界，但其指数常数为
\(O(\eta^2)\)，比删除素数乘积带来的 \(O(\eta)\) 收益小一个 \(\eta\) 因子。

## 3. 构造及失败集严格等于 \(\{0\}\)

取高阶引理给出的 \(t\)，并置

\[
n=tA=\frac{tkL_k}{P}.
\tag{30}
\]

### 3.1 整数性和 \(n\ge2k\)

每个所选 \(p\) 在 \(L_k\) 中恰有一份，且所选素数不同，所以 \(P\mid L_k\)；
故 \(n\) 是整数。

另一方面，充分大时 \(\log(2x)/\log x\le2\)，故

\[
\log P
\le R\log((1+\eta)x)
\le\frac{\eta x}{4\log x}\log(2x)
\le\frac{\eta x}{2}.
\tag{31a}
\]

而素数定理的等价形式给出

\[
\log L_k=\psi(k-1)\sim k=2x,
\]

特别地充分大时 \(\log L_k\ge x\)。所以

\[
\log(L_k/P)\ge(1-\eta/2)x>\log2
\tag{31b}
\]

对充分大的 \(x\) 成立。由于 \(t\ge1\)，

\[
n=tk(L_k/P)\ge2k.
\tag{31}
\]

### 3.2 被删除素数

固定 \(p\in\mathcal P\)，令

\[
r=n\bmod p=tA\bmod p.
\]

由 (21)，

\[
0\le r<k-p.
\tag{32}
\]

在分子块

\[
n(n-1)\cdots(n-k+1)
\]

中，被 \(p\) 整除的项对应下标

\[
i=r,\quad i=r+p.
\]

由 (32)，两者都在 \(0\le i<k\)；而 \(r+2p\ge2p>k\)，所以恰有两项。
因为 \(p^2>k\)，至多一项可被 \(p^2\) 整除。若这两项中的最大
\(p\)-进赋值为 \(M\)，则分子块的总 \(p\)-进赋值为 \(M+1\)。
又 \(v_p(k!)=1\)，所以

\[
v_p{n\choose k}=M.
\tag{33}
\]

因此被删除的 \(p\) 仍覆盖每个 \(n-i\) 中的全部 \(p\)-因子，包括
\(r=0\) 以及 \(t\equiv0\pmod p\) 的边界。

### 3.3 未删除且不整除 \(k\) 的素数

固定未删除素数 \(q\le k\)，且 \(q\nmid k\)。由于 \(q\) 的最高不超过
\(k-1\) 的幂整除 \(L_k\)，而 \(q\nmid P\)，整数 \(n\) 被每个
\(q^j\le k\) 整除。

对每个 \(q^j\le k\)，分子块中 \(q^j\) 的倍数下标为

\[
0,q^j,2q^j,\ldots,
\left\lfloor\frac{k-1}{q^j}\right\rfloor q^j.
\]

因 \(q^j\nmid k\)，其数目是

\[
\left\lfloor\frac{k}{q^j}\right\rfloor+1,
\]

比分母 \(k!\) 中的数目净多 \(1\)。

若某个目标项 \(n-i\) 的 \(q\)-进赋值为 \(M\)，则每层
\(q^j\le k\)、\(j\le M\) 提供一个净因子；对 \(q^j>k\)、\(j\le M\)，
长度为 \(k\) 的分子块中该目标是唯一的 \(q^j\) 倍数，分母没有该层。
因此

\[
v_q{n\choose k}\ge v_q(n-i).
\tag{34}
\]

### 3.4 整除 \(k\) 的素数

固定 \(q\mid k\)，写 \(s=v_q(k)\ge1\)。这样的 \(q\) 没有被删除。
令 \(e\) 是 \(L_k\) 中 \(q\) 的指数。因为

\[
v_q(n)\ge s+e>e\ge v_q(i)
\qquad(1\le i<k),
\]

有

\[
v_q(n-i)=v_q(i)
\qquad(1\le i<k).
\tag{35}
\]

逐 \(q^j\) 层计数：当 \(j\le s\) 时，分子与 \(k!\) 的倍数数目相同；
当 \(s<j\le v_q(n)\) 时，每层净多一个，超过 \(k\) 后该倍数就是唯一的
\(i=0\) 项。再令 \(v=v_q(n)\)。因为 \(v\ge e+s\ge e+1\)，
\(q^v\ge k\)；对 \(j>v\)，非零剩余数 \(n\bmod q^j\) 是 \(q^v\) 的正倍数，
因而至少为 \(k\)，不会命中任何 \(0\le i<k\)。所以没有遗漏更高层，且

\[
v_q{n\choose k}=v_q(n)-v_q(k).
\tag{36}
\]

由 \(v_q(n)-s\ge e\)，(35)--(36) 覆盖所有 \(i\ge1\)。但对 \(i=0\)，

\[
v_q{n\choose k}=v_q(n)-s<v_q(n),
\]

故 \(n\nmid{n\choose k}\)。任意 \(k\ge2\) 至少有一个素因子，所以
\(i=0\) 确实失败。

### 3.5 大于 \(k\) 的素数

若 \(q>k\)，则 \(v_q(k!)=0\)，故分子块任一单项中的全部 \(q\)-因子都保留在
\({n\choose k}\) 中。它们不会造成新的失败项。

四类素数穷尽全部可能。由 (33)--(36)，

\[
\boxed{\displaystyle
\{0\le i<k:n-i\nmid{n\choose k}\}=\{0\}.}
\tag{37}
\]

## 4. 大小估计和最终符号

由每个所选 \(p>x\) 及 (19)，

\[
\log P\ge R\log x\ge\frac{\eta x}{8}.
\tag{38}
\]

充分大时还有

\[
\log k\le\frac{\eta x}{32}.
\tag{39}
\]

结合 (29)、(30)、(38)、(39)，

\[
\begin{aligned}
\log\frac n{L_k}
&=\log t+\log k-\log P\\
&\le10\eta^2x+\frac{\eta x}{32}-\frac{\eta x}{8}.
\end{aligned}
\tag{40}
\]

因为 \(\eta=1/1000<1/320\)，

\[
10\eta^2+\frac{\eta}{32}-\frac{\eta}{8}
\le-\frac{\eta}{16}.
\tag{41}
\]

所以

\[
\log\frac n{L_k}
\le-\frac{\eta x}{16}
=-\frac{\eta k}{32}
=-\frac{k}{32000}.
\tag{42}
\]

这里收益项是 \(-\log P\)，成本项是 \(+\log t+\log k\)；(40)--(42)
显式检查了最终符号，没有把节省方向写反。结合 (31)、(37)，候选定理 (1)
随即成立。

常数脚本还用精确有理数检查：

\[
\frac1{8000}-\frac1{100000}-\frac1{32000}
=\frac{67}{800000}
>\frac1{16000},
\]

这正是每 \(x\) 的净节省严格大于所声称 \(1/16000\)。

## 5. 第三轮多项式短乘子候选的实际进展

第三轮在 BHP 窗口

\[
(x,x+x^{21/40}]
\]

中拟取

\[
R\asymp x^{19/40}\log x
\]

枚素数，希望证明 \(t\le x^C\)。

高阶 Bonferroni–CRT 引理对此给出

\[
\alpha=O(\log x),\qquad
C=O(x\log x),\qquad
\ell=O(\log x),
\]

从而

\[
\log t=O((\log x)^2).
\tag{43}
\]

这只是

\[
t\le\exp(O((\log x)^2)),
\]

并非第三轮原先要求的固定幂 \(x^C\)。所以“多项式短乘子引理”本身仍未证明。

不过 (43) 已足够实现它原定的删除收益。因为

\[
\log P\gg x^{19/40}(\log x)^2,
\]

而 \(\log t=O((\log x)^2)\) 是低阶项，故可严格推出

\[
n_k\le
L_k\exp(-c x^{19/40}(\log x)^2).
\tag{44}
\]

(44) 又被固定比例素数带所得的线性指数候选 (1) 严格超越。因此本轮没有
证明原候选的字面形式，但绕过了它，并实现了更强的最终收益。

## 6. 任意 \(p\)-进深度的一份因子删除结构

这一节不用于 (1)，但回答多层/素数幂路线。

令 \(p<k\) 为素数且 \(p\nmid k\)。令 \(e\ge1\) 唯一满足

\[
p^e\le k-1<p^{e+1},
\qquad q=p^e,
\]

并写

\[
r=k\bmod q,\qquad
a=\left\lceil\frac r{p^{e-1}}\right\rceil,
\qquad c=p-a.
\tag{45}
\]

因为 \(p\nmid k\)，\(1\le r<q\)，故 \(1\le a\le p\) 和 \(c\ge0\)。
从 \(L_k\) 中只删除一份 \(p\)，令

\[
A=\frac{kL_k}{p}.
\]

则 \(v_p(A)=e-1\)。写

\[
U=A/p^{e-1},
\]

则 \(U\bmod p\) 是单位。若

\[
tU\bmod p<a,
\tag{46}
\]

并令 \(n=tA\)，则对每个 \(1\le j<e\)，

\[
n\bmod p^j=0<k\bmod p^j,
\]

而对 \(j=e\)，若 \(z=tU\bmod p\)，则

\[
n\bmod p^e=p^{e-1}z<r=k\bmod p^e.
\tag{47}
\]

因此对每个 \(j\le e\)，分子块中 \(p^j\) 的倍数数目都是

\[
\left\lfloor\frac{k}{p^j}\right\rfloor+1,
\]

比分母净多 \(1\)。又因 \(p^{e+1}>k-1\) 且 \(p\nmid k\)，实际上
\(p^{e+1}>k\)；所以每个 \(j>e\) 的 \(p^j\) 在长度 \(k\) 的块中至多
命中一次。若块内最大 \(p\)-进赋值为 \(M\)，逐层相加得到

\[
\begin{aligned}
v_p{n\choose k}
&=\sum_{j=1}^e
\left(\left\lfloor\frac{k}{p^j}\right\rfloor+1
-\left\lfloor\frac{k}{p^j}\right\rfloor\right)
+(M-e)\\
&=M.
\end{aligned}
\tag{48}
\]

条件 (46) 模 \(p\) 允许恰好 \(a\) 类、禁止 \(c=p-a\) 类。\(c=0\) 时
这一素数完全不消耗筛预算。\(e=1\) 时 (45)--(48) 正好退化为主证明使用的
\(p>k/2\) 删除。

## 7. 多窗口/多深度的保守收费规则（不是 barrier）

设 \(\theta=21/40\)。在固定 \(p\)-进深度 \(e\) 和端点层 \(m\) 中，令

\[
y=(k/m)^{1/e}.
\]

若只使用宽度 \(y^\theta\) 的一个 BHP 素数窗口，则泰勒尺度给出的坏密度
**上包络**为

\[
\frac cp\ll e\,m\,y^{\theta-1}.
\tag{49}
\]

若在构造设计阶段保守地把每枚素数都按这个最坏上包络收费，则“对数收益/所分配
包络费用”为

\[
\frac{y^{1-\theta}\log y}{em}
=
\frac{
k^{(1-\theta)/e}
m^{-1-(1-\theta)/e}
\log(k/m)}
{e^2}.
\tag{50}
\]

对固定 \(e\)，它随 \(m\) 增大而下降；而 \(e\ge2\) 时 \(k\) 的幂至多

\[
k^{(1-\theta)/2}=k^{19/80}.
\]

所以在“每枚素数一律按窗口最坏包络预付费用”这一保守设计规则下，
\(e=1,m=2\) 的账面幂次最高。

但 (49) 是 \(c/p\) 的**上界**，不能反向推出实际
收益/实际预算的上界；例如第 6 节已经显示某些高深度素数可以有 \(c=0\)。
因此 (49)--(50) 不能排除选择异常低费用的高深度素数，也不能证明任何严格
方法 barrier。它只解释了为何按最坏包络平均选窗不会自动带来改善。主定理
使用固定比例第一层和高阶 Bonferroni–CRT，不依赖本节。

## 8. 有限审计

脚本
[audit_bonferroni_and_padic_deletion.py](../work/1063/audit_bonferroni_and_padic_deletion.py)
做了两类有限反例搜索。

第一类使用 12 个不同素数模和显式坏类：

- 精确枚举所有至第 9 阶的 CRT 交集；
- 对每一阶核验 (7)--(8)；
- 核验奇阶 Bonferroni 下界方向；
- 用全阶容斥计算真实好整数数目；
- 理论 \(T=225378379190\)，Bonferroni 下界与真实好整数数目均为
  \(204526205770>0\)。

第二类在 \(40\le k\le260\) 上审计任意 \(p\)-进深度的一份删除：

- 219 个有效构造；
- 118 个构造使用至少一个 \(e\ge2\) 的素数；
- 610 次被删素数逐层赋值核验；
- 109 次全部素数分支核验；
- 49 次直接计算二项式并核验失败集恰为 \([0]\)；
- 出现的最大 \(p\)-进深度为 \(7\)；
- 全部 PASS。

存档输出为
[bonferroni_padic_audit.json](../work/1063/bonferroni_padic_audit.json)。

脚本
[verify_asymptotic_constants.py](../work/1063/verify_asymptotic_constants.py)
只用精确有理数复核 (28)、(40)--(42) 的常数算术；结果存于
[asymptotic_constants.json](../work/1063/asymptotic_constants.json)。

这些计算只属于 falsification。全称结论依赖第 1--4 节的符号证明，不依赖
有限样本通过。

## 9. 外部输入、来源和优先权边界

本轮候选主定理只用素数定理的两个标准等价后果：

\[
\pi((1+\eta)x)-\pi(x)\sim\eta x/\log x,
\qquad
\psi(x)\sim x.
\]

第三轮使用的 Baker--Harman--Pintz 定量短区间结果只用于第 5 节的
\((\log k)^2\) 中间改善，不用于线性指数候选 (1)。Runbo Li 的
\(0.52\) 预印本完全没有用于本轮无条件候选结论。

前轮基线：

- 第三轮主报告：
  [1063.md](../../erdos_campaign_20260720_round3/results/1063.md)
- 第三轮独立 QA：
  [1063.md](../../erdos_campaign_20260720_round3/qa/1063.md)
- 第三轮 BHP PDF SHA-256：
  d3b6011255c49e52b002e08faebb7d252ca1027e545b72fa097176e6285443a2

本轮没有完成全面 MathSciNet、zbMATH 或专家级优先权检索。因此即使内部 QA
通过，也只能说明当前推导没有发现缺口，不能说明此构造首次出现、可直接投稿，
或已经得到数学共同体认可。

## 10. 本报告不证明什么

本报告不证明：

1. Erdős #1063 已闭合；
2. \(n_k\) 的正确渐近阶；
3. 线性指数 \(1/32000\) 最优；
4. 第三轮字面上的固定幂短乘子 \(t\le x^C\)；
5. 高 \(p\)-进深度不可能改善结果，或任何严格的多深度 barrier；
6. 任何依赖 Runbo Li \(0.52\) 输入的无条件结论；
7. 新结果的优先权、可发表性或同行评审接受。

## 11. 复现命令

所有本轮计算都限制在 core 0、单线程、4 GiB 虚拟内存和低优先级下：

    cd /home/biostar/work/projects/amra
    ulimit -v 4194304
    taskset -c 0 nice -n 10 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
      python3 -m py_compile \
      artifacts/erdos_campaign_20260720_round4/work/1063/audit_bonferroni_and_padic_deletion.py \
      artifacts/erdos_campaign_20260720_round4/work/1063/verify_asymptotic_constants.py

    ulimit -v 4194304
    taskset -c 0 nice -n 10 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
      python3 \
      artifacts/erdos_campaign_20260720_round4/work/1063/audit_bonferroni_and_padic_deletion.py \
      --kmin 40 --kmax 260 --full-prime-kmax 150 --direct-kmax 90

    ulimit -v 4194304
    taskset -c 0 nice -n 10 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
      python3 \
      artifacts/erdos_campaign_20260720_round4/work/1063/verify_asymptotic_constants.py

执行重计算前应先检查 \(/proc/loadavg\)，仅在 load1 不超过 \(3.2\) 时启动；一次
只运行一个计算进程。
