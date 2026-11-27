# Erdős 问题 301 中的剩余扩张与孤立半素数

## 摘要

设 \(f(N)\) 为 \(\{1,\ldots,N\}\) 的子集在不含任何满足
\[
 \frac1a=\frac1{b_1}+\cdots+\frac1{b_k}
\]
的两两不同整数时所能达到的最大基数。我们证明了如下相应的上下界：
\[
 \frac N2+\left(\frac16+o(1)\right)
 \frac{N\log\log N}{\log N}
 \leq f(N)\leq
 \left(\frac{17339219}{20976956}+o(1)\right)N.
\]
上界系数 \(0.826584133560\ldots\) 严格改进了可公开复现的预印本界 \(667/806\)。讨论帖中曾宣称一个更小的系数 \(319/390\)，但我们未找到公开证明或可重放的证书，因此不将该结果作为定理进行比较。我们的证明从 \(720\) 的非平凡因子的已知伸缩构造出发；该构造占据所有非零的 \((v_2\bmod5,v_3\bmod3,v_5\bmod2)\) 类，并迫使遗漏密度达到 \(139/806\)。在尚未使用的零类中，我们利用三个精确的两项单位分数恒等式构造了第二个逐点不交层。素数赋值解码保证所有几何副本以及所有具有正密度的伸缩副本均在顶点上互不相交，从而贡献 \(20123/20976956\) 的遗漏密度。另有一个包含 \(29\) 条边的有限截断本身已能给出严格改进。

对于下界，当 \(N/3<a\leq N/2\) 时，每个表示的右端均恰有两项，并且等价于
\((b-a)(c-a)=a^2\)。若 \(a=pq\)，其中素数 \(p>2q\)，则 \(a^2\) 的所有非中心因子均落在所需中心区间之外，因此即使允许使用 \([N]\) 中的全部整数，\(a\) 也不存在这样的表示。将由此得到的孤立半素数加入 \((N/2,N]\)，并利用一致素数定理和 Mertens 公式进行计数，即得到上述二阶项。猜想中的首项系数 \(1/2\) 仍是一个未解决问题。

\[
 \frac1a=\frac1{b_1}+\cdots+\frac1{b_k}.
\]

## 引言

\label{sec:introduction-301}

若对任意整数 \(k\geq1\)，均不存在两两不同的元素
\[
 a,b_1,\ldots,b_k\in A
\]
使得
\begin{equation}\label{eq:forbidden-301}
 \frac1a=\sum_{i=1}^k\frac1{b_i},
\end{equation}
则称有限集 \(A\) 为\emph{无单位分数关系集}。令 \(f(N)\) 表示
\([N]=\{1,\ldots,N\}\) 的无单位分数关系子集所能具有的最大基数。Erd{\H{o}}s 和 Graham 猜想
\[
 f(N)=\left(\frac12+o(1)\right)N
\]
\citep{erdosGraham1980}。取 \([N]\) 的上半部分即可得到下界，而与之匹配的上界仍是一个开放问题。当前维护的问题记录给出了上界系数 \(25/28\) 的一个初等证明梗概，并将其归于 Wouter van Doorn \citep{bloom301}。近期，Wang 给出了一个系数为 \(667/806\) 的可复现预印本构造 \citep{wang2026}。

倒数方程在拉姆齐理论中也有大量研究文献。Brown 和 R\"odl 研究了单位分数方程的单色解 \citep{brownRodl1991}，Croot 则证明了关于单位分数的 Erd\H{o}s--Graham 着色猜想 \citep{croot2003}。这些结果迫使构型出现在某个颜色类中；而本文的问题是寻找初始区间中避开所有此类构型的最大子集，因此这些结果并不能给出本文所考察的极值密度界。

我们从两个互补的方向改进了公开可复现的上下界。在上界方面，Wang 对 \(720\) 的 \(29\) 个非平凡因子所作的伸缩覆盖了素数 \(2,3,5\) 处模 \((5,3,2)\) 的每个非零赋值类，但不覆盖零类。我们在其逐点补集中放置了一个实质上不同的倒数构型。在下界方面，我们刻画了左侧分母位于 \(N/3\) 与 \(N/2\) 之间的所有可能表示。这揭示出一族不平衡半素数：即使右侧可以使用 \([N]\) 中的所有整数，它们仍不存在任何表示。

一篇日期为 2026 年 7 月 4 日的讨论帖宣布了更小的上界系数 \(319/390\) \citep{bloom301forum}。我们没有发现该声明附有公开证明或可重放证书。因此，我们将其标记为优先权和比较方面的风险，但不将其作为定理使用，也不将其作为下述结论的可复现基准。

\begin{theorem}[改进的上界]\label{thm:main-301}
当 \(N\to\infty\) 时，
\[
 f(N)\leq
 \left(\frac{17339219}{20976956}+o(1)\right)N
 =\left(0.826584133560\ldots+o(1)\right)N.
\]
\end{theorem}

由于
\begin{equation}\label{eq:strict-improvement-301}
 \frac{667}{806}-\frac{17339219}{20976956}
 =\frac{20123}{20976956}
 =0.000959290756\ldots>0,
\end{equation}
该上界改进在精确算术意义下是严格的。我们将三个二项单位分数恒等式扩展为互不相交的几何族，随后沿一个正密度赋值格对其进行伸缩。这些新的强制排除项全部位于继承的 \(720\) 层之外。

\begin{theorem}[二阶下界]\label{thm:lower-301}
当 \(N\to\infty\) 时，
\[
 f(N)\geq
 \frac N2+
 \left(\frac16+o(1)\right)
 \frac{N\log\log N}{\log N}.
\]
\end{theorem}

定理~\ref{thm:lower-301} 中的修正项趋于无穷的速度快于 \(N/\log N\)，因此相较于取上半区间的构造，它构成了严格的渐近改进。然而，该修正项仍为 \(o(N)\)，因而与猜想中的首项系数 \(1/2\) 完全相容。其证明仅使用素数定理以及 Mertens 关于素数倒数和的估计 \citep{montgomeryVaughan2007}。

上界构造中唯一的无限对象是一个正项收敛几何族。我们并不对可数多个密度误差项求和：首先对每个有限截断证明相应界，得到一个下密度不等式，然后才令截断规模增长。作为比较，一个完全有限的版本已经足以给出严格改进。

