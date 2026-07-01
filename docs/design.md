# 多源文档智能问答 Agent 设计文档

## 1. 目标

本项目选择题目三：多源文档智能问答 Agent（RAG）。

目标是实现一个可在 Docker 中整体运行的 Python Agent 应用。系统支持从本地目录和页面上传接入文档，将原文存入 MinIO，将向量写入 Milvus，通过 LangGraph 编排 RAG 问答流程，使用 DeepSeek 生成最终答案，并用 Langfuse 与 AgentLedger 记录可观测数据和 Agent 执行轨迹。

产品交互上拆成两个核心对象：

- 知识库：管理文档来源、上传文件、embedding 模型、Milvus collection。
- Agent：绑定一个知识库，选择 LLM 模型，维护预置问题和检索参数。

内置 5 篇示例文档作为默认知识库 `sample-kb`，3 个验收问题作为默认 Agent `default-rag-agent` 的预置问题。

核心验收点：

- 至少 2 种文档接入方式：本地目录、Web 上传。
- RAG 流水线：文档接入、对象存储、切分、embedding、Milvus 检索、DeepSeek 生成回答。
- 回答必须带引用来源：文档名、章节、片段摘要、相似度分数。
- 检索不到相关内容时明确回复「知识库中未找到」，不编造答案。
- 支持至少 1 轮追问。
- 所有关键行为可通过 YAML / env 配置。
- 知识库和 Agent 均可在页面创建，模型从配置目录选择。
- 提供 Web UI 展示最终回答、引用、检索片段和执行状态。
- 整体通过 Docker Compose 运行；只提交实际用到并被 Compose 挂载/引用的 infra 配置。

## 2. 技术选型

后端与 Agent：

- Python 3.10+
- FastAPI：提供 Web 页面、上传接口、问答 API、索引 API。
- LangGraph：编排 Agent 状态机，包括问题改写、检索、拒答判断、生成回答、记录审计。
- Temporal：执行文档索引这类长任务，避免上传或重建索引阻塞 Web 请求。
- AgentLedger：记录 Agent 每次运行的输入、节点状态、工具调用、最终输出，便于审计和演示。
- Pydantic：定义请求、响应、配置和内部状态模型。

LLM 与 embedding：

- DeepSeek Chat：通过 OpenAI-compatible API 生成回答。
- Embedding 模型：默认使用本仓库 standalone `/embed` 服务，也支持同 Docker 网络下的外部服务和 FastGPT/OpenAI-compatible embedding endpoint。
- 支持通过 `model_catalog` 配置切换 provider、base_url、api_key、model、dimension。

存储与检索：

- MinIO：文档原文对象存储，默认由本仓库 standalone profile 启动。
- Milvus：向量数据库，保存 chunk embedding 和 metadata，默认由本仓库 standalone profile 启动。
- Temporal/Postgres、MinIO、Milvus、embedding 服务默认通过本仓库 Compose 启动；开发机已有外部 `docker-infra` 时可显式使用 `MODE=infra` 复用同网络下的服务。

可观测与审计：

- Langfuse：记录 LLM prompt、completion、latency、token 等观测数据。
- AgentLedger：记录 Agent 运行账本，包括每个节点输入输出、检索结果、拒答原因、引用来源。

前端：

- React + TypeScript + Vite：实现工作台型 Web UI。
- lucide-react：按钮和状态使用常见图标。
- 页面和交互参考工程型控制台的设计方向：高信息密度、清晰状态、三栏工作区、避免营销页。
- Docker 构建时编译前端产物，由 FastAPI 静态托管，提交给对方后不需要单独启动前端服务。

部署：

- Dockerfile：构建应用容器。
- docker-compose.yml：默认支持 standalone 完整依赖栈，也保留 `MODE=infra` 下复用外部 Docker 网络 `infra` 的精简启动能力。
- start.sh / restart.sh / stop.sh：容器内服务脚本，由 Dockerfile 和 docker-compose 调用。
- start_mac.sh / restart_mac.sh / stop_mac.sh：Mac/Linux 宿主机脚本，用于一键启动、重启、停止 Docker Compose；默认 `MODE=standalone` 启动本仓库完整基础设施。
- `standalone` profile：启动本项目自带 MinIO、Milvus、Temporal/Postgres 和轻量 embedding 服务，作为对外交付默认模式。
- infra 配置放在项目内 `docker-infra/`。只提交本项目实际使用的配置、初始化脚本和必要说明；未使用或没有被 Compose 引用的配置不提交。

