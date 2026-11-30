# ARA · Auto Research Agent

ARA 把研究提案、实验计划、代码执行、结果校验和论文写作串成可复查的流程。运行记录按任务 ID 保存，实验复用会核对输入、代码和产物。形式化数学能力见 [AMRA](AMRA/)。

## 三分钟恢复演示

使用 Python 3.11 或 3.12。演示使用内置样例，无需模型账号或 Docker。

~~~bash
cd ARA
python -m pip install -r requirements.txt
python -m scripts.demo_resume
python -m scripts.demo_resume --discard-proposal
~~~

第一遍会终止一个正在运行的工作进程，然后从未完成的阶段恢复。第二遍会删除样例产物，验证系统能检测缺失并从对应阶段重跑。

## 运行面板

正式实验默认在 Docker 中执行。在 ARA 目录构建实验镜像，再启动面板。

~~~bash
docker build -f Dockerfile.experiment -t ara-experiment:local .
bash frontend/start.sh
~~~

浏览器打开 [本地面板](http://127.0.0.1:8000)。Windows 启动命令、模型配置和共享部署见 [ARA 使用说明](ARA/README.md#running)。

## 提交前检查路径

在仓库根目录运行以下命令。第一条检查暂存区新增的路径和改名后的路径，第二条扫描当前所有已跟踪的文件并列出问题。

~~~powershell
python -B .github/scripts/check_repo_paths.py --staged
python -B .github/scripts/check_repo_paths.py --all
~~~

新路径的预算是 180 个 UTF-16 代码单元，给 Windows 检出目录留出余量。GitHub 的 [路径检查](.github/workflows/paths.yml) 同时覆盖 ARA 和 AMRA，也检查 Windows 保留文件名、非法字符及大小写冲突。

新增实验和复现包时可以用短运行 ID 命名目录。完整研究主题、输入和产物来源写在清单里。旧路径保留在全量检查报告中，ARA 的运行时检查只检出所需源码和测试夹具。
