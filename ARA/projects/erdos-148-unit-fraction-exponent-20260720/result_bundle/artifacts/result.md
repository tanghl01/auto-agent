# Erdős #148 第四轮：两层 dyadic 优化、剩余类加强与方法最优性

日期：2026-07-20（Asia/Hong_Kong）

## 结论

本轮没有把统一五项指数严格降到 \(94/61\) 以下，官网基底下的系数仍为
\(47/244\)。但得到三项严格推进：

1. 从 Elsholtz--Planitzer 2020 的证明直接抽出一条不依赖“令
   \(\delta\) 随输入变化”的统一四项界
   \[
   \boxed{
   f_4(M,N)\ll_\varepsilon N^\varepsilon
   \left(
   \frac{N^{4/3}}{M^{2/3}}
   +\left(\frac NM\right)^{28/17}
   \right).}
   \tag{1}
   \]
2. 若 \(\rho=\rho(m,n)\in\{1,\ldots,m\}\) 是
   \(\rho\equiv-n\pmod m\) 的最小正代表，令
   \[
   X=\frac{n^2}{m},\qquad U=X^{10/61},
   \]
   则在主范围 \(X\ge1\) 有本轮推得的剩余类敏感形式
   \[
   \boxed{
   f_5(m,n)\ll_\varepsilon n^\varepsilon
   \left(
   \mathbf 1_{\rho\le U}X^{3/2}\rho^{-3/4}
   +\frac{X^{94/61}}m
   +X^{84/61}
   \right).}
   \tag{2}
   \]
   它严格强化第三轮的
   \(X^{94/61}/m+X^{3/2}\)，但不改善 \(m=1,\rho=1\) 的统一最坏情形。
3. 对本轮明确列出的“已发表 pointwise majorant + 任意
   \(\delta\) + 内外 dyadic 分块 + 单剩余类计数 + 正插值”方法类，证明了
   完整最优性定理。若写 \(m=X^r\)，该方法能给出的最优指数函数恰为
   \[
   \boxed{C_{\rm method}(r)=
   \max\left(\frac32,\frac{94}{61}-r\right),\qquad0\le r\le1.}
   \tag{3}
   \]
   特别地 \(C_{\rm method}(0)=94/61\)，第三轮的纯 \(m\)-各向异性界已经
   在该方法类内最优。

这些结论均不闭合 Erdős #148。状态为
strict_refinement_and_method_optimality_no_uniform_exponent_improvement，
full_solution_claim = none。

## 一、一手来源与假设核对

本轮完整读取了三篇被使用的一手论文，并回到 TeX/证明而不只读取最终
corollary。

| 来源 | 本轮实际使用的输入 | 量词和限制 |
|---|---|---|
| Browning--Elsholtz 2011 | \(f_3(A,B)\ll B^\varepsilon(B/A)^{2/3}\)；\(N^{4/3}M^{-2/3}+(N/M)^{5/3}\) 型四项界；最小分母 lifting；Curtiss 前缀 | 定理对全部正整数参数成立；证明可先约分，但结论不要求输入已约分 |
| Elsholtz--Planitzer 2020 | \(f_3(A,B)\ll B^\varepsilon B^{3/5}A^{-2/5}\)；任意固定 \(0<\delta<1\) 的四项拆分；高 \(v\) 参数乘积论证；Lemma C | \(\delta\) 在原证明中是预先固定常数；本轮用 dyadic \(V\) 重新证明统一式 (1)，不把输入相关 \(\delta\) 偷塞进隐含常数 |
| Elsholtz--Planitzer 2021 | \(N^{3/2}M^{-3/4}\)、\(N^{8/5}M^{-1}\) 两个完整四项界，并汇总全部旧分支 | Theorem 1 明确适用于全部 \(M,N\in\mathbb N\)，没有互素或比例区间前提 |
| Erdős Problems #148 | 严格递增分母题面、OPEN 状态、官网 \(1/5\) 系数 | \(F(k)\) 只计严格递增解；这里只使用 \(F(k)\le f_k(1,1)\) |

本地复核版本的 SHA-256：

- Elsholtz--Planitzer 2020 PDF：
  05517beb9268ed027fcd1d137984ecd3180e7d15f6d6225c9c49eef9828e62a7；
- 2020 arXiv source tar：
  f5fe9f772e69c28fab066ceb5bd0d48884c53f9bf6071646a91050d49a76a5e9；