## 3. 项目结构

项目结构参考 PDF 中建议结构，并补充 Docker 和 infra 配置：

```text
project/
├── README.md
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── start.sh
├── restart.sh
├── stop.sh
├── start_mac.sh
├── restart_mac.sh
├── stop_mac.sh
├── .env.example
├── scripts/
│   ├── bootstrap.sh
│   └── smoke_test.sh
├── config/
│   ├── example.yaml
│   └── prompts/
│       └── rag_system.md
├── data/
│   ├── knowledge/
│   │   ├── onboarding.md
│   │   ├── release-process.md
│   │   ├── incident-response.md
│   │   ├── coding-standard.md
│   │   └── observability.md
│   ├── uploads/
│   └── storage/
│       ├── minio/
│       ├── milvus/
│       ├── temporal/
│       ├── langfuse/
│       ├── agentledger/
│       └── app/
├── docker-infra/
│   ├── milvus/
│   │   └── embedEtcd.yaml
│   ├── minio/
│   │   └── create-bucket.sh
│   ├── temporal/
│   │   └── dynamicconfig/
│   │       └── development-sql.yaml
│   └── langfuse/
│       └── README.md
├── docs/
│   └── design.md
├── src/
│   ├── app.py
│   ├── worker.py
│   ├── embedding_service.py
│   ├── config.py
│   ├── models.py
│   ├── agent/
│   │   ├── graph.py
│   │   ├── state.py
│   │   ├── nodes.py
│   │   └── ledger.py
│   ├── rag/
│   │   ├── loader.py
│   │   ├── splitter.py
│   │   ├── embedder.py
│   │   ├── retriever.py
│   │   └── citations.py
│   ├── storage/
│   │   ├── minio_store.py
│   │   └── milvus_store.py
│   ├── workflows/
│   │   ├── indexing.py
│   │   └── activities.py
│   ├── llm/
│   │   ├── deepseek.py
│   │   └── embeddings.py
│   └── observability/
│       └── langfuse_client.py
└── web/
    ├── package.json
    ├── vite.config.ts
    ├── tsconfig.json
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── api.ts
        ├── styles.css
        └── components/
            ├── AgentListPage.tsx
            ├── ChatPanel.tsx
            ├── KnowledgeBasePage.tsx
            └── ModelPage.tsx
```

说明：

- `config/example.yaml` 是应用主配置，必须随仓库提交。
- `.env.example` 是环境变量模板，不包含真实密钥。
- `docker-infra/` 只保存本项目实际使用的基础设施配置和初始化脚本，避免提交无效文件。
- `data/storage/` 是 Docker volume 的本地挂载目录，可在 `.gitignore` 中忽略真实运行数据，只提交目录说明文件。
- `data/storage/app/app.db` 存页面新增和修改的模型、知识库、Agent 配置，属于运行数据，不提交。
- `src/app.py` 是 FastAPI 入口。
- `src/worker.py` 是 Temporal worker 入口。
- `src/agent/graph.py` 定义 LangGraph 状态图。
- `web/` 是 React/Vite 前端源码，生产环境由 Docker 构建为静态文件。

## 4. Docker 运行架构

默认通过 Docker Compose 启动完整依赖栈：

```text
browser
  -> app(FastAPI + LangGraph)
     -> DeepSeek Chat API
     -> Embedding API
     -> Milvus
     -> MinIO
     -> Temporal frontend
     -> Langfuse
     -> AgentLedger

worker(Temporal worker)
  -> MinIO
  -> Embedding API
  -> Milvus
```

Compose 服务规划：

- `app`：FastAPI Web 服务，暴露 `8000`。
- `worker`：Temporal worker，处理索引工作流。
- `minio-init`：初始化 `knowledge-docs` 和 `langfuse` bucket。
- 默认 `standalone` profile 下启动 `temporal`、`postgres`、`milvus`、`minio`、`temporal-ui` 和轻量 `embedding` 服务。

本地目录挂载：

```text
./data/knowledge        -> 示例知识库
./data/uploads          -> 上传文档落地目录
./data/storage/app      -> 应用 SQLite 数据库，保存模型/知识库/Agent 配置
./data/storage/agentledger -> AgentLedger 本地账本
```

说明：

