# Auto Agent · ARA & AMRA

- **[ARA · Auto Research Agent](ARA/README.md)** 把研究提案转成实验计划，执行任务、核验结果并生成分析报告，支持中断恢复和指标复算。
- **[AMRA · 数学研究智能体](AMRA/README.md)** 将数学命题拆成引理和证明子目标，用 Lean 4 构建和检查形式化证明。

## ARA 的实验恢复和结果校验

- **中断恢复**。继续运行时，复用已完成且通过输入、代码和产物校验的任务，重跑未完成任务和受影响的下游任务。
- **独立复算**。生成报告前，从逐条预测记录复算已声明的准确率、平均绝对误差（MAE）和均方根误差（RMSE）。报告列出原值和复算值，指标不符或证据文件发生变化时会阻止生成。

## 试跑离线恢复

按 [安装说明](ARA/README.md#running) 准备 Python 和依赖。从仓库根目录运行。演示使用内置样例，无需模型账号或 Docker。

~~~bash
cd ARA
python -m scripts.demo_resume
~~~

演示会在实验规划阶段结束工作进程，再启动恢复。终端会显示研究提案已复用、规划阶段已完成。

[启动运行面板和 Docker 实验](ARA/README.md#running) · [提交前检查路径](ARA/README.md#checking-repository-paths)
