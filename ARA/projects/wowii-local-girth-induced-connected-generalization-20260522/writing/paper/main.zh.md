# 诱导树的局部围长界的一个初等最优结果

## 摘要

设 $G$ 为有限简单连通图，记 $\tree(G)$ 为 $G$ 中诱导树的最大阶，并定义
\[
L(G)=\max_{v\in V(G)}\alpha(G[N(v)]).
\]
我们证明了一个尖锐的局部围长下界：
\[
  \tree(G)\ge L(G)+\max\{1,\girth(G)-3\}
\]
其中当且仅当 $G$ 含有回路时该不等式成立，并采用通常约定：$\girth(G)$ 表示最短回路的长度。这个单一不等式涵盖了 Written on the Wall II 中关于局部诱导树的两个结论：诱导星情形推出 Conjecture 140，而更强的加性项 $\max\{1,g-3\}$ 压倒了 Conjecture 141 中的围长一半向上取整项。证明是初等的：$+1$ 项来自一个诱导星引理；当围长至少为四时，可将一个最大度顶点与一段最短回路路径连接，构造出一个具有 $\Delta(G)+\girth(G)-3$ 个顶点的诱导扫帚图。对于任意形如 $\tree(G)\ge L(G)+a(\girth(G))$ 的普适不等式，这个围长加性项都是最佳可能的，这可由完全图、完全二部图和回路加以说明。因此，该结果不仅验证了 WOWII 中的向上取整项，而且给出了推出该项的最优局部参数强化。配套的 Lean development 在一个公开的可复现性包中验证了主不等式及其两个形式化推论。

## 引言

诱导树是最简单的连通诱导子图之一，但其最大阶的下界往往编码了关于图的局部结构与度量结构的非平凡信息。设 $\tree(G)$ 表示有限简单图 $G$ 的诱导树中顶点数的最大值。诱导树的经典极值理论研究在禁止团、稀疏性或大阶等全局限制下存在大的诱导树这一问题 \citep{erdosSaksSos1986,foxLohSudakov2008}。Graffiti.pc 程序生成的猜想集 Written on the Wall II 包含了一族互补的关于 $\tree(G)$ 及相关诱导子图不变量的局部下界，它们以局部独立数、围长、直径与半径参数来表述 \citep{delavina2005graffiti,delavina2018wowii}。本文证明了一个尖锐的局部-围长不等式，它同时涵盖了 WOWII 猜想 140 的局部独立星形下界和 WOWII 猜想 141 的半围长下界。主定理刻画了由局部参数 $L(G)$ 所能提供的最佳附加围长项。这里所谓的最优性，是指这种普适加法意义下的最优，而非逐点等号陈述或对所有极值图的分类。

对任意顶点 $v$，记 $N(v)$ 为其开邻域，并定义
\[
  \ell(v)=\alpha(G[N(v)]),\qquad L(G)=\max_{v\in V(G)}\ell(v).
\]
参数 $L(G)$ 衡量的是能够以单个顶点为中心形成的最大诱导星。一个基本的星形观察表明，在每个非空图中都有 $\tree(G)\ge L(G)+1$：在 $N(v)$ 中取一个最大独立集，再加入中心顶点 $v$ 即可。Written on the Wall II 猜想 141 要求对这一下界作围长意义上的改进，即增加一个数量级为围长一半的项。更具体地说，原始 WOWII 表述自然理解为作用于含圈连通图，此时围长具有通常的最短圈含义，并断言
\[
  \tree(G)\ge \frac{1}{2}\girth(G)-1+L(G).
\]
由于 $\tree(G)$ 与 $L(G)$ 都是整数，在同一含圈图域上该陈述等价于 ceiling 形式
\[
  \tree(G)\ge L(G)+\ceil{\girth(G)/2}-1.
\]
下面的主结果证明了在含环且无三角形的范围内更强的项 $g-3$，同时在小围长情形下保留星形项。

\begin{theorem}[局部-围长诱导树下界]\label{thm:main}
设 $G$ 是一个包含环的有限简单连通图，且令 $g=\girth(G)$。则
\[
  \tree(G)\ge L(G)+\max\{1,g-3\}.
\]
\end{theorem}

