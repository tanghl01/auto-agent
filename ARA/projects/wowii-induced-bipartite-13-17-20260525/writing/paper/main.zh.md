# 重新审视两个关于诱导二分子图的 WOWII 直径界

## 摘要

本文重新审视两个关于最大诱导二分子图阶的 Written on the Wall II 下界。第一个是 WOWII 13 不等式
\[
  \operatorname{bip}(G)\ge \operatorname{diam}(G)+\max_v \alpha(G[N(v)])-1
\]
它对每个有限连通非平凡简单图都成立；我们给出一个以预先固定顶点为索引的见证构造。第二个是 WOWII 17 不等式
\[
  \operatorname{bip}(G)\ge \alpha(G)+\left\lceil \frac{\operatorname{diam}(G)}{3}\right\rceil .
\]
需要强调的是，本文并不把这两个命题表述为仍然开放的问题：WOWII 记录已经将相关条目标为已解决，其中 WOWII 17 明确记载了 Benny John 与 David Schindl 的独立证明。本文的贡献在于给出一个统一且精简的测地路证明，记录 WOWII 13 的定点见证构造，并提供一个公开 Lean package 对文中精确陈述进行形式化核对。

## 引言

具有受限结构的大型诱导子图衡量了在排除局部障碍之后仍保留了多少有序性。这里的目标结构是二分性。全文中，环境图均为有限、连通、非平凡简单图，其中“非平凡”指 \(G\) 至少有两个顶点；记号 \(G[S]\)、\(N(v)\) 和 \(\alpha(H)\) 在预备知识部分中已固定。我们记 \(\bip(G)\) 为诱导二分子图的最大阶，记 \(\diam(G)\) 为直径。

本文讨论的两个不等式出现在 DeLaVina 汇编的 Graffiti.pc 猜想清单 Written on the Wall II 中 \citep{DeLaVinaWOWII}；关于这一背景下的自动猜想生成，另见 \citet{DeLaVinaGraffitiPC,LarsonVanCleemput2016}。这两个条目不应被表述为当前仍开放的问题。WOWII 将相关的二分数下界列在已解决清单中：对应 WOWII 13 的条目标注为 “DeLaVina and Waller 2004”，DeLaVina 的历史性说明也写明同一局部独立数-直径界由 Waller 和作者证明 \citep{DeLaVinaWOWII,DeLaVinaHistory}。第一个界在本文记号下表述为
\[
  \bip(G)\ge \diam(G)+\max_{v\in V(G)} \alpha(G[N(v)])-1.
\]
第一个定理给出了这一界的一个自足定点证明路线。对于每个给定顶点 \(v\)，它构造出一个阶至少为
\[
  \diam(G)+\alpha(G[N(v)])-1
\]
的诱导二分子图。因此，全局的直径项与局部的邻域项可以在以所选顶点为索引的见证构造中结合。由于最大值版本立即推出每个固定 \(v\) 的数值不等式，这不应被理解为逻辑上更强的定理；重点是分离出一种从预先指定的局部邻域见证出发的构造性证明，然后再通过对 \(v\) 取最大值得到 WOWII 13 的记录形式。

第二个结果给出 WOWII 17 的一个简洁证明：
\[
  \bip(G)\ge \alpha(G)+\left\lceil\frac{\diam(G)}{3}\right\rceil .
\]
WOWII 条目明确记载，该不等式已由 Benny John 于 2005 年 12 月和 David Schindl 于 2006 年 1 月独立证明 \citep{DeLaVinaWOWII}。本文保留这一证明，是因为它与第一个界共享同一个测地路机制，并且足够简洁，适合形式化：它将一个固定的最大独立集与直径测地路上按规则间隔选取的顶点结合起来。对于位置 \((3j,3j+1)\) 处的每一对相邻顶点，至少有一个端点不属于所选独立集；而从不同配对中选出的顶点在测地路上彼此相距足够远，因此仍然两两不相邻。

