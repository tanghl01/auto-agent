# “墙上所书 II”猜想 141 的循环域上限形式之证明

## 摘要

由 Graffiti.pc 生成的 Written on the Wall II Conjecture 141 预测：在连通图中，最大诱导树的阶存在一个关于围长与局部独立性的下界。我们证明了这一预测的循环域上取整形式：若 $G$ 是包含一个圈的有限简单连通图，$\tree(G)$ 表示 $G$ 的一个诱导树所含顶点数的最大值，且 $\ell(v)=\alpha(G[N(v)])$，则
\[
  \tree(G)\ge \ceil{\frac{\girth(G)}{2}}-1+\max_{v\in V(G)}\ell(v).
\]
证明是初等的。邻域中的一个最大独立集给出一棵诱导星，从而解决围长较小的情形；当围长较大时，各邻域均为独立集，而一类基于生成树距离的论证构造出一条长路，其与一个最大邻域的并诱导出一棵满足所需阶数的树。与之配套的 Lean 形式化工作在如下约定下，形式化了同一上取整不等式的一个依赖约定的全连通扩张：无圈图的围长取零，且 $\mathbb N$ 中的减法采用截断定义。

## 引言

Written on the Wall II 猜想 141 由 Graffiti.pc 生成，提出了这样一个问题：每个包含圈的有限简单连通图，是否都满足一个关于其最大诱导树阶数的下界，该下界由 girth 和 local independence 给出 \citep{DeLaVinaWOWII,DeLaVinaGraffitiPC,LarsonVanCleemput2016}。在全文中，我们记
\[
  \tree(G)=\max\{|X|: G[X]\text{ is a tree}\}
\]
为有限简单图 $G$ 的 \emph{tree number}。对任意顶点 $v$，令 $N(v)$ 表示其开邻域，并定义
\[
  \ell(v)=\alpha(G[N(v)]),
\]
即由 $v$ 的邻居诱导的子图的独立数。因此，$\ell(v)$ 是顶点 $v$ 处的 local independence number。它等于以 $v$ 为中心的诱导星中叶子数可能达到的最大值；相应的星的阶为 $\ell(v)+1$。

本文所证明的数学结果，正是原始 WOWII 条目所建议的 cyclic-domain ceiling 形式。

\begin{theorem}\label{thm:main}
设 $G$ 是一个至少包含一个圈的有限简单连通图。则
\[
  \tree(G)\ge \ceil{\frac{\girth(G)}{2}}-1+\max_{v\in V(G)}\ell(v).
\]
\end{theorem}

下面的说明厘清了原始猜想、上述定理以及相应形式化定理之间的关系。

\begin{remark}\label{rem:three-statements}
应当区分三个彼此紧密相关的表述。原始 WOWII 陈述适用于包含圈的有限简单连通图，因此 $\girth(G)$ 具有通常的“最短圈长度”含义，并断言
\[
  \tree(G)\ge \frac{1}{2}\girth(G)-1+\max_{v\in V(G)}\ell(v)
\]
\citep{DeLaVinaWOWII}。在该 cyclic domain 上，这与
\[
  \tree(G)\ge \ceil{\frac{\girth(G)}{2}}-1+\max_{v\in V(G)}\ell(v)
\]
是等价的，因为 $\tree(G)$ 与 $\max_v\ell(v)$ 都是整数。与之配套的 Lean 定理则按照上述约定表述于所有有限简单连通图之上，因此它是对循环情形定理的扩展，而不仅仅是重述。因此，本文在图论上的贡献恰是 \cref{thm:main} 的 cyclic ceiling 陈述，而形式化产物则提供了一个依赖约定的“全连通”扩展。
\end{remark}