\begin{theorem}[有限上界证书]\label{thm:finite-301}
存在一个显式剩余层，由 \(87\) 个顶点上的 \(29\) 个三元组构成，使得
\[
 f(N)\leq
 \left(\frac{64374043}{77878944}+o(1)\right)N
 =\left(0.826591112997\ldots+o(1)\right)N.
\]
特别地，仅此有限构造就改进了 \(667/806\)。
\end{theorem}

第一层的独立集计算以及所有新的有理恒等式均附有精确且可复现的证书。两条主要证明链均经过彼此独立的内部对抗性审查。这些材料为候选定理提供了证据，但并不构成外部同行评议或证明助手验证。一项有限范围的检索未发现该二阶项更早的公开记录，但这并不能确立优先权。我们并不声称解决了该猜想，也不声称获得了全局最优构造。

\paragraph{文章结构。}
第~\ref{sec:high-band-301} 节和第~\ref{sec:semiprime-301} 节证明定理~\ref{thm:lower-301}。第~\ref{sec:dilation-301} 节给出上界部分所使用的互不相交伸缩原理。第~\ref{sec:first-layer-301} 节回顾 \(720\) 层，第~\ref{sec:identities-301} 节和第~\ref{sec:countable-301} 节构造并计数剩余层。第~\ref{sec:finite-301} 节证明有限版本。第~\ref{sec:evidence-301} 节记录可复现性与适用范围。

## high_band

\label{sec:high-band-301}

下界构造依赖于对左侧分母略小于 \(N/2\) 的表示的精确刻画。

\begin{lemma}[项数截断]\label{lem:term-truncation-301}
设 \(r\geq1\) 为整数。若 \(a>N/(r+1)\)，且
\[
 \frac1a=\sum_{i=1}^k\frac1{b_i},
 \qquad 1\leq b_i\leq N,
\]
则 \(k\leq r\)。
\end{lemma}

\begin{proof}
右侧每一项均至少为 \(1/N\)，因此
\[
 \frac1a\geq\frac{k}{N}.
\]
于是 \(k\leq N/a<r+1\)。由于 \(k\) 为整数，故 \(k\leq r\)。
\end{proof}

特别地，若 \(N/3<a\leq N/2\)，则每个合法表示的右侧至多包含两项。单项表示必然有 \(a=b_1\)，因此互异性条件排除了这种情形，只剩下 \(k=2\)。此外，在任意表示
\[
 \frac1a=\frac1b+\frac1c
\]
中，\(b\) 和 \(c\) 均大于 \(a\)：例如，若 \(b\leq a\)，则 \(1/b\geq1/a\)，再加上另一个正项后便不可能成立等式。

\begin{proposition}[中心区间平方因子判据]
\label{prop:central-divisor-301}
设 \(N/3<a\leq N/2\)。存在两两互异的
\(a,b,c\in[N]\) 满足
\[
 \frac1a=\frac1b+\frac1c
\]
当且仅当 \(a^2\) 存在一个因子 \(d\neq a\)，使得
\begin{equation}\label{eq:central-divisor-interval-301}
 \frac{a^2}{N-a}\leq d\leq N-a.
\end{equation}
对于每个这样的表示，\(b\) 和 \(c\) 均属于 \((N/2,N]\)。
\end{proposition}

\begin{proof}
直接展开可得
\begin{equation}\label{eq:square-factorization-301}
 \frac1a=\frac1b+\frac1c
 \quad\Longleftrightarrow\quad
 (b-a)(c-a)=a^2.
\end{equation}
由前述观察可知，两个因子均为正。令 \(d=b-a\)；则 \(d\mid a^2\)、\(b=a+d\)，且 \(c=a+a^2/d\)。两个不等式 \(b,c\leq N\) 恰好等价于
\[
 d\leq N-a,\qquad \frac{a^2}{d}\leq N-a,
\]
而这又等价于 \eqref{eq:central-divisor-interval-301}。此外，\(b=c\) 当且仅当 \(d=a\)。由此得到必要性。

反之，给定上述区间内的一个因子 \(d\neq a\)，定义
\[
 b=a+d,\qquad c=a+\frac{a^2}{d}.
\]
它们均为 \([N]\) 中的整数，均大于 \(a\)，彼此不同，并满足 \eqref{eq:square-factorization-301}。

最后还需确定右侧两个分母所在的区间。由于 \(a>N/3\)，有
\begin{equation}\label{eq:half-band-inequality-301}
 \frac{a^2}{N-a}>\frac N2-a;
\end{equation}
将两边乘以 \(N-a>0\) 后，该不等式等价于 \(3a>N\)。因此，\(d\) 的下界给出 \(a+d>N/2\)。而上界 \(d\leq N-a\) 给出 \(a^2/d\geq a^2/(N-a)>N/2-a\)，故 \(c\) 也满足同样的结论。
\end{proof}

同一恒等式还可导出熟知的互素参数化。

\begin{corollary}\label{cor:binary-parameterization-301}
在允许交换 \(b,c\) 的意义下，方程 \(1/a=1/b+1/c\) 的所有互异正整数解均唯一地具有如下形式：
\[
 a=tuv,\qquad
 b=tu(u+v),\qquad
 c=tv(u+v),
\]
其中 \(t\geq1\)、\(1\leq u<v\)，且 \((u,v)=1\)。
\end{corollary}

\begin{proof}
写成 \(b=gu,c=gv\)，其中 \((u,v)=1\) 且 \(u<v\)。该方程给出
\[
 a=\frac{guv}{u+v}.
\]
由于 \((u+v,uv)=1\)，其为整数当且仅当 \(g=t(u+v)\)，从而得到上述公式。其逆命题显然成立。
\end{proof}

命题~\ref{prop:central-divisor-301} 还指出了一个自然但尚未解决的上界研究方向：可以利用位于 \((N/3,N/2]\) 某个固定子区间内的 \(a\)，以及位于 \((N/2,N]\) 内的 \(b,c\)，构造一个线性三均匀超图。近完美匹配将给出一个有用的分摊不等式，但本文并未证明这样的匹配定理。下文仅使用该命题来验证显式给出的不可表示整数。

## semiprime_lower

\label{sec:semiprime-301}

对于一类简单的半素数族，命题~\ref{prop:central-divisor-301} 中的中心区间不含非中心因子。