- 2020 主 TeX：
  c565f04cf737c1442c5ed1d8a97631424eb13d8cf1393351920191fc2b55e381；
- Elsholtz--Planitzer 2021 PDF：
  6b664f5c68f7040cdb22cbc5fd3baa3ca3a041f36f9d6d86574403d1eaac2f33；
- 2021 主 TeX：
  90582585c128587c992df83c4e52c293c7f68a0384f7737fc12f391514df442f；
- Browning--Elsholtz 2011 作者终稿：
  809f3b7b2a3c6313531ad6b0dc061bc50219ba5a986fb694f3429f462cd7c335。

定向检索 2021 年后的论文、作者论文页、精确题名和 DOI，没有找到另一条可直接
代入本问题的、比上述输入更强的完整 \(f_4(M,N)\) counting majorant。2024 年
Michael Pilz 的硕士论文研究 \(5/n\) 是否能写成四个不同单位分数，是存在性与
计算覆盖问题，不提供这里需要的统一 \(f_4\) 计数界。此检索不是
MathSciNet/zbMATH 的完整查新，本文不声称任何文献新颖性或优先权。

## 二、统一四项 dyadic 界

本节证明 (1)。为避免和外层五项 lifting 的变量混淆，把四到三 lifting 的变量
记作 \(v\)。一手 lifting 式给

\[
f_4(M,N)\le
\sum_{\substack{0<v\le3N\\v\equiv-N\pmod M}}
f_3\!\left(v,\frac{N(v+N)}M\right).
\tag{4}
\]

取 dyadic 壳 \(V<v\le2V\)。因 \(v+N\le4N\)，Browning--Elsholtz 的
三项界和壳中同余点数 \(O(1+V/M)\) 给

\[
\mathcal S_V\ll_\varepsilon N^\varepsilon
\frac{N^{4/3}}{M^{2/3}V^{2/3}}
\left(1+\frac VM\right).
\tag{5}
\]

式 (5) 中最后的括号乘在前一项上，即

\[
\mathcal S_V\ll_\varepsilon N^\varepsilon
\left(
\frac{N^{4/3}}{M^{2/3}V^{2/3}}
+\frac{N^{4/3}V^{1/3}}{M^{5/3}}
\right).
\tag{6}
\]

另一方面，重做 2020 论文 (27)--(33) 的高参数部分，而不先写
\(V=N^\delta\)。若 \(v>V\)，则最小分母
\(a_1=(N+v)/M\le4N/M\)，且

\[
\frac{v}{Na_1}
=\frac1{a_2}+\frac1{a_3}+\frac1{a_4}
\le\frac3{a_2},
\]

所以

\[
a_2\le\frac{12N^2}{MV}.
\]

论文的五因子分解于是把 (33) 精确替换为

\[
\#\{v>V\text{ 对应的四项解}\}
\ll_\varepsilon
N^\varepsilon\frac{N^{12/5}}{M^{8/5}V^{4/5}}.
\tag{7}
\]

这里没有新增参数化假设：只是把原证明中
\(N^\delta\) 的下界保留为任意实数 \(V\)。

若 \(V\le M\)，(6) 为
\[
\mathcal S_V\ll_\varepsilon
N^\varepsilon\frac{N^{4/3}}{M^{2/3}}.
\tag{8}
\]

若 \(V\ge M\)，令

\[
G=\frac{N^{4/3}V^{1/3}}{M^{5/3}},
\qquad
H=\frac{N^{12/5}}{M^{8/5}V^{4/5}}.
\]

由 (6)、(7)，壳贡献至多 \(N^\varepsilon\min(G,H)\)。使用
\(\min(G,H)\le G^{12/17}H^{5/17}\)，\(V\) 指数严格抵消，并得到

\[
\min(G,H)\le
\frac{N^{28/17}}{M^{28/17}}
=\left(\frac NM\right)^{28/17}.
\tag{9}
\]

对 \(O(\log N)\) 个壳求和并把对数吸收到 \(N^\varepsilon\)，即得 (1)。
这是完整、统一的四项 majorant；它也说明第三轮的
\(\delta=(16+s)/17\) 点态优化并非数值巧合。

### 另一个三项输入没有降低临界点

若在 (4) 中改用 Elsholtz--Planitzer 2020 Theorem 1 的
\(f_3(A,B)\ll B^\varepsilon B^{3/5}A^{-2/5}\)，相同分块得到

