# 基于验证器辅助的保形测试时计算：面向 GSM8K、TruthfulQA 和 MBPP 上可靠的大语言模型推理

## 摘要

大语言模型推理流水线日益依赖测试时计算、验证器重排序以及选择性弃答，但这些组件通常是围绕准确率或平均效用进行优化，而非围绕对被接受答案中的错误率进行显式控制。本文研究一种由验证器辅助的保形测试时计算策略，该策略在接受答案之前获取额外的推理计算，并对最终的接受决策进行校准，以控制被接受答案的风险。评估采用一项覆盖 GSM8K、TruthfulQA 和 MBPP 的 live-model 试点，并在此基础上扩展为由三个全新面板和三个受试模型构成的 540 个条目面板：\texttt{gpt-4.1-mini}、\texttt{gpt-4.1-nano} 和 \texttt{gpt-4o-mini}。在覆盖率匹配的运行点上，所提出的策略与覆盖率匹配的验证器阈值基线均接受 226 个答案，对应 41.85% 的覆盖率，但该策略将被接受答案的风险从 56.64% 降至 17.26%，风险差为 -0.3938，95% bootstrap 区间为 [-0.4664, -0.3207]。该策略的归一化成本为 0.8833，而覆盖率匹配的阈值基线为 0.9352；不过，由于成本差异的 95% 区间跨越零，因此该成本结果仅具描述性意义，而不能视为普遍性的定论。相较于更强的成本感知 top-\(k\) 压力测试，该策略在覆盖率匹配时仍显著更安全，以 95% 区间 [-0.4172, -0.2669] 将风险降低了 -0.3407，同时仅带来较小的平均成本增加。在各个 model-panel 单元中，严格的 Pareto 证据呈现混合状态：9 个 threshold/top-\(k\) 检查中有 7 个通过，另有 2 个失败，原因是在风险更低的同时成本出现了小幅增加。结果支持一个保守的结论：保形测试时计算能够在覆盖率匹配的条件下显著降低被接受答案的风险，同时揭示而非消除其底层的风险-成本前沿。

## 引言

面向推理的 large language models 部署日益依赖于推理时作出的决策，而非单次固定的 forward pass。在 arithmetic reasoning、factual question answering 与 code synthesis 等任务中，实践者如今依赖 chain-of-thought prompting、self-consistency sampling、verifier reranking 以及 selective abstention，以从同一 base model family 中提取更可靠的行为 \citep{wei2022chainofthought, wang2023selfconsistency, cobbe2021training}。这一转变反映了运行目标的实质性变化。在许多应用中，相关问题不再是额外的 test-time computation 是否能够提高平均 benchmark accuracy，而是它是否能够产生一个被接受答案的子集，且该子集的 error rate 足够低，从而能够支持下游使用。这一区分尤为重要，因为同一部署栈往往需要覆盖异质任务，如 GSM8K-style mathematical reasoning、TruthfulQA-style factual reliability 与 MBPP-style code generation，而这些任务的 failure modes 在严重性和可检测性上存在显著差异 \citep{cobbe2021training, lin2022truthfulqa, austin2021programsynthesis}。近期关于 test-time scaling 的研究清楚表明，额外 computation 的确能够实质性提升性能，但也同样表明，inference 应被视为一个 resource allocation 问题，而非一种无条件适用的配方 \citep{snell2024scaling}。一旦将 inference 视为可控资源，核心方法论问题便转化为：如何分配额外 compute，以及何时停止、接受或 abstain。

困难在于，通过更强的 abstention，人们很容易制造出表面上更高的可靠性，而这种改进本身并不能解决 accepted-answer risk 问题。Selective prediction 通过 risk-coverage tradeoff 对这一问题进行了形式化，表明系统可以仅通过缩小保留集合来降低 retained set 上的 error，而往往并未对由此产生的 operating point 提供有原则的控制 \citep{geifman2017selective, geifman2019selectivenet, schuster2022confident}。Conformal methods 则为 uncertainty calibration 与 error control 提供了一个互补框架，在 exchangeability assumptions 下给出 finite-sample guarantees，且近期扩展已开始将这些思想适配于现代 generative models \citep{lei2018distributionfree, angelopoulos2022conformal, kumar2023conformal, quach2024conformal, zecchin2024llmvalidity}。然而，在 reasoning pipelines 中，关注对象并不仅仅是静态预测的 confidence，而是在 generation、verification 以及可能追加 computation 的自适应序列之后，被接受答案之间的 risk。这一对象将两个通常被分开评估的决策耦合在一起：需要获取多少 reasoning compute，以及得到的答案是否足够安全以予发布。若不同方法之间 coverage 不匹配，比较还会将更安全的接受策略与更激进的拒绝策略混淆起来，从而掩盖某一方法究竟是真正提高了可靠性，还是仅仅保留了更多输出 \citep{geifman2017selective, angelopoulos2024conformalrisk, ulmer2024nonexchangeable}。