在此所追溯的 Graffiti.pc 来源脉络中，猜想 141 先前的状态虽然范围有限，但相当清楚。WOWII 列表将其列为一个猜想 \citep{DeLaVinaWOWII}；West 关于 Graffiti.pc 诱导子图问题的综述记录了相邻的一些猜想性下界，而未给出其解决结果 \citep{WestGraffitiPC}；当前上游的 \texttt{FormalConjectures} 条目则只记录了较弱的 floor-version 替代表述
\[
  \tree(G)\ge \left\lfloor \frac{\girth(G)}{2}\right\rfloor -1+\max_{v\in V(G)}\ell(v)
\]
并附有一个 proof placeholder \citep{FormalConjectures141}。这就是支撑本文当前优先性主张的文献核查范围：在上述被引的 WOWII/Graffiti 来源以及当前的 \texttt{FormalConjectures} 记录中，我们未发现 cyclic-domain ceiling 陈述的证明，也未发现任何迹象表明该猜想已在这些来源中被解决。因此，本文所证明的定理应理解为在该有文献记录的来源谱系内解决了该猜想，而不应被理解为建立在对所有后来出现的相关诱导树不等式都进行了穷尽性检索这一主张之上。

猜想 141 属于 Graffiti.pc 中一小类关于诱导无环子图的不等式，它们将局部邻域信息与全局距离或圈参数结合起来 \citep{DeLaVinaWOWII,WestGraffitiPC}。在同一份 Written on the Wall II 列表中，相邻的一些下界将 bipartite number 和 forest number 与 $\max_v \ell(v)$ 及 diameter 联系起来，而猜想 140 给出了基本的 star 下界 $\tree(G)\ge 1+\max_v \ell(v)$。从数学上看，猜想 141 的独特之处在于，它要求构造这些局部证据的一个 connected induced-tree 类比：在某个顶点处取得尽可能多叶子的一个星，必须在不产生诱导圈的前提下，沿一条受 girth 控制的路径加以延伸。该定理揭示了一种具体机制：仅利用 girth 作为全局障碍，就可以将一个单顶点证据提升为一个更大的诱导树。

证明是结构性的，并且只使用初等图论。一个邻域中的极大独立集给出一个诱导星，这已经足以处理小 girth 的情形。在其余情形中，图的 girth 至少为五，因此每个邻域都是独立的，$\ell(v)$ 也就成为 $v$ 的度数。从一个使 $\ell(v)$ 最大的顶点出发，生成树中的一个 eccentricity bound 给出一条长度为 $\ceil{\girth(G)/2}-1$ 的路径，而 girth 的排除条件进一步排除了该路径上的弦、所选邻域内部的边，以及这两个部分之间的交叉边。因此，所得诱导子图就是一个满足所需阶数的树。

\[
  \tree(G)\ge \ceil{\frac{\girth(G)}{2}}-1+\max_{v\in V(G)}\ell(v),
\]

## 相关工作

