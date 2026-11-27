# Erdős #148 第五轮：临界窗严格引理与剩余 incidence 接口

日期：2026-07-21（Asia/Hong_Kong）

这份笔记只处理第四轮留下的

\[
u\asymp X^{10/61},\qquad v\asymp X^{58/61}
\]

双临界窗。所有结论都是上界证明的局部接口，不声称闭合官网问题，也不声称
文献新颖性。

## 1. 记号与临界尺度

先取第四轮最坏情形 `m=1`，于是 `X=n^2`。外层最小分母写成

\[
a_1=n+u,\qquad N=n(n+u).
\]

第二次 lifting 令

\[
a_2=w=\frac{N+v}{u},\qquad v=uw-N,
\]

而最后三个分母满足

\[
\frac{v}{B}=\frac1{a_3}+\frac1{a_4}+\frac1{a_5},
\qquad B=Nw=\frac{N(N+v)}u.                         \tag{1}
\]

在临界窗中

\[
u\asymp X^{10/61},\quad v\asymp X^{58/61},\quad
w\asymp X^{51/61},\quad B\asymp X^{112/61},\quad
R:=\frac Bv\asymp X^{54/61}.                         \tag{2}
\]

合法 `(u,v)` 对的总数为

\[
\sum_{u\asymp U}O(1+V/u)\ll U+V\asymp X^{58/61}.    \tag{3}
\]

Browning--Elsholtz 的逐点三项界每对损失
`R^(2/3)=X^(36/61)`，所以 (3) 恰给 `X^(94/61)`。

## 2. 已有的前两条严格不等式在临界窗自动成立

由定义直接计算

\[
a_2-a_1=\frac{n^2-u^2+v}{u}.                          \tag{4}
\]

当 `u<n` 时右侧为正。因此在 (2) 中 `a_2>a_1` 自动成立。

又因为最后三项按非降次序排列，(1) 给

\[
\frac1{a_3}<\frac v{Na_2},
\qquad a_3>\frac{Na_2}{v}.                            \tag{5}
\]

在临界窗 `v<N`，所以 `a_3>a_2` 也自动成立。故尚未用到的 distinct 信息只可能
是 `a_3<a_4<a_5`。

## 3. 重复尾部只有除数函数多个

### 引理 1（重复三项解）

对任意正整数 `m,b`，令 `f_3^<(m,b)` 计数

\[
\frac mb=\frac1x+\frac1y+\frac1z,\qquad x<y<z,
\]

而 `f_3(m,b)` 使用 `x<=y<=z`。则

\[
0\le f_3(m,b)-f_3^<(m,b)\le 2\tau(2b^2).              \tag{6}
\]

这个结论不要求 `(m,b)=1`。

### 证明

若 `x=y`，清分母后有

\[
(mx-2b)(mz-b)=2b^2.                                    \tag{7}
\]

两个因子均为正，而且正因子 `mx-2b` 决定 `x`，故这类解至多
`tau(2b^2)` 个。若 `y=z`，同理

\[
(mx-b)(my-2b)=2b^2,                                    \tag{8}
\]

也至多 `tau(2b^2)` 个。三者相等时的重复计数只会加强上界。(6) 得证。

### 推论 2（distinct-tail 与全尾在临界尺度等价）

对 (2) 中所有 `(u,v)` 求和，因 `B\ll X^{112/61}`，标准除数界和 (3) 给

\[
\sum_{u,v}\bigl(f_3(v,B)-f_3^<(v,B)\bigr)
\ll_\varepsilon X^{58/61+\varepsilon}.                \tag{9}
\]

这比第四轮的 `X^(94/61)` 少整整 `X^(36/61)`。因此，对任意
`0<eta<36/61`，

\[
\sum_{u,v} f_3^<(v,B)\ll X^{94/61-\eta}
\]

当且仅当相同幂次精度下

\[
\sum_{u,v} f_3(v,B)\ll X^{94/61-\eta}.
\]

所以“只减去相等分母层”不可能产生所需节省；任何 distinct-tail 幂节省实际
必须是对占主体的严格三元组的新的平均定理。第四轮列出的两条潜在路线在这个
临界窗并不是独立路线，而归并为同一个 generic average 问题。

## 4. Browning--Elsholtz 的 `d` 参数只在一个中心窗困难

对既约的三项分数，Browning--Elsholtz 令 `d` 落在 dyadic 区间
`D<=d<2D`，其两条引理给

\[
F(v,B;D)\ll_\varepsilon B^\varepsilon
\min\left(\frac RD,\sqrt{RD}\right),\qquad R=B/v.       \tag{10}
\]

写

\[
D=R^{1/3}X^\lambda.
\]

当 `lambda>=0`，(10) 至多 `R^(2/3)X^(-lambda)`；当
`lambda<=0`，至多 `R^(2/3)X^(-|lambda|/2)`。因此，给定任意固定
`eta>0`，所有

\[
|\lambda|>2\eta                                          \tag{11}
\]

的 `d` 壳在对 `(u,v)` 求和后已经比 `X^(94/61)` 节省 `X^eta`。

唯一必须获得新输入的是

\[
D\asymp R^{1/3}\asymp X^{18/61}.                        \tag{12}
\]

在这里 (10) 的两个分支同时等于 `X^(36/61)`。原证明的 Lemma 2 可理解为
粗略枚举 `d` 和 `y_12` 各 `D` 个，其他变量由除数函数多个选择补全；这就是
每对 `(u,v)` 的 `D^2=R^(2/3)` 损失。

## 5. 外层 lifting 的精确二次判别式