之所以将这两个论证放在一起呈现，是因为它们使用了同一个初等的结构来源：直径测地路是无弦的。在猜想 13 中，将一条直径路径与 \(N(v)\) 的一个大独立子集作朴素并合可能失效，因为靠近附着点的顶点会产生同侧冲突。有用的结构事实是，所有此类冲突都局限在测地路上的一个距离为 2 的窗口内，因此这种损失可以得到统一控制。在猜想 17 中，同样的无弦测地路原理被更稀疏地使用：每经过三步路径选取一个顶点，从而使新增顶点彼此独立，并且与固定的独立集见证也保持独立。

这些定理应结合由定义本身已隐含的最接近的一般下界来理解。单独一条直径测地路就给出 \(\bip(G)\ge \diam(G)+1\)。对于任意顶点 \(v\)，若 \(A\subseteq N(v)\) 是独立集，则 \(\{v\}\cup A\) 上的诱导星图给出 \(\bip(G)\ge \alpha(G[N(v)])+1\)。一个最大独立集给出 \(\bip(G)\ge \alpha(G)\)。第一个定理表明，测地路见证与局部星图见证可以合并，而仅损失一个顶点；第二个定理则表明，可以通过从同一测地路来源中抽取一个受直径控制的贡献来扩张最大独立集。简单例子表明，这两个界在不同情形下各有信息量：路径使直径项占主导，星图强调局部邻域项，而具有大独立集但直径适中的图则更有利于猜想 17 的估计。

本文还记录了一个与此处所证明定理陈述相对应的 Lean 伴随工件。更准确地说，下文引用的公开 package 对 WOWII 13 不等式及其证明中使用的定点见证形式进行了 type-check，并在相同的有限、连通、非平凡简单图假设下对 WOWII 17 不等式进行了 type-check。该形式化被用作这些精确陈述的可复现支持性证据，而不是对书面证明的替代，也不是对 WOWII 所记录早期人工证明的优先性主张。

## 相关工作

导出路径、导出树、导出森林以及导出二分子图是有限图论中的经典对象；参见 \citet{diestel2017graph,bondy2008graph,west2001introduction,harary1969graph}。在本文语境下，相关的动机来源并非一般教材中的陈述，而是由 DeLaVina 编纂的 Graffiti.pc 猜想清单 Written on the Wall II \citep{DeLaVinaWOWII}；在该清单中，WOWII 13 和 17 分别要求给出最大导出二分子图的阶关于直径以及局部邻域独立数、全局独立数的下界。这些条目在来源记录中已经是已解决状态：WOWII 将局部独立数-直径界归于 DeLaVina 和 Waller，DeLaVina 的历史说明也确认该界由 Waller 和作者证明，而 WOWII 17 被归于 John 和 Schindl 的独立证明 \citep{DeLaVinaWOWII,DeLaVinaHistory}。下文引用的公开 Lean 支持包以本文所用记号形式化了这些目标陈述 \citep{chainstartFormalProof}。因此，本文的新意主张是有限的：提供统一的精简证明、记录第一个界的显式定点见证构造，并给出与文中陈述完全对应的机器可核查伴随工件。

最接近的一般性下界是由这些猜想中出现的两个参数所给出的初等见证。首先，若 \(P\) 是一条直径测地路径，则 \(P\) 是导出的，从而也是二分的，因此有
\[
  \bip(G)\ge \diam(G)+1.
\]
其次，对任意顶点 \(v\)，若 \(A\subseteq N(v)\) 是独立集且满足 \(|A|=\alpha(G[N(v)])\)，则由 \(\{v\}\cup A\) 上的导出星得到
\[
  \bip(G)\ge \alpha(G[N(v)])+1.
\]
第三，任意独立集本身就是一个导出二分子图，因此
\[
  \bip(G)\ge \alpha(G).
\]
这些下界刻画了 WOWII 两个猜想中出现的三个要素，但每次只涉及其中一个参数。

