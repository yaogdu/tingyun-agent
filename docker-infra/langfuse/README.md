# Langfuse Notes

本项目默认 `MODE=standalone` 不启动 Langfuse，主流程会降级使用本地 AgentLedger。

如果开发机已有外部 `docker-infra` 中的 Langfuse，可以显式使用 `MODE=infra` 复用：

- 容器网络别名：`langfuse-web`
- 应用配置：`LANGFUSE_HOST=http://langfuse-web:3000`
- 本机常见访问地址：`http://localhost:3002`

RAG 主流程不依赖 Langfuse key。需要启用时，将 `.env` 中 `LANGFUSE_ENABLED=true`，
并在 Langfuse UI 创建项目，把 public key 和 secret key 填入 `.env`。

未配置 Langfuse 时应用会降级为本地 AgentLedger 审计。
