# Erdős #148 第四轮独立敌对性 QA

日期：2026-07-21（Asia/Hong_Kong）

判定：**PASS_INTERNAL**。

本次复核确认三项仓库内部结论：

1. 从 Elsholtz--Planitzer 2020 高参数证明重做出的统一四项界成立；
2. 保留外层单剩余类后得到的 \(\rho\)-敏感五项界成立；
3. \(C_{\rm method}(r)=\max(3/2,94/61-r)\) 是报告明确定义的正
   pointwise-majorant 演算中的精确数值障碍。

第三项不是 \(f_4\) 或 \(f_5\) 的真实下界，不是所有数学方法中的最优性，
也不闭合 Erdős #148。报告正文和 JSON 均保留了这个边界。

## 1. 一手证明接口

重新取得并阅读了 arXiv:1805.02945 的原始 TeX。其 Theorem 2 证明先固定
\(0<\delta<1\)，在最终取 \(\delta=16/17\) 之前证明：

\[
S_1\ll_\varepsilon N^\varepsilon
\left(\frac{N^2}{M}\right)^{2/3}
\left(1+\frac{N^{\delta/3}}M\right)
\]

\[
f_4^{(2)}(M,N)
\ll_\varepsilon
N^\varepsilon N^{(12-4\delta)/5}M^{-8/5}.
\]

更直接地保留阈值 \(V\) 时，若 lifting 参数 \(v>V\)，则

\[
a_1=\frac{N+v}{M}\le\frac{4N}{M},\qquad
\frac{v}{Na_1}=\frac1{a_2}+\frac1{a_3}+\frac1{a_4}
\le\frac3{a_2},
\]

故

\[
a_2\le\frac{12N^2}{MV}.
\]

原证明的五因子乘积论证只使用这个上界，于是逐字给出

\[
\#\{v>V\text{ 的解}\}
\ll_\varepsilon
N^\varepsilon N^{12/5}M^{-8/5}V^{-4/5}.
\]

这是一遍直接的 \(V\)-参数重证，隐含常数不依赖 \(V\)，因此没有把随输入
变化的 \(\delta\) 塞入原论文的隐含常数。

原始来源哈希与报告完全一致：

- 2020 PDF：
  05517beb9268ed027fcd1d137984ecd3180e7d15f6d6225c9c49eef9828e62a7；
- 2020 source tar：
  f5fe9f772e69c28fab066ceb5bd0d48884c53f9bf6071646a91050d49a76a5e9；
- 2020 主 TeX：
  c565f04cf737c1442c5ed1d8a97631424eb13d8cf1393351920191fc2b55e381；
- 2021 PDF：
  6b664f5c68f7040cdb22cbc5fd3baa3ca3a041f36f9d6d86574403d1eaac2f33；
- 2021 主 TeX：
  90582585c128587c992df83c4e52c293c7f68a0384f7737fc12f391514df442f。

2021 Theorem 1 确实对全部正整数 \(M,N\) 给出

\[
f_4(M,N)\ll_\varepsilon N^\varepsilon
\min\{N^{3/2}M^{-3/4},N^{8/5}M^{-1}\},
\]

且其 Corollary 同时记录另两条完整 majorant；没有互素前提。

## 2. 统一四项 dyadic 界

在 \(V<v\le2V\) 壳上，Browning--Elsholtz 三项界与单剩余类点数
\(O(1+V/M)\) 给

\[
\mathcal S_V\ll_\varepsilon N^\varepsilon
\left(
N^{4/3}M^{-2/3}V^{-2/3}
+N^{4/3}M^{-5/3}V^{1/3}
\right).
\]

当 \(V\le M\) 时，这由 \(N^{4/3}M^{-2/3}\) 控制。当 \(V\ge M\)
时第二项控制直接界，记

\[
G=N^{4/3}M^{-5/3}V^{1/3},\qquad
H=N^{12/5}M^{-8/5}V^{-4/5}.
\]