- 对外交付默认使用 `standalone`，对方无需预装或预启动 `docker-infra`。
- 如果本机或团队环境已有 `docker-infra` 组件，可显式使用 `MODE=infra` 复用相同网络别名：`minio`、`milvus`、`temporal`、`embedding`、`langfuse-web`。
- 本仓库仍提交 `docker-compose.yml` 和实际用到的 `docker-infra/` 配置；`standalone` profile 保证提交给面试方后也可复现运行。
- 未被 Compose 挂载或应用读取的 infra 配置不提交，避免无效配置干扰验收。

## 5. 数据源与文档存储

题目要求至少 2 种文档接入方式，本项目实现：

1. 本地文件夹导入
   - 默认读取 `./data/knowledge` 中的 `.md` / `.txt`。
   - 容器内挂载为 `/app/data/knowledge`。
   - 通过 `config/example.yaml` 配置路径和 patterns。

2. 页面上传文件
   - Web UI 支持上传 `.md` / `.txt`。
   - 上传文件先落到 `/app/data/uploads`。
   - 后端把上传文件写入 MinIO。
   - 上传成功后自动触发当前知识库的 Temporal indexing workflow；页面仍保留“重建索引”用于手动重跑。

文档原文统一进入 MinIO：

- bucket：`knowledge-docs`
- object key 示例：
  - `local/onboarding.md`
  - `local/release-process.md`
  - `uploads/20260630/xxx.md`

内部文档模型：

```python
class Document:
    id: str
    source_type: str
    source_uri: str
    object_key: str
    title: str
    content: str
    metadata: dict
```

切分后的片段模型：

```python
class Chunk:
    id: str
    document_id: str
    object_key: str
    title: str
    section: str | None
    text: str
    chunk_index: int
    metadata: dict
```

## 6. RAG 流程

### 6.1 索引流程

索引流程由 Temporal workflow 执行：

```text
触发 reindex
  -> 扫描当前知识库的本地目录和上传目录
  -> 写入 MinIO
  -> 从 MinIO 读取文档
  -> Markdown/TXT 切分
  -> 调用 embedding 服务生成向量
  -> 写入 Milvus collection
  -> 记录 AgentLedger 和 Langfuse event
```

Temporal 的价值：

- 索引是长任务，不阻塞 FastAPI 请求。
- 工作流状态可查询，便于 UI 展示“索引中 / 成功 / 失败”。
- 失败后可重试 embedding、MinIO、Milvus 等外部依赖调用。

### 6.2 问答流程

问答流程由 LangGraph 编排：

```text
用户问题
  -> normalize_question
  -> rewrite_with_history
  -> retrieve_chunks
  -> decide_answer_or_refuse
  -> generate_answer_with_deepseek
  -> build_citations
  -> write_agent_ledger
  -> return_response
```

LangGraph 节点说明：

- `normalize_question`：清理空白、限制长度、识别空问题。
- `rewrite_with_history`：结合最近一轮历史，生成检索用 query。
- `retrieve_chunks`：调用 Milvus 检索 top-k chunk。
- `decide_answer_or_refuse`：根据命中数量和分数判断是否拒答。
- `generate_answer_with_deepseek`：把上下文交给 DeepSeek 生成答案。
- `build_citations`：结构化引用来源。
- `write_agent_ledger`：写入 AgentLedger 审计记录。

### 6.3 文档切分

Markdown 文档优先按标题分段，再按配置的 chunk 大小切分。

配置项：

```yaml
rag:
  chunk_size: 512
  chunk_overlap: 64
```

切分策略：

- 保留 Markdown 标题作为 `section`。
- 单个 section 超过 `chunk_size` 时按字符长度拆分。
- 相邻 chunk 保留 `chunk_overlap`，减少上下文断裂。
- chunk metadata 中写入 `document_id`、`object_key`、`section`、`chunk_index`。

### 6.4 Embedding 配置

Embedding 参考当前 Docker FastGPT 中的配置思路：把 provider、base_url、model、dimension、api key 都放到配置中。默认使用 standalone 的 `local_http` `/embed` 服务；也可以显式复用外部 docker-infra embedding 或切换到 FastGPT/OpenAI-compatible embedding endpoint。

默认配置形态：

```yaml
embedding:
  provider: "local_http"
  base_url: "${EMBEDDING_BASE_URL}"
  api_key: "${EMBEDDING_API_KEY}"
  model: "${EMBEDDING_MODEL}"
  dimension: "${EMBEDDING_DIMENSION}"
  batch_size: 16
  timeout_seconds: 60
```