\[
f_4(M,N)\ll_\varepsilon N^\varepsilon
\left(
\frac{N^{6/5}}{M^{3/5}}
+\frac{N^{12/7}}{M^{8/5}}
\right).
\tag{10}
\]

第二项来自
\[
\min\left(
\frac{N^{6/5}V^{3/5}}{M^{8/5}},
\frac{N^{12/5}}{M^{8/5}V^{4/5}}
\right)
\le
G_2^{4/7}H^{3/7}.
\]

在五项临界尺度 \(M=X^{10/61},N\asymp X\)，(10) 的指数是
\[
\max\left(
\frac65-\frac35\frac{10}{61},
\frac{12}{7}-\frac85\frac{10}{61}
\right)
=\frac{620}{427}
>\frac{84}{61}.
\tag{11}
\]

因此把两条已发表 \(f_3\) 界逐壳取最小也不能改变临界点。

## 三、五项 lifting 与剩余类敏感加强

对五项解的最小分母 \(a_1\)，置

\[
u=ma_1-n,\qquad
N=na_1=\frac{n(u+n)}m,\qquad
X=\frac{n^2}{m}.
\]

则

\[
0<u\le4n,\qquad u\equiv-n\pmod m,\qquad X<N\le5X
\]

且

\[
f_5(m,n)\le
\sum_{\substack{0<u\le4n\\u\equiv-n\pmod m}}
f_4(u,N).
\tag{12}
\]

令 \(U=X^{10/61}\)。在 \(u\le U\) 使用 2021 年的 \(A\) 界

\[
f_4(u,N)\ll n^\varepsilon X^{3/2}u^{-3/4};
\tag{13}
\]

在 \(u>U\) 使用 (1)

\[
f_4(u,N)\ll n^\varepsilon
\left(
X^{4/3}u^{-2/3}+X^{28/17}u^{-28/17}
\right).
\tag{14}
\]

删除同余已经给第三轮统一平衡

\[
\frac32+\frac14\frac{10}{61}
=\frac{28}{17}-\frac{11}{17}\frac{10}{61}
=\frac{94}{61}.
\tag{15}
\]

现在保留同余。令 \(\rho\) 是 \(-n\bmod m\) 的最小正代表，并令
\(\sigma\) 是满足
\[
U<\sigma\le4n,\qquad \sigma\equiv-n\pmod m
\]
的最小整数；若不存在则约定 \(\sigma=\infty\)。步长 \(m\) 的积分比较给

\[
\sum_{\substack{u\le U\\u\equiv-n\pmod m}}u^{-3/4}
\ll
\mathbf1_{\rho\le U}\rho^{-3/4}+\frac{U^{1/4}}m,
\tag{16}
\]

\[
\sum_{\substack{U<u\le4n\\u\equiv-n\pmod m}}u^{-28/17}
\ll
\sigma^{-28/17}+\frac{U^{-11/17}}m,
\tag{17}
\]

\[
\sum_{\substack{U<u\le4n\\u\equiv-n\pmod m}}u^{-2/3}
\ll
\sigma^{-2/3}+\frac{n^{1/3}}m.
\tag{18}
\]

因此先得到更精确的形式

\[
\begin{aligned}
f_5(m,n)\ll_\varepsilon n^\varepsilon\bigg(&
\mathbf1_{\rho\le U}X^{3/2}\rho^{-3/4}
+X^{4/3}\sigma^{-2/3}
+X^{28/17}\sigma^{-28/17}\\
&+\frac{X^{94/61}}m
+X^{3/2}m^{-5/6}\bigg).
\end{aligned}
\tag{19}
\]

因 \(\sigma>U\)，两个首点项至多分别为
\[
X^{224/183},\qquad X^{84/61}.
\]
第一项严格小于第二项。

还可把 \(X^{3/2}m^{-5/6}\) 吸收掉。若
\(m\le X^{15/61}\)，它不超过 \(X^{94/61}/m\)；若
\(m\ge X^{9/61}\)，它不超过 \(X^{84/61}\)。两个范围有重叠且覆盖全部
\(m\ge1\)，故 (19) 推出 (2)。

特别地：

- 若 \(\rho>U\)，小 \(u\) 段完全为空，
  \[
  f_5(m,n)\ll_\varepsilon n^\varepsilon
  \left(\frac{X^{94/61}}m+X^{84/61}\right);
  \]
