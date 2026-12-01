# Auto Agent · ARA & AMRA

- **[ARA · Auto Research Agent](ARA/README.md)** 把研究提案转成实验计划，执行任务、核验结果并生成分析报告，支持中断恢复和指标复算。
- **[AMRA · 数学研究智能体](AMRA/README.md)** 将数学命题拆成引理和证明子目标，用 Lean 4 构建和检查形式化证明。

## ARA 的实验恢复和结果校验

- **中断恢复**。继续运行时，复用已完成且通过输入、代码和产物校验的任务，重跑未完成任务和受影响的下游任务。
- **独立复算**。生成报告前，从逐条预测记录复算已声明的准确率、平均绝对误差（MAE）和均方根误差（RMSE）。报告列出原值和复算值，指标不符或证据文件发生变化时会阻止生成。

## 使用真实模型 API

支持 OpenAI、Claude、Gemini、DeepSeek、通义千问、Kimi、智谱 GLM、豆包、MiniMax、Grok、Mistral 和 OpenRouter。面板可选择服务商和常用模型，也可填写账号支持的模型或推理接入点 ID。密钥在运行 ARA 的环境中配置。 [安装文档](ARA/README.md#running) · [API 配置](ARA/README.md#hosted-model-apis)

例如，设置 `DEEPSEEK_API_KEY` 后，从仓库根目录运行下面的命令。它会调用 DeepSeek 生成研究提案并在选题阶段结束。

~~~text
cd ARA
python -m ara --provider deepseek --model deepseek-flash --stop-after ideation "小样本分类任务中的概率校准"
~~~

[容器构建与运行](ARA/docs/docker.zh.md) · [安装和启动面板](ARA/README.md#running) · [提交前检查路径](ARA/README.md#checking-repository-paths)
