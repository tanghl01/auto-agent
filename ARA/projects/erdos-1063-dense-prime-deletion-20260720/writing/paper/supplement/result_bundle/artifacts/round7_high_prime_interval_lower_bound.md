# Erdős #1063：高素数坏区间给出无条件次多项式下界

日期：2026-07-21（Asia/Hong_Kong）

状态：`candidate_unverified_pending_independent_QA`。

## 1. 候选定理

令 \(n_k\) 如官网 #1063 所定义。存在绝对常数 \(c>0\)，使对
所有充分大的 \(k\)，

\[
\boxed{
n_k>k\exp\!\left(
c\frac{(\log k)^{3/5}}{(\log\log k)^{1/5}}
\right).}                                           \tag{1}
\]

特别地，只用较弱的 de la Vallée Poussin 误差即得

\[
n_k>k\exp(c'\sqrt{\log k})                         \tag{2}
\]

对某个 \(c'>0\) 成立。

证明不使用第六轮构造的固定素数带常数，也不使用特殊
\(k\) 的素因子。其核心是：任一只有一个失败位置的候选 \(n\)
都迫使一个具有线性总对数质量的高素数集整除同一个整数
\(n-e\)。

## 2. 高素数唯一倍数引理

设 \(n\ge2k\)，且

\[
\{0\le i<k:n-i\nmid {n\choose k}\}=\{e\}.         \tag{3}
\]

固定素数

\[
\frac{k}{2}<p<k,
\]

并写

\[
h=k-p,\qquad a=n\bmod p,qquad 0\le a<p.
\]

**引理。** 若 \(a\ge h\)，则 \(a=e\) 且 \(p\mid n-e\)。

**证明。** 分子块

\[
n-k+1,n-k+2,\ldots,n

\]

中的 \(p\) 倍数对应下标 \(a,a+p,\ldots\)。由

\[
a+p\ge h+p=k,
\]

当 \(a\ge h\) 时块内只有一个 \(p\) 倍数 \(n-a\)。令

\[
M=v_p(n-a)\ge1.
\]

因 \(p>k/2\)，充分大的 \(k\) 有 \(p^2>k\)。在 \(p\) 层，分子块与
\(k!\) 都恰有一个 \(p\) 倍数，净贡献为零。对 \(2\le j\le M\)，
\(p^j>k\)，分母没有 \(p^j\) 倍数，而分子块中唯一的 \(p\) 倍数
\(n-a\) 是 \(p^j\) 倍数。更高层没有贡献。因此精确地

\[
v_p{n\choose k}=M-1<v_p(n-a).                      \tag{4}
\]

所以 \(n-a\) 必是一个失败项。由 (3) 的唯一性，\(a=e\)，
从而 \(p\mid n-e\)。证毕。

定义

\[
\mathcal B(n,k)=
\left\{p:\frac{k}{2}<p<k, p\text{ prime},
n\bmod p\ge k-p\right\}.                          \tag{5}
\]

则上述引理给出

\[
\prod_{p\in\mathcal B(n,k)}p\mid n-e,
\qquad
\sum_{p\in\mathcal B(n,k)}\log p\le\log(n-e)\le\log n. \tag{6}
\]

注意 \(n-e>0\)：由 \(n\ge2k\) 且 \(0\le e<k\)，甚至有
\(n-e>k\)。

## 3. 按 \(q=\lfloor n/p\rfloor\) 的精确坏区间

置

\[
\lambda=\frac nk\ge2.
\]

对 \(p\in(k/2,k)\)，若 \(q=\lfloor n/p\rfloor\)，则

\[
\frac n{q+1}<p\le\frac nq.                         \tag{7}
\]

条件 \(n\bmod p\ge k-p\) 等价于

\[
n-qp\ge k-p
\quad\Longleftrightarrow\quad
p\le\frac{n-k}{q-1}.                               \tag{8}
\]

因而每个完全落在 \((k/2,k)\) 中的区间

\[
J_q=\left(\frac n{q+1},\frac{n-k}{q-1}\right]      \tag{9}
\]

只要右端不超过 \(n/q\) 且区间非空，就全部由坏素数组成。
不同 \(q\) 的 \(J_q\) 位于不同的 (7) cell 中，故两两不交。

### 3.1 \(2\le\lambda<24\)

写 \(m=\lfloor\lambda\rfloor\) 和 \(\delta=\lambda-m\in[0,1)\)。
对 \(q=m\)，整个 cell 都是坏的，在 \((k/2,k)\) 中的长度是

\[
L_m=k-\frac n{m+1}=k\frac{1-\delta}{m+1}.          \tag{10}
\]

对 \(q=m+1\)，坏区间是

\[
\left(\frac n{m+2},\frac{n-k}{m}\right]
\]

且长度为

\[
L_{m+1}
=k\frac{m+2\delta-2}{m(m+2)}\ge0.                 \tag{11}
\]

两区间不交，并且

\[
\frac{L_m+L_{m+1}}k
=\frac{1-\delta}{m+1}
 +\frac{m+2\delta-2}{m(m+2)}
\ge\frac1{m+2}
\ge\frac1{25}>\frac1{40}.                          \tag{12}
\]

最后一个不等式使用 \(m\le23\)。两区间的左端至少是
\(k/2\)，右端至多是 \(k\)；与端点重合的单个素数可单独收费。

### 3.2 \(\lambda\ge24\)

取全部整数

\[
\left\lceil\frac{4\lambda}{3}\right\rceil
\le q\le
\left\lfloor\frac{3\lambda}{2}\right\rfloor.    \tag{13}
\]

这些 \(q\) 严格大于 \(\lambda\)，所以 (9) 的右端严格小于
\(n/q\)。其区间长度为

\[
|J_q|
=\frac{2n-k(q+1)}{q^2-1}
=k\frac{2\lambda-q-1}{q^2-1}.                     \tag{14}
\]

由 \(q\le3\lambda/2\) 和 \(\lambda\ge24\)，

\[
2\lambda-q-1
\ge\frac{11}{24}\lambda,
\qquad
q^2-1\le\frac94\lambda^2,

\]

故

\[
|J_q|>\frac{k}{5\lambda}.                          \tag{15}
\]

区间 (13) 中的整数个数至少是

\[
\frac\lambda6-1\ge\frac\lambda8.                \tag{16}
\]

另一方面，它们的左端满足

\[
\frac n{q+1}
\ge\frac{k\lambda}{3\lambda/2+1}>\frac k2,

\]

右端不超过 \(n/q\le3k/4\)。因而所选区间全部包含在
\((k/2,k)\)，且它们两两不交。由 (15)--(16)，总长度至少

\[
\sum_q|J_q|\ge\frac{k}{40}.                        \tag{17}
\]

结合两个 \(\lambda\) 分支，对每个 \(\lambda\ge2\)，都得到至多
\(O(1+\lambda)\) 个互不相交的坏区间，它们全部位于 \((k/2,k)\)
并有总长度至少 \(k/40\)。

## 4. PNT 统一误差与矛盾

使用标准 Vinogradov--Korobov 素数定理误差：存在绝对常数
\(A,C>0\)，使

\[
\vartheta(x)=x+O\!\left(
x\exp\!\left[-A
\frac{(\log x)^{3/5}}{(\log\log x)^{1/5}}
\right]\right).                                   \tag{18}
\]

记

\[
\Phi(k)=\frac{(\log k)^{3/5}}{(\log\log k)^{1/5}}.

\]

对所有 \(x\in[k/2,k]\)，充分大时 \(\Phi(x)\ge\Phi(k)/2\)。
因此对上节选出的每个区间，\(\vartheta\) 的两端点总误差至多

\[
O\bigl(k\exp[-A\Phi(k)/2]\bigr).                 \tag{19}
\]

假设某个候选 \(n\) 满足

\[
n\le k\exp(c\Phi(k)),                             \tag{20}
\]

其中先固定 \(0<c<A/4\)。则

\[
\lambda=\frac nk\le\exp(c\Phi(k)).

\]

所有 \(O(1+\lambda)\) 个区间的 (19) 误差之和为

\[
O\bigl(k\exp[-(A/2-c)\Phi(k)]\bigr)=o(k).         \tag{21}
\]

删去可能的端点素数 \(p=k\) 只损失 \(O(\log k)\)。使用总长度
\(k/40\)，对充分大 \(k\) 得

\[
\sum_{p\in\mathcal B(n,k)}\log p
\ge\frac{k}{80}.                                  \tag{22}
\]

可是 (6) 又给出

\[
\log n\ge\log(n-e)\ge\frac{k}{80}.              \tag{23}
\]

而 (20) 的右边满足

\[
\log n\le\log k+c\Phi(k)=o(k),                   \tag{24}
\]

与 (23) 矛盾。所以不存在满足 (20) 的候选 \(n\)，定理 (1)
得证。

## 5. 证据边界

- 这是无条件的渐近下界候选，不是有限数据拟合。
- 它与第六轮已通过内部 QA 的指数上界相距仍很大，不确定
  \(n_k\) 的正确渐近阶，所以不声称闭合官网原题。
- 初步检索了官网历史、Monier 的 1985 Monthly 解答书目及
  网络可检索的相关关键词，未见这个下界；这不是完整文献新颖性
  认证。
- 在独立工作流 QA 前保持
  `candidate_unverified_pending_independent_QA`。