权重 \(12/17,5/17\) 精确消去 \(V\)，并同时给出 \(N\)、\(M\) 指数
\(28/17,-28/17\)。因此

\[
f_4(M,N)\ll_\varepsilon N^\varepsilon
\left(N^{4/3}M^{-2/3}+(N/M)^{28/17}\right).
\]

对 \(O(\log N)\) 个壳求和只损失可吸收的 \(N^\varepsilon\)。不存在漏掉
跨越 \(V=M\) 的壳：该壳可归入 \(V\le M\) 的第一种估计。

改用另一条三项界时，直接项为
\(N^{6/5}M^{-8/5}V^{3/5}\)。权重 \(4/7,3/7\) 与同一 \(H\)
插值，得到

\[
N^{12/7}M^{-8/5},
\]

所以报告的替代完整界及临界指数 \(620/427\) 正确。

## 3. 四个已发表 majorant 与临界点

令四项输入的分子参数为 \(M=X^s\)、分母参数为 \(N\asymp X\)。各分支为

\[
\begin{array}{c|c}
\text{分支}&X\text{-指数}\\ \hline
A=N^{3/2}M^{-3/4}&3/2-3s/4\\
D=N^{8/5}M^{-1}&8/5-s\\
B=N^{4/3}M^{-2/3}&4/3-2s/3\\
C=N^{28/17}M^{-8/5}&28/17-8s/5\\
E=(N/M)^{5/3}&(5/3)(1-s)\\
R=(N/M)^{28/17}&(28/17)(1-s).
\end{array}
\]

在 \(s_0=10/61\) 处独立精确复算：

\[
\begin{array}{c|c}
A&84/61\\
D&438/305\\
B+C&1436/1037\\
B+E&85/61\\
B+R&84/61.
\end{array}
\]

因此报告没有把 \(C\) 的 \(M^{-8/5}\) 误写成新分支的
\(M^{-28/17}\)，也没有对和式 majorant 错用较小分支；\(B+C\)、
\(B+E\)、\(B+R\) 均正确取两项最大指数。

## 4. 五项剩余类加强

置

\[
X=n^2/m,\quad U=X^{10/61},\quad
\rho=\min\{u\ge1:u\equiv-n\pmod m\}.
\]

若存在 \(U<u\le4n\) 的同余点，令 \(\sigma\) 为第一个；否则
\(\sigma=\infty\)。步长 \(m\) 的积分比较正确给出

\[
\sum_{\substack{u\le U\\u\equiv-n\pmod m}}u^{-3/4}
\ll {\bf1}_{\rho\le U}\rho^{-3/4}+U^{1/4}/m,
\]

\[
\sum_{\substack{U<u\le4n\\u\equiv-n\pmod m}}u^{-28/17}
\ll \sigma^{-28/17}+U^{-11/17}/m,
\]

\[
\sum_{\substack{U<u\le4n\\u\equiv-n\pmod m}}u^{-2/3}
\ll \sigma^{-2/3}+n^{1/3}/m.
\]

定义覆盖了三个边界：模 \(m\) 的零剩余类以 \(\rho=m\) 表示；
\(\rho=U\) 属于小段；大段为空时 \(\sigma^{-\alpha}=0\)。

乘入四项界后，密度项和首点项的指数分别为

\[
X^{94/61}/m,\quad X^{3/2}m^{-5/6},\quad
X^{224/183},\quad X^{84/61}.
\]

其中 \(224/183<84/61\)。剩余密度项满足

\[
X^{3/2}m^{-5/6}\le X^{94/61}/m
\quad(m\le X^{15/61}),
\]

\[
X^{3/2}m^{-5/6}\le X^{84/61}
\quad(m\ge X^{9/61}).
\]

两范围重叠并覆盖全部 \(m\ge1\)，故最终式

\[
f_5(m,n)\ll_\varepsilon n^\varepsilon
\left(
{\bf1}_{\rho\le U}X^{3/2}\rho^{-3/4}
+X^{94/61}/m+X^{84/61}
\right)
\]