现有方法仅覆盖了这一问题的部分方面。关于 chain-of-thought 与 self-consistency 的研究表明，多条采样得到的 reasoning traces 可以提升答案质量，但这些方法主要优化的是 performance，而非 accepted-answer risk \citep{wei2022chainofthought, wang2023selfconsistency}。基于 verifier 的 reasoning pipelines，包括那些表明评判解答可能比生成解答更容易的研究，推动了利用 auxiliary scores 对候选答案进行排序或筛选，但尚未形成与自适应 compute acquisition 相联系的 calibrated acceptance rule \citep{cobbe2021training, lightman2023verify}。与此同时，conformal prediction 与 conformal risk control 为有效的 uncertainty quantification 与 selective guarantees 提供了一套通用语言，而近期面向 language model 的变体则将这些工具扩展至 generated outputs 与非标准依赖结构 \citep{lei2018distributionfree, angelopoulos2022conformal, angelopoulos2024conformalrisk, kumar2023conformal, quach2024conformal, zecchin2024llmvalidity, ulmer2024nonexchangeable}。仍然界定不足的是：对于一个 verifier-mediated reasoning system，在作出最终 accept-or-abstain 决策之前，必须逐项判断是否值得再投入一个 compute 单位，其实际决策规则应当是什么。在这种设定下，目标量是显式条件性的：给定 coverage level 下 accepted answers 之间的 error rate，以及达到该水平所需的 compute。

本文研究一种 verifier-assisted conformal test-time compute policy，其设计围绕这一条件性目标展开。该 policy 首先利用 verifier information 在不同 reasoning budgets 之间进行选择，随后对所选 candidate 应用 conformal accept rule，由此将“是否获取更多 computation”的决策与“是否接受最终答案”的决策区分开来，同时以后者针对 accepted-answer risk 进行 calibration。经验上，本文在一个新的 540-item panel 上评估该 policy，该 panel 覆盖 GSM8K、TruthfulQA 与 MBPP，包含三个 subject models，以及九个 model-panel cells，每个 cell 含 60 items；并且在 matched coverage 下比较各方法，从而确保 reliability gains 不能仅归因于额外 abstention。在 headline operating point 上，所提出的 policy 与 verifier-threshold baseline 均接受 226 个答案，对应 41.85\% coverage；然而，所提出的 policy 将 accepted-answer risk 从 56.64\% 降至 17.26\%，同时平均使用了略低的 normalized cost。本文作出三点贡献：
\begin{enumerate}
\item 将 verifier-assisted reasoning 的 conformal test-time compute 表述为一个联合的 action-selection 与 calibrated acceptance 问题，其主要 estimand 是 accepted-answer risk，而非无条件 accuracy。
\item 在一个异质的 540-item evaluation 上提供 matched-coverage 证据，表明相较于 verifier-threshold baseline，accepted-answer risk 出现了显著下降，并给出 paired bootstrap uncertainty estimates。
\item 通过与更强的 cost-aware top-\(k\) stress test 进行比较，并报告由此得到的 risk-cost frontier，而非将 safety improvements 视为无成本，刻画了该经验性主张的边界。
\end{enumerate}

## 相关工作

第一类研究工作确立了这样一个事实：当把大语言模型中的推理视为一种可控的计算过程，而非单次固定前向传递时，其推理质量可以显著提升。\citet{wei2022chainofthought} 表明，诱导中间推理过程能够实质性提升多步问题求解能力；\citet{wang2023selfconsistency} 则进一步证明，通过利用潜在推理路径中的多样性，对多个采样得到的推理轨迹进行聚合，可以优于贪心解码。正如 \citet{snell2024scaling} 所强调的，这些思想自然地联系到对推理时资源分配的更显式理解：只有在预期能够提升下游效用时，才购买额外计算。与此同时，面向事实可靠性与程序合成的基准构建也清楚表明，推理工作负载之间的差异不仅体现在难度上，也体现在错误结构上；TruthfulQA 揭示了系统性的真实性失效 \citep{lin2022truthfulqa}，而 MBPP 风格的编程任务则凸显了在紧凑自然语言规范下的可执行正确性 \citep{austin2021programsynthesis}。当前设定正是继承了这种异质性：我们研究的 540 个条目横跨 arithmetic、factual 和 code-generation 任务，因此需要一种决策规则，能够比较额外计算在性质截然不同的领域中的价值，而不能假定“更多推理带来更好结果”之间存在单一的单调关系。基于这一原因，既有测试时推理研究与本文目标直接相关，但又并不完整，因为它们主要优化的是最终任务表现，而非部署策略最终接受的那部分答案中的错误率。