Graffiti 和 Graffiti.pc 项目一直是图论问题的富有成效的来源。Graffiti.pc 由 DeLaVina 开发，作为 Graffiti 的后继项目，生成了图不变量之间的不等式，并将其汇编和注释于 Written on the Wall II \citep{DeLaVinaGraffitiPC,LarsonVanCleemput2016}。在此处以及全文中，$\tree(G)$ 表示图 $G$ 的诱导树的最大阶，$\ell(v)=\alpha(G[N(v)])$ 表示顶点 $v$ 处的局部独立数。在 WOWII 列表中，Conjecture 141 涉及包含圈的有限简单连通图，并询问是否总有
\[
  \tree(G)\ge \frac{1}{2}\girth(G)-1+\max_{v\in V(G)}\ell(v)
\]
成立 \citep{DeLaVinaWOWII}。在 WOWII 列表本身以及 West 的 Graffiti.pc 注记中，这一式子均作为一个开放不等式出现 \citep{DeLaVinaWOWII,WestGraffitiPC}。因此，支撑本文新颖性主张的文献核查范围也作了相应限定：在这些原始来源以及下文综述的关于诱导树与诱导森林的论文中，我们未发现 Conjecture 141 的证明，未发现其可归约为某个既有定理，也未发现有文献将大围长情形单独识别出来。由此，本文所作主张是有意保持狭义的。该不等式在所引 WOWII/Graffiti 来源中是开放的，在本节综述的来源中也未得到解决；并且在这一经核查的语料范围内，本文定理为其等价的含圈定义域上取上整形式提供了有文献记录的解决。这并不意味着对所有后来出现的相关诱导树不等式都作出穷尽性的书目学主张。尽管如此，一个特例仍可由相邻的诱导星界 $\tree(G)\ge 1+\max_v \ell(v)$ 立即推出，因为当 $\girth(G)\in\{3,4\}$ 时，有 $\ceil{\girth(G)/2}-1=1$ \citep{DeLaVinaWOWII,WestGraffitiPC}。因此，Conjecture 141 的实质性内容位于 $\girth(G)\ge 5$ 的情形；在该范围内，问题在于：由独立邻域给出的局部证据，是否总能在保持连通性的同时，进一步延伸出一条长度约为围长一半的诱导路径。本文证明的定理恰好解决了这一剩余情形，从而也解决了完整的含圈定义域猜想。其意义也因此是明确而具体的：它给出了一个单邻域不变量与全局圈参数之间的精确加法关系，并表明这种相互作用受一个具体的局部到整体构造所支配，而非仅由环境阶数所决定。

更广义的诱导树问题早于 Graffiti.pc。Erd\H{o}s、Saks 和 S\'os 开启了对诱导树最大阶的系统研究，并将其与密度、独立数等经典图参数联系起来 \citep{ErdosSaksSos1986}。后续工作往往试图在全局稀疏性或禁团假设下，给出关于环境阶 $n$ 的下界。Fox、Loh 和 Sudakov 证明，每个有 $n$ 个顶点的连通无三角形图都包含一个阶至少为 $\sqrt n$ 的诱导树；更一般地，他们还在连通 $K_r$-free 图中得到了对数级下界 \citep{FoxLohSudakov2009}；Pfender 则证明，连通无三角形图的每个指定顶点都属于一个阶至少为 $\lceil(1+\sqrt{8n-7})/2\rceil$ 的诱导树 \citep{Pfender2010}。这些结果说明，为寻找较大的诱导树，无三角形和大围长情形是自然的研究场域；但其结论是全局性的，并且由 $n$ 驱动，而非局部性的。Conjecture 141 所处的位置不同：它要求一个与图阶无关的精确下界，而该下界取决于围长与最大独立邻域的加法组合。上述全局下界并不蕴含这样的结论：在完全二部图中，正确的下界由较大部的大小控制，而不是由 $\sqrt n$ 控制；而在长圈中，围长项贡献了一个 $n$ 阶的量，这一点仅靠局部参数是无法察觉的。

另一条平行的研究路线考察诱导森林，在那里连通性条件被去除。Alon、Mubayi 和 Thomas 在稀疏图中证明了普遍下界，而 Hoppen 和 Wormald 则分析了大围长正则图中的诱导森林 \citep{AlonMubayiThomas2001,HoppenWormald2008}。Rautenbach 在最大度为 $3$ 的连通仙人掌图以及连通三次图中，建立了本质上最优的诱导树下界 \citep{Rautenbach2007}。综合来看，这些论文表明，度限制、局部稀疏性和围长是迫使出现大无圈诱导子图的标准工具。与这些极值性研究方案相比，本文的贡献更为狭窄，但就其自身目标而言更为尖锐：它给出了一个独立于环境阶 $n$ 的参数特定不等式，并且在完全图和完全二部图等标准小围长族上是紧的。从这个意义上说，本文作为更广泛渐近存在性定理的一个精确的局部围长补充，嵌入于诱导树文献之中。

## 方法