说明：

- `local_http` 的 `/embed` 服务不需要 API Key。
- 如果 FastGPT 当前使用的是 OneAPI / NewAPI / Ollama / vLLM 暴露的 OpenAI-compatible embedding endpoint，只需要改 `.env`。
- Milvus collection 的 vector dimension 必须和 embedding 模型一致。
- README 需要明确说明如何从 FastGPT 的 Docker 环境中确认 embedding 的 `base_url`、`model` 和 `dimension`。

### 6.5 Milvus 检索

Milvus collection 设计：

```text
collection: knowledge_chunks

fields:
- id: varchar, primary key
- document_id: varchar
- object_key: varchar
- source_type: varchar
- title: varchar
- section: varchar
- chunk_index: int64
- text: varchar
- embedding: float_vector
- metadata_json: varchar
```

索引：

- metric：`COSINE`
- index type：`HNSW` 或 `AUTOINDEX`
- top-k：配置控制，默认 5。
- min_score：配置控制，默认 0.35，按实际 embedding 调整。

## 7. 拒答与引用策略

拒答条件：

- Milvus 返回空结果。
- 最高相似度低于 `rag.min_score`。
- top-k 结果经过过滤后没有有效 chunk。

拒答输出固定为：

```text
知识库中未找到
```

这种情况下不调用 DeepSeek，避免产生幻觉。

引用来源由后端生成，不交给 LLM 自由发挥：

```json
{
  "source": "release-process.md",
  "section": "发布前检查",
  "object_key": "local/release-process.md",
  "snippet": "发布前必须完成代码评审、CI 检查、回滚方案确认...",
  "score": 0.72
}
```

UI 展示：

- 文档名。
- 章节。
- 片段摘要。
- 相似度分数。
- MinIO object key，便于追溯原文。

## 8. DeepSeek 生成设计

DeepSeek 只负责根据上下文组织答案。

LLM 配置：

```yaml
llm:
  provider: "deepseek"
  base_url: "https://api.deepseek.com/v1"
  api_key: "${DEEPSEEK_API_KEY}"
  model: "deepseek-chat"
  temperature: 0
  timeout_seconds: 60
```

Prompt 约束：

- 只能根据上下文回答。
- 上下文不足时必须回答「知识库中未找到」。
- 不输出未在上下文出现的制度、流程或数字。
- 回答使用中文。
- 引用编号可以在答案中出现，但最终引用列表由后端返回。

Prompt 文件：

```text
config/prompts/rag_system.md
```

运行时从配置读取，便于调整 Agent 行为。

## 9. AgentLedger 与 Langfuse

### 9.1 AgentLedger

AgentLedger 用于记录业务侧审计轨迹，重点证明 Agent 不是黑盒。

每次问答记录：

- `run_id`
- 用户问题。
- 历史上下文摘要。
- LangGraph 每个节点的输入输出。
- Milvus 检索结果。
- 拒答原因或生成答案。
- 引用来源。
- 耗时和错误信息。

第一版存储方式：

- SQLite 文件：`/app/data/storage/agentledger/ledger.db`
- 当前实现固定使用 SQLite，后续可扩展切换到 PostgreSQL。

### 9.2 Langfuse

Langfuse 用于记录 LLM 可观测数据：

- trace：一次问答。
- span：检索、prompt 构造、LLM 调用。
- generation：DeepSeek 请求和响应。
- metadata：top-k、chunk ids、是否拒答。

配置：

```yaml
observability:
  langfuse:
    enabled: true
    host: "${LANGFUSE_HOST}"
    public_key_env: "LANGFUSE_PUBLIC_KEY"
    secret_key_env: "LANGFUSE_SECRET_KEY"
```

如果未配置 Langfuse key：

- 应用仍可运行。
- 后端记录 warning。
- README 中说明如何启用。

## 10. 支持追问

系统支持至少 1 轮追问。

处理方式：

- 前端每次请求携带最近 N 轮对话。
- LangGraph 的 `rewrite_with_history` 节点将追问改写为完整检索 query。
- DeepSeek 生成时接收最近一轮对话和当前检索上下文。

示例：

```text
Q1: 发布流程是什么？
A1: ...
Q2: 那回滚怎么做？
```

第二个问题会改写为：

```text
发布流程中的回滚怎么做？
```

第一版范围：

- 历史保存在前端内存。
- 后端不做用户登录和长期会话存储。
- AgentLedger 会保存每次请求的历史摘要，便于审计。