在含环情形下，就这种局部形式的加法下界而言，该定理是最优的：若不等式
\[
  \tree(G)\ge L(G)+a(\girth(G))
\]
要求对所有连通含环图都成立，那么必有
$a(3)\le 1$、$a(4)\le 1$，并且对每个 $g\ge 5$ 都有 $a(g)\le g-3$。完全图、完全二分图和圈分别给出了这三类障碍。该定理还立即推出
\[
  \tree(G)\ge L(G)+1
  \qquad\text{and}\qquad
  \tree(G)
  \ge L(G)+\ceil{g/2}-1,
\]
第一个不等式是对应于 Written on the Wall II 猜想 140 的独立诱导星下界，且不需要任何含环假设；第二个不等式是对应于 Written on the Wall II 猜想 141 的连通含环形式。因此，\cref{thm:main} 是对 WOWII 141 陈述的真正加强，而不仅仅是对其的证明：在固定局部星形项之后，猜想中的半围长增量被最优增量 $g-3$ 所取代。本文有意给出完整证明，因为该论证简短且稳健：当围长至少为四时，图是无三角形的，因此 $L(G)=\Delta(G)$；而从一个最大度顶点朝某个最短圈延伸的一条路径，则提供了一个诱导扫帚的长柄。由于每棵诱导树都是诱导森林，定理也为 induced-forest number 给出了同样的局部-围长下界，尽管这一精确的森林不等式并未作为 WOWII 中单独编号的条目出现。该结果的意义不在于与按图阶尺度给出的诱导树定理竞争，而在于刻画局部参数 $L(G)$ 所能提供的精确附加围长项。

## 相关工作

极大导出树的研究至少可以追溯到 \citet{erdosSaksSos1986} 的工作，他们考察了连通图中关于“大团”或“大导出树”的 Ramsey 型问题。后续研究大多是在结构限制下寻求全局下界。例如，\citet{foxLohSudakov2008} 研究了 $K_r$-free 图中的导出树，并且特别证明了：每个具有 $n$ 个顶点的连通无三角形图都包含一个阶至少为 $\sqrt n$ 的导出树，这一表述与该研究方向中常数层面的表述一致。与之并行的导出森林问题则关注大的无环导出顶点集，而非连通的导出顶点集；代表性结果包括 \citet{alonMubayiThomas2001} 关于稀疏图的界，以及 \citet{hoppenWormald2007} 关于大围长正则图的分析。

本文定理在尺度和目的上均有所不同。它并不是关于 $n$、稀疏性、禁团条件或最大度类的渐近下界。相反，它给出了由两个局部量所强制决定的精确加性贡献：一个邻域中的最大独立集以及围长。这一区别之所以重要，是因为极值例子是小规模且刚性的。完全图、完全二部图和环表明，形如 $\tree(G)\ge L(G)+a(\girth(G))$ 的不等式不可能采用比 \cref{thm:main} 中更大的通用加性项。因此，这一贡献更应被理解为一个尖锐的局部参数不等式，它涵盖了相关的 Written on the Wall II 局部独立性预测，而不是全局极值意义下一个新的大导出树定理。

更具体地说，Written on the Wall II 将星形下界和半围长下界记述为局部导出树陈述。精确不等式
\[
  \tree(G)\ge L(G)+\max\{1,\girth(G)-3\}
\]
是一个更强的单一局部陈述：它给出星形下界，证明所猜想的半围长项，并解释了为什么更大的项 $g-3$ 是任何仅依赖于 $L(G)$ 和围长的通用界所能达到的端点。上述关于导出树的论文处理的是不同的全局情形，而导出森林文献则是在不要求连通性的前提下优化无环导出顶点集。本文所主张的新意在于这一尖锐的局部表述及其对 WOWII 两个推论的导出；除此之外，我们并不宣称在该局部参数设定之外得到了新的阶数量级导出树定理。

该证明还解释了为什么局部参数 $L(G)$ 是在所有围长情形下表述结果的恰当方式。在围长为三时，三角形会使邻域高度非独立，此时唯一的通用局部证据是由某个邻域的独立子集所诱导出的星形。在围长至少为四时，每个邻域都是独立的，因此 $L(G)=\Delta(G)$，并且同样的局部证据可以沿一条路径延伸，而不会产生弦或额外的叶到路径的边。正是这种从局部独立性到最大度的转变构成了 Written on the Wall II 表述所捕捉的特征：所猜想的上限项不仅成立，而且在无三角形情形下，它还可由更大的最优项 $g-3$ 推出。