\begin{lemma}[因子间隙]\label{lem:semiprime-gap-301}
设 \(a=pq\)，其中 \(p,q\) 为素数且 \(p>2q\)。对于每个满足 \(d\neq a\) 的因子 \(d\mid a^2\)，均有
\[
 d\leq\frac a2\qquad\text{或}\qquad d\geq2a.
\]
\end{lemma}

\begin{proof}
\(a^2=p^2q^2\) 的小于 \(a=pq\) 的因子必在下列各数之中：
\[
 1,\ q,\ q^2,\ p.
\]
此处，\(p/a=1/q\leq1/2\)，而 \(q^2/a=q/p<1/2\)。因此，每个严格小于 \(a\) 的因子至多为 \(a/2\)。在映射
\(d\mapsto a^2/d\) 下，因子两两配对，故每个严格大于 \(a\) 的因子至少为 \(2a\)。
\end{proof}

\begin{corollary}[孤立半素数]\label{cor:isolated-semiprime-301}
若 \(N/3<a\leq N/2\)，且 \(a=pq\)，其中素数 \(p>2q\)，则 \(a\) 不可能是任何合法表示
\eqref{eq:forbidden-301} 的左侧分母，即使右侧可以使用 \([N]\) 中的所有数亦然。
\end{corollary}

\begin{proof}
引理~\ref{lem:term-truncation-301} 表明右侧至多仅有两项，故命题~\ref{prop:central-divisor-301} 适用。由于 \(a>N/3\)，
\[
 \frac{a^2}{N-a}>\frac a2
 \quad\Longleftrightarrow\quad 3a>N,
\]
且同一不等式还给出 \(N-a<2a\)。因此，该因子区间严格位于 \(a/2\) 与 \(2a\) 之间。引理
\ref{lem:semiprime-gap-301} 表明，该区间内唯一可能的因子是已被排除的中心因子 \(a\)。
\end{proof}

定义
\begin{equation}\label{eq:semiprime-set-301}
 \mathcal S_N=
 \left\{pq:
 \begin{array}{l}
 q\leq N^{1/4},\quad p,q\ \text{为素数},\\[1mm]
 N/(3q)<p\leq N/(2q)
 \end{array}\right\}.
\end{equation}
对于所有充分大的 \(N\)，此处计数的每一对素数均满足
\[
 p>\frac{N^{3/4}}3>2N^{1/4}\geq2q.
\]
此外，\(p>q\)，故较小的素因子 \(q\) 唯一确定其所属的求和项，且不会重复计数任何乘积。\(\mathcal S_N\) 的每个元素均位于 \((N/3,N/2]\) 内，并由推论~\ref{cor:isolated-semiprime-301} 可知是孤立的。

\begin{lemma}[加权素数调和和]\label{lem:weighted-mertens-301}
当 \(N\to\infty\) 时，
\[
 \sum_{\substack{q\leq N^{1/4}\\q\text{ 为素数}}}
 \frac1{q\log(N/q)}
 \sim\frac{\log\log N}{\log N}.
\]
\end{lemma}

\begin{proof}
固定 \(0<\delta<1/4\)。素数的 Mertens 公式给出
\[
 \sum_{\substack{q\leq N^\delta\\q\text{ 为素数}}}\frac1q
 =\log\log N+O_\delta(1).
\]
在此范围内，
\[
 (1-\delta)\log N\leq\log(N/q)\leq\log N,
\]
故该范围的贡献为
\[
 (1+O(\delta)+o(1))\frac{\log\log N}{\log N}.
\]
在补充范围 \(N^\delta<q\leq N^{1/4}\) 上，素数倒数和为
\[
 \log\log(N^{1/4})-\log\log(N^\delta)+O(1)
 =O_\delta(1).
\]
由于 \(\log(N/q)\geq(3/4)\log N\)，补充范围的贡献为
\[
 O_\delta\left(\frac1{\log N}\right)
 =o\left(\frac{\log\log N}{\log N}\right).
\]
先令 \(N\to\infty\)，再令 \(\delta\downarrow0\)。
\end{proof}

\begin{proposition}\label{prop:semiprime-count-301}
该孤立集合满足
\[
 |\mathcal S_N|=
 \left(\frac16+o(1)\right)
 \frac{N\log\log N}{\log N}.
\]
\end{proposition}

\begin{proof}
素数定理对 \(q\leq N^{1/4}\) 一致地给出
\[
\begin{aligned}
 \pi\left(\frac{N}{2q}\right)
 -\pi\left(\frac{N}{3q}\right)
 &=
 \left(\frac16+o(1)\right)
 \frac{N}{q\log(N/q)}.
\end{aligned}
\]
一致性源于 \(N/q\geq N^{3/4}\)：素数定理中的相对误差在此范围内的所有自变量上一致趋于零。对所有素数 \(q\leq N^{1/4}\) 求和，恰好将 \(\mathcal S_N\) 的每个元素计数一次。引理~\ref{lem:weighted-mertens-301} 完成了计算。
\end{proof}

\begin{proof}[定理~\ref{thm:lower-301} 的证明]
取
\[
 A_N=\bigl((N/2,N]\cap\mathbb N\bigr)\cup\mathcal S_N.
\]
这两部分互不相交。若某个假定表示的左侧分母 \(a\) 位于上半区间，则在 \(r=1\) 时应用引理
\ref{lem:term-truncation-301} 可得 \(k\leq1\)，而单项等式违反互异性条件。若 \(a\in\mathcal S_N\)，则推论~\ref{cor:isolated-semiprime-301} 排除了这种表示，即使右侧分母可以任意取自 \([N]\) 亦然。因此，\(A_N\) 不含单位分数表示。最后，由命题~\ref{prop:semiprime-count-301}，
\[
 |A_N|=\frac N2+O(1)+|\mathcal S_N|
 =\frac N2+
 \left(\frac16+o(1)\right)
 \frac{N\log\log N}{\log N}.
\]
\end{proof}

## dilation_lemma

\label{sec:dilation-301}

我们采用如下计数原理：每个禁形均对应一个不同的被遗漏整数。该表述允许禁形族为可数族，但特意以安全的次序取极限。对于素数 \(p\)，\(v_p(n)\) 表示 \(n\) 的 \(p\)-进赋值；当集合 \(S\) 的自然密度存在时，以 \(\dens(S)\) 表示该密度。