## 11. Web UI 设计

页面打开后直接进入工作台，不做 landing page。

前端使用 React + TypeScript + Vite。UI 参考 FastGPT 的资源管理方式：左侧全局菜单，右侧按资源类型进入列表页；知识库和 Agent 都支持从列表点入详情页。页面需要适合验收人员快速试用，而不是展示营销内容。

主要区域：

1. 左侧全局菜单
   - 知识库。
   - Agent。
   - 模型。
   - 底部展示当前知识库、当前 Agent 和当前模型摘要。

2. 知识库列表与详情
   - 列表页展示“我的知识库”卡片，可搜索和创建知识库。
   - 点入详情页后展示数据集文件表、本地目录、上传入口、重建索引按钮。
   - 右侧配置面板展示知识库 ID、文档数量、chunk 数量、Milvus collection、embedding 模型。

3. Agent 列表与详情
   - 列表页展示 Agent 卡片和创建表单。
   - 点入详情页后左侧展示 Agent 描述、LLM 模型、绑定知识库、Top K、阈值和预置问题。
   - 详情页右侧直接展示聊天区；答案中内嵌引用来源和执行状态。

4. 模型配置
   - 独立菜单管理 LLM 和 Embedding 两类模型。
   - 支持新增和编辑 provider、base_url、api_key、model、dimension、batch_size、timeout_seconds。
   - 知识库创建和详情页编辑时选择 Embedding 模型，Agent 创建和详情页编辑时选择 LLM 模型。

5. 问答区
   - 输入问题。
   - 展示 DeepSeek 回答。
   - 支持追问。

6. 引用区
   - 展示来源文档、章节、片段摘要、分数。
   - 展示 object key。

7. 执行轨迹
   - 展示 run_id。
   - 展示是否拒答、是否调用 LLM。
   - 展示 Langfuse trace 链接或 AgentLedger run id。

交互要求：

- 首屏直接展示知识库列表，符合“先建知识库，再建 Agent”的流程。
- 示例问题保存在 Agent 详情页，以按钮形式展示，便于验收人员点击试用。
- 重新索引时显示 Temporal workflow 状态。
- 上传文档后自动启动当前知识库索引，并提示 workflow id。
- 回答区展示 loading、成功、拒答、错误四类状态。
- 引用来源展示在对应回答内容中，不能隐藏在控制台日志中。
- 对知识库外问题，UI 明确显示「知识库中未找到」和“未调用 LLM”状态。

## 12. API 设计

### `GET /`

返回 Web UI。

### `GET /api/status`

返回系统和知识库状态。

响应示例：

```json
{
  "knowledge_base_id": "sample-kb",
  "documents": 5,
  "chunks": 42,
  "milvus_collection": "kb_sample_kb_chunks",
  "llm_model": "deepseek-v4-flash",
  "embedding_model": "infra-bge-small-zh",
  "last_index_status": "completed",
  "temporal_enabled": true
}
```

### `POST /api/upload`

上传 `.md` / `.txt` 文档，写入 MinIO，并自动触发当前知识库索引。

### `GET /api/knowledge-bases/{knowledge_base_id}/documents`

返回知识库本地目录和上传目录下的文档列表，用于知识库详情页数据集表格。

### `POST /api/models`

新增运行时模型配置。模型配置会写入 `data/storage/app/app.db`，包括 provider、base_url、api_key、model、dimension 等字段；API 响应不返回明文 key。

### `PUT /api/models/{model_id}`

更新已有模型配置。默认 YAML 中的模型也可以通过同 ID 运行时覆盖；如果 API Key 留空，则保留当前 DB 中已有 key。

### `DELETE /api/models/{model_id}?kind=llm|embedding`

删除未被知识库或 Agent 引用的模型。

### `POST /api/knowledge-bases`

创建知识库，写入 `data/storage/app/app.db`。

### `PUT /api/knowledge-bases/{knowledge_base_id}`

更新知识库名称、描述和 embedding 模型。

### `DELETE /api/knowledge-bases/{knowledge_base_id}`

删除未被 Agent 引用的知识库。

### `POST /api/agents`

创建 Agent，绑定知识库、LLM 模型、检索参数和预置问题。

### `PUT /api/agents/{agent_id}`

更新 Agent 名称、描述、知识库、LLM 模型、Top K、阈值和预置问题。

### `DELETE /api/agents/{agent_id}`