因此，本文与原始 Conjecture 141 记录之间的关系并不是一篇单独的 141 证明。此前围绕 Conjecture 141 撰写的材料已被吸收到本文中，作为推论、陈述澄清与形式化约定说明。在 WOWII 和 Graffiti.pc 来源中，半围长不等式是动机目标；在本文中，它有意不作为主定理，而是从更强的局部围长定理经由简单算术推出。这也澄清了 Formal Conjectures 条目的作用：上游文件记录的是一个带有证明占位符的 floor 版本，而本文引用的公开 artifact 则检查更强的局部定理及其 ceiling 形式的 WOWII 141 推论。

## 预备知识

本文中的所有图均为有限简单图。对于图 $G$，记 $V(G)$ 为其顶点集，$N(v)$ 为 $v$ 的开邻域，$G[X]$ 为由 $X\subseteq V(G)$ 诱导的子图，$\Delta(G)$ 为最大度，$\alpha(H)$ 为图 $H$ 的独立数。当 $G$ 含有环时，围长 $\girth(G)$ 定义为其最短环的长度。$G$ 的诱导树是一个形如 $G[X]$ 的诱导子图，且该子图是一棵树；$\tree(G)$ 表示 $|X|$ 的最大可能值。

第一个观察是局部星界。当 $\girth(G)=3$ 时，这也构成了主定理的完整证明。

\begin{lemma}[诱导星界]\label{lem:star}
对于任意有限简单图 $G$ 以及任意顶点 $v\in V(G)$，
\[
  \tree(G)\ge \ell(v)+1.
\]
因此，只要 $V(G)$ 非空，就有 $\tree(G)\ge L(G)+1$。
\end{lemma}

\begin{proof}
取一个独立集 $S\subseteq N(v)$，使其大小为 $\ell(v)$。诱导子图 $G[S\cup\{v\}]$ 包含中心点 $v$，$S$ 中每个顶点都与 $v$ 相邻，并且 $S$ 内部不存在边。因此，$G[S\cup\{v\}]$ 是一个具有 $\ell(v)+1$ 个顶点的诱导星。
\end{proof}

我们将使用围长的一个基本推论。若 $g\ge 4$，则 $G$ 不含三角形，因此每个邻域都是独立集，并且对每个顶点都有 $\ell(v)=\deg(v)$。特别地，$L(G)=\Delta(G)$。

## 证明

我们抽离出证明中所用的有根构造。所谓以 $v$ 为根的 induced broom，是指从一条以 $v$ 起始的路径出发，在 $v$ 上附加若干额外叶子而得到的一棵诱导树。

\begin{lemma}[有根 induced broom]\label{lem:rooted-broom}
设 $G$ 是一个围长 $g\ge 4$ 的有限简单连通图。对每个顶点 $v\in V(G)$，图 $G$ 都包含一个以 $v$ 为根、具有
\[
  \deg(v)+g-3
\]
个顶点的 induced broom。
\end{lemma}

\begin{proof}
由于 $g\ge 4$，该图不含三角形。我们首先寻找一条从 $v$ 出发、长度至少为 $g-3$ 的简单路径。设 $C$ 是一个长度为 $g$ 的最短圈。若 $v\in V(C)$，则从 $v$ 沿 $C$ 行进，并在回到 $v$ 之前停止。这给出一条从 $v$ 出发、长度为 $g-1$ 的简单路径。若 $v\notin V(C)$，则取一条从 $v$ 到 $C$ 的最短路径，其终点为某个顶点 $c\in V(C)$。该路径仅在 $c$ 处与 $C$ 相交，否则它就不是最短路径。将该路径与从 $c$ 出发沿 $C$ 行进并在回到 $c$ 之前停止的一段连接起来，就得到一条从 $v$ 出发、长度至少为 $g-1$ 的简单路径：到 $C$ 的最短路径没有内部顶点位于 $C$ 上，而所选取的 $C$ 上弧段本身也是简单的。无论哪种情形，都取其初始段
\[
  P=(v=x_0,x_1,\ldots,x_r),\qquad r=g-3.
\]
由于预先得到的路径长度至少为 $g-1$，这样的初始段确实存在。

令 $X=N(v)\cup V(P)$。该构造如 \cref{fig:local-girth-broom} 所示：路径 $P$ 提供 broom 的柄，$v$ 的其余邻点作为预期的叶子，而虚线边恰好标示出围长假设所禁止的额外邻接。我们断言 $G[X]$ 就是所需的 induced broom。