本文中的所有图均为有限简单图。对任意 $X\subseteq V(G)$，记 $G[X]$ 为由 $X$ 诱导的子图。若 $X$ 中任意两个顶点都不相邻，则称 $X$ 为独立集。当图中存在圈时，围长 $\girth(G)$ 定义为最短圈的长度。因此，下文中所有涉及围长的陈述都默认适用于包含圈的图。

全文采用如下记号。树数 $\tree(G)$ 表示 $G$ 中诱导树的最大阶，即
\[
  \tree(G)=\max\{|X|: G[X]\text{ is a tree}\}.
\]
对任意 $v\in V(G)$，$v$ 处的局部独立数定义为
\[
  \ell(v)=\alpha(G[N(v)]).
\]
最大局部独立数记为
\[
  L(G)=\max_{v\in V(G)}\ell(v).
\]

\begin{lemma}\label{lem:star}
对图 $G$ 的任意顶点 $v$，都有
\[
  \ell(v)+1\le \tree(G).
\]
\end{lemma}

\begin{proof}
设 $S\subseteq N(v)$ 是 $G[N(v)]$ 中一个大小为 $\ell(v)$ 的独立集。则 $G[S\cup\{v\}]$ 是一个以 $v$ 为中心的星，因此是一个包含 $\ell(v)+1$ 个顶点的树。故 $\tree(G)\ge \ell(v)+1$。
\end{proof}

\begin{lemma}\label{lem:neighborhood-independent}
若 $\girth(G)\ge 4$，则对每个 $v\in V(G)$，$N(v)$ 都是独立集。
\end{lemma}

\begin{proof}
若 $v$ 的两个不同邻点 $x,y$ 相邻，则 $vxyv$ 构成一个三角形，这与 $\girth(G)\ge 4$ 矛盾。
\end{proof}

下一个引理是连通性和围长以实质方式进入论证的唯一位置。最好将其理解为：在一棵生成树中，一个给定顶点到其余部分的距离有一个下界；\cref{fig:c141-path-star} 左图说明了如果每个顶点都离根过近将会导致的矛盾。

\begin{figure}[t]
  \centering
  \includegraphics[width=\linewidth]{figures/girth_path_and_induced_tree.pdf}
  \caption{证明中的两个结构步骤。左：若每个顶点到 \(v\) 的距离都不超过 \(r-1\)，则一条非树边
  \(xy\) 连同生成树中连接 \(x\) 与 \(y\) 的路径，将产生一个长度小于围长的圈。右：一旦找到一条长度为 \(r\) 的路径 \(P\)，
  则 \(N(v)\cup V(P)\) 诱导出一棵树，因为任何额外的禁用边同样会产生一个短圈。}
  \label{fig:c141-path-star}
\end{figure}

\begin{lemma}\label{lem:long-path}
设 $G$ 是一个包含圈的有限连通图，$T$ 是 $G$ 的一棵生成树，并固定 $v\in V(G)$。令
\[
  r=\ceil{\frac{\girth(G)}{2}}-1.
\]
若 $r\ge 2$，则 $T$ 中存在某个顶点，其在 $T$ 中到 $v$ 的距离至少为 $r$。等价地，$T$ 中包含一条从 $v$ 出发、长度至少为 $r$ 的路径。
\end{lemma}

\begin{proof}
反设 $T$ 的每个顶点在 $T$ 中到 $v$ 的距离都至多为 $r-1$。由于 $G$ 包含圈，$G$ 中存在一条不属于 $T$ 的边 $xy$。$T$ 中连接 $x$ 与 $y$ 的唯一 $x$-$y$ 路径与边 $xy$ 一起在 $G$ 中构成一个圈。其长度为
\[
  \dist_T(x,y)+1
  \le \dist_T(x,v)+\dist_T(v,y)+1
  \le (r-1)+(r-1)+1
  =2r-1.
\]
由于
\[
  2r-1=2\ceil{\frac{\girth(G)}{2}}-3\le \girth(G)-2<\girth(G),
\]
这与围长的定义矛盾。
\end{proof}