由这些基线论证并不能立即得到如下形式的任何加性组合：
\[
  \diam(G)+\alpha(G[N(v)])-1
\]
或
\[
  \alpha(G)+\left\lceil \frac{\diam(G)}{3}\right\rceil .
\]
一条直径测地路径未必能与一个大的独立邻域良性互动：所选邻域中的顶点可能会向该路径在附着点附近的顶点连边，因此这两个见证的朴素并集未必仍然是导出的或二分的。类似地，一个最大独立集可能占据一条固定测地路径上的许多顶点，因此不能简单地将整条路径附加到一个 \(\alpha(G)\)-见证上。本文的展示说明：对于所述下界而言，这些障碍可以通过很小的局部选择加以控制。对于 WOWII 13，测地路径与给定独立邻域之间的所有冲突都局限于一个有界的距离二窗口内；对于 WOWII 17，则可以在一个固定最大独立集之外选取沿路径规则间隔的顶点。从这个意义上说，这些结果是标准见证的组合原理，而不是其中任一见证单独推出的结果。

本文还遵循了近期将简洁的组合论论证与机器校验的 Lean 成果配对的做法 \citep{deMoura2021lean,mathlib2020}。在这里，形式化工作的作用是确定与 WOWII 界对应的有限图定义和定理陈述的精确表述；它补充数学证明的展开，而非取而代之。

## 预备知识

\noindent
本文中的所有图均为有限、简单、连通且非平凡的，其中“非平凡”指至少含有两个顶点。对于图 \(G\)，记 \(V(G)\) 为其顶点集，记 \(G[S]\) 为由顶点集 \(S\subseteq V(G)\) 在 \(G\) 中诱导的子图，记 \(N(v)\) 为顶点 \(v\) 的开邻域。我们用 \(\alpha(H)\) 表示图 \(H\) 的独立数，即 \(H\) 中张成诱导无边子图的顶点集的最大基数。测地路是指长度等于其两个端点之间距离的简单路径。

\begin{definition}
对于图 \(G\)，令 \(\bip(G)\) 表示满足 \(G[S]\) 为二分图的顶点集 \(S\subseteq V(G)\) 的最大基数。对于顶点 \(v\in V(G)\)，令 \(\ell(v)=\alpha(G[N(v)])\)。
\end{definition}

\begin{theorem}[WOWII 13 的定点见证形式]\label{thm:conj13}
若 \(G\) 是一个有限、连通、非平凡简单图，则
\[
  \bip(G)\ge \diam(G)+\max_{v\in V(G)}\ell(v)-1.
\]
等价地，对每个顶点 \(v\)，都有
\[
  \bip(G)\ge \diam(G)+\ell(v)-1.
\]
\end{theorem}

\begin{theorem}[WOWII 17]\label{thm:conj17}
若 \(G\) 是一个有限、连通、非平凡简单图，则
\[
  \bip(G)\ge \alpha(G)+\left\lceil\frac{\diam(G)}{3}\right\rceil .
\]
\end{theorem}

## 证明

\begin{proof}
固定 \(v\)，并令 \(A\subseteq N(v)\) 为独立集，满足 \(|A|=\ell(v)\)。设
\(P=p_0,\ldots,p_D\) 为一条直径测地路径，因此 \(D=\diam(G)\)。由于 \(P\)
是测地路径，它必为诱导路径：若 \(p_i p_j\in E(G)\) 且 \(i+1<j\)，则子路径
\(p_i,p_{i+1},\ldots,p_j\) 可以被缩短，这与测地性矛盾。

定义
\[
  Q=\{p_i:\dist(v,p_i)\le 2\}.
\]
\Cref{fig:diameter-window} 以示意方式展示了该构造。直径测地路径
\(P=p_0,\ldots,p_D\) 是水平路径。粉色和红色顶点标示短窗口 \(Q\)，两个红色端点是
\(T\subseteq Q\) 中的补偿顶点，绿色顶点是 \(Q\) 之外被保留的路径顶点。蓝色顶点是独立邻居集
\(A\subseteq N(v)\)，黄色顶点是 \(v\)。因此，该图准确地可视化了下文所使用的集合
\[
  S=(V(P)\setminus Q)\cup A\cup\{v\}\cup T.
\]
将 \(Q\) 单独分离出来的关键在于，它是直径路径中唯一可能与 \(v\) 或 \(A\) 发生相互作用的部分；在该窗口之外，路径顶点可以被保留而不会产生冲突。