\begin{figure}[t]
  \centering
  \includegraphics[width=\linewidth]{figures/induced_tree_from_local_girth.pdf}
  \caption{在 \cref{lem:rooted-broom} 中使用的 induced broom。集合
  $X=N(v)\cup V(P)$ 由路径 $P=(v=x_0,x_1,\ldots,x_r)$（其中
  $r=g-3$）以及附接为叶子的 $v$ 的其他邻点组成。任意一条虚线边
  都会闭合成一个短于围长 $g$ 的圈。}
  \label{fig:local-girth-broom}
\end{figure}

首先，$N(v)$ 与 $V(P)$ 仅在 $x_1$ 处相交。若对某个 $i\ge 2$ 有 $x_i\in N(v)$，则路径段 $x_0x_1\cdots x_i$ 连同边 $x_iv$ 构成一个长度为 $i+1\le r+1=g-2$ 的圈，这与围长的定义矛盾。

诱导子图 $G[X]$ 是连通的，因为 $N(v)$ 中所有顶点都与 $v$ 邻接，而 $P$ 的顶点构成一条从 $v$ 出发的路径。$N(v)$ 内部不存在边，因为 $G$ 不含三角形。路径中不存在弦 $x_ix_j$（其中 $j\ge i+2$），因为该弦连同相应的子路径将构成一个长度为 $j-i+1\le r+1=g-2$ 的圈。最后，设
$u\in N(v)\setminus\{x_1\}$。由不含三角形可知，顶点 $u$ 不与 $x_1$ 邻接。若对某个 $i\ge 2$，$u$ 与 $x_i$ 邻接，则边 $uv$ 和 $ux_i$ 连同路径段 $x_0x_1\cdots x_i$ 将构成一个长度为 $i+2\le r+2=g-1$ 的圈，这同样不可能。

上述检验涵盖了 \cref{fig:local-girth-broom} 中所示的所有可能额外边：叶子之间的边、路径的弦，以及非路径叶子返回到路径上的边。因此，$G[X]$ 中唯一的边就是 $P$ 的路径边，以及从 $v$ 到 $N(v)$ 其余顶点的叶边。于是 $G[X]$ 是一个 induced broom。其阶为
\[
  |X|=|N(v)|+|V(P)|-1=\deg(v)+r=\deg(v)+g-3.
\]
\end{proof}

\begin{proof}[\cref{thm:main} 的证明]
令 $g=\girth(G)$。若 $g=3$，则由 \cref{lem:star} 得
\[
  \tree(G)\ge L(G)+1=L(G)+\max\{1,g-3\}.
\]
若 $g\ge 4$，则每个邻域都是独立集，因此 $L(G)=\Delta(G)$。设
$v$ 是一个最大度顶点。在 $v$ 处应用 \cref{lem:rooted-broom}，可得一个具有
\[
  \deg(v)+g-3=\Delta(G)+g-3=L(G)+g-3
\]
个顶点的诱导树。当 $g\ge 4$ 时，这正是 $L(G)+\max\{1,g-3\}$。
\end{proof}

## 推论

局部围长定理立即推出了促使该命题提出的两个 Written on the Wall II 推论。第一个是星形下界；第二个则是 \cref{thm:main} 中更强局部围长项的一个较弱推论。

\begin{corollary}[星形形式；WOWII Conjecture 140]\label{cor:wowii140}
对于每个有限简单连通图 $G$，
\[
  \tree(G)\ge L(G)+1.
\]
\end{corollary}

\begin{proof}
这就是将 \cref{lem:star} 应用于一个达到 $L(G)$ 的顶点。
\end{proof}

\begin{corollary}[围长上取整形式；WOWII Conjecture 141]\label{cor:wowii141}
设 $G$ 是一个包含圈的有限简单连通图，并设 $g=\girth(G)$。则
\[
  \tree(G)\ge L(G)+\ceil{g/2}-1.
\]
\end{corollary}

\begin{proof}
当 $g\ge 3$ 时，有
\[
  \max\{1,g-3\}\ge \ceil{g/2}-1.
\]
情形 $g=3,4,5$ 是直接的，而当 $g\ge 6$ 时，该不等式由 $g-3\ge g/2-1$ 推出。应用 \cref{thm:main} 即得结论。
\end{proof}