删除 Agent。

### `POST /api/reindex`

启动 Temporal indexing workflow。

响应示例：

```json
{
  "workflow_id": "index-20260630-180000",
  "status": "started"
}
```

### `GET /api/index-runs/{workflow_id}`

查询索引任务状态。

### `POST /api/ask`

请求：

```json
{
  "question": "发布前需要做哪些检查？",
  "history": [
    {
      "role": "user",
      "content": "发布流程是什么？"
    },
    {
      "role": "assistant",
      "content": "发布流程包括代码合并、测试、审批、发布和验证。"
    }
  ]
}
```

响应：

```json
{
  "run_id": "run_01H...",
  "answer": "发布前需要完成代码评审、CI 检查、变更记录、发布审批和回滚方案确认。",
  "citations": [
    {
      "source": "release-process.md",
      "section": "发布前检查",
      "object_key": "local/release-process.md",
      "snippet": "发布前必须完成代码评审、CI 检查、回滚方案确认...",
      "score": 0.72
    }
  ],
  "used_llm": true,
  "refused": false,
  "langfuse_trace_id": "trace_..."
}
```

## 13. 配置设计

### 13.1 应用配置

`config/example.yaml`：

```yaml
server:
  host: "0.0.0.0"
  port: 8000

sources:
  local:
    enabled: true
    path: "/app/data/knowledge"
    patterns: ["**/*.md", "**/*.txt"]
  upload:
    enabled: true
    path: "/app/data/uploads"
    allowed_extensions: [".md", ".txt"]
    max_file_mb: 10

storage:
  minio:
    endpoint: "minio:9000"
    access_key_env: "MINIO_ROOT_USER"
    secret_key_env: "MINIO_ROOT_PASSWORD"
    secure: false
    bucket: "knowledge-docs"

vector_store:
  milvus:
    uri: "http://milvus:19530"
    collection: "knowledge_chunks"
    metric_type: "COSINE"
    index_type: "AUTOINDEX"
    dimension: "${EMBEDDING_DIMENSION}"

temporal:
  target_host: "temporal:7233"
  namespace: "default"
  task_queue: "rag-indexing"
  enabled: true

rag:
  chunk_size: 512
  chunk_overlap: 64
  top_k: 5
  min_score: 0.35

embedding:
  provider: "local_http"
  base_url: "${EMBEDDING_BASE_URL}"
  api_key: "${EMBEDDING_API_KEY}"
  model: "${EMBEDDING_MODEL}"
  dimension: "${EMBEDDING_DIMENSION}"
  batch_size: 16
  timeout_seconds: 60

llm:
  provider: "deepseek"
  base_url: "${DEEPSEEK_BASE_URL}"
  api_key: "${DEEPSEEK_API_KEY}"
  model: "${DEEPSEEK_MODEL}"
  temperature: 0
  timeout_seconds: 60

agent:
  graph_recursion_limit: 20
  refuse_when_no_context: true
  system_prompt_path: "config/prompts/rag_system.md"
  max_history_turns: 2

agentledger:
  enabled: true
  storage_url: "sqlite:////app/data/storage/agentledger/ledger.db"

observability:
  langfuse:
    enabled: "${LANGFUSE_ENABLED}"
    host: "${LANGFUSE_HOST}"
    public_key_env: "LANGFUSE_PUBLIC_KEY"
    secret_key_env: "LANGFUSE_SECRET_KEY"

ui:
  show_citations: true
  show_trace: true
```

### 13.2 环境变量模板

`.env.example`：

```bash
CONFIG_PATH=config/example.yaml
APP_PORT=18080

DEEPSEEK_API_KEY=replace-me
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-v4-flash

EMBEDDING_BASE_URL=http://embedding:8000
EMBEDDING_API_KEY=
EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
EMBEDDING_DIMENSION=512

FASTGPT_EMBEDDING_BASE_URL=http://host.docker.internal:3000/v1
FASTGPT_EMBEDDING_API_KEY=replace-me

MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin
MINIO_ENDPOINT=http://minio:9000

LANGFUSE_ENABLED=false
LANGFUSE_HOST=http://langfuse-web:3000
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=

POSTGRES_PASSWORD=postgres
```

说明：

- `.env.example` 随仓库提交。
- `.env` 不提交。
- 默认 `local_http` embedding 不需要 key；选择 FastGPT/OpenAI-compatible embedding 时再填写 `FASTGPT_EMBEDDING_*`。
- README 中说明如何把 FastGPT Docker 环境里的 embedding 配置填到 `.env` 或页面模型配置。