第二条研究脉络考察了 verifier、confidence signal 以及可在生成之后用于排序或筛选候选答案的辅助判别机制。\citet{cobbe2021training} 在数学推理中表明，基于 verifier 引导的选择能够实质性提升答案质量，从而支持这样一个更广泛的判断：相较于从头生成候选解，对候选解进行评估可能更为容易。与之相关的、面向验证的监督以及经过校准的置信度估计研究，同样将模型产生的分数视为有意义的决策统计量，而非解码过程的附带产物 \citep{lightman2023verify, schuster2022confident}。当同一评分机制必须跨 GSM8K 风格的 arithmetic、TruthfulQA 风格的 factual judgment 以及 MBPP 风格的 code synthesis 等领域运作时，这一视角尤其相关，因为只有当高分的语义能够在评估的全部 9 个 model-panel cell 中支持可比决策时，这些分数才真正有用。然而，大多数基于 verifier 的流程对这些分数的使用方式仍然相对狭窄，例如对固定候选池进行重排序，或直接施加阈值，而并未将该分数显式耦合到一种策略之中，以决定在接受答案之前是否值得获取更多计算。这一区别十分关键，因为仅靠 verifier 阈值无法区分“是否花费额外推理预算”的决策与“是否向用户展示最终答案”的决策，而这两类决策未必共享同一个最优工作点。因此，本文的表述建立在基于 verifier 的推理研究之上，但将目标从单纯改进排序转向通过分数介导的控制，在自适应计算获取下调节接受风险。

第三类且与本文联系最为直接的文献涉及 abstention、selective prediction 和 conformal risk control，它们都对“做出更多预测”与“做出更安全预测”之间的权衡进行了形式化。选择性分类方法为带拒绝选项的预测引入了明确的 risk--coverage 分析 \citep{geifman2017selective, geifman2019selectivenet}，后续工作则进一步发展出更广泛的 conformal 框架，用于在有限样本保证下进行不确定性量化与决策校准 \citep{lei2018distributionfree, angelopoulos2022conformal}。更新近的扩展强调了 conformal risk control，以及对任务层面损失而非仅对集合值覆盖事件进行校准的必要性 \citep{angelopoulos2024conformalrisk, kumar2023conformal}；另一些研究则讨论了分布偏移与非交换性带来的实际脆弱性 \citep{ulmer2024nonexchangeable}。Conformal 方法也开始进入语言场景，包括生成文本有效性以及模型输出的置信度校准 \citep{quach2024conformal, zecchin2024llmvalidity}。其中的关键缺口并非表面性的，而是结构性的：现有大多数 conformal 应用校准的对象是静态预测器、预测集，或事后置信分数，而本文的问题则要求对一种两阶段策略进行校准：该策略首先选择购买多少推理计算，然后才决定所得答案是否属于被接受集合。我们采用 matched-coverage comparison，沿袭了 selective prediction 传统中在相同接受率下评估安全性的做法，但将这一传统扩展到了这样一种设定：被校准的对象不再是固定预测器的置信阈值，而是自适应推理流程中已接受答案的边界。

## 方法

该方法围绕选择性推理系统中最关键的部署量而设计，即：系统在消耗可控的推理时计算量之后，选择返回的答案中发生错误的概率。这样的表述不同于标准基准报告，后者将接受、搜索和正确性压缩为一个单一的无条件准确率数值；它也不同于传统的 conformal language generation 设定，在后者中，被校准的对象通常是集合值预测，而非接受或弃权动作 \citep{angelopoulos2022conformal, angelopoulos2024conformalrisk, quach2024conformal, zecchin2024llmvalidity}。因此，所提出的策略结合了三个通常被分别研究的组成部分：在多种推理预算下进行候选生成、基于 verifier 的候选答案评分，以及对最终接受决策进行 conformal calibration。由此形成的流程面向异质性推理任务，包括 arithmetic word problems、truthfulness-oriented question answering 和 code synthesis；在这些任务中，额外计算的价值在不同样本间并不均匀，而错误接受的代价也无法仅由平均准确率充分概括 \citep{cobbe2021training, lin2022truthfulqa, austin2021programsynthesis}。全文中，该方法将计算获取视为一个先于接受发生的决策问题，而非固定的预处理步骤，这使其相比 single-pass prompting schemes，更接近近期关于 inference-time scaling 与 selective prediction 的研究 \citep{snell2024scaling, geifman2017selective, geifman2019selectivenet}。其核心目标是保守而非扩张性的：在固定 coverage 水平下降低被接受答案的风险，并明确呈现由此诱导的成本权衡。

\begin{figure}[t]
    \centering
    \includegraphics[width=\linewidth]{system_architecture.png}
    \caption{Verifier-assisted conformal test-time compute pipeline。对于每个 prompt，系统评估一组具有不同计算预算的有限推理动作，利用 verifier score 与成本惩罚选择一个候选动作，随后对所选 score 应用经 conformal calibration 的接受规则。最终输出要么是被接受的答案，要么是 abstention，这使得风险可以在被接受子集上衡量，而不是不加区分地在所有 prompts 上衡量。}
    \label{fig:method_pipeline}