\begin{lemma}[互不相交的倍乘]\label{lem:dilation-301}
设 \(\mathcal T\) 是由 \(\NN\) 的有限子集构成的有限或可数集合族。假设每个 \(T\in\mathcal T\) 均为禁形，即任何 unit-fraction-free 集合都不包含 \(T\)。令
\[
 q_T=\max T
\]
并假设 \(\sum_{T\in\mathcal T}q_T^{-1}<\infty\)。设
\(\mathcal M\subseteq\NN\) 的自然密度为 \(\rho\)。假设映射
\[
 (m,T,t)\longmapsto mt,\qquad
 m\in\mathcal M,\quad T\in\mathcal T,\quad t\in T,
\]
是单射。则
\[
 \liminf_{N\to\infty}
 \inf_{\substack{A\subseteq[N]\\
                  A\ {\rm unit\text{-}fraction\text{-}free}}}
 \frac{|[N]\setminus A|}{N}
 \geq \rho\sum_{T\in\mathcal T}\frac1{q_T}.
\]
\end{lemma}

\begin{proof}
首先固定一个有限子族 \(\mathcal F\subseteq\mathcal T\)。对于每个 \(T\in\mathcal F\) 以及每个
\[
 m\in\mathcal M\cap[1,N/q_T],
\]
完整倍乘 \(mT\) 均包含于 \([N]\) 中，并且仍为禁形。因此，\(A\) 至少遗漏 \(mT\) 的一个顶点。由单射性可知，所有这些倍乘在顶点上互不相交，因而相应的遗漏彼此不同。于是，对于每个容许的 \(A\subseteq[N]\)，均有
\[
 |[N]\setminus A|
 \geq\sum_{T\in\mathcal F}
 \#\bigl(\mathcal M\cap[1,N/q_T]\bigr)
 =\rho N\sum_{T\in\mathcal F}\frac1{q_T}+o_{\mathcal F}(N).
\]
误差项依赖于 \(\mathcal F\)，但不依赖于 \(A\)。两边除以 \(N\) 后，先对所有容许的 \(A\subseteq[N]\) 取下确界，再在固定 \(\mathcal F\) 的情况下取下极限。最后，令 \(\mathcal F\) 沿 \(\mathcal T\) 的一个有限穷竭序列递增。由于各求和项均非负，且最大元倒数级数收敛，遂得所述不等式。需要注意的是，此处并未对误差项 \(o_{\mathcal F}(N)\) 进行任何可数求和。
\end{proof}

我们只将该引理应用于三元组
\[
 T=(x,y,z),\qquad \frac1x=\frac1y+\frac1z,
\]
其中三个顶点互不相同。由取 \(k=2\) 时的
\eqref{eq:forbidden-301}，这样的三元组是禁形，其任意公共倍乘也同样是禁形。

我们还将反复使用如下初等局部密度公式
\begin{equation}\label{eq:valuation-density-301}
 \dens\{n:\vpad p(n)\equiv0\pmod r\}
 =\sum_{j\geq0}\left(\frac1{p^{rj}}-\frac1{p^{rj+1}}\right)
 =\frac{1-1/p}{1-p^{-r}}.
\end{equation}
对于有限多个互异素数，相应赋值条件的密度等于各局部密度之积。这一结论既可通过截断赋值尾项后的周期计数得到，也可由中国剩余定理推出；其中被舍弃的尾项可由收敛的几何级数控制。精确条件 \(\vpad p(n)=0\) 的密度为 \(1-1/p\)。

## first_layer

\label{sec:first-layer-301}

记 \(\Div(m)\) 为 \(m\) 的正因数集合。令
\[
 D_{720}=\Div(720)\setminus\{1\}
 =\{d_1<d_2<\cdots<d_{29}\}.
\]
由于 \(720=2^4 3^2 5\)，映射
\begin{equation}\label{eq:d720-residue-map-301}
 d\longmapsto
 \bigl(\vpad2(d),\vpad3(d),\vpad5(d)\bigr)
 \pmod{(5,3,2)}
\end{equation}
是从 \(D_{720}\) 到 \(29\) 个非零剩余类的双射。定义
\[
 \Mzero=\left\{m:
 \vpad2(m)\equiv0\pmod5,\ 
 \vpad3(m)\equiv0\pmod3,\ 
 \vpad5(m)\equiv0\pmod2\right\}.
\]
公式~\eqref{eq:valuation-density-301} 给出
\begin{equation}\label{eq:m0-density-301}
 \dens(\Mzero)
 =\frac{1/2}{1-2^{-5}}
  \frac{2/3}{1-3^{-3}}
  \frac{4/5}{1-5^{-2}}
 =\frac{120}{403}.
\end{equation}

该剩余映射还证明了分块 \(mD_{720}\)（\(m\in\Mzero\)）两两顶点不交。事实上，若 \(m_1d=m_2e\)，则将三个赋值分别模 \((5,3,2)\) 化简，由 \eqref{eq:d720-residue-map-301} 可得 \(d=e\)；约去后便有 \(m_1=m_2\)。每个此类分块中的每个点均对应一个非零剩余类。

为完整起见，下面精确陈述每个分块内使用的有限证书。在 \(D_{720}\) 上构造超图 \(\mathcal H\)，其边是满足下述条件且关于包含关系极小的子集 \(E\)：存在某个 \(a\in E\)，使得
\[
 \frac1a=\sum_{b\in E\setminus\{a\}}\frac1b.
\]
令 \(\alpha_j\) 为 \(\{d_1,\ldots,d_j\}\) 所诱导超图的独立数。精确枚举得到以下数据：
\[
\begin{array}{c|rrrrrrrrrrrrrrr}
j&1&2&3&4&5&6&7&8&9&10&11&12&13&14&15\\ \hline
d_j&2&3&4&5&6&8&9&10&12&15&16&18&20&24&30\\
\alpha_j&1&2&3&4&4&5&6&7&7&7&8&9&9&9&9
\end{array}
\]
\[
\begin{array}{c|rrrrrrrrrrrrrr}
j&16&17&18&19&20&21&22&23&24&25&26&27&28&29\\ \hline
d_j&36&40&45&48&60&72&80&90&120&144&180&240&360&720\\
\alpha_j&10&10&10&10&10&11&11&11&11&11&11&11&11&11 .
\end{array}
\]
该精确证书包含三项可独立检查的验证要求。第一，验证器将每个倒数关系乘以 \(720\)，以 \(720/d\) 为权重枚举相应的整数子集和，并删除所有非极小边；由此得到 \(3622\) 条真正的极小倒数关系边。第二，对于每个前缀，验证器将所列大小为 \(\alpha_j\) 的见证与全部诱导边逐一核对。第三，带缓存的递归判定搜索分别对包含和不包含某个选定顶点的情形进行分支，并穷尽地排除大小为 \(\alpha_j+1\) 的独立集。因此，在每个报告的等式
\(\alpha(\{d_1,\ldots,d_j\})=\alpha_j\) 中，见证证明了下界不等式，而失败的判定搜索证明了上界不等式。

