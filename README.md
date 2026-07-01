# 多源文档智能问答 Agent

本项目实现 AI 研发工程师实操题的题目三：多源文档智能问答 Agent（RAG）。

系统把“知识库”和“Agent”拆成两个可操作对象：先创建或选择知识库，配置 embedding 模型和文档来源；再创建或选择 Agent，绑定知识库、选择 LLM 模型并保存预置问题。内置 5 篇示例文档作为默认知识库，3 个验收问题作为默认 Agent 的预置问题。

## 功能

- 知识库管理：内置示例知识库、列表页、新建知识库、详情页、上传 `.md` / `.txt` 文档
- Agent 管理：列表页、详情页、创建 Agent、绑定知识库、选择 DeepSeek 模型、维护预置问题和聊天验证
- 模型管理：独立菜单配置 LLM / Embedding 模型，知识库和 Agent 创建时从模型目录选择
- 文档原文存储：MinIO
- 向量检索：Milvus
- Agent 编排：LangGraph
- 长任务索引：Temporal
- LLM：DeepSeek OpenAI-compatible API
- Embedding：默认使用本仓库内置 `/embed` 服务，也支持同 Docker 网络下的外部服务和 FastGPT/OpenAI-compatible endpoint
- 可观测：Langfuse 可选启用
- 审计：AgentLedger 本地 SQLite 审计账本
- Web UI：React + Vite 工作台，在回答中展示引用、run id、trace id 和拒答状态

## 架构图

系统架构：

![系统架构](docs/architecture.svg)

处理流程：

![处理流程](docs/rag-flow.svg)

## 快速启动

默认启动方式会在 Docker 中拉起完整依赖栈：

- `app`：FastAPI + React 静态页面
- `worker`：Temporal 索引任务 worker
- `minio`：文档对象存储
- `milvus`：向量数据库
- `postgres` + `temporal` + `temporal-ui`：索引工作流
- `embedding`：轻量 `/embed` 兼容服务
- `minio-init`：初始化 `knowledge-docs` bucket

### 1. 准备配置

```bash
./scripts/bootstrap.sh
```

`.env` 会随启动脚本从 `.env.example` 自动创建。DeepSeek key 有两种配置方式：

1. 启动前写入 `.env`，默认 DeepSeek 模型会在首次建库时读取该 key。
2. 启动后在 Web UI 左侧“模型”菜单里编辑 DeepSeek 模型，直接填写 API Key 并保存。

如果 `.env` 中暂时没有真实 key，服务仍然可以启动；只是在配置模型 key 之前，Agent 问答不能正常调用 DeepSeek。

```bash
DEEPSEEK_API_KEY=sk-xxx
APP_PORT=18080
```

### 2. 一键启动完整 Docker 服务

Mac/Linux 宿主机执行：

```bash
./start_mac.sh
```

默认 `MODE=standalone`，对方 clone 仓库后不需要本机已有 `docker-infra`，脚本会通过 Docker Compose 启动本项目需要的 MinIO、Milvus、Temporal/Postgres、Embedding、App 和 Worker。

如果开发机已经有可复用的 `docker-infra`，可以显式切到精简模式，只启动本项目 app、worker 和 bucket 初始化任务：

```bash
MODE=infra ./start_mac.sh
MODE=infra ./restart_mac.sh
MODE=infra ./stop_mac.sh
```

`MODE=infra` 需要外部网络 `infra` 下已有 `minio`、`milvus`、`temporal`、`embedding` 等网络别名；对外提交和验收建议使用默认 `standalone`。

说明：`start_mac.sh` / `restart_mac.sh` / `stop_mac.sh` 是 Mac/Linux 宿主机脚本，用于管理 Docker Compose。当前交付版本不把这套宿主机脚本纳入自动化验证，验收时可按实际 Docker 环境执行。

容器内脚本：

- `start.sh`：Docker 容器入口，根据 `SERVICE=app|worker|embedding` 启动对应进程。
- `restart.sh`：在容器内向 PID 1 发送 HUP，重启当前服务进程。
- `stop.sh`：在容器内向 PID 1 发送 TERM，停止当前容器服务。

也可以直接使用 Compose 启动完整依赖栈：

```bash
docker network create infra
docker compose --profile standalone up -d --build
```

常用访问地址：

- Web UI：http://localhost:18080
- MinIO Console：http://localhost:9001
- Temporal UI：http://localhost:8088
- Langfuse：默认不随 standalone 启动，未配置时不影响主流程

如果修改了 `.env` 中的 `APP_PORT`，Web UI 端口以实际配置为准。

