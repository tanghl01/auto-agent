# ARA 容器构建与运行

ARA 的命令行、运行面板和工作进程在宿主机上运行，负责调用真实模型 API、生成实验代码和保存任务状态。执行 Python 实验时，工作进程通过本机 Docker Engine 为每次尝试启动临时容器。容器只收到实验脚本和已声明的输入，不联网。模型密钥由宿主进程读取。

## 1. 准备环境

- Windows 使用 Docker Desktop 的 Linux 容器引擎。若从 WSL 执行命令，在 Docker Desktop 开启对应发行版的 WSL 集成。Linux 使用本机 Docker Engine。 [Docker Desktop 与 WSL 2](https://docs.docker.com/desktop/features/wsl/)
- 宿主机用 Python 3.11 或 3.12。运行面板还需要 Node.js 22。运行到 PDF 报告或论文阶段时，在宿主机安装 `pdflatex` 和 `bibtex`。 [ARA 安装步骤](../README.md#running)
- 在启动 ARA 的终端里配置所选服务商的 API 密钥。下文以已经配置有效 `DEEPSEEK_API_KEY` 为例。 [服务商与密钥变量](../README.md#hosted-model-apis)

下文命令都从仓库内的 `ARA` 目录运行。先用 `docker info` 确认能连接本机 Docker Engine，且 `OSType` 是 `linux`。

## 2. 构建和检查实验镜像

Windows PowerShell、Linux 和 WSL 都可以执行以下命令。

```text
docker info --format "{{.OSType}}"
docker build -f Dockerfile.experiment -t ara-experiment:local .
docker image inspect ara-experiment:local --format "{{.Id}}"
docker run --rm --pull=never --network=none --read-only --user 65534:65534 ara-experiment:local python -c "import numpy, pandas, scipy, sklearn, matplotlib, PIL; print('ARA runtime OK')"
```

最后一条打印 `ARA runtime OK`，说明本地镜像可以在断网和只读根文件系统的条件下启动 Python 并导入基础依赖。[基础镜像定义](../Dockerfile.experiment)

镜像的 Python 依赖在构建时安装。若任务需要额外的包，可以创建自己的 Dockerfile。下面以在基础镜像上加一个固定版本的 Seaborn 为例。

```dockerfile
FROM ara-experiment:local
RUN python -m pip install --no-cache-dir seaborn==0.13.2
```

保存为 `Dockerfile.experiment.custom`，执行 `docker build -f Dockerfile.experiment.custom -t ara-experiment:science-v1 .`。在实际使用的配置中将 `execution.docker_image` 改为 `ara-experiment:science-v1`。为每个依赖版本使用独立镜像标签，并记录镜像 ID。恢复时使用原标签对应的镜像，避免同一个标签指向不同的运行环境。 [Docker 构建上下文](https://docs.docker.com/build/concepts/context/)

## 3. 配置执行和数据

`config.yaml` 中与 Docker 实验直接相关的默认项如下。

```yaml
execution:
  backend: docker
  docker_image: ara-experiment:local
  docker_memory: 2g
  timeout: 1800
  max_retries: 3
resources:
  max_cpu_cores: 3
parallel_runtime:
  enabled: true
  stage_limits:
    experiment: 1
```

单次尝试默认限制 3 个 CPU 核、2 GiB 内存和 1,800 秒，每个任务最多尝试 3 次，实验阶段并发默认 1。Docker 自动清理正常退出的任务容器。当前启动参数按 CPU 运行，宿主机检测到 GPU 时实验容器仍需单独的 GPU 透传支持。 [执行配置](../config.yaml) · [容器启动参数](../ara/tools/sandbox.py) · [Docker 资源限制](https://docs.docker.com/engine/containers/resource_constraints/)

把数据文件预先放进项目目录。实验计划 `exp/task_plan.json` 用 `input_files` 声明项目内的相对路径，用 `required_output_files` 声明相对于任务工作目录的产物，用 `required_result_fields` 声明 `results.json` 的必需字段。声明了 `dependencies` 的任务会收到上游的 `results.json`。若还需要上游的 CSV、图片等文件，在 `input_files` 里单独列出。模型生成的脚本可以在容器的临时工作目录写产物。

## 4. 用真实模型启动任务

**命令行**

先按安装文档准备虚拟环境，再执行以下命令。将服务商、模型和课题换成你的配置。这个步骤从选题开始，调用真实模型，执行到实验阶段结束。 [安装步骤](../README.md#running)

```text
python -m ara --provider deepseek --model deepseek-flash --name calibration-run --stop-after experiment "小样本分类任务中的概率校准"
```

首次验证 API 密钥时可把 `--stop-after experiment` 改为 `--stop-after ideation`。要验证容器调用，运行到 `experiment` 并确认执行报告里有成功的任务。

**面板**

Linux 或 WSL 在配置好模型密钥的终端执行 `bash frontend/start.sh`。在 Windows PowerShell 执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pip install -r frontend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m frontend.api_server
```

打开 `http://127.0.0.1:8000`，选择「启动新项目」，填写研究主题，选择 API 服务商和模型，将「运行到」设为实验阶段。Windows 的前台服务用 Ctrl+C 停止。Linux 或 WSL 可在同一个运行配置下执行 `bash frontend/stop.sh`。

远程使用时，可在服务器上同时运行 ARA 与 Docker Engine，让面板保持监听回环地址。再从本机执行 `ssh -NT -L 8000:127.0.0.1:8000 user@server`，打开本机的 `http://127.0.0.1:8000`。需要通过域名提供面板时，使用同源 HTTPS 并启用访问令牌。 [远程访问和恢复配置](../README.md#runtime-and-recovery)

## 5. 检查产物、验证容器、恢复任务

- 在 `projects/<项目名>/exp/execution_report.json` 查看实验完成情况。单个任务的 `status.json`、`stdout.txt`、`stderr.txt` 和 `results.json` 位于 `projects/<项目名>/exp/<任务 ID>/`。面板的任务库和运行日志在 `.ara-runtime`，也可通过 `ARA_RUNTIME_DIR` 指定。
- 在测试环境运行真实 Docker 回归测试，可以检查容器进程用户、环境和文件隔离、断网以及超时。这个检查独立验证容器本身。 [真实容器测试](../tests/test_runtime_recovery.py)

```bash
python -m pip install pytest -r frontend/requirements.txt
ARA_TEST_DOCKER_IMAGE=ara-experiment:local python -m pytest -q tests/test_runtime_recovery.py -k real_container
```

```powershell
python -m pip install pytest -r frontend/requirements.txt
$env:ARA_TEST_DOCKER_IMAGE = "ara-experiment:local"
python -m pytest -q tests/test_runtime_recovery.py -k real_container
```

- 任务中断后，在面板选择恢复，或在原 CLI 命令上加 `--resume-run <运行 ID>`。恢复时沿用原项目、主题、配置、阶段范围和模型。已校验的任务会复用，未完成任务会重跑。修改镜像标签或配置后，用新运行验证。保留项目目录和运行状态目录，可以在服务重启后继续查看历史或恢复任务。

## 6. 常见故障

| 现象 | 检查和处理 |
| --- | --- |
| 无法连接 Docker daemon | 先运行 `docker info`。Windows 启动 Docker Desktop 并确认在使用 Linux 容器，WSL 检查当前发行版的集成。 |
| 本地找不到镜像 | 对照 `execution.docker_image` 与 `docker image ls` 的标签。在 ARA 使用的同一个 Docker Engine 构建镜像。 |
| `ModuleNotFoundError` | 用第 2 节的镜像检查命令确认依赖，将缺失的包加进 Dockerfile 并重建。 |
| 容器里找不到数据文件 | 检查项目内文件是否实际存在，核对实验计划的 `input_files` 和脚本里的相对路径。 |
| 退出码 124 或 137 | 124 通常是超时。137 表示进程被强制终止，结合任务日志、Docker 事件和宿主机资源判断是否触发内存限制。 |
| 模型 API 返回 401 | 检查宿主进程的服务商和 API 密钥。通过面板运行时，更新环境后重启面板再发起任务。 |