\end{figure}

\subsection{Problem Setup and Statistical Target}

设 $x_i$ 表示第 $i$ 个 prompt，其中 prompts 来自与评估中相同的 benchmark family，并在 GSM8K、TruthfulQA 和 MBPP 之间汇总。对于每个样本，系统可以从一个有限动作集合 $\mathcal{A}$ 中选择一个动作，其中每个动作对应一种不同的推理预算或候选生成机制，例如采样推理轨迹数量较少或较多、搜索较浅或较深，或生成配置较便宜或较昂贵。执行动作 $a \in \mathcal{A}$ 会产生候选答案 $y_i(a)$、verifier score $s_i(a)$，以及归一化成本 $c_i(a) \in [0,\infty)$。verifier score 是一个标量统计量，用于对候选答案的可靠性进行排序，其基本直觉是：评估候选推理有时比从头生成推理更容易 \citep{cobbe2021training, lightman2023verify}。由于同一框架被应用于三个答案空间和失败模式均不同的任务族，本文将该 score 纯粹视为一种排序工具，而非正确性概率的校准估计。

接受或弃权决策用指示变量 $A_i \in \{0,1\}$ 表示，其中 $A_i=1$ 表示所选答案返回给用户，$A_i=0$ 表示弃权。主要估计对象是 accepted-answer risk，即在接受条件下的经验错误率，而非在所有 prompts 上的无条件错误率。形式化地，对于大小为 $n$ 的样本，风险定义为
\begin{equation}
R = \frac{\sum_{i=1}^{n} A_i \, \mathbf{1}\{y_i^\star \text{ is incorrect}\}}{\sum_{i=1}^{n} A_i},
\label{eq:risk}
\end{equation}
其中 $y_i^\star$ 表示所选动作产生的答案。式 \eqref{eq:risk} 分离出了选择性部署中真正重要的实际失败事件，即系统在本可弃权的情况下返回了错误答案。这与 selective classification 和 reject-option models 所采用的 risk-coverage 视角一致 \citep{geifman2017selective, geifman2019selectivenet, schuster2022confident}，但在这里，被接受集合是由计算分配与 conformal acceptance boundary 共同塑造的。

Coverage 定义为系统接受答案的 prompt 比例，
\begin{equation}
C = \frac{1}{n}\sum_{i=1}^{n} A_i,
\label{eq:coverage}
\end{equation}
平均归一化成本为
\begin{equation}
\bar{c} = \frac{1}{n}\sum_{i=1}^{n} c_i^\star,
\label{eq:cost}
\end{equation}
其中 $c_i^\star$ 是样本 $i$ 的所选动作所产生的成本。式 \eqref{eq:coverage} 确保观察到的安全性提升不会与平凡的弃权行为相混淆，而式 \eqref{eq:cost} 记录了获得这些提升所支付的计算代价。风险、coverage 与成本这三者构成了本文比较所需的最小充分摘要：只有当某一方法在不依赖 coverage 崩塌或未报告的计算膨胀来掩饰自身的情况下，降低了被接受答案中的错误率时，它才是更优的。对 accepted-answer risk 的强调也使该框架对跨领域异质性具有稳健性，因为相关比较不要求 arithmetic、factuality 和 program synthesis 之间共享同一个 generative likelihood model \citep{lin2022truthfulqa, austin2021programsynthesis, lei2018distributionfree}。

\subsection{Verifier-Assisted Compute Selection}

该策略的第一阶段在接受任何答案之前决定应投入多少推理计算。对于每个 prompt $x_i$，该方法评估一个有限的动作菜单，并选择使 verifier-aware utility 在 score 与成本之间取得平衡的动作：
\begin{equation}
a_i^\star = \arg\max_{a \in \mathcal{A}} \left[s_i(a) - \lambda c_i(a) + \delta(a)\right].
\label{eq:action_selection}
\end{equation}
其中，$\lambda \ge 0$ 是成本惩罚项，用于在 verifier score 的提升不足以匹配额外成本时抑制昂贵推理；$\delta(a)$ 是一个可选偏移项，当 score 差异较小时，它可以偏向某个指定的低成本动作。式 \eqref{eq:action_selection} 的直觉在于，额外的推理轨迹或更深的搜索，只有在其能将候选答案推进到一个预期可靠性实质更高的区域时才有价值；否则，额外计算只会增加成本，而不会改善被接受集合。这一结构与近期证据相一致：inference-time scaling 可能是有效的，但其回报会迅速递减，并且在样本层面存在显著变异性 \citep{snell2024scaling, wei2022chainofthought, wang2023selfconsistency}。