如果只想复用已有 `docker-infra`，可以直接使用 Compose 精简启动：

```bash
docker compose up -d --build app worker
```

### 3. 页面配置与验证

1. 打开 `http://localhost:18080`。
2. 进入“模型”菜单，确认 DeepSeek LLM 模型已配置 API Key；如果 `.env` 未填写 key，可以直接在页面编辑并保存。
3. 进入“知识库”菜单，打开“内置示例知识库”，点击“重建索引”，等待文件状态变为“已就绪 100%”。
4. 进入“Agent”菜单，打开“文档问答 Agent”，确认已绑定内置示例知识库和 DeepSeek 模型。
5. 点击三个预置问题进行问答，确认回答下方展示引用来源、分数、Run id 和 LLM 调用状态。
6. 输入知识库外问题，例如“公司今年的销售额是多少？”，确认系统返回「知识库中未找到」且显示未调用 LLM。

### 4. 停止或重启

```bash
./restart_mac.sh
./stop_mac.sh
```

## AI 使用说明

- 开发过程使用 AI Coding 工具辅助生成、调整和检查代码，核心架构、技术选型、验收口径和最终修改由人工确认。
- 运行时 Agent 先通过 Milvus 检索当前知识库，再把命中的上下文交给 DeepSeek 生成答案；没有命中时不调用 LLM，直接返回「知识库中未找到」。
- LLM 模型在“模型”菜单维护，必须配置 `base_url`、模型名称和 API Key；默认示例使用 DeepSeek OpenAI-compatible API。
- Embedding 模型同样在“模型”菜单维护；默认 `local_http` embedding 服务不需要 API Key，FastGPT/OpenAI-compatible embedding endpoint 需要按实际服务填写 API Key 和维度。
- 回答页会展示引用来源、章节/片段摘要、Milvus 分数、AgentLedger run id 和 Langfuse trace id 或未启用状态，便于核验答案是否来自知识库。

## 模型配置

默认模型配置集中在 [config/example.yaml](config/example.yaml) 的 `model_catalog`，页面“模型”菜单也可以新增运行时模型：

- `model_catalog.llm`：Agent 可选 LLM，例如 `deepseek-chat`、`deepseek-reasoner`
- `model_catalog.embedding`：知识库可选 embedding，例如 `infra-bge-small-zh`、`fastgpt-bge-m3`
- 页面新增或修改的模型会写入 `data/storage/app/app.db`
- 模型配置包含 `provider`、`base_url`、`api_key`、`model`、`dimension`、`batch_size`、`timeout_seconds`
- API 不返回明文 key，只返回该模型是否已配置 key

运行时配置流程：

1. 打开“模型”菜单，编辑或新增 LLM 模型，填写 `Provider`、`Base URL`、`模型名称`、`API Key`、超时等参数。
2. 打开“知识库”菜单，创建知识库并选择一个 Embedding 模型；上传 `.md` / `.txt` 后会自动触发索引。
3. 打开“Agent”菜单，创建 Agent，绑定知识库和 LLM 模型，填写预置问题、Top K 和最低分数。
4. 这些页面配置会写入 `data/storage/app/app.db`，重启容器后仍然可用。

`data/storage/app/app.db` 是运行时数据，不随 git 提交。对方 clone 仓库后首次启动会自动创建 SQLite 数据库，并从 [config/example.yaml](config/example.yaml) 初始化默认模型、内置示例知识库和默认 Agent。

默认知识库使用本仓库 standalone 内置 embedding 服务：

```bash
EMBEDDING_BASE_URL=http://embedding:8000
EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
EMBEDDING_DIMENSION=512
```

默认 `MODE=standalone` 下，`embedding` 网络别名会指向本仓库内置的 `/embed` 服务；正式接入时仍建议改为团队现有 embedding 或 FastGPT/OpenAI-compatible endpoint。

FastGPT 参考配置保留为可选模型：

```bash
FASTGPT_EMBEDDING_BASE_URL=http://host.docker.internal:3000/v1
FASTGPT_EMBEDDING_API_KEY=replace-me
```

如果选择 `fastgpt-bge-m3`，需要确认实际 embedding 维度与 `config/example.yaml` 中的 `dimension` 一致；Milvus collection 创建时会使用该维度。

关键配置字段：

