from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel


_ENV_PATTERN = re.compile(r"^\$\{([A-Z0-9_]+)\}$")


def _expand_env(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, str):
        match = _ENV_PATTERN.match(value)
        if match:
            return os.getenv(match.group(1), "")
        return os.path.expandvars(value)
    return value


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000


class LocalSourceConfig(BaseModel):
    enabled: bool = True
    path: str
    patterns: list[str] = ["**/*.md", "**/*.txt"]


class UploadSourceConfig(BaseModel):
    enabled: bool = True
    path: str
    allowed_extensions: list[str] = [".md", ".txt"]
    max_file_mb: int = 10


class SourceConfig(BaseModel):
    local: LocalSourceConfig
    upload: UploadSourceConfig


class MinioConfig(BaseModel):
    endpoint: str
    access_key_env: str
    secret_key_env: str
    secure: bool = False
    bucket: str = "knowledge-docs"


class StorageConfig(BaseModel):
    minio: MinioConfig


class MilvusConfig(BaseModel):
    uri: str
    collection: str
    metric_type: str = "COSINE"
    index_type: str = "AUTOINDEX"
    dimension: int


class VectorStoreConfig(BaseModel):
    milvus: MilvusConfig


class TemporalConfig(BaseModel):
    target_host: str
    namespace: str = "default"
    task_queue: str = "rag-indexing"
    enabled: bool = True


class RagConfig(BaseModel):
    chunk_size: int = 512
    chunk_overlap: int = 64
    top_k: int = 5
    min_score: float = 0.35


class EmbeddingConfig(BaseModel):
    provider: str = "openai_compatible"
    base_url: str
    api_key: str = ""
    model: str
    dimension: int
    batch_size: int = 16
    timeout_seconds: int = 60


class LlmConfig(BaseModel):
    provider: str = "deepseek"
    base_url: str
    api_key: str = ""
    model: str = "deepseek-chat"
    temperature: float = 0
    timeout_seconds: int = 60


class AgentConfig(BaseModel):
    graph_recursion_limit: int = 20
    refuse_when_no_context: bool = True
    system_prompt_path: str
    max_history_turns: int = 2


class AgentLedgerConfig(BaseModel):
    enabled: bool = True
    storage_url: str


class LangfuseConfig(BaseModel):
    enabled: bool = False
    host: str = ""
    public_key_env: str = "LANGFUSE_PUBLIC_KEY"
    secret_key_env: str = "LANGFUSE_SECRET_KEY"


class ObservabilityConfig(BaseModel):
    langfuse: LangfuseConfig


class UiConfig(BaseModel):
    show_citations: bool = True
    show_trace: bool = True


class CatalogStorageConfig(BaseModel):
    db_path: str = "/app/data/storage/app/app.db"


class ModelOptionConfig(BaseModel):
    id: str
    name: str
    kind: str
    provider: str
    base_url: str
    api_key: str = ""
    model: str
    dimension: int | None = None
    batch_size: int = 16
    timeout_seconds: int = 60
    description: str = ""


class ModelCatalogConfig(BaseModel):
    llm: list[ModelOptionConfig] = []
    embedding: list[ModelOptionConfig] = []


class KnowledgeBaseConfig(BaseModel):
    id: str
    name: str
    description: str = ""
    source_path: str
    upload_path: str
    patterns: list[str] = ["**/*.md", "**/*.txt"]
    allowed_extensions: list[str] = [".md", ".txt"]
    embedding_model_id: str
    collection: str


class AgentDefinitionConfig(BaseModel):
    id: str
    name: str
    description: str = ""
    knowledge_base_id: str
    llm_model_id: str
    system_prompt_path: str
    example_questions: list[str] = []
    top_k: int = 5
    min_score: float = 0.35
    max_history_turns: int = 2


class Settings(BaseModel):
    server: ServerConfig
    sources: SourceConfig
    storage: StorageConfig
    vector_store: VectorStoreConfig
    temporal: TemporalConfig
    rag: RagConfig
    embedding: EmbeddingConfig
    llm: LlmConfig
    agent: AgentConfig
    agentledger: AgentLedgerConfig
    observability: ObservabilityConfig
    ui: UiConfig
    catalog: CatalogStorageConfig = CatalogStorageConfig()
    model_catalog: ModelCatalogConfig = ModelCatalogConfig()
    knowledge_bases: list[KnowledgeBaseConfig] = []
    agents: list[AgentDefinitionConfig] = []

    @property
    def root_dir(self) -> Path:
        return Path(__file__).resolve().parents[1]

    @property
    def system_prompt(self) -> str:
        path = Path(self.agent.system_prompt_path)
        if not path.is_absolute():
            path = self.root_dir / path
        return path.read_text(encoding="utf-8")

    def env_value(self, name: str) -> str:
        return os.getenv(name, "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    config_path = Path(os.getenv("CONFIG_PATH", "config/example.yaml"))
    if not config_path.is_absolute():
        config_path = Path.cwd() / config_path
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    data = _expand_env(raw)
    return Settings.model_validate(data)