\begin{figure}[H]
  \centering
  \includegraphics[width=\linewidth]{figures/diameter_window_construction.png}
  \caption{见证集
  \(S=(V(P)\setminus Q)\cup A\cup\{v\}\cup T\) 的示意图。路径
  \(P=p_0,\ldots,p_D\) 是一条直径测地路径，因此 \(D=\diam(G)\)。粉色和红色
  顶点构成距离二窗口 \(Q\)，红色端点是 \(T\) 中的补偿顶点，绿色顶点是
  \(Q\) 之外被保留的路径顶点，蓝色顶点构成独立集
  \(A\subseteq N(v)\)。}
  \label{fig:diameter-window}
\end{figure}

若 \(p_i,p_j\in Q\)，则
\[
  |i-j|=\dist(p_i,p_j)\le \dist(p_i,v)+\dist(v,p_j)\le 4,
\]
因为 \(P\) 中从 \(p_i\) 到 \(p_j\) 的子路径是测地路径。因此，\(Q\) 中所对应下标的跨度至多为四，从而 \(|Q|\le 5\)。
我们并不需要 \(Q\) 本身是连续的。此外，若 \(a\in A\) 且
\(a p_i\in E(G)\)，则沿步行 \(v-a-p_i\) 有 \(\dist(v,p_i)\le 2\)，故
\(p_i\in Q\)。因此，与 \(A\) 中某个顶点相邻的每个路径顶点都位于 \(Q\) 中。

接下来定义 \(T\subseteq Q\)。

若 \(|Q|\le 3\)，令 \(T=\varnothing\)。

若 \(|Q|=4\)，取 \(T=\{x\}\)，其中 \(x\in Q\) 满足 \(\dist(v,x)=2\)。
这样的顶点必然存在。确实，若 \(Q\) 中每个顶点到 \(v\) 的距离都至多为 \(1\)，则它们都属于
\(N(v)\cup\{v\}\)。设 \(p_i,p_j\in Q\) 分别具有最小和最大的下标。由于
\(Q\) 含有四个不同的路径顶点，故 \(j-i\ge 3\)，从而沿测地路径 \(P\) 有
\(\dist(p_i,p_j)=j-i\ge 3\)。另一方面，\(\dist(p_i,p_j)\le 2\)：若两个端点都不是
\(v\)，则它们都位于 \(N(v)\) 中，且 \(p_i-v-p_j\) 是一条长度为 \(2\) 的路径；若其中一个端点是
\(v\)，则距离为 \(1\)；若两个端点都是 \(v\)，则它们就不是不同的顶点。这一矛盾说明
\(Q\) 中某个顶点到 \(v\) 的距离恰为 \(2\)。

若 \(|Q|=5\)，则跨度界意味着这五个下标恰为五个连续整数，记为
\(r,r+1,r+2,r+3,r+4\)。令
\(T=\{p_r,p_{r+4}\}\)。这两个被选顶点到 \(v\) 的距离都恰为 \(2\)。它们属于
\(Q\)，因此各自到 \(v\) 的距离都至多为 \(2\)。若
\(\dist(v,p_r)\le 1\) 且 \(\dist(v,p_{r+4})\le 1\)，则由与上面相同的论证可得
\(\dist(p_r,p_{r+4})\le 2\)，然而沿测地路径 \(P\) 有
\(\dist(p_r,p_{r+4})=4\)，不可能。因此，\(p_r,p_{r+4}\) 中至少有一个到
\(v\) 的距离为 \(2\)。将同样的论证应用于一对 \(p_r,p_{r+3}\)，可得
\(\dist(v,p_r)\neq 1\)；将其应用于 \(p_{r+1},p_{r+4}\)，可得
\(\dist(v,p_{r+4})\neq 1\)。由于这两个顶点都位于 \(Q\) 中，唯一剩下的可能性就是
\(\dist(v,p_r)=\dist(v,p_{r+4})=2\)。

无论哪种情况，都有
\[
  |T|=\max(0,|Q|-3),
\]
且 \(T\) 中每个顶点到 \(v\) 的距离都恰为 \(2\)。令
\[
  S=(V(P)\setminus Q)\cup A\cup\{v\}\cup T.
\]
则
\[
  |S|=(D+1-|Q|)+|A|+1+|T|\ge D+|A|-1.
\]
这些集合在计数所关心的地方两两不交：\(A\cap (V(P)\setminus Q)=\varnothing\)，因为
\(A\subseteq N(v)\subseteq Q\)；并且 \(T\cap (A\cup\{v\})=\varnothing\)，因为
\(T\) 中每个顶点到 \(v\) 的距离都恰为 \(2\)。