自包含且仅使用标准库的复现命令为
\begin{quote}\small
\texttt{python3 supplement/result\_bundle/artifacts/verify\_720.py}.
\end{quote}
该命令报告 \texttt{minimal\_hyperedges=3622}、全部 \(29\) 个经认证的前缀值，以及以下精确的末尾输出：
\[
 \texttt{weighted\_sum=139/240},\quad
 \texttt{dilation\_density=120/403},\quad
 \texttt{forced\_omission\_density=139/806}.
\]
特别地，令 \(d_{30}=\infty\)，从而 \(1/d_{30}=0\)，该命令验证了精确恒等式
\begin{equation}\label{eq:720-weighted-certificate-301}
 \sum_{j=1}^{29}(j-\alpha_j)
 \left(\frac1{d_j}-\frac1{d_{j+1}}\right)
 =\frac{139}{240}.
\end{equation}

\begin{proposition}[第一层缺失]\label{prop:first-layer-301}
对所有无单位分数关系的 \(A\subseteq[N]\)，以下结论一致成立：在所示分块中，至少有
\[
 \left(\frac{139}{806}+o(1)\right)N
\]
个缺失点属于分块 \(mD_{720}\)（\(m\in\Mzero\)）的并集。
\end{proposition}

\begin{proof}
若
\[
 \frac{N}{d_{j+1}}<m\leq\frac{N}{d_j},
\]
则 \(mD_{720}\) 中恰有前 \(j\) 个顶点位于 \([N]\) 内。它们与 \(A\) 的交集在 \(\mathcal H\) 的相应前缀中构成独立集，因为缩放保持每个倒数恒等式。因此，其中至少有 \(j-\alpha_j\) 个顶点缺失。各分块逐点不交，故可以对 \(m\in\Mzero\) 的这些缺失数求和。在这有限多个区间中的每一个上使用密度 \eqref{eq:m0-density-301}，可得如下估计，其中误差与 \(A\) 无关：
\[
\begin{aligned}
 |[N]\setminus A|_{\rm first}
 &\geq \frac{120}{403}N
 \sum_{j=1}^{29}(j-\alpha_j)
 \left(\frac1{d_j}-\frac1{d_{j+1}}\right)+o(N)\\
 &=\frac{120}{403}\frac{139}{240}N+o(N)
 =\frac{139}{806}N+o(N),
\end{aligned}
\]
其中第二行使用了 \eqref{eq:720-weighted-certificate-301}。
\end{proof}

该命题是取自 \citet{wang2026} 的可复现 \(720\)-层输入。其互补的上界系数为
\(1-139/806=667/806\)。下文所需的新观察并非对同一盒子进行重新加权：由 \eqref{eq:d720-residue-map-301}，整个零类
\begin{equation}\label{eq:zero-residue-301}
 \mathcal U=\left\{n:
 (\vpad2(n),\vpad3(n),\vpad5(n))
 \equiv(0,0,0)\pmod{(5,3,2)}\right\}
\end{equation}
中的每个点均未被该层使用。

## residual_identities

\label{sec:identities-301}

初等等式
\[
 31+1=32,\qquad 7+25=32,\qquad 13+19=32
\]
给出如下精确的倒数恒等式：
\begin{equation}\label{eq:three-identities-301}
 \frac1{31}=\frac1{32}+\frac1{992},\qquad
 \frac1{175}=\frac1{224}+\frac1{800},\qquad
 \frac1{247}=\frac1{416}+\frac1{608}.
\end{equation}
每个恒等式中的三个分母均两两不同。定义以下三个三元组集合，其中，括号三元组前的标量乘以该三元组的每个顶点：
\[
 \Tzero=\{(31,32,992)\},
\]
\[
 \Tone=
 \left\{7^i31^j(175,224,800):
 i\geq0,\ j\in\{0,1\}\right\},
\]
以及
\begin{equation}\label{eq:t2-family-301}
 \Ttwo=
 \left\{25^a7^b13^c31^d(247,416,608):
 a,d\in\{0,1\},\ b,c\geq0\right\}.
\end{equation}
\(\mathcal T=\Tzero\cup\Tone\cup\Ttwo\) 中的每个三元组均为禁止三元组。

我们首先证明，即使在进行正密度伸缩之前，这些三元组中也没有任意两个共享顶点。六个整数
\[
 (32,25,7,13,19,31)
\]
两两互素，因此每个顶点在这一有序基下都具有唯一的宏指数向量。各向量及其参数如下：
\begin{equation}\label{eq:macro-vectors-301}
\begin{array}{c|c|c}
\text{族}&\text{角色}&
(e_{32},e_{25},e_7,e_{13},e_{19},e_{31})\\ \hline
\Tzero&31&(0,0,0,0,0,1)\\
&32&(1,0,0,0,0,0)\\
&992&(1,0,0,0,0,1)\\ \hline
\Tone&175&(0,1,i+1,0,0,j)\\
&224&(1,0,i+1,0,0,j)\\
&800&(1,1,i,0,0,j)\\ \hline
\Ttwo&247&(0,a,b,c+1,1,d)\\
&416&(1,a,b,c+1,0,d)\\
&608&(1,a,b,c,1,d).
\end{array}
\end{equation}
在每一族内部，该向量均可恢复角色及全部参数。每个 \(\Tone\)-顶点的 \(25\)-指数或 \(7\)-指数为正，而其 \(13\)-指数和 \(19\)-指数均为零。每个 \(\Ttwo\)-顶点的 \(13\)-指数或 \(19\)-指数为正。\(\Tzero\) 的三个顶点在这四个指数上均为零。因此，这些族也彼此不相交。