- 若 \(\rho\le U\)，孤立首点损失精确保留为
  \(X^{3/2}\rho^{-3/4}\)；
- 仅用 \(m\) 而不使用剩余类时，\(\rho=1\) 仍可能发生，所以无法从 (2)
  删除 \(X^{3/2}\) 的最坏情形。

若 \(m>5n\)，五项和不可能达到 \(m/n>5\)；\(n<5\) 的有限非零参数对仍吸收
到隐含常数。故所有统一结论覆盖全部正整数 \(m,n\)。

## 四、完整的两层线性/分段优化

本节把“现有输入族内最优”写成严格方法定理。

### 4.1 方法类

允许使用：

1. 2021 Corollary 1 的四个完整 majorant
   \[
   A,\ D,\ B+C,\ B+E;
   \]
2. 2020 证明中任意固定 \(\delta\) 的两个解类估计；
3. 本轮 (4)--(10) 所列的两条 \(f_3\) 输入和高 \(v\) 参数界；
4. 内外变量任意有限或 \(O(\log X)\) 个 dyadic 分块；
5. 每个块逐点取最小、对子类取交、正的几何/凸插值；
6. 外层及内层单个剩余类的
   \(O(1+\text{长度}/\text{模数})\) 计数；
7. 在调用 \(f_3\)、\(f_4\) 界之前约分，并按相关 gcd 的除数分层；
8. 最后对非负 majorant 求和。

不允许凭空加入跨块平均抵消、不同 \(u\) 间相关、不同尾分母约束或新的
distinct-tail 定理。方法最优性只针对这个明确定义的推理闭包。

### 4.2 临界单元

在统一最坏情形 \(m=1\) 中写

\[
u\asymp X^s,\qquad v\asymp X^t.
\]

内层一个 \(v\)-壳的两个直接界和高参数界的指数分别为

\[
L_{\rm BE}(s,t)
=\frac43-\frac{2s}{3}-\frac{2t}{3}+\max(0,t-s),
\tag{20}
\]

\[
L_{\rm EP}(s,t)
=\frac65-\frac{3s}{5}-\frac{2t}{5}+\max(0,t-s),
\tag{21}
\]

\[
H(s,t)=\frac{12}{5}-\frac{8s}{5}-\frac{4t}{5}.
\tag{22}
\]

取

\[
s_0=\frac{10}{61},\qquad t_0=\frac{58}{61}.
\]

则精确有

\[
A(s_0)
=L_{\rm BE}(s_0,t_0)
=H(s_0,t_0)
=\frac{84}{61},
\tag{23}
\]

而
\[
L_{\rm EP}(s_0,t_0)=\frac{92}{61}.
\]

其余完整 majorant 在 \(s_0\) 的值为

| 输入 | 临界单点指数 |
|---|---:|
| \(A=N^{3/2}M^{-3/4}\) | \(84/61\) |
| \(D=N^{8/5}M^{-1}\) | \(438/305\) |
| \(B+C\) | \(1436/1037>84/61\) |
| \(B+E\) | \(85/61\) |
| 本轮 \(B+R\) | \(84/61\) |
| 另一 \(f_3\) 路线 (10) | \(620/427>84/61\) |

任意 \(\delta\) 的两个决定项是

\[
G_\delta(s)=\frac43+\frac\delta3-\frac{5s}{3},
\qquad
H_\delta(s)=\frac{12-4\delta}{5}-\frac{8s}{5}.
\]

在 \(s=s_0\) 上，一个随 \(\delta\) 严增，另一个严减，故

\[
\inf_{0<\delta<1}\max(G_\delta,H_\delta)
=\frac{84}{61},
\]

且唯一极小点是 \(\delta=58/61\)。因此即使按每个 dyadic 壳单独选择
\(\delta\)，临界单元也不能下降。

该外层壳有 \(\Theta(X^{10/61})\) 个整数，所以所有允许输入在这个单元提供的
最强正 majorant 仍有指数

\[
\frac{84}{61}+\frac{10}{61}=\frac{94}{61}.
\tag{24}
\]

这不是 \(f_4\) 或 \(f_5\) 的真实下界，而是从所列不等式能够推出的最强
逐块数值上界的下限。正几何插值无法绕开：若 \(F\le A_i\)，则
\(\prod A_i^{\lambda_i}\ge\min_i A_i\)。