一旦选定 $a_i^\star$，所选答案和 score 分别记为 $y_i^\star = y_i(a_i^\star)$ 与 $s_i^\star = s_i(a_i^\star)$。该 score 本身可以来源于任何相对于答案质量单调的 verifier，包括 correctness-likelihood surrogate 或 pairwise ranking signal；该方法并不要求该 score 在概率意义上是完美校准的。这样的设计选择是有意为之的。即便在跨任务失校准或 distribution shift 条件下，verifier 输出往往仍可作为有信息量的排序信号，尤其是在 multi-step reasoning 和 code-generation 场景中 \citep{cobbe2021training, lightman2023verify, kumar2023conformal}。通过将 verifier 置于动作选择规则之内，并将 calibration 保留给最终的 acceptance boundary，该过程利用了 verifier 排序的优势，同时避免作出更强假设，即原始 verifier scores 可以在 GSM8K、TruthfulQA 和 MBPP 之间被直接解释为可信的概率。

Table \ref{tab:method_parameters} 总结了定义该策略运行点的参数。在用于 matched-coverage evaluation 的主要配置中，cost-regularized policy 采用正的成本惩罚和零的 cheap-action offset，这意味着低成本动作仅在其改善 score-minus-cost 目标值时才会受到偏好，而不是通过单独的启发式偏置获得偏向。这样的设定被有意保持简洁，因为本文的推断贡献不在于复杂的搜索控制器，而在于对自适应计算获取与风险校准接受之间进行清晰分解。更简单的策略也更容易在 matched acceptance counts 条件下与 threshold 和 top-$k$ baselines 进行比较，而这对于将安全性效应与弃权行为的偶然变化区分开来是必要的 \citep{gei

## 实验

\subsection{实验设置}

实验评估旨在检验，在匹配覆盖率的比较协议下，验证器辅助的保形测试时计算是否能够提高被接受答案的可靠性。我们使用了一个扩展后的全新面板，共包含 540 个条目，涵盖 GSM8K 风格的数学推理、TruthfulQA 事实问答以及 MBPP 代码生成，这些任务家族分别以 \citet{cobbe2021training}、\citet{lin2022truthfulqa} 和 \citet{austin2021programsynthesis} 中的既有基准设定为锚点。该面板组织为三个全新面板与三个主题模型的交叉设计，即 \texttt{gpt-4.1-mini}、\texttt{gpt-4.1-nano} 和 \texttt{gpt-4o-mini}，每个模型-面板单元包含 60 个条目，从而形成 9 个单元，并以全新面板条目作为共同的推断单位。之所以采用这一设计，是为了在异质性的推理情境下而非单一基准切片上评估同一决策规则，因为即使平均准确率朝同一方向变化，被接受答案的风险在算术、事实性和代码生成之间也可能出现显著差异。所研究的策略采用带有验证器感知的计算选择器，成本惩罚设为 \(0.025\)，廉价动作偏移量为零，随后对所选候选施加保形接受规则。我们报告被接受答案风险、覆盖率以及每个条目的平均归一化成本，从而确保观测到的更低错误率不能仅仅归因于更激进的弃答，这与选择性预测和保形风险控制中的风险-覆盖率视角保持一致 \citep{geifman2017selective, geifman2019selectivenet, angelopoulos2022conformal, angelopoulos2024conformalrisk, schuster2022confident, kumar2023conformal}。

\begin{figure}[t]
    \centering
    \includegraphics[width=\linewidth]{experiment_setup.png}
    \caption{验证器辅助保形测试时计算的实验流程。每个提示词都在一个有限的推理预算动作集合下进行评估，验证器感知选择器基于分数与成本的权衡选择候选动作，随后对所选答案施加经校准的接受决策。评估将该自适应策略与同一全新 540 条目面板上的匹配覆盖率基线进行比较，并报告被接受答案风险、覆盖率和归一化成本。}
    \label{fig:experiment-setup}
\end{figure}

主要的验证性基线是一个全新的验证器阈值规则，该规则经过校准，以在锁定的评估汇总上匹配该策略的接受数量。一个更强的压力测试则以具成本感知的验证器 top-\(k\) 启发式替代保形接受阶段，并再次匹配相同的接受数量，从而分离出简单的验证器引导动作选择是否足以解释增益而无需保形校准。所有不确定性区间均为基于共享条目决策进行 2{,}000 次抽样的配对 bootstrap 区间，这保留了匹配比较所诱导的依赖结构。由于自适应生成流程中的保形程序在分布与依赖偏移下可能对评估协议敏感 \citep{lei2018distributionfree, angelopoulos2022conformal, ulmer2024nonexchangeable}，我们还对面向论文的证据包进行了协议一致性审计。该审计发现了 18 行原始差异记录，但在对 42 行指标记录进行核对后，未留下任何未解决的指标不匹配，因此本文将修复后的全新面板 estimand 作为主要推断对象，并仅将重放输出视为敏感性诊断。图~\ref{fig:quality-by-task} 总结了跨任务家族的运行点行为，而图~\ref{fig:mechanism-diagnostics} 则报告了限定主要论断的机制与协议诊断。

\subsection{主要结果}

表~\ref{tab:main-results} 报告了核心的匹配覆盖率比较结果。验证器辅助的保形策略在 540 个条目中接受了 226 个，对应覆盖率为 41.85\%，并产生了 39 个已接受错误，从而得到 17.26\% 的被接受答案风险。按构造，匹配的验证器阈值基线同样接受了这 226 个条目，但产生了 128 个已接受错误，对应的被接受答案风险为 56.64\%。由此得到的风险差为 \(-0.3938\)，其配对 95\% bootstrap 区间 \([-0.4664,-0.3207]\) 以较大幅度排除了零。所提出策略的平均归一化成本也略低，为 0.8833，而基线为 0.9352，对应成本差为 \(-0.0519\)；不过，95\% 区间 \([-0.2019,0.1000]\) 跨越零，因此这一成本优势仅具有描述性，而不具备统一的推断意义。相对于更强的具成本感知验证器 top-\(k\) 压力测试，该策略同样接受了 226 个条目，并将风险维持在 17.26\%，而基线风险上升至 51.33\%；相应的风险差为 \(-0.3407\)，95\% 区间为 \([-0.4172,-0.2669]\)。在这一更强比较中，基线的平均成本略低，为 0.8370，而该策略为 0.8833，因此 \(+0.0463\) 的成本差清楚表明，该方法提升了安全性，但并未将底层的风险-成本前沿压缩为一个统一占优的点。

\begin{table}[t]
    \centering
    \caption{540 条目全新面板上的匹配覆盖率结果。两个基线都匹配到该策略接受的 226 个条目。风险差与成本差均按策略减去基线报告，并给出配对 95\% bootstrap 区间。}
    \label{tab:main-results}
    \begin{tabular}{lcccccccc}
        \hline
        比较基线 & 接受数 & 覆盖率 & 策略风险 & 基线风险 & 风险差 & 策略成本 & 基线成本 & 成本差 \\
        \hline
        验证器阈值 & 226 & 0.4185 & 0.1726 & 0.5664 & -0.3938 \([{-}0.4664,{-}0.3207]\) & 0.8833 & 0.9352 & -0.0519 \([{-}0.2019,0.1000]\) \\
        具成本感知的验证器 top-\(k\) & 226 & 0.4185 & 0.1726 & 0.5133 & -0.3407 \([{-}0.4172,{-}0.2669]\) & 0.8833 & 0.8370 & 0.0463 \([{-}0.0908,0.1871]\) \\
        \hline
    \end{tabular}
\end{table}

这一总体结果并非由某一个主题模型单独驱动。当对每个模型跨三个面板汇总结果时，该策略对 \texttt{gpt-4.1-mini} 接受了 180 个条目中的 73 个，对 \texttt{gpt-4.1-nano} 接受了 77 个，对 \texttt{gpt-4o-mini} 接受了 76 个，对应覆盖率分别为 40.56\%、42.78\% 和 42.22\%。相应的被接受答案风险分别为 16.44\%、18.18\% 和 17.11\%，而匹配阈值基线在相同三个模型汇总上的风险分别达到 52.05\%、59.74\% 和 57.89\%，更强的具成本感知 top-\(k\) 基线则分别达到 46.58\%、53.25\% 和 53.95\%。该策略在三个模型上的平均归一化成本分别为 0.8333、0.9056 和 0.9111，而阈值基线分别为 0.9000、0.9722 和 0.9333，这确认了匹配阈值比较在模型面板上具有方向一致性。图~\ref{fig:quality-by-task} 将同样的运行点分离可视化到任务家族层面，表明该策略的优势体现为在几乎固定的接受数量下实现更低风险，而非通过简单转向更低覆盖率获得。

\begin{figure}[t]
    \centering
    \includegraphics[width=\linewidth]{quality_by_task.png}
    \caption{各任务家族及总体上的覆盖率、被接受答案风险和归一化成本。保形测试时计算策略与匹配的验证器阈值基线之间的差异主要体现在被接受风险轴上，而更强的具成本感知验证器基线则揭示出仍然存在的成本-安全性权衡，而非消除了安全性优势。}
    \label{fig:quality-by-task}
\end{figure}

\subsection{机制分析}

该比较设计支持一种有限但具有信息量的机制分解。相对于匹配的验证器阈值基线，该策略同时结合了两个组成部分：自适应计算获取以及对所选动作施加的保形接受。由于阈值基线作用于固定存储的动作，表~\ref{tab:main-results} 中 \(-0.3938\) 的风险下降反映了这两个组成部分的联合效应。更强的具成本感知验证器 top-\(k\) 基线通过赋予基线由验证器介导的动作选择但不进行保形校准，消除了其中一部分模糊性；即使在这一压力测试下，该策略仍在相同覆盖率下保持 \(-0.3407\) 的风险优势，这表明仅凭自适应动作选择并不能解释观测到的安全性增益。同时，现有台账并未暴露固定动作的保形轨迹，因此无法从存储的工件中重构仅保形化的反事实。因而，机制性论断被有意限定在较窄范围内：证据表明，该联合策略在相同接受水平下比固定动作阈值规则以及更强的验证器引导非保形动作选择器都更安全，但并未识别出增益中究竟有多大比例仅归因于保形 ca

## 讨论

这些结果的主要实践含义在于，测试时推理计算应被作为一个选择性决策问题来管理，而不是作为追求更高平均准确率的单调搜索过程。在覆盖率匹配的运行点上，所提出的策略与 verifier-threshold 基线均接受了 540 个条目中的 226 个，对应 41.85\% 的覆盖率；然而，被接受答案的风险从 56.64\% 降至 17.26\%，下降了 39.38 个百分点。这一差距过大，不可能仅由阈值的边际调节来解释，而是表明决策顺序本身具有重要影响：在决定是否接受最终答案之前，先决定是否值得获取额外计算，会以实质上更安全的方向改变被接受集合的构成。这一观察补充了既有关于 inference-time scaling、chain-of-thought 和 self-consistency 的研究；这些研究表明，额外推理可以提升任务表现，但其本身并未规定进一步计算应在何时停止，或答案应在何时被拒绝 \citep{wei2022chainofthought, wang2023selfconsistency, snell2024scaling}。它还相对于仅用于 reranking 的用途，更明确了 verifier 的操作性角色，因为 verifier score 不再只是一个排序统计量，而成为同时用于计算获取与答案接受的控制信号 \citep{cobbe2021training, lightman2023verify}。在算术错误、事实性 hallucinations 和 buggy code 会带来不对称下游成本的部署场景中，相关的量通常是被接受子集的可靠性，而非对所有 prompts 的无条件平均值。因此，当前结果主张应通过覆盖率匹配条件下的风险比较来评估推理系统，因为这种比较可以防止一个系统仅仅由于更激进地 abstain 而显得更安全 \citep{geifman2017selective, geifman2019selectivenet, schuster2022confident}。

与此同时，也应以适当的审慎态度解读这些证据，因为本研究建立的是一个强而窄的经验性主张。新的评估包含 540 个条目，涵盖 GSM8K、TruthfulQA 和 MBPP，涉及三个 subject models 和九个 model-panel cells；这一规模足以揭示显著的安全效应，但相对于异质性语言模型推理基准的变异性而言仍然有限 \citep{lin2022truthfulqa, austin2021programsynthesis}。成本结果尤其受到边界约束：该策略的归一化成本为 0.8833，而覆盖率匹配的阈值基线为 0.9352；然而，成本差异的 bootstrap 区间跨越了零，因此本文只能为描述性的效率优势提供辩护，而不能提出普遍占优的主张。strict-Pareto 结果的混合记录进一步强化了这一谨慎立场，因为 9 个 threshold/top-\(k\) 检查中有 7 个通过，而另外 2 个失败，原因在于更低的被接受答案风险伴随着小幅成本上升。更根本地说，conformal calibration 并不能消除性能对 verifier score 质量与稳定性的依赖；如果该分数不再能够有效地区分可信与不可信的输出，那么计算选择阶段与接受阶段都会同时退化。这一担忧与更广泛的 conformal 文献是一致的：后者在既定假设下可为经过校准的程序提供强有力的有限样本保证，但并不能消除模型设定错误、nonexchangeability 或基础分数分布中与任务相关的偏移 \citep{lei2018distributionfree, angelopoulos2022conformal, angelopoulos2024conformalrisk, ulmer2024nonexchangeable}。因此，本文在 protocol 上将 confirmatory fresh-panel evidence 与 replay-based sensitivity evidence 分离，并非次要的记账安排，而是关于这些结果究竟确立了什么、没有确立什么这一实质性主张的一部分。

这些发现还连接了两个往往被分开研究的领域：conformal risk control 与自适应推理时间分配。selective prediction 文献清楚表明，经校准的 abstention 可以提高被接受预测的可靠性，而近期的 conformal 方法则将这一逻辑扩展到更丰富的损失形式与结构化输出 \citep{geifman2017selective, geifman2019selectivenet, angelopoulos2022conformal, angelopoulos2024conformalrisk, kumar2023conformal}。与此同时，关于语言模型推理的研究表明，多样本生成、deliberation 与 verification 能够实质性改变基准结果，尤其是在涉及 arithmetic decomposition、truthfulness 和 code synthesis 的任务上 \citep{wei2022chainofthought, wang2023selfconsistency, cobbe2021training, lin2022truthfulqa, austin2021programsynthesis}。本研究表明，当这些研究脉络围绕同一个 estimand 结合起来时，其效用最大：即系统在自适应地花费计算之后愿意发布的答案中的错误率。在这一视角下，conformal machinery 不再只是静态置信分数之外的一个包装层，测试时计算也不再只是受预算约束的搜索程序；相反，二者都成为风险受控决策流水线的组成部分。对于答案效用高度不连续的领域，这一框架可能尤为重要，因为少量高度可见的失败就可能压倒许多低风险正确响应所带来的价值。它也有助于澄清为何覆盖率匹配比较在方法论上居于核心地位：没有这种比较，就无法区分被接受集合质量的真实提升与 abstention 激进程度的变化。从这个意义上说，这一贡献与其说是一种普适配方，不如说是针对结合了生成、验证与拒答的推理流水线的一项严格评估原则。

若干未来工作方向可直接从当前证据的边界中推导出来。第一，是将 calibration 从单一全局运行点扩展到 cell-aware 或 shift-aware 的程序，以更好地容纳 benchmarks、models 和 prompt families 之间的异质性；distribution shift 与 nonexchangeability 条件下的 distribution-free prediction 已经强调了这一问题 \citep{lei2018distributionfree, ulmer2024nonexchangeable}。第二，是丰富 action space，使计算决策不仅包括采样推理轨迹的数量，还包括 verifier 变体、tool use 或基于执行的检查；这对于 programming tasks 可能尤其有价值，因为其语义正确性有时可以被直接测试 \citep{austin2021programsynthesis}。第三个方向，是从标量 verifier scores 转向更丰富的不确定性总结，将答案层面的置信度与分歧、执行结果或过程信号结合起来，从而将 conformal acceptance 与对推理质量更具信息量的概念联系起来 \citep{cobbe2021training, lightman2023verify, quach2024conformal, zecchin2024llmvalidity}。此外，研究 target-risk formulations 也将具有价值，即将校准目标设定为预先规定的被接受答案损失水平，而不只是覆盖率匹配比较，因为这样的目标天然地与操作性安全预算相一致 \citep{angelopoulos2024conformalrisk, kumar2023conformal}。更广泛地说，还需要规模更大、时间上更新更及时的评估，以判断所观察到的风险从 56.64\% 降至 17.26\% 的幅度在模型更新与 benchmark drift 下能在多大程度上保持稳定，尤其是对于 truthfulness tasks，因为其失效模式对 prompt wording 和 world knowledge 高度敏感 \citep{lin2022truthfulqa}。当前结果有理由支持一种审慎的乐观态度，即 conformal test-time compute 可以使被接受答案显著更安全；但它们同样清楚表明，关键的科学对象是一个关于风险、覆盖率与成本的前沿，而不是某个单一、普遍最优的运行点。

## 结论

本文提出了一种用于可靠推理的 verifier-assisted conformal test-time compute policy，将计算获取与答案接受统一视为一个风险敏感的决策问题，从而在统一的部署场景中将 adaptive inference、selective prediction 与 conformal calibration 连接起来 \citep{snell2024scaling, geifman2017selective, angelopoulos2022conformal}。在涵盖 GSM8K、TruthfulQA 和 MBPP 的一项全新 540 个样本评估中，该方法在接受答案数量为 226、coverage 为 41.85\% 时，与 verifier-threshold baseline 持平，同时将 accepted-answer risk 从 56.64\% 降至 17.26\%，对应的 risk difference 为 $-0.3938$，其 95\% bootstrap interval 为 [$-0.4664$, $-0.3207$]。同一比较还显示出更低的平均 normalized cost，即 0.8833 对 0.9352，尽管 cost difference 的区间跨越零，因此这一区别只能支持描述性的效率结论，而不能支持普遍性的效率主张。面对更强的 cost-aware top-\(k\) stress test，该策略在 coverage 匹配时依然明显更安全，将 accepted-answer risk 降低了 $-0.3407$，其 95\% interval 为 [$-0.4172$, $-0.2669$]，这表明该改进并不能仅由简单的 verifier-threshold heuristic 来解释。这些结果通过将估计目标聚焦于 accepted set 的风险，而非无条件 benchmark accuracy 或 generated-set validity，拓展了既有关于 reasoning-time scaling、verifier-guided selection 以及 abstention-calibrated uncertainty 的研究 \citep{cobbe2021training, quach2024conformal, zecchin2024llmvalidity}。与此同时，9 个 model-panel cells 上严格 Pareto 证据的混合结果也凸显出，conformal control 并不能消除底层的 risk-cost frontier，而是使其 operating points 更加明确，并且能够在统计上接受审计 \citep{lei2018distributionfree, angelopoulos2024conformalrisk}。一个自然的下一步，是开发能够在模型、领域以及变化的 prompt distributions 之间自适应的 nonexchangeable 和 task-conditional conformal policies，同时在更广泛的推理与 code-generation 场景中保留可解释的 accepted-answer guarantees \citep{ulmer2024nonexchangeable, kumar2023conformal, lin2022truthfulqa, austin2021programsynthesis}。