现定义第二层乘子集合
\begin{equation}\label{eq:m1-definition-301}
\begin{aligned}
 \Mone=\{m:\;&\vpad2(m)\equiv0\pmod {10},\
 \vpad3(m)\equiv0\pmod3,\
 \vpad5(m)\equiv0\pmod4,\\
 &\vpad7(m)=\vpad{13}(m)=0,\
 \vpad{19}(m)\equiv\vpad{31}(m)\equiv0\pmod2\}.
\end{aligned}
\end{equation}

\begin{proposition}[完全解码]\label{prop:decoding-301}
映射
\[
 (m,T,t)\longmapsto mt,\qquad
 m\in\Mone,\quad T\in\mathcal T,\quad t\in T,
\]
是单射。
\end{proposition}

\begin{proof}
假设 \(m_1t_1=m_2t_2\)。由这一共同乘积，剩余类
\[
 \vpad2\bmod10,\qquad \vpad5\bmod4,\qquad
 \vpad{19}\bmod2,\qquad \vpad{31}\bmod2
\]
分别恢复 \(t_1\) 和 \(t_2\) 的 \(32\)-指数、\(25\)-指数、\(19\)-指数和 \(31\)-指数：这些指数分别属于
\(\{0,1\},\{0,1\},\{0,1\},\{0,1\}\)，且 \(32=2^5\)、
\(25=5^2\)。由于每个 \(m\in\Mone\) 在 \(7\) 和 \(13\) 处的赋值都恰为零，因此在 \(7\) 和 \(13\) 处的精确赋值可恢复两个无界的宏指数。于是，\(t_1\) 和 \(t_2\) 在 \eqref{eq:macro-vectors-301} 中具有相同的完整向量。该表由此证明
\(t_1=t_2\)，其中包括族、角色和参数均相同。约去该公共因子后即得 \(m_1=m_2\)。
\end{proof}

此外，第二层与继承层之间也存在完全分离。\eqref{eq:macro-vectors-301} 中的每个宏顶点都满足
\[
 (\vpad2,\vpad3,\vpad5)\equiv(0,0,0)\pmod{(5,3,2)};
\]
乘以任意 \(m\in\Mone\) 后，该性质仍然成立。因此，每个第二层点都属于 \eqref{eq:zero-residue-301} 中的 \(\mathcal U\)，而每个第一层点都具有非零剩余类。这两层逐点不相交。

## countable_bound

\label{sec:countable-301}

由 \eqref{eq:valuation-density-301}，\(\Mone\) 的自然密度为
\begin{equation}\label{eq:m1-density-301}
\begin{aligned}
 \rho_1:=\dens(\Mone)
 ={}&
 \frac{1/2}{1-2^{-10}}
 \frac{2/3}{1-3^{-3}}
 \frac{4/5}{1-5^{-4}}
 \frac67\frac{12}{13}\\
 &\times
 \frac{18/19}{1-19^{-2}}
 \frac{30/31}{1-31^{-2}}
 =\frac{34200}{169169}.
\end{aligned}
\end{equation}
此处仅涉及有限多个素数。因此，这是通常意义下的自然密度，而非概率独立性假设。

对于三元组 \(T\)，记 \(q_T=\max T\)。这三个族的最大值倒数之和为
\begin{equation}\label{eq:s-sum-301}
\begin{aligned}
 S:=\sum_{T\in\mathcal T}\frac1{q_T}
 ={}&\frac1{992}\\
 &+\frac1{800}
 \left(\sum_{i\geq0}7^{-i}\right)
 \left(1+\frac1{31}\right)\\
 &+\frac1{608}
 \left(1+\frac1{25}\right)
 \left(\sum_{b\geq0}7^{-b}\right)
 \left(\sum_{c\geq0}13^{-c}\right)
 \left(1+\frac1{31}\right)\\
 ={}&\frac1{992}
 +\frac1{800}\frac76\frac{32}{31}
 +\frac1{608}\frac{26}{25}\frac76\frac{13}{12}\frac{32}{31}\\
 ={}&\frac{20123}{4240800}.
\end{aligned}
\end{equation}
例如，\(800\cdot7^i31^j\) 是相应 \(\Tone\) 三元组的最大值，而 \(608\cdot25^a7^b13^c31^d\) 是 \(\Ttwo\) 中相应三元组的最大值，这解释了该和式中的每一个因子。

\begin{proposition}[剩余遗漏]\label{prop:residual-omission-301}
对于所有单位分数自由集 \(A\subseteq[N]\)，零剩余类 \(\mathcal U\) 中遗漏点的数量一致地至少为
\[
 \left(\frac{20123}{20976956}+o(1)\right)N.
\]
\end{proposition}

\begin{proof}
由 \eqref{eq:three-identities-301}，\(\mathcal T\) 中的每个三元组都是禁用的。命题~\ref{prop:decoding-301} 给出了引理~\ref{lem:dilation-301} 所需的单射性，而 \eqref{eq:s-sum-301} 是一个收敛的最大值倒数和。因此，第二层遗漏集的下渐近密度至少为
\[
 \rho_1S
 =\frac{34200}{169169}\frac{20123}{4240800}
 =\frac{20123}{20976956}.
\]
根据命题~\ref{prop:decoding-301} 之后的跨层剩余类计算，所有计入的点均位于 \(\mathcal U\) 中。
\end{proof}

我们强调该命题背后的量词次序。首先固定 \(i,b,c\) 的上界，仅对由此得到的有限个三元组进行计数，并令 \(N\to\infty\)。这给出了一个误差和有限的下密度不等式。随后令这些上界趋于无穷。由 \eqref{eq:s-sum-301} 中正项级数的单调收敛性，即得到所示常数。在任何阶段都没有对可数多个非一致的 \(o(N)\) 项求和。

