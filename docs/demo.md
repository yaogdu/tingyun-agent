# 演示脚本

1. 展示 `.env` 中已配置 DeepSeek，默认 embedding 使用本仓库 standalone 内置 `/embed` 服务。
2. 执行 `docker compose --profile standalone up -d --build`，启动完整 Docker 依赖栈；Mac/Linux 宿主机也可以使用 `./start_mac.sh` 包装脚本。
3. 打开 `http://localhost:18080`。
4. 在左侧“知识库”菜单选择“内置示例知识库”。
5. 展示该知识库绑定的 embedding 模型和 Milvus collection。
6. 点击“重建索引”，说明后续上传文件会自动触发当前知识库索引。
7. 切到“Agent”菜单，选择“文档问答 Agent”。
8. 展示该 Agent 绑定的知识库、DeepSeek 模型和三个预置问题。
9. 提问“发布前需要完成哪些检查？”。
10. 展示右侧引用来源、章节、相似度分数和 MinIO object key。
11. 提问“P1 故障应该怎么响应？”。
12. 展示 AgentLedger run id 和 Langfuse trace 状态。
13. 提问“服务上线后需要接入哪些可观测能力？”。
14. 创建一个新知识库，选择 embedding 模型，上传 `.md` / `.txt` 文档。
15. 创建一个新 Agent，绑定新知识库，选择 DeepSeek 模型，填写预置问题。
16. 提问“公司今年的销售额是多少？”。
17. 展示系统回答「知识库中未找到」且未调用 LLM。