剩下要证明的是 \(G[S]\) 是二分图。将 \(v\) 和 \(T\) 中每个顶点染为颜色 \(0\)，将
\(A\) 中每个顶点染为颜色 \(1\)。考虑 \(P\) 在
\((V(P)\setminus Q)\cup T\) 上诱导的子图。由于 \(P\) 是诱导路径，该子图是若干条路径的不交并。其每个连通分支至多包含 \(T\) 中一个顶点。当 \(|T|\le 1\) 时这显然成立。当 \(|T|=2\) 时，我们处于 \(|Q|=5\) 的情形，此时
\(T=\{p_r,p_{r+4}\}\)，且 \(p_{r+1},p_{r+2},p_{r+3}\in Q\setminus T\)。因此，所选顶点
\(p_r\) 和 \(p_{r+4}\) 在路径 \(P\) 上被三个删除的顶点隔开，所以任何路径分支都不可能同时包含它们二者。

现在对每个被选中的路径分支沿路径交替染色；若该分支含有 \(T\) 中唯一的顶点，则从该顶点赋颜色 \(0\) 开始，否则任选该分支的一个二分划分。于是，所选路径子图内部的每条边都连接异色顶点。

其余边也不会产生同色端点。\(A\) 内部没有边，因为 \(A\) 是独立集。\(v\) 与
\(A\) 之间的每条边都连接颜色 \(0\) 与颜色 \(1\)。由 \(Q\) 的定义，\(v\) 在
\(V(P)\setminus Q\) 中没有邻点；并且它在 \(T\) 中也没有邻点，因为 \(T\) 中每个顶点到 \(v\) 的距离都恰为 \(2\)。\(A\) 中任何顶点都不与
\(V(P)\setminus Q\) 中的顶点相邻，因为任何这样的邻点都必位于 \(Q\) 中。\(A\) 到
\(T\) 的任意边也都连接颜色 \(1\) 与颜色 \(0\)。因此，\(G[S]\) 是二分图，从而它是一个阶至少为
\(D+|A|-1=D+\ell(v)-1\) 的诱导二分子图，命题得证。
\end{proof}

\[
  S=(V(P)\setminus Q)\cup A\cup\{v\}\cup T
\]

## WOWII 17 的证明

我们现在证明 \Cref{thm:conj17}。该论证只使用最短路的无弦性质。

\begin{lemma}\label{lem:no-chord}
设 \(P=v_0v_1\cdots v_D\) 是图 \(G\) 中的一条测地路。若 \(0\le i<j\le D\) 且 \(i+1<j\)，则 \(v_i\) 不与 \(v_j\) 相邻。
\end{lemma}

\begin{proof}
如果 \(v_i v_j\) 是一条边，那么将子路 \(v_i v_{i+1}\cdots v_j\) 替换为单条边 \(v_iv_j\)，就会得到一条从 \(v_0\) 到 \(v_D\) 的、比 \(P\) 更短的步行。将该步行中的重复顶点删去后，会得到一条比 \(P\) 更短的路径，这与 \(P\) 是测地路相矛盾。
\end{proof}

\begin{lemma}\label{lem:selection}
设 \(I\) 是 \(G\) 中的一个独立集，且设 \(P=v_0v_1\cdots v_D\) 是一条测地路。令
\[
  k=\left\lceil\frac{D}{3}\right\rceil .
\]
则存在一个独立集 \(S\subseteq V(P)\setminus I\)，使得 \(|S|=k\)。
\end{lemma}

\begin{proof}
若 \(D=0\)，则 \(k=0\)，取 \(S=\varnothing\) 即可。现设 \(D>0\)。对于每个满足 \(0\le j<k\) 的整数 \(j\)，路径上的两个位置 \(3j\) 和 \(3j+1\) 都存在。顶点 \(v_{3j}\) 与 \(v_{3j+1}\) 相邻，因此独立集 \(I\) 不可能同时包含二者。从这对端点中选取一个不在 \(I\) 中的顶点，记为 \(s_j\)。