成立。\(m=1\) 时 \(\rho=1\)，所以它没有虚构统一指数改善。
\(m>5n\) 无解；其余 \(X<1\) 只留下有限小 \(n\) 参数，边界处理正确。

## 5. 两层优化与方法类最优性

对 \(m=1\)，内外壳 \(u\asymp X^s,v\asymp X^t\) 的三个审计指数为

\[
\begin{aligned}
L_{\rm BE}&=4/3-2s/3-2t/3+\max(0,t-s),\\
L_{\rm EP}&=6/5-3s/5-2t/5+\max(0,t-s),\\
H&=12/5-8s/5-4t/5.
\end{aligned}
\]

在 \((s,t)=(10/61,58/61)\)：

\[
A=L_{\rm BE}=H=84/61,\qquad L_{\rm EP}=92/61.
\]

任意固定 \(\delta\) 的两条决定项一增一减，唯一 minimax 点为
\(\delta=58/61\)。外层壳再贡献 \(10/61\)，得到 \(94/61\)。

独立端点和斜率检查确认上界包络：

- \(0\le s\le10/61\) 时为 \(3/2+s/4\)，最大 \(94/61\)；
- \(10/61\le s\le1/2\) 时，
  \(4/3+s/3\le3/2\)，而
  \(28/17-11s/17\le94/61\)。

若 \(m=X^r\)，外层单剩余类壳大小指数为 \(\max(0,s-r)\)，且
\(s\le(1+r)/2\)。同样的分段比较给出

\[
C_{\rm method}(r)\le\max(3/2,94/61-r).
\]

反向数值障碍分别由临界单元和 \((s,t)=(0,1/2)\) 的首剩余类单元实现，
转折点为 \(5/122\)。报告对整数可实现性的检查也正确：素数 \(n\) 的
临界外壳中 \(\gcd(u,n(n+u)/m)=1\)；内层写
\(v=uw-N\)，取 \((w,N)=1\) 即有 \(\gcd(v,Nw)=1\)，而这样的 \(w\)
仍有 \(X^{48/61-o(1)}\) 个。首点分支可取 \(n=mq-1\)，使 \(u=1\)。

这里“最优”严格解释为：只使用报告 4.1 节列出的完整 pointwise
majorant、明确的高低参数子类、单剩余类计数、约分/gcd 分层、正插值和
非负求和时，所得幂指数的最小包络。它不覆盖新的跨 \(u\) 平均抵消、
尾分母互异性定理或任何未列出的结构输入。报告多处明确说明它不是原问题
最优性，也不是函数的真实下界，措辞通过。

## 6. 证书与文件完整性

优化脚本在 nice 10、单核下重跑，输出与保存证书字节完全相同：

    PASS: certificate byte-identical

独立 Fraction 计算另行核对了所有分支、插值权重、吸收阈值、临界点和
\(r\)-分段包络。结果 JSON 与证书 JSON 均可解析，四份被审文件均为合法
UTF-8，控制字节扫描通过。

审计时 SHA-256：

- results/148.md:
  016c15522ad6d77385156fe54f357700491b38eee313c08a8c1769b89cd10070
- results/148.json:
  96923593b7fe798fbcacea530e8a6eb5c76555af1382e5b637be6211563a1d4f
- optimize_piecewise.py:
  c79e05c8a9e200d2e13f39eab44db39ce79e2dae9356dd6e27b9d4b5037e8e7d
- optimization_certificate.json:
  ce45d514cb9b2ae583fd3b02a6df757855bcb8fe4881632b329b4300731a1ced

最终边界：**PASS_INTERNAL 认证新四项界、剩余类敏感五项界及指定正
majorant calculus 的精确障碍；不认证原问题闭合、真实最优性、文献新颖性
或同行评审。**

一手来源：
[Elsholtz--Planitzer 2020](https://arxiv.org/abs/1805.02945)、
[Elsholtz--Planitzer 2021](https://arxiv.org/abs/2012.05984)。