### 引理 3（lifting quadratic）

固定正整数 `n`。若正整数 `u,w` 给出

\[
N=n(n+u),\quad B=Nw,\quad v=uw-N,
\]

则二次多项式

\[
p_{n,v,B}(T)=n^2T^2+(nv-B)T+nB                         \tag{13}
\]

的两个根恰为

\[
T=n+u,\qquad T=w.                                      \tag{14}
\]

反过来，若 (13) 有两个正整数根，选其中一个根 `z>n` 并令
`u=z-n`、另一个根为 `w`，则 Vieta 公式恢复
`B=n(n+u)w` 与 `v=uw-n(n+u)`。

特别地，在存在上述整数根时，判别式满足精确恒等式

\[
\Delta=(B-nv)^2-4n^3B=n^4(w-n-u)^2.                    \tag{15}
\]

在临界窗，两个根的尺度分别为 `X^(1/2)` 和 `X^(51/61)`，故根的标签唯一。

### Browning--Elsholtz 参数中的形式

在第四轮构造的互素临界子壳中，无需约分。沿用 2011 论文记号，令

\[
P=x_1x_2x_3h_{12}h_{13}h_{23}h_{123}=B,
\]

\[
L=d y_{12}y_{13}y_{23},
\]

\[
Q=x_1x_2h_{12}y_{12}+x_1x_3h_{13}y_{13}
  +x_2x_3h_{23}y_{23}=vL.                               \tag{16}
\]

把 (16) 代入 (15)，每个来自五项 lifting 的参数组必须满足

\[
(LP-nQ)^2-4n^3PL^2=\square.                             \tag{17}
\]

### 引理 4（固定 `P,L` 的候选 `Q`）

固定正整数 `n,P,L`，满足 (17) 的整数 `Q` 至多

\[
2\tau(4n^3PL^2).                                        \tag{18}
\]

证明只需令 `A=LP-nQ`、平方根为 `S`，并分解

\[
(A-S)(A+S)=4n^3PL^2.                                    \tag{19}
\]

每个有符号因子对至多决定一个 `A`，继而至多决定一个 `Q`。

## 6. 判别式路线能做什么、不能做什么

(17)--(19) 给出了逐点 `f_3(v,B)` 完全丢失的联合 `(u,v)` 结构。它允许在
“先固定一部分 relative-gcd 参数、后恢复 `(u,v)`”的计数次序中，把候选
`Q` 压到除数函数多个。

但仅对 `L` 做平方筛不会产生节省：对每个真实外层对 `(v,P)` 和每个正整数
`L`，取 `Q=vL` 后，(17) 恒等于

\[
L^2 n^4(w-n-u)^2.
\]

所以平方条件沿射线 `Q=vL` 退化为恒平方。任何有效使用必须把 (17) 与
Browning--Elsholtz 的线性式 (16)、`P` 的因子分解和中心限制 (12) 同时
计数；把判别式当成“随机平方”会给出错误启发式。

## 7. 当前最窄的未证命题

令 `n` 取素数，`X=n^2`，并令

\[
U=X^{10/61},\quad V=X^{58/61},\quad D=X^{18/61}.
\]

对 `u in (U,2U]`，置 `N_u=n(n+u)`；对

\[
v\in(V,2V],\qquad v\equiv-N_u\pmod u,
\]

置 `B_{u,v}=N_u(N_u+v)/u`。令 `F_D(v,B)` 计数三项尾中
Browning--Elsholtz 参数 `d in [D,2D)` 的解。当前足以越过第四轮障碍、且
不含非临界冗余的最窄目标是：存在固定 `delta>0` 使

\[
\boxed{
\sum_{u\asymp U}
\sum_{\substack{v\asymp V\\v\equiv-N_u\pmod u}}
F_D(v,B_{u,v})
\ll_\varepsilon X^\varepsilon V D^{2-\delta}.}          \tag{20}
\]

因为

\[
VD^2=X^{58/61}X^{36/61}=X^{94/61},
\]

(20) 会给 `eta=18 delta/61` 的真正平均幂节省。结合 (9)--(12)，它同时处理
全尾与 distinct-tail，并足以把第四轮五项指数严格降到 `94/61` 以下。

本轮没有证明 (20)。最可能的下一步是选取 2011 Lemma 2 的不完整 defining
set，保留 `P,L,Q`，用 (19) 先恢复除数函数多个 `Q`，再证明剩余
`(d,y_12)` incidence 的平均数为 `D^(2-delta)`；目前缺少的正是最后这个
统一 incidence 估计。

## 8. 可复算检查

`verify_critical_window.py` 做了三件事：

1. 用精确有理数验证全部临界指数；
2. 在 570 组整数输入上验证 (13)--(15)；
3. 对 `n=17` 的一个取整临界盒完整枚举三项尾，并验证 (7)、(8) 与
   Browning--Elsholtz 参数方程。

样本含 172 个 `(u,v)` 对、72,293 个非降三项尾，其中 71,634 个严格递增、
659 个含重复分母。这个有限样本只说明重复层在该盒中很小，与 (9) 一致；它
不是渐近证明，也不用于推出 (20)。

复现命令：

```bash
cd /home/biostar/work/projects/amra
ulimit -v 4194304
taskset -c 1 nice -n 10 env \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
  python3 artifacts/erdos_campaign_20260721_round5/work/148/verify_critical_window.py
```

运行前 `load1=2.09<3.2`；墙钟约 6.5 秒。脚本 SHA-256：

`3b2f269a2e7788f667f15fff90fe06a0a8c1dac95faf91ce4e12f2d883ef783f`。