\begin{figure}[t]
  \centering
  \includegraphics[width=\linewidth]{figures/diameter_pair_selection.pdf}
  \caption{对于 Conjecture 17，从每一对相邻顶点 \((v_{3j},v_{3j+1})\) 中选取一个不属于固定独立集的顶点。不同选择之间至少隔着一个未被使用的路径顶点，因此由测地路的无弦性质可知，它们两两不相邻。}
  \label{fig:diameter-pair-selection}
\end{figure}

令 \(S=\{s_j:0\le j<k\}\)。这些选择彼此不同，因为它们位于互不相交的路径位置块中。若 \(i<j\)，则来自第 \(i\) 对的一个选择，其下标至多为 \(3i+1\)；而来自第 \(j\) 对的一个选择，其下标至少为 \(3j\)。后者下标至少比前者大 2，因此由 \Cref{lem:no-chord} 可知，这两个被选中的顶点不相邻。故 \(S\) 是独立集，与 \(I\) 不交，且其基数为 \(k\)。
\end{proof}

\begin{proof}[Proof of \Cref{thm:conj17}]
设 \(I\) 是 \(G\) 的一个最大独立集，因此 \(|I|=\alpha(G)\)。选取顶点 \(x,y\) 使得 \(\dist(x,y)=\diam(G)\)，并令
\[
  P=v_0v_1\cdots v_D
\]
为一条从 \(x\) 到 \(y\) 的测地路。于是 \(D=\diam(G)\)。由 \Cref{lem:selection}，存在独立集 \(S\subseteq V(P)\setminus I\)，使得
\[
  |S|=\left\lceil\frac{D}{3}\right\rceil
  =\left\lceil\frac{\diam(G)}{3}\right\rceil .
\]
集合 \(I\) 与 \(S\) 不交，且二者都是独立集。因此，\(G[I\cup S]\) 是二分图，其二分划分为 \((I,S)\)。于是
\[
  \bip(G)\ge |I\cup S|
  =\alpha(G)+\left\lceil\frac{\diam(G)}{3}\right\rceil ,
\]
即得所需结论。
\end{proof}

## Lean 形式化

这些定理是确定性证明，因此并未使用统计实验作为相关主张的证据。相关的形式化证据是公开支持包的 Lean 成功构建。该证据说明所述形式化声明能在记录的 Lean 环境中 elaboration 成功；它不是相对于 WOWII 所记录早期证明的优先性主张。在该支持包中，手稿中的 WOWII~13 不等式被形式化为 \path{SimpleGraph.conjecture13}，而论文中证明的定点见证形式被形式化为
\begin{quote}\footnotesize
\path{SimpleGraph.diam_add_indepNeighborsCard_sub_one_le_largestInducedBipartiteSubgraphSize}.
\end{quote}
手稿中的 WOWII~17 不等式则由以下声明形式化：
\begin{quote}\footnotesize
\path{WrittenOnTheWallII.GraphConjecture17.conjecture17_nat_bound}、
\path{WrittenOnTheWallII.GraphConjecture17.conjecture17_real_bound} 和
\path{WrittenOnTheWallII.GraphConjecture17.conjecture17}.
\end{quote}
这些声明旨在与手稿中的图论约定保持一致：有限、连通、非平凡简单图，并且在所述界中出现相同的开邻域和独立数相关量。