\begin{lemma}[路径-星构造]\label{lem:path-star}
设 $G$ 是一个包含圈的有限简单图，记 $g=\girth(G)$，并设 $r\ge 2$ 满足 $r+2<g$。设 $P=(v=x_0,x_1,\ldots,x_r)$ 是 $G$ 中的一条路径，且 $N(v)$ 是独立集。令
\[
  X=N(v)\cup V(P).
\]
则 $G[X]$ 是一棵包含 $|N(v)|+r$ 个顶点的诱导树。
\end{lemma}

\begin{proof}
首先确定该路径与邻域的交。显然 $x_1\in N(v)\cap V(P)$。若对某个 $i\ge 2$ 有 $x_i\in N(v)$，则路径 $v=x_0,x_1,\ldots,x_i$ 与边 $x_iv$ 一起构成一个长度为 $i+1\le r+1<g$ 的圈，矛盾。因此
\[
  N(v)\cap V(P)=\{x_1\},
\]
从而 $|X|=|N(v)|+|V(P)|-1=|N(v)|+r$。

接下来验证不会出现额外的诱导边。这些边恰好对应于 \cref{fig:c141-path-star} 右图中的禁用虚线边。除路径边外，$V(P)$ 内不存在两端都落在其中的边：若 $x_ix_j$ 是一条边且 $j\ge i+2$，则子路径 $x_i,x_{i+1},\ldots,x_j$ 与 $x_ix_j$ 一起构成一个长度为 $j-i+1\le r+1<g$ 的圈。由独立性假设，$N(v)$ 内也不存在两端都落在其中的边。最后，取任意 $u\in N(v)\setminus\{x_1\}$。由于 $N(v)$ 是独立集，顶点 $u$ 不与 $x_1$ 相邻；若对某个 $i\ge 2$，$u$ 与 $x_i$ 相邻，则路径 $v=x_0,x_1,\ldots,x_i$ 连同边 $uv$ 和 $ux_i$ 将构成一个长度为 $i+2\le r+2<g$ 的圈。因此，$N(v)\setminus\{x_1\}$ 中的每个顶点在 $G[X]$ 中仅与 $v$ 相邻。

因此，$G[X]$ 由路径 $P$ 以及附着在 $v$ 上的若干叶子组成，如 \cref{fig:c141-path-star} 所示。它是连通且无圈的，因而是一棵诱导树。
\end{proof}

\subsection{主定理的证明}

现证明 \cref{thm:main}。设 $G$ 是一个包含圈的有限简单连通图，记 $g=\girth(G)$。令
\[
  r=\ceil{\frac{g}{2}}-1.
\]
若 $r\le 1$，则将 \cref{lem:star} 应用于达到 $L(G)$ 的顶点可得
\[
  \tree(G)\ge L(G)+1\ge L(G)+r,
\]
这就是所需的下界。

以下均假设 $r\ge 2$。此时 $g\ge 5$，且
\[
  2r-1=2\ceil{\frac{g}{2}}-3\le g-2<g,\qquad
  r+1=\ceil{\frac{g}{2}}<g,\qquad
  r+2=\ceil{\frac{g}{2}}+1<g.
\]
这些不等式恰好是 \cref{lem:long-path} 中生成树阻碍论证以及 \cref{lem:path-star} 中诱导路径-星构造所需要的条件。

由 \cref{lem:neighborhood-independent}，每个邻域都是独立集，因此对每个顶点 $v$ 都有
\[
  \ell(v)=|N(v)|.
\]
取顶点 $v$ 使得 $|N(v)|=L(G)$。令 $T$ 为 $G$ 的一棵生成树。由 \cref{lem:long-path}，$T$ 中存在某个顶点，其在 $T$ 中到 $v$ 的距离至少为 $r$，故 $T$ 中包含一条从 $v$ 出发、长度至少为 $r$ 的路径。设
\[
  P=(v=x_0,x_1,\ldots,x_r)
\]
是这样一条路径的长度为 $r$ 的初始段，并定义
\[
  X=N(v)\cup V(P).
\]
由 \cref{lem:path-star}，$G[X]$ 是一棵包含 $|N(v)|+r$ 个顶点的诱导树。因此
\[
  \tree(G)\ge |X|=|N(v)|+r=L(G)+\ceil{\frac{g}{2}}-1,
\]
从而定理得证。