\begin{proof}[定理~\ref{thm:main-301} 的证明]
对于每个 \(N\)，选取一个满足 \(|A_N|=f(N)\) 的单位分数自由集 \(A_N\subseteq[N]\)。命题~\ref{prop:first-layer-301} 和命题~\ref{prop:residual-omission-301} 的一致形式分别给出非零剩余类中的遗漏密度下界 \(139/806\) 和零剩余类中的遗漏密度下界 \(20123/20976956\)。由于相应的整数集合两两不交，下密度可以相加：
\[
 \liminf_{N\to\infty}\frac{|[N]\setminus A_N|}{N}
 \geq
 \frac{139}{806}+\frac{20123}{20976956}
 =\frac{3637737}{20976956}.
\]
因此
\[
 \limsup_{N\to\infty}\frac{f(N)}{N}
 \leq
 1-\frac{3637737}{20976956}
 =\frac{17339219}{20976956}.
\]
这就证明了该定理。与 \(667/806\) 的严格比较由恒等式 \eqref{eq:strict-improvement-301} 精确给出。
\end{proof}

## finite_certificate

\label{sec:finite-301}

可数几何扩展使常数略微更优，但严格改进并不依赖于此。保留
\[
 \Tzero,
\]
将 \(\Tone\) 截断为
\[
 0\leq i\leq1,\qquad j\in\{0,1\},
\]
并将 \(\Ttwo\) 截断为
\[
 a,d\in\{0,1\},\qquad
 0\leq b\leq2,\qquad 0\leq c\leq1.
\]
共有
\[
 1+2\cdot2+2\cdot3\cdot2\cdot2=29
\]
个三元组。\eqref{eq:macro-vectors-301} 中的宏向量证明表明，它们的 \(87\) 个顶点互不相同。

将 \(\Mone\) 中的精确条件
\(\vpad7(m)=\vpad{13}(m)=0\) 替换为
\[
 \vpad7(m)\equiv\vpad{13}(m)\equiv0\pmod3
\]
并保持其余五个赋值条件不变。将所得集合记为
\(\mathcal M_{\rm fin}\)。在有限宏集合中，\(7\) 和
\(13\) 的指数均属于 \(\{0,1,2\}\)，因此它们模 \(3\) 的剩余类能够精确恢复这些指数。于是，命题~\ref{prop:decoding-301} 的证明在采用这两个有限周期时可以原封不动地适用。伸缩后的三元组仍然两两顶点不交，并且仍属于零
\((5,3,2)\)-类。

密度计算给出
\begin{equation}\label{eq:finite-density-301}
\begin{aligned}
 \rho_{\rm fin}
 ={}&
 \frac{1/2}{1-2^{-10}}
 \frac{2/3}{1-3^{-3}}
 \frac{4/5}{1-5^{-4}}
 \frac{6/7}{1-7^{-3}}
 \frac{12/13}{1-13^{-3}}\\
 &\times
 \frac{18/19}{1-19^{-2}}
 \frac{30/31}{1-31^{-2}}
 =\frac{1225}{6039}.
\end{aligned}
\end{equation}
有限倒数最大值之和为
\begin{equation}\label{eq:finite-sum-301}
\begin{aligned}
 S_{\rm fin}
 ={}&\frac1{992}
 +\frac1{800}\left(1+\frac17\right)
                    \left(1+\frac1{31}\right)\\
 &+\frac1{608}\left(1+\frac1{25}\right)
 \left(1+\frac17+\frac1{49}\right)
 \left(1+\frac1{13}\right)
 \left(1+\frac1{31}\right)
 =\frac{163}{34720}.
\end{aligned}
\end{equation}
引理~\ref{lem:dilation-301} 此时应用于有限族，迫使产生如下额外遗漏量：
\[
 \rho_{\rm fin}S_{\rm fin}
 =\frac{1225}{6039}\frac{163}{34720}
 =\frac{5705}{5990688}.
\]

\begin{proof}[定理~\ref{thm:finite-301} 的证明]
对每个 \(N\)，选取一个无单位分数的集合 \(A_N\subseteq[N]\)，使得
\(|A_N|=f(N)\)。将一致的有限层遗漏量与逐点不交的第一层遗漏量相加：
\[
 \liminf_{N\to\infty}\frac{|[N]\setminus A_N|}{N}
 \geq\frac{139}{806}+\frac{5705}{5990688}.
\]
用一减去该值并约分，得到
\[
 \limsup_{N\to\infty}\frac{f(N)}{N}
 \leq\frac{64374043}{77878944}.
\]
精确相减可验证
\[
 \frac{667}{806}-\frac{64374043}{77878944}>0,
\]
因此，仅凭有限证书即可得到严格改进。
\end{proof}

该定理可用作稳健性检验：它仅使用 \(29\) 条显式参数化的边、七个有限赋值条件以及通常的有限密度估计。定理~\ref{thm:main-301} 中更强的系数来自对同一清晰几何模式的穷尽。

## evidence_scope

\label{sec:evidence-301}

新证明由精确倒数恒等式、素数赋值解码和有理数密度运算构成。证据包包含一个仅使用标准库的验证器，可独立核验：
\begin{itemize}
 \item 全部 \(29\) 个有限三元组和全部 \(87\) 条顶点记录；
 \item 它们的两两不交性和零类剩余；
 \item \eqref{eq:m1-density-301}--\eqref{eq:finite-sum-301} 中的密度与倒数和；
 \item 两个最终有理常数，以及它们与 \(667/806\) 的严格比较。
\end{itemize}
论文内的完整证据包位于 \path{supplement/result_bundle/}，它与用于撰写本文的
41 文件 AMRA 结果包逐字节一致。精确重放说明见
\path{supplement/README_REPRODUCE.md}。投稿附件
\path{supplement/erdos301_computational_support.v1.zip} 的 SHA-256 摘要为
\nolinkurl{71b9b3739f63de49e2016e6a2a5401fb367ee0228b2f040a2f6f8078b7bec2eb}。

主要文件为
\begin{quote}\small
\path{supplement/result_bundle/artifacts/verify_joint_residual_certificate.py}
\quad 和\quad
\path{supplement/result_bundle/artifacts/joint_residual_certificate.json},
\end{quote}
其各自的 SHA-256 摘要为
\begin{quote}\footnotesize
\texttt{e74451556dbc3f9ad2a3780a2aa93ae9cb61bf85c4343c83b5306fa142dba1fe},

\texttt{d2577812b803a670ea6ea52fe5a4f83e21a5c112674c6574f974ec635623eb4b}.
\end{quote}