公开支持包托管于
\begin{quote}\footnotesize
\url{https://github.com/chainstart/formal_proof/tree/46972388bacc4d816a01fc27fc29c236d01e607e/wowii_induced_bipartite_13_17}
\end{quote}
其中记录了 Lean 工具链 \path{leanprover/lean4:v4.26.0}、形式化证明仓库提交 \path{46972388bacc4d816a01fc27fc29c236d01e607e}，以及用于固定 mathlib 的 Lake manifest。在该记录环境下，本地命令
\begin{quote}\footnotesize
\path{lake build}
\end{quote}
已成功完成。附件还通过 \path{lake env lean AxiomAudit.lean} 对八个引用声明运行了签名和公理审计；保存的输出只包含 \path{propext}、\path{Classical.choice} 与 \path{Quot.sound}。

对诸如 \texttt{sorry}、\texttt{admit}、\texttt{axiom}、\texttt{constant} 和 \texttt{opaque} 等标记进行的仓库扫描，以及在 Conjecture~13 构造开发过程中较早使用的有限图回归计算，都仅属于辅助性的规范检查。它们并不是 \Cref{thm:conj13} 或 \Cref{thm:conj17} 的数学证据的一部分；相关证据是在记录环境中对所述 Lean 声明的成功 elaboration。

## 尖锐性与进一步方向

这两个结果应当被理解为关于基本见证的组合原则，而不是关于极值图的分类。它们并不确定 \(\bip(G)\)，并不刻画何时取等，也不声称在每一个参数区间内都是尖锐的。它们的局限性同时也是其优势：由于证明只使用测地路径、一个独立邻域以及一个最大独立集，因此证明保持了稳健性并且易于形式化，但也因此忽略了可能产生大得多的二分诱导子图的额外全局结构。

一些基本图族同时展示了这些界的适用范围与局限。对于路径，\(\Cref{thm:conj13}\) 是精确的：若 \(G=P_n\)，则 \(\diam(G)=n-1\) 且 \(\max_v \ell(v)=2\)，因此该定理给出 \(\bip(G)\ge n\)；这时恰为等号，因为 \(P_n\) 本身已经是二分图。对于星图 \(K_{1,m}\)，同一定理仍然是精确的，因为 \(\diam(G)=2\) 且中心点满足 \(\ell(v)=m\)，从而得到 \(\bip(G)\ge m+1=|V(G)|\)。相较之下，在诸如 \(K_{m,m}\) 这样的稠密二分图上，这两个定理都只能给出 \(m+1\)，而 \(\bip(G)=2m\)；此处的问题不在于所选见证之间存在局部不相容性，而在于这些见证只能捕捉到一个从整体上看原本就是二分图的图中的一小部分。

因此，这两个定理在不同情形下各具信息价值。当长测地路径与大的独立邻域同时出现时，\(\Cref{thm:conj13}\) 最为有力，因为它只损失一个顶点便将路径见证与星形见证合并起来。\(\Cref{thm:conj17}\) 则更适用于这样的图：其中 \(\alpha(G)\) 是更稳定的参数，同时仍可从一条直径测地路径中提取出规则间隔的顶点。完全图很好地说明了这种对比：对于 \(K_n\)，\(\Cref{thm:conj17}\) 给出 \(\bip(G)\ge 2\)，这是精确的，而 \(\Cref{thm:conj13}\) 只能给出平凡下界 \(1\)。反过来，在类路径图或类星图上，\(\Cref{thm:conj13}\) 基本上与整个图相匹配，而 \(\Cref{thm:conj17}\) 通常较弱。

作为比较基线，这一对照澄清了本文有限的新意。仅基于路径的证明不会产生 \(\ell(v)\) 项，而仅基于星形的证明则不会产生直径项。\(\Cref{thm:conj13}\) 表明，这两类见证在只付出一个顶点代价后便可以合并，而且该构造可从每个预先给定的顶点 \(v\) 出发，然后再对 \(v\) 取最大值。对于 \(\Cref{thm:conj17}\)，基线 \(\bip(G)\ge\alpha(G)\) 通过从一条直径测地路径中提取额外顶点而得到加强，同时又不扰动固定的独立集；这应被理解为对 WOWII 已记录证明结果的精简展示。在这两种情形中，概念上的关键都是局部测地障碍：对于 WOWII 13，冲突被限制在一个有界的路径窗口内；对于 WOWII 17，按间隔选取的顶点对会自动保持独立。这也解释了为何仅凭当前论证本身并不期待得到统一的取等分类：这些证明旨在验证一个显式的二分诱导见证，而不是对构造此类子图的所有全局方式进行优化。

主要的可复现性关切在于代码可用性：Lean source、manifest、toolchain 以及自然语言证明提纲均已归档于公开的 support repository 中 \citep{chainstartFormalProof}。本文有意引用该公开 artifact，而非私有的 build paths。