\cref{cor:wowii141} 的证明在 \cref{thm:main} 之后只用到算术，不再需要额外的图论论证。这种分离对于形式化验证是有益的，因为主要的结构性工作集中在 induced-broom 构造中，而这两个 WOWII 陈述则成为简短的推论。特别地，\cref{cor:wowii141} 并未作为一个孤立目标被形式化：它是由一个严格更强的局部定理推出的，而该定理中的加法项在下文证明的普适意义下是最优的。

\begin{remark}[原始表述与形式化约定]\label{rem:wowii141-forms}
原始 WOWII 141 表述在含圈连通图上使用
\[
  \tree(G)\ge \frac{1}{2}\girth(G)-1+L(G).
\]
在这个含圈图域上，它等价于 \cref{cor:wowii141}，因为 $\tree(G)$ 与
$L(G)$ 都是整数。Lean 开发采用的是另一套标准形式化约定：每个连通图都有一个自然数围长值，无圈图按照 Formal Conjectures 的约定和截断自然数减法处理，而含圈图上的陈述则通过限制到含圈图恢复。因此，形式化定理最好理解为对含圈图论陈述的一个约定依赖型全连通图扩展；\cref{cor:wowii141} 才是与 WOWII 来源相对应的精确含圈图域推论。
\end{remark}

\begin{corollary}[诱导森林推论]\label{cor:forest}
设 $F(G)$ 表示 $G$ 中诱导森林的最大阶。若 $G$ 是一个包含圈的有限简单连通图，且 $g=\girth(G)$，则
\[
  F(G)\ge L(G)+\max\{1,g-3\}.
\]
\end{corollary}

\begin{proof}
每棵诱导树都是诱导森林，因此 $F(G)\ge \tree(G)$。结论由 \cref{thm:main} 立即推出。
\end{proof}

这一诱导森林推论记录了该定理的一个额外蕴含，但我们并不将其视为一个单独解决的 WOWII 条目：上面的精确森林不等式并未在该列表中作为单独编号的陈述出现。

## Lean 形式化