| 字段 | 说明 |
| --- | --- |
| `sources.local.path` / `patterns` | 本地知识库目录和文件匹配规则，默认读取 `data/knowledge` 下的 `.md` / `.txt` |
| `sources.upload.path` / `allowed_extensions` | 页面上传文件落地目录和允许扩展名 |
| `rag.chunk_size` / `chunk_overlap` | 文档切分大小和重叠长度 |
| `agents[].top_k` / `agents[].min_score` | Agent 检索数量和拒答阈值，可在 Agent 详情页调整 |
| `model_catalog.llm[]` | 可选 LLM 模型，包含 `provider`、`base_url`、`api_key`、`model`、`timeout_seconds` |
| `model_catalog.embedding[]` | 可选 embedding 模型，包含 `provider`、`base_url`、`api_key`、`model`、`dimension`、`batch_size` |
| `knowledge_bases[]` | 初始知识库配置，包含本地目录、上传目录、Milvus collection 和 embedding 模型 |
| `observability.langfuse.*` | Langfuse 开关、地址和 key 环境变量名 |
| `temporal.*` | 索引工作流的 Temporal 地址、namespace 和 task queue |

## 验收步骤

1. 打开 Web UI：`http://localhost:18080`。
2. 在左侧“模型”菜单确认 LLM / Embedding 均可配置，DeepSeek API Key 可通过页面保存。
3. 在左侧“知识库”菜单选择“内置示例知识库”。
4. 点击“重建索引”，观察文件状态列从索引中变为“已就绪 100%”；后续上传文件会自动触发当前知识库索引。
5. 切到“Agent”菜单，选择“文档问答 Agent”。
6. 点击 Agent 内置问题：
   - 发布前需要完成哪些检查？
   - P1 故障应该怎么响应？
   - 服务上线后需要接入哪些可观测能力？
7. 输入知识库外问题：`公司今年的销售额是多少？`

内置验收问题的期望引用来源：

| 问题 | 期望命中文档 | 期望章节 |
| --- | --- | --- |
| 发布前需要完成哪些检查？ | `release-process.md` | 发布前检查 |
| P1 故障应该怎么响应？ | `incident-response.md` | P1 响应流程 |
| 服务上线后需要接入哪些可观测能力？ | `observability.md` | 日志、指标、链路追踪、告警、Agent 观测 |
| 公司今年的销售额是多少？ | 无 | 应返回「知识库中未找到」，且不调用 LLM |

期望结果：

- 知识库内问题返回 DeepSeek 组织后的答案。
- 回答中展示引用来源、章节、MinIO object key 和 Milvus 分数。
- 回答中展示 run id、AgentLedger id、Langfuse trace id 或未启用提示。
- 知识库外问题返回「知识库中未找到」，并显示未调用 LLM。

## API

- `GET /api/catalog`：查看知识库、Agent、可选模型
- `POST /api/models`：新增运行时 LLM / Embedding 模型配置
- `PUT /api/models/{model_id}`：更新 LLM / Embedding 模型配置
- `DELETE /api/models/{model_id}?kind=llm|embedding`：删除未被知识库或 Agent 引用的模型
- `POST /api/knowledge-bases`：创建知识库
- `PUT /api/knowledge-bases/{knowledge_base_id}`：更新知识库名称、描述和 embedding 模型
- `DELETE /api/knowledge-bases/{knowledge_base_id}`：删除未被 Agent 引用的知识库
- `GET /api/knowledge-bases/{knowledge_base_id}/documents`：查看知识库文档列表
- `POST /api/agents`：创建 Agent
- `PUT /api/agents/{agent_id}`：更新 Agent 名称、描述、知识库、LLM 模型、检索参数和预置问题
- `DELETE /api/agents/{agent_id}`：删除 Agent
- `GET /api/status`：查看默认知识库、Milvus、Langfuse、AgentLedger 状态
- `POST /api/reindex`：按 `knowledge_base_id` 触发 Temporal 索引工作流
- `POST /api/upload?knowledge_base_id=sample-kb`：上传 `.md` 或 `.txt` 文件，并自动触发该知识库索引
- `POST /api/ask`：按 `agent_id` 提问

提问请求：

```json
{
  "agent_id": "default-rag-agent",
  "question": "发布前需要完成哪些检查？",
  "history": []
}
```

## 运行数据

本地运行数据不会提交：

- `.env`
- `.venv/`
- `node_modules/`
- `web/dist/`
- `*.pdf`
- `data/uploads/*`
- `data/storage/*`

业务运行数据保存在 `data/storage/app/app.db`，包括模型、知识库和 Agent 配置。该数据库不提交，只提交 `.env.example`、配置、源码、示例知识库、Docker 配置和必要 `.gitkeep`。

提交邮件前还需要补充一个不超过 5 分钟的演示视频链接，覆盖启动服务、重建索引、三个内置问题、引用展示和知识库外拒答；截图可以作为补充材料。

## 设计文档

见 [docs/design.md](docs/design.md)。