先约分也不能删除这个临界单元。取外层 \(m=1\)、\(n\) 为素数；此时
\(X=n^2\)，且对每个临界壳中的 \(u<n\)，
\[
\gcd\bigl(u,n(n+u)\bigr)=1.
\]
内层令 \(N=n(n+u)\)，并写
\[
v=uw-N,
\qquad
g=\gcd\left(v,\frac{N(v+N)}u\right)=\gcd(v,Nw).
\]
若 \(\gcd(w,N)=1\)，则 \(g=1\)。临界 \(v\)-壳对应一个长度
\[
L\asymp X^{t_0-s_0}=X^{48/61}
\]
的 \(w\)-区间；Möbius 反演的标准区间计数给
\[
\#\{w\in I:(w,N)=1\}
=L\frac{\varphi(N)}N+O\!\left(2^{\omega(N)}\right)
=X^{48/61-o(1)}.
\tag{25}
\]
因此未约分的 Browning--Elsholtz 直接壳指数仍在一个具有完整幂次大小的
互素子壳上出现；Elsholtz--Planitzer 的 \(f_3\) 界即使约分也不能在这里胜过
它。故 gcd 分层不改变 (24) 的方法障碍。

### 4.3 上界也恰好达到该值

写

\[
B(s)=\frac43-\frac{2s}{3},\qquad
R(s)=\frac{28}{17}(1-s).
\]

由 \(A\) 和 (1)，四项点态指数不超过

\[
q(s)=\min\{A(s),\max(B(s),R(s))\}.
\]

若 \(s\le10/61\)，
\[
q(s)+s\le\frac32+\frac s4\le\frac{94}{61}.
\]

若 \(10/61\le s\le1/2\)，则
\[
B(s)+s=\frac43+\frac s3\le\frac32<\frac{94}{61},
\]
\[
R(s)+s=\frac{28}{17}-\frac{11s}{17}\le\frac{94}{61}.
\]

结合 (24)，统一方法最优值严格等于 \(94/61\)，而不是网格搜索猜测。

### 4.4 完整 \(m\)-各向异性最优值

令 \(m=X^r\)。非零范围 \(m\le5n\) 给
\[
0\le r\le1,\qquad0\le s\le\frac{1+r}{2}.
\]

一个外层壳中的同余点指数为 \(\max(0,s-r)\)。

- 若 \(s\le r\)，壳中至多一个点，而 \(A(s)\le3/2\)；
- 若 \(s>r\) 且 \(s\le s_0\)，
  \(A(s)+s-r\le94/61-r\)；
- 若 \(s>r\) 且 \(s\ge s_0\)，
  \(R(s)+s-r\le94/61-r\)，并且由
  \(s\le(1+r)/2\)
  \[
  B(s)+s-r
  \le\frac32-\frac{5r}{6}\le\frac32.
  \]

这证明方法上界不超过 (3)。反向的方法障碍由两个单元给出：

- 当 \(0\le r\le5/122\)（事实上只需 \(r<s_0\)）时，临界单元
  \((s,t)=(10/61,58/61)\) 连同外层同余点数给 \(94/61-r\)；
- 首剩余类单元 \((s,t)=(0,1/2)\) 上，
  \(A=L_{\rm BE}=L_{\rm EP}=3/2\)，对 \(r\ge5/122\) 给不可去掉的
  \(3/2\) 方法障碍。

这两个形式单元也能在整数参数上实现到 \(X^{o(1)}\) 精度。第一段可取
\(n\) 为素数、\(m=n^{2r/(1+r)+o(1)}<n\)；临界 \(u\)-壳含
\(X^{s_0-r+o(1)}\) 个所需剩余类点，且上述互素子壳论证仍适用。第二段可取
\(n=mq-1\)，按 \(m=X^{r+o(1)}\) 选择 \(m,q\)，于是 \(u=1\) 是实际首点；
内层 \(v\asymp X^{1/2}\) 中仍有 \(X^{1/2-o(1)}\) 个 \((v,N)=1\) 的候选。
这里说的“实现”仍只是实现方法 majorant 的障碍单元，不声称这些候选都产生
单位分数解。

所以 (3) 是该方法类的精确最优值。转折点为

\[
r=\frac{94}{61}-\frac32=\frac5{122}.
\]