本文附有一个 Lean 4 形式化。该 Lean 开发首先形式化了更强的局部围长定理，然后将 WOWII Conjecture 140 和 141 的表述作为推论导出，而不是将这两个猜想视为彼此无关、相互孤立的目标。可复现实验包固定在公共仓库提交 \texttt{0392cb2f2cb270e025aebf2c3a246b159117775d} \citep{formalproofpackage}。相关源代码目录为 \texttt{local\_girth\_induced\_tree\_bound}。其中记录了 Lean toolchain、Lake manifest、复现命令、本地验证报告以及目标源文件
\[
  \texttt{FormalConjectures/WrittenOnTheWallII/LocalGirthInducedTreeBound.lean}.
\]
目标模块为
\[
  \texttt{FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound}.
\]
在该模块中，主要经验证的声明为
\begin{verbatim}
local_girth_induced_tree_bound
conjecture140_from_local_girth_strong
conjecture141_from_local_girth_strong
\end{verbatim}
第一个声明是 \cref{thm:main} 的形式化对应物：将 Lean 定理限制到包含一个圈的图，并将 Formal Conjectures 采用的自然数围长约定转换为通常的最短圈约定之后，它恰好给出该定理中展示的不等式。其余两个声明则形式化了如何从同一个更强的局部围长不等式推出 Written on the Wall II Conjecture 140 和 141 的形式。具体而言，该 Lean 定理在假设 `G.Connected' 下的结论为
\begin{verbatim}
(Finset.univ.sup (indepNeighborsCard G)) + Nat.max 1 (G.girth - 3) <=
  largestInducedTreeSize G
\end{verbatim}
这里，`indepNeighborsCard' 是 $\ell(v)=\alpha(G[N(v)])$ 的形式化版本，对所有顶点取有限上确界得到 $L(G)$，而 `largestInducedTreeSize' 对应于 $\tree(G)$。本文在通常约定下陈述主定理，即围长是对含圈图定义的。相比之下，Formal Conjectures 开发为每个连通图都赋予一个自然数值 `G.girth'，其中无圈情形通过截断算术处理。因此，该 Lean 定理是在特定约定下对所有连通图的扩展，而其在含圈情形下的特化恰好是
$L(G)+\max\{1,g-3\}\le \tree(G)$。
记录在案的本地验证运行了
\begin{verbatim}
lake exe cache get
lake build \
  FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound
lake env lean AxiomAudit.lean
rg -n "\bsorry\b|\badmit\b|axiom|constant|opaque" \
  FormalConjectures/WrittenOnTheWallII/\
LocalGirthInducedTreeBound.lean
\end{verbatim}
构建成功，并且目标文件中没有匹配到占位符。三条具名声明的公理审计只报告 \path{propext}、\path{Classical.choice} 与 \path{Quot.sound}；完整输出与干净解压构建记录均包含在附件中。

该 Lean 文件还保留了若干源自早期 Conjecture-141-focused 开发的历史名称。本文将 \path{local_girth_induced_tree_bound} 作为主要定理引用，因为该结果强于原始的 Conjecture 141 表述；\path{conjecture140_from_local_girth_strong} 和 \path{conjecture141_from_local_girth_strong} 则是被引用的推论接口。此前单独的 WOWII 141 Lean artifact 因此不再作为本文主证据使用；从投稿角度看，它已被主定理直接推出 141 的 local-girth package 取代。

## 尖锐性与进一步方向

\begin{proposition}[最优加性围长项]\label{prop:optimality}
设 $a:\{3,4,5,\ldots\}\to\mathbb N$ 为任意函数，使得
\[
  \tree(G)\ge L(G)+a(\girth(G))
\]
对每个包含圈的有限简单连通图 $G$ 都成立。则
$a(3)\le 1$，$a(4)\le 1$，且对每个 $g\ge 5$ 都有 $a(g)\le g-3$。
因此，在形如
$\tree(G)\ge L(G)+a(\girth(G))$
的不等式中，\cref{thm:main} 里的加性项是仅依赖于围长的最大可能通用项。
\end{proposition}

\begin{proof}
对于 $n\ge 3$ 的完全图 $K_n$，其围长为 $3$，$L(K_n)=1$，且每棵导出树至多有两个顶点。因此 $2\ge 1+a(3)$，故 $a(3)\le 1$。
对于 $m\ge 2$ 的完全二部图 $K_{m,m}$，其围长为 $4$，且
$L(K_{m,m})=m$。$K_{m,m}$ 的导出连通无圈子图不可能在每一部分中都至少取两个顶点，因为这四个顶点会导出一个 4-cycle。因此，$K_{m,m}$ 中的每棵导出树都是一颗星，而其中最大的这类星的阶为 $m+1$。于是 $m+1\ge m+a(4)$，故 $a(4)\le 1$。最后，对于 $g\ge 5$ 的圈 $C_g$，有 $L(C_g)=2$ 且 $\tree(C_g)=g-1$，因为删去一个顶点可得到一条含 $g-1$ 个顶点的导出路径，而整个圈本身不是树。因此 $g-1\ge 2+a(g)$，从而 $a(g)\le g-3$。
\end{proof}

这些例子还表明了局部下界中等号成立的位置：完全图实现了围长为三的障碍，完全二部图实现了围长为四的障碍，而圈则实现了每个 $g\ge 5$ 的障碍。

它们同时说明了本文定理与较弱的 WOWII 141 推论之间的差异。在完全图和完全二部图上，半围长推论与局部定理出于同一原因是紧的：最大诱导树被迫成为星形。而在 $g\ge 5$ 的圈 $C_g$ 上，由于 $L(C_g)=2$ 且 $\tree(C_g)=g-1$，局部定理给出等号；WOWII 141 推论则只给出 $\ceil{g/2}+1$。因此，更强的局部围长定理不只是通往 Conjecture 141 的更干净路径；它还捕捉了半围长陈述在大围长圈上没有用尽的精确局部加性障碍。

该证明提示了一种更广泛的局部模板原理。在高围长图中，根附近的一个局部构型常常可以沿着一条路径延伸，而围长不等式会禁止不希望出现的、从该局部构型回连进去的导出边。当前定理在可能存在三角形时使用邻域中的最大独立子集，在图无三角形时则使用整个邻域。类似论证或可适用于圈空间数有界的导出连通子图，或适用于那些允许邻域内保留某些受控内部边的局部参数。此类推广将需要新的陈述，因为仅靠 \cref{thm:main} 本身并不能控制直径、半径、Hamiltonicity，或附近 Written on the Wall II 猜想中出现的其他参数。