### 13.3 Docker infra 配置

必须随仓库提交：

- `docker-compose.yml`
- `Dockerfile`
- `.env.example`
- `docker-infra/milvus/embedEtcd.yaml`：仅当 Milvus Compose 服务挂载该配置时提交。
- `docker-infra/temporal/dynamicconfig/development-sql.yaml`：仅当 Temporal 服务挂载该配置时提交。
- `docker-infra/minio/create-bucket.sh`：用于初始化 `knowledge-docs` bucket。
- `docker-infra/langfuse/README.md`：仅记录本项目用到的 Langfuse 初始化说明和默认访问地址。

运行数据不提交：

- `data/storage/minio/*`
- `data/storage/milvus/*`
- `data/storage/temporal/*`
- `data/storage/langfuse/*`
- `data/storage/agentledger/*`

原则：

- 用到的 infra 配置必须提交。
- 没用到、没挂载、没有被 README 引用的配置不提交。
- 默认配置应支持 `./start_mac.sh` 后启动完整 Docker 依赖栈；需要复用外部 docker-infra 时显式使用 `MODE=infra ./start_mac.sh`。
- `start_mac.sh` / `restart_mac.sh` / `stop_mac.sh` 是宿主机交付入口，当前不纳入自动化验证；容器内 `start.sh` / `restart.sh` / `stop.sh` 随镜像复制并由 Compose 调用。

## 14. 示例知识库与验收问题

内置 5 篇文档：

1. `onboarding.md`
   - 新人入职、环境准备、权限申请。

2. `release-process.md`
   - 发布流程、发布前检查、回滚策略。

3. `incident-response.md`
   - 故障响应、分级、复盘。

4. `coding-standard.md`
   - Python 代码规范、测试要求、代码评审。

5. `observability.md`
   - 日志、指标、链路追踪、告警规则。

README 中准备 3 个标准问题：

1. 发布前需要完成哪些检查？
   - 期望命中：`release-process.md`

2. P1 故障应该怎么响应？
   - 期望命中：`incident-response.md`

3. 服务上线后需要接入哪些可观测能力？
   - 期望命中：`observability.md`

知识库外问题示例：

- 问题：公司今年的销售额是多少？
- 期望回答：知识库中未找到

## 15. 交付与验收方式

主交付目标：对方拿到仓库后，可以在本机通过 Docker 直接拉起服务试用。

推荐验收路径：

```bash
cp .env.example .env
# 填写 DEEPSEEK_API_KEY
./start_mac.sh
```

服务启动后：

- 打开 Web UI：`http://localhost:18080`
- MinIO Console：`http://localhost:9001`
- Temporal UI：`http://localhost:8088`
- Langfuse：可选启用，未配置 key 时不影响主流程。

Web UI 内置验收动作：

- 点击“重新索引”，触发 Temporal workflow。
- 点击标准问题 1：发布前需要完成哪些检查？
- 点击标准问题 2：P1 故障应该怎么响应？
- 点击标准问题 3：服务上线后需要接入哪些可观测能力？
- 输入知识库外问题：公司今年的销售额是多少？

验收人员应能看到：

- DeepSeek 返回的答案。
- 每条答案对应的引用来源。
- MinIO object key。
- Milvus 检索分数。
- AgentLedger run id。
- Langfuse trace id 或降级提示。
- 知识库外问题返回「知识库中未找到」。

视频和截图：

- 最终提交邮件需要提供不超过 5 分钟的演示视频链接。
- 截图可以作为补充材料，用于展示关键页面和回答引用。
- 视频重点展示从启动服务、重建索引、提问、查看引用、拒答测试的完整路径，控制在 5 分钟内。

辅助脚本：

- `scripts/bootstrap.sh`：创建本地目录、检查 `.env`、提示缺失配置。
- `scripts/smoke_test.sh`：调用 `/api/status`、`/api/reindex`、`/api/ask` 做基本连通性验证。

## 16. 关键取舍

### 16.1 为什么选择题目三

相比自然语言转 SQL，RAG 的验收边界更清晰。NL2SQL 准确率依赖 schema linking、业务口径理解、JOIN 路径推理和 SQL 安全控制，短时间内很难稳定。

RAG 项目可以通过以下方式控制质量：