\[
  \ell(v)=|N(v)|
\]

## 讨论

正如 \cref{rem:three-statements} 所精确说明的，本文所证明的定理是 Written on the Wall II Conjecture 141 的 cyclic-domain ceiling 表述，并且在含有圈的图上与原始来源中的措辞等价。该证明同时解释了该界的形式。若某个顶点满足 $\ell(v)=L(G)$，则可得到一个阶为 $L(G)+1$ 的 induced star；如果该星图尚未达到目标阶数，则必有 $r=\ceil{\girth(G)/2}-1\ge 2$，从而 $\girth(G)\ge 5$。在这一情形下，每个邻域都是独立的，因此 $\ell(v)=\deg(v)$，并且由 spanning-tree distance obstruction 可构造出一条长度为 $r$ 的路径，其起点为满足 $\ell(v)=L(G)$ 的顶点 $v$。随后，girth 不等式恰好排除了所有可能破坏 inducedness 的边：路径上的 chords、$N(v)$ 内部的边，以及从 $N(v)\setminus\{x_1\}$ 中顶点回连到该路径的边。因此，所需的 induced tree 可通过将一条由 girth 强制出现的路径附接到一个最大独立邻域上得到，而 ceiling 的出现则是因为 induced tree 的阶必须是整数。

该界在一些基本的小 girth 图族上是 sharp 的。对于完全图 $K_n$（$n\ge 3$），有 $\girth(K_n)=3$、$L(K_n)=1$，以及 $\tree(K_n)=2$，因此取到等号。对于完全二部图 $K_{a,b}$（$a,b\ge 2$），有 $\girth(K_{a,b})=4$ 且 $L(K_{a,b})=\max\{a,b\}$。任一在 $K_{a,b}$ 中使用两个部分中各至少两个顶点的 induced tree 都包含一个 induced $4$-cycle，因此最大的 induced trees 都是 stars，其阶为 $\max\{a,b\}+1$，这再次与定理一致。该不等式在大 girth 情形下一般并不紧：对于圈图 $C_m$（$m\ge 5$），$L(C_m)=2$ 且 $\tree(C_m)=m-1$，而定理仅给出 $\ceil{m/2}+1$。

