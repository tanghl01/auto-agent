# Zenodo 支撑材料发布指南

## 发布规则

ARA 将内部研究过程、公开分发和永久归档分开管理：

| 材料类型 | `support.publication.mode` | 公开位置 | 论文引用 |
|---|---|---|---|
| 静态支撑材料、最终脚本、结果表、附录、数据说明 | `zenodo_only` | Zenodo | 具体 Version DOI |
| 需要安装、持续维护、Issue 或二次开发的软件 | `github_zenodo` | GitHub + Zenodo 快照 | 具体 Version DOI |
| 已放弃且无公开复用价值的论文 | `not_required` | 不发布 | 不适用 |

GitHub 不是 DOI 的替代品。`github_zenodo` 模式下，GitHub 用于维护，Zenodo 保存论文所对应的不可变版本。默认策略登记在 `paper_inventory/config.json#support_publication`；单篇论文可在 `support.publication` 中覆盖。

## 元数据结构

```json
"support": {
  "publication": {
    "mode": "zenodo_only",
    "status": "prepared",
    "package_files": [
      "/absolute/local/path/paper-support.zip"
    ],
    "zenodo": {
      "environment": "sandbox",
      "upload_type": "other",
      "access_right": "open",
      "license": "cc-by-4.0",
      "version": "1.0.0",
      "keywords": ["reproducibility", "supporting materials"]
    }
  }
}
```

`package_files` 可以不写入仓库，而在命令中用 `--file` 指定本地材料包。不要把访问令牌、受限数据、审稿意见或作者隐私信息放进配置或材料包。

发布后登记：

```json
"support": {
  "publication": {
    "mode": "zenodo_only",
    "status": "published",
    "zenodo": {
      "environment": "production",
      "deposition_id": 12345678,
      "record_id": 12345678,
      "concept_record_id": 12345677,
      "concept_doi": "10.5281/zenodo.12345677",
      "version_doi": "10.5281/zenodo.12345678",
      "record_url": "https://zenodo.org/records/12345678",
      "version": "1.0.0",
      "published_at": "2026-07-20T12:00:00Z"
    }
  }
}
```

只有 `version_doi` 已登记时，ARA 才把支撑材料标记为“Zenodo 已归档”。仅有 GitHub URL 只算部分完成。

## 账号后置配置

当前代码不需要账号即可扫描、显示和预检。拿到账号后：

1. 先分别注册 Zenodo Sandbox 和正式站账号，并创建具有 `deposit:write`、`deposit:actions` 权限的访问令牌。
2. 从模板建立本地配置，文件本身已被 Git 忽略：

```bash
cp paper_inventory/.env.example paper_inventory/.env
chmod 600 paper_inventory/.env
set -a
source paper_inventory/.env
set +a
```

3. Sandbox 使用 `ZENODO_SANDBOX_ACCESS_TOKEN`；正式站使用 `ZENODO_ACCESS_TOKEN`。令牌不得写入 `config.json`、命令行参数、Issue、PR 或日志。

默认环境是 `sandbox`。正式站操作必须同时指定 `--environment production --confirm-production`，以免误发。

## 发布流程

### 1. 本地预检

预检不访问 Zenodo，也不需要账号：

```bash
python3 -m paper_inventory zenodo plan \
  --paper-id 20260525mathgraph0004 \
  --file /absolute/path/paper-support.zip
```

预检检查作者、Zenodo 元数据、文件存在性、重名、总数、总大小，并输出每个文件的 SHA-256。`ready: true` 后才能创建草稿。

### 2. Sandbox 草稿

```bash
python3 -m paper_inventory zenodo create-draft \
  --paper-id 20260525mathgraph0004 \
  --environment sandbox \
  --file /absolute/path/paper-support.zip
```

该命令只创建可删除的草稿并上传文件，不会注册正式 DOI。登录 Sandbox 后人工检查标题、作者顺序、单位、许可证、文件清单和匿名要求。
命令同时输出 `config_registration`；核对后，必须先把其中的环境和草稿 `deposition_id`
写入该论文的 `support.publication`。后续发布只接受与这条库存登记完全匹配的草稿。

### 3. 显式发布

Sandbox 验证通过后，使用正式站令牌重新创建 production 草稿。发布是不可逆操作，必须同时确认环境和论文 ID：

```bash
python3 -m paper_inventory zenodo publish \
  --paper-id 20260525mathgraph0004 \
  --environment production \
  --deposition-id 12345678 \
  --confirm-production \
  --confirm-paper-id 20260525mathgraph0004
```

`publish` 会在访问 Zenodo 前核对：所选环境、`deposition_id` 和库存中的论文登记必须一致。
命令输出新的 `config_registration`，将其中的 Zenodo 编号、Concept DOI、Version DOI 和版本号人工核对后合并进该论文的 `support.publication`，再运行：

```bash
python3 -m paper_inventory scan
```

### 4. 返修后的新版本

文件发生实质变化时，从最新的具体版本创建新版本草稿：

```bash
python3 -m paper_inventory zenodo new-version \
  --paper-id 20260525mathgraph0004 \
  --environment production \
  --deposition-id 12345678 \
  --confirm-production \
  --file /absolute/path/paper-support.zip
```

新版本草稿会继承上一版文件，因此更新同一材料包时应保持稳定文件名，让上传覆盖草稿中的旧文件；需要删除或拆分文件时先在 Zenodo 草稿页面核对文件清单。检查并发布新草稿后，更新 `version_doi`、`record_id`、`version` 和 `published_at`；`concept_doi` 保持不变。论文正文引用能够精确复现实验的 Version DOI。
`new-version` 只接受该论文库存中已登记的已发布 deposition/record ID；命令返回新草稿的
`config_registration`，发布新草稿前也必须先将它登记回同一论文。

## 发布前门禁

- 确认材料包不含令牌、Cookie、私钥、原始审稿意见和个人敏感信息。
- 确认数据允许再分发；不能再分发时只提供来源、版本、下载脚本和校验值。
- 确认代码、数据、图片分别使用合适许可证，不默认替作者作出授权决定。
- 双盲投稿前确认 Zenodo 公开元数据不会暴露作者身份；必要时延后正式发布或使用经过批准的匿名方案。
- `github_zenodo` 必须登记固定 release/commit；论文仍引用 Zenodo Version DOI。
- 发布后把 DOI 写回 `paper_inventory/config.json`，不要只依赖 Zenodo 网页或聊天记录。

接口实现依据 Zenodo 官方的 [REST API](https://developers.zenodo.org/)、[记录生命周期](https://help.zenodo.org/docs/deposit/about-records/) 和[版本管理](https://help.zenodo.org/docs/deposit/manage-versions/)说明。