- 示例知识库可控。
- 检索结果可解释。
- 回答必须带引用。
- 检索不到时强制拒答。
- Langfuse 和 AgentLedger 可以展示完整执行过程。

### 16.2 为什么使用 LangGraph

题目要求实现 Agent，而不是单次函数调用。LangGraph 可以把问答流程拆成清晰节点，让每一步可观测、可测试、可审计。

### 16.3 为什么使用 Temporal

索引流程涉及 MinIO、embedding、Milvus 等外部依赖，耗时和失败概率都高于普通 API。Temporal 适合承载可重试、可查询状态的后台任务。

### 16.4 为什么使用 MinIO

文档原文不直接散落在本地文件系统里，而是统一进入对象存储。这样 citation 可以稳定指向 object key，后续接语雀、URL、上传文件时也能统一管理。

### 16.5 为什么使用 Milvus

Milvus 是专门的向量数据库，适合展示真实 RAG 工程能力。相比本地 TF-IDF，它更贴近生产系统，也更符合 FastGPT 这类产品的知识库检索形态。

### 16.6 为什么前端使用 React

React/Vite 能更快做出清晰的工作台交互，包括对话状态、引用面板、索引任务状态和上传流程。前端最终由 Docker 构建并由 FastAPI 托管，不会增加对方试用时的启动步骤。

## 17. 实现步骤

第一阶段：配置与 Docker 骨架

- 创建 `requirements.txt`。
- 创建 `Dockerfile`。
- 创建 `docker-compose.yml`。
- 创建 `.env.example`。
- 创建 `config/example.yaml`。
- 创建实际用到的 `docker-infra/` 配置文件。

第二阶段：基础服务

- 创建 FastAPI 应用。
- 创建 React/Vite Web UI。
- 接入配置加载。
- 实现健康检查和状态接口。

第三阶段：存储与索引

- 实现 MinIO 文档写入和读取。
- 实现 Markdown/TXT loader。
- 实现 splitter。
- 实现 embedding client。
- 实现 Milvus collection 初始化和 upsert。
- 实现 Temporal indexing workflow。

第四阶段：Agent 问答

- 实现 LangGraph state 和节点。
- 实现 Milvus 检索。
- 实现拒答策略。
- 实现 DeepSeek 回答生成。
- 实现 citations 构造。

第五阶段：可观测与审计

- 接入 AgentLedger。
- 接入 Langfuse。
- UI 展示 run id、trace id、引用和拒答状态。

第六阶段：README 和验收材料

- 补充安装步骤。
- 补充配置说明。
- 补充启动命令。
- 补充 AI 使用说明。
- 补充 3 个标准问题和期望引用来源。
- 准备不超过 5 分钟的演示视频链接，截图作为补充材料。

## 18. 风险与处理

Docker 组件较多：

- 通过 `docker-compose.yml` 固化依赖。
- README 给出一条启动命令。
- 配置文件随仓库提交，降低环境漂移。

Embedding 配置不一致：

- `EMBEDDING_MODEL`、`EMBEDDING_BASE_URL`、`dimension` 都配置化。
- README 说明如何参考 FastGPT Docker 配置填写。
- Milvus collection 初始化时校验 dimension。

DeepSeek API Key 未配置：

- 应用可以启动。
- 问答接口返回明确错误，提示配置 `DEEPSEEK_API_KEY`。

Langfuse 未配置：

- 不影响主流程。
- 自动降级为本地日志和 AgentLedger。

LLM 幻觉：

- 后端先做 Milvus 阈值判断。
- 无上下文时不调用 DeepSeek。
- system prompt 强制只基于上下文回答。
- UI 显示引用，便于验收核对。

上传恶意文件：

- 只允许 `.md` / `.txt`。
- 限制文件大小。
- 不执行上传文件内容，只作为纯文本读取。

前端构建增加复杂度：

- 前端源码和依赖锁文件随仓库提交。
- Dockerfile 中完成前端构建。
- 运行时只暴露 FastAPI 一个入口，验收人员不需要单独执行 `npm run dev`。

## 19. 可扩展方向

- 接入语雀 API，把语雀文档同步为 MinIO 对象。
- 增加静态 URL 抓取。
- 增加 rerank 模型提升召回质量。
- 增加用户登录和会话持久化。
- 增加引用片段高亮。
- 支持按知识库、标签、文档来源过滤检索范围。
- 将 AgentLedger 从 SQLite 切换为 PostgreSQL。