一个配套的 Lean formalization 已公开发布于 \url{https://github.com/chainstart/formal_proof/tree/main/wowii_conjecture141_induced_tree}。确切的 revision、file path、theorem name 以及 build command 记录在下文的 reproducibility section 中。用人类可读的方式表述，这个经认证的 Lean theorem 断言：对于每个有限的非平凡类型 $\alpha$，以及定义在 $\alpha$ 上的每个 connected simple graph $G$，
\[
  \tree(G)\ge \ceil{\frac{\girth(G)}{2}}-1+\max_{v\in V(G)}\ell(v),
\]
其中采用 Lean 的约定：acyclic connected graphs 满足 $\girth(G)=0$，并且自然数中的减法是 truncated 的。将该定理限制到含有圈的图上，便恰好恢复了本文证明的 cyclic statement；而对于 acyclic connected graphs，它则特化为 star bound $\tree(G)\ge \max_{v\in V(G)}\ell(v)$。实质性的形式化证据，是在公开仓库中以固定的 toolchain 和 Mathlib dependency 成功完成的 Lean build。相比之下，下文所引的上游 \texttt{FormalConjectures} 条目记录的是一个较弱的 floor-version surrogate，且仅含 proof placeholder \citep{FormalConjectures141}；并且该 floor version 只有在 $\girth(G)$ 为偶数时才与 WOWII statement 一致。

论文侧与形式化对象之间的对应关系是直接的：\texttt{largestInducedTreeSize G} 是形式化中的 tree number，\texttt{indepNeighborsCard G v} 是顶点 $v$ 处邻域诱导子图的 independence number，\texttt{Finset.univ.sup} 表示在有限顶点类型上取最大值，而 \texttt{(G.girth + 1) / 2} 则是 $\ceil{\girth(G)/2}$ 的自然数表达式。形式化假设 \texttt{Fintype}、\texttt{DecidableEq} 和 \texttt{Nontrivial} 记录了 finiteness 及常规的 type-theoretic side conditions；其数学上的假设则是 connectedness。

这些区分也标示了所获认证结果的边界。本文证明的是 cyclic ceiling theorem；Lean artifact 认证的是其依赖约定的 all-connected extension；而 reproducibility section 中描述的辅助 source scan 并不能替代 kernel verification。关于等号成立情形、extremal constructions，或其他 induced connected subgraph parameters 的类似 sharp additive bounds 等问题，仍然超出这篇 short note 的范围。

## 结论

我们证明了 Written on the Wall II 猜想 141 在包含环的有限简单连通图上的 cyclic-domain ceiling 形式。该论证在一个公共顶点处提炼出两个基本要素：一个极大独立邻域，以及当该邻域本身不足以达到 girth 贡献时，一条其长度由 girth 所强制决定的路径。这直接构造出所需的 induced tree，并自然引出了关于取等情形、相关 induced connected subgraph 参数以及在同一 girth-and-local-independence 框架下可能进一步改进的问题。本文精确的数学贡献是这一 cyclic-domain 定理；与之配套的 Lean 形式化开发则是一个依赖约定的、面向 all-connected 扩展的独立产物。

\section*{Data, Code, and Reproducibility}

Lean 源码、Lake 配置、依赖清单、toolchain 固定版本、验证记录以及复现说明均已公开，见
\begin{center}
\url{https://github.com/chainstart/formal_proof/tree/main/wowii_conjecture141_induced_tree}
\end{center}
对应的精确修订版本为 commit
\[
  \texttt{27719d00\allowbreak{}243d7b71\allowbreak{}655e0444\allowbreak{}dfad1962\allowbreak{}154ac8d0}.
\]
在该修订版本下，文件 \path{FormalConjectures/WrittenOnTheWallII/GraphConjecture141.lean} 包含定理 \path{WrittenOnTheWallII.GraphConjecture141.conjecture141_strong}。在固定的 toolchain 下运行 \texttt{lake exe cache get}，然后再运行
\[
  \texttt{lake build FormalConjectures.WrittenOnTheWallII.GraphConjecture141}
\]
即可证明 Lean kernel 接受该模块及其导入的依赖。该经认证的定理是在如下形式化约定下，对所有有限简单连通图陈述的：acyclic graphs 的 girth 取零，且自然数中的减法采用截断定义。对于包含环的图，这与本文证明的 cyclic ceiling 定理完全一致；对于无环连通图，它仅特化为
\[
  \tree(G)\ge \max_{v\in V(G)}\ell(v).
\]
文中报告的对 \texttt{sorry}、\texttt{admit}、\texttt{axiom}、\texttt{constant} 和 \texttt{opaque} 等占位符记号的扫描，仅是对所附源文件的辅助审计，并不属于 kernel 认证的一部分。生成的 \texttt{.lake/} 目录是构建缓存，不属于受版本控制的源代码。

\section*{Conflict of Interest}

作者声明不存在竞争性利益。

\section*{Acknowledgments}

该问题源自 Ermelinda DeLaVina 的 Graffiti.pc 猜想集 Written on the Wall II。Lean 形式化开发使用了 Mathlib 以及 FormalConjectures 项目的相关材料。