沿用的第一层计算可通过以下文件重放：
\begin{quote}\small
\path{supplement/result_bundle/artifacts/verify_720.py},
\end{quote}
其摘要为
\begin{quote}\footnotesize
\texttt{77479e2d1572ceefdb576446e47e3f2c2a19c09591ed394c15dca1d8761ee787}.
\end{quote}
该文件重构了 \(3622\) 条极小超边，核验了第~\ref{sec:first-layer-301} 节中的每个前缀独立数，并返回
\(139/240\)、\(120/403\) 和 \(139/806\)。另一个沿用的独立验证器
\path{supplement/result_bundle/artifacts/verify_fractional_dual.py} 的摘要为
\begin{quote}\footnotesize
\texttt{278dc9ae22b4647064e4f24d3e908370ec30862a1afab2cdf17044fed36aa495}
\end{quote}
并重放固定 \(720\)-盒上的精确对偶计算。新的上界并不需要这一对偶结果；它仅用于确认，新的改进来自不同的剩余层，而非对沿用的计算作了未加说明的更改。

下界证明是符号性的，不使用大规模计算。其第五轮报告和独立对抗性审查归档于
\begin{quote}\small
\path{supplement/result_bundle/artifacts/round5_result.md}
\quad 和\quad
\path{supplement/result_bundle/artifacts/round5_qa.md},
\end{quote}
其各自的 SHA-256 摘要为
\begin{quote}\footnotesize
\texttt{88a6d8d64301e004e9163fc216ee8041b8d3c9ad5e2875390c8edbff827ec22c},

\texttt{9e0c342ef9eff6d8d89acbb929c0cf0914e3da5279e8bd2db7df2f64d7ab1c5e}.
\end{quote}
最终的机器可读结果和 QA 记录的摘要为
\begin{quote}\footnotesize
\texttt{db1741882913a97c670b5b5764dcdad1810bb9191448cdfcae390f523ddf0823},

\texttt{2b3ab18a5dcee6390b22f4f451b39eec59a73c08c3c30398cb571813f3df169f}.
\end{quote}
第五轮的所有最终摘要（包括路线说明）均汇总于
\path{supplement/result_bundle/artifacts/artifact_hashes.json}。
该审查重新推导了项数截断、平方因子判据、半素数因子间隙、素数定理的一致性、加权 Mertens 和中的常数，以及最终的并集论证。对于定理~\ref{thm:lower-301}，审查返回 \texttt{PASS\_INTERNAL}。其结论明确排除了尚未证明的高区间匹配方案、文献优先权以及原始渐近猜想。

作为补充搜索，联合验证器穷举了 \(63\) 个非单位单项式
\[
 32^a25^b7^c13^d19^e31^f,\qquad
 (a,b,c,d,e,f)\in\{0,1\}^6\setminus\{0\}.
\]
验证器恰好找到 \(32\) 个形如
\(1/x=1/y+1/z\) 的三元组，随后通过精确动态规划核验每个顶点不交子族。该盒中的最佳匹配含有 \(11\) 条边，其倒数最大值权重为 \(14237/3298400\)；计算共访问 \(6229\) 个状态。这一结果仅对于所述 \(63\)-顶点盒、右侧含两项以及顶点不交匹配而言是完备的。它并非全局最优性定理，也不是定理~\ref{thm:main-301} 的输入。

问题来源目前将 Erd{\H{o}}s Problem 301 标记为开放问题，并将所记录的 \(25/28\) 上界系数归于 Wouter van Doorn \citep{bloom301}。比较值 \(667/806\) 来自作者上传的预印本 \citep{wang2026}，并不表示其已经同行评审发表。讨论帖中关于 \(319/390\) 的公告 \citep{bloom301forum} 被披露为一项优先权风险，但由于未找到公开证明或可重放的证书，故未将其纳入定理比较。针对上界常数、恒等式族和二阶下界项所作的有限范围检索未发现更早的公开证明，但此类检索无法确证优先权。两次仓库审查均返回 \texttt{PASS\_INTERNAL}；这表示在其指定的重新推导和证书重放中未发现错误，并不表示已获得外部专家验证、期刊评审或形式化证明助理验证。

ARA 证据门报告的主张—证据状态为
\(\texttt{supported}\)，形式化验证状态为
\(\texttt{not\_formally\_verified}\)。获准的主张为：
\begin{itemize}
  \item \texttt{erdos301-countable-joint-bound}: supported
  \item \texttt{erdos301-finite-joint-bound}: supported
  \item \texttt{erdos301-residual-dilation-injectivity}: supported
  \item \texttt{erdos301-binary-box-search}: supported
  \item \texttt{erdos301-second-order-lower-bound}: supported
  \item \texttt{erdos301-high-band-factor-criterion}: supported
\end{itemize}
证据包中的主张限制仍然构成证据边界的一部分；获准的自然语言证明或独立内部 QA 记录并非机器核验的证明，也不属于外部同行评审。

## 结论

\label{sec:conclusion-301}

我们改进了 Erd{\H{o}}s 问题 301 的上下界：
\[
 \frac N2+\left(\frac16+o(1)\right)
 \frac{N\log\log N}{\log N}
 \leq f(N)\leq
 \left(\frac{17339219}{20976956}+o(1)\right)N.
\]
这两个论证揭示了不同的算术结构。下界利用了如下事实：当 \(p>2q\) 时，\(p^2q^2\) 的平方根附近不存在非中心因子。上界则利用 \(720\) 的非平凡因子所留下的赋值—剩余类补集，在其中放置三个经几何扩展的倒数恒等式，并逐点解码所有伸缩。一个有限的 \(29\) 边版本便已能证明，其结果严格优于可公开复现的 \(667/806\) 构造。更小的系数 \(319/390\) 虽已公布，但我们的有界搜索未找到相应的公开证明或可复现证书，因此本文不对无条件的当前最佳结果作出任何断言。

这两项进展均未确定首项渐近行为。下界的修正项仍为 \(o(N)\)，而上界构造所迫使的总遗漏比例仅为
\[
 \frac{3637737}{20976956}=0.173415866439\ldots,
\]
远低于猜想中的 \(1/2\)。中心平方因子判据表明，可以研究高带二项表示之间的匹配，但所需的近完美匹配尚未得到证明，且半素数例外表明某种损失不可避免。在上界方面，当未使用的剩余类能够容纳新构型时，单个固定因子盒内的最优性并不构成全局障碍。要朝该猜想取得进一步进展，需要同时控制多个此类层次，或建立一种真正的多尺度分摊机制；本文不声称在这些更广泛的方向上达到了最优性。