因此第三轮
\[
\frac{X^{94/61}}m+X^{3/2}
\]
的纯 \(m\)-形式已经方法最优；本轮能加强它，是因为 (2) 保留了纯 \(m\)
无法看见的剩余类位置 \(\rho\)。

## 五、约分、严格阈值与更长尾部

方法障碍在这些常见补丁下仍然存在。

取外层 \(m=1\)、\(n\) 为素数，并令
\(u\asymp X^{10/61}=n^{20/61}<n\)。此时

\[
\gcd(u,n(n+u))=1,
\]

所以先约分不提供幂节省。又因

\[
a_1=n+u,\qquad N=n(n+u),
\]

每个四项尾分母 \(b\) 都满足

\[
\frac1b<\frac uN,\qquad
b>\frac Nu=a_1\frac nu>a_1.
\]

因此恢复“尾分母必须大于已标记最小分母”的阈值也没有收益。尚未进入所列
majorant 的严格信息只剩尾部四个分母彼此不同；一手来源没有提供更强的
distinct-tail \(f_4\) 计数定理。内层 \(f_3\) 约分的可能收益已经由 (25)
单独排除。

五项之后只用 Lemma C 反复 lifting，\(m=1,u=1\) 的首点使指数逐次加倍，
固定尾长 \(L\) 的官网系数仍为

\[
\frac{94/61}{8}=\frac{47}{244}.
\]

Sylvester/Curtiss 贪心前缀本身就会留下分子 \(1\) 的余量，所以 (2) 的剩余类
加强在这个最坏前缀上有 \(\rho=1\)，不降低官网主系数。

## 六、可复现证书

精确有理数脚本：

artifacts/erdos_campaign_20260720_round4/work/148/optimize_piecewise.py

输出：

artifacts/erdos_campaign_20260720_round4/work/148/optimization_certificate.json

复现命令：

    cd /home/biostar/work/projects/amra
    ulimit -v 4194304
    taskset -c 1 nice -n 10 env \
      OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
      python3 artifacts/erdos_campaign_20260720_round4/work/148/optimize_piecewise.py \
      > /tmp/erdos148_round4_certificate.json
    cmp /tmp/erdos148_round4_certificate.json \
      artifacts/erdos_campaign_20260720_round4/work/148/optimization_certificate.json

实际重跑为单进程、core 1、nice 10，运行前 load1 低于 3.2；
墙钟 0.01 秒，峰值 RSS 12,160 KB。

- 脚本 SHA-256：
  c79e05c8a9e200d2e13f39eab44db39ce79e2dae9356dd6e27b9d4b5037e8e7d；
- 输出 SHA-256：
  ce45d514cb9b2ae583fd3b02a6df757855bcb8fe4881632b329b4300731a1ced。

## 七、证据边界与下一目标

本轮严格证明：

- 统一 dyadic 四项界 (1)；
- 剩余类敏感五项界 (2)；
- 所定义 majorant calculus 的统一及 \(m\)-各向异性最优性 (3)；
- 现有输入不能把 \(94/61\) 或 \(47/244\) 再降。

本轮没有证明：

- \(f_4\)、\(f_5\) 的任何真实下界；
- \(94/61\) 对所有可能数学方法最优；
- 临界窗存在平均幂节省或 distinct-tail 幂节省；
- \(94/61\)、(1)、(2) 或方法定理在文献中的新颖性；
- Erdős #148 的正确增长阶、匹配估计或闭合。

下一条真正越过 barrier 的输入必须包含目前方法类之外的信息，例如

\[
\sum_{u\asymp X^{10/61}}
f_4\!\left(u,n(n+u)\right)
\ll X^{94/61-\eta}
\]

的平均节省，或在
\((u,v)\asymp(X^{10/61},X^{58/61})\) 的双临界单元上利用尾部分母互异性得到
幂节省。再增加现有 pointwise majorant、重新选择 \(\delta\) 或继续细分壳本身
已经被本轮方法定理排除。

## 一手链接

- [Browning--Elsholtz 2011 作者终稿](https://www.math.tugraz.at/~elsholtz/WWW/papers/papers33FINAL2013.pdf)
- [Elsholtz--Planitzer 2020](https://arxiv.org/abs/1805.02945)
- [Elsholtz--Planitzer 2021 / BLMS](https://doi.org/10.1112/blms.12452)
- [Erdős Problems #148](https://www.erdosproblems.com/148)
