from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.config import (
    AgentDefinitionConfig,
    EmbeddingConfig,
    KnowledgeBaseConfig,
    LlmConfig,
    ModelOptionConfig,
    get_settings,
)


SAFE_ID_RE = re.compile(r"[^a-z0-9_-]+")


class ModelOption(BaseModel):
    id: str
    name: str
    kind: Literal["llm", "embedding"]
    provider: str
    base_url: str
    api_key_configured: bool = False
    model: str
    dimension: int | None = None
    batch_size: int = 16
    timeout_seconds: int = 60
    description: str = ""


class KnowledgeBase(BaseModel):
    id: str
    name: str
    description: str = ""
    source_path: str
    upload_path: str
    patterns: list[str] = Field(default_factory=lambda: ["**/*.md", "**/*.txt"])
    allowed_extensions: list[str] = Field(default_factory=lambda: [".md", ".txt"])
    embedding_model_id: str
    collection: str


class AgentDefinition(BaseModel):
    id: str
    name: str
    description: str = ""
    knowledge_base_id: str
    llm_model_id: str
    system_prompt_path: str
    example_questions: list[str] = Field(default_factory=list)
    top_k: int = 5
    min_score: float = 0.35
    max_history_turns: int = 2


class CatalogSnapshot(BaseModel):
    llm_models: list[ModelOption]
    embedding_models: list[ModelOption]
    knowledge_bases: list[KnowledgeBase]
    agents: list[AgentDefinition]


class CreateKnowledgeBaseRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    embedding_model_id: str


class UpdateKnowledgeBaseRequest(CreateKnowledgeBaseRequest):
    pass


class CreateAgentRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    knowledge_base_id: str
    llm_model_id: str
    example_questions: list[str] = Field(default_factory=list, max_length=8)
    top_k: int | None = Field(default=None, ge=1, le=20)
    min_score: float | None = Field(default=None, ge=0, le=1)


class UpdateAgentRequest(CreateAgentRequest):
    pass


class CreateModelRequest(BaseModel):
    kind: Literal["llm", "embedding"]
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    provider: str = Field(..., min_length=1, max_length=60)
    base_url: str = Field(..., min_length=1, max_length=400)
    api_key: str = Field(default="", max_length=2000)
    model: str = Field(..., min_length=1, max_length=160)
    dimension: int | None = Field(default=None, ge=1)
    batch_size: int = Field(default=16, ge=1, le=256)
    timeout_seconds: int = Field(default=60, ge=1, le=600)


class UpdateModelRequest(CreateModelRequest):
    pass


class CatalogStore:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.db_path = self._db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._seed_defaults()

    def snapshot(self) -> CatalogSnapshot:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            llm_models = [
                self._public_model(row)
                for row in conn.execute("SELECT * FROM models WHERE kind='llm' AND deleted_at IS NULL ORDER BY created_at ASC")
            ]
            embedding_models = [
                self._public_model(row)
                for row in conn.execute("SELECT * FROM models WHERE kind='embedding' AND deleted_at IS NULL ORDER BY created_at ASC")
            ]
            knowledge_bases = [
                self._kb_from_row(row)
                for row in conn.execute("SELECT * FROM knowledge_bases WHERE deleted_at IS NULL ORDER BY created_at ASC")
            ]
            agents = [self._agent_from_row(row) for row in conn.execute("SELECT * FROM agents WHERE deleted_at IS NULL ORDER BY created_at ASC")]
        return CatalogSnapshot(
            llm_models=llm_models,
            embedding_models=embedding_models,
            knowledge_bases=knowledge_bases,
            agents=agents,
        )

    def get_knowledge_base(self, knowledge_base_id: str) -> KnowledgeBase:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM knowledge_bases WHERE id=? AND deleted_at IS NULL", (knowledge_base_id,)).fetchone()
        if row is None:
            raise KeyError(f"knowledge base not found: {knowledge_base_id}")
        return self._kb_from_row(row)

    def get_agent(self, agent_id: str) -> AgentDefinition:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM agents WHERE id=? AND deleted_at IS NULL", (agent_id,)).fetchone()
        if row is None:
            raise KeyError(f"agent not found: {agent_id}")
        return self._agent_from_row(row)

    def get_embedding_model_config(self, model_id: str) -> EmbeddingConfig:
        model = self._model_config_by_id(model_id, "embedding")
        return EmbeddingConfig(
            provider=model["provider"],
            base_url=model["base_url"],
            api_key=model["api_key"],
            model=model["model"],
            dimension=int(model["dimension"] or self.settings.embedding.dimension),
            batch_size=int(model["batch_size"]),
            timeout_seconds=int(model["timeout_seconds"]),
        )

    def get_llm_model_config(self, model_id: str) -> LlmConfig:
        model = self._model_config_by_id(model_id, "llm")
        return LlmConfig(
            provider=model["provider"],
            base_url=model["base_url"],
            api_key=model["api_key"],
            model=model["model"],
            temperature=self.settings.llm.temperature,
            timeout_seconds=int(model["timeout_seconds"]),
        )

    def create_knowledge_base(self, request: CreateKnowledgeBaseRequest) -> KnowledgeBase:
        self._model_config_by_id(request.embedding_model_id, "embedding")
        existing_ids = {item.id for item in self.snapshot().knowledge_bases}
        kb_id = self._unique_id(request.name, existing_ids, "kb")
        kb = KnowledgeBase(
            id=kb_id,
            name=request.name.strip(),
            description=request.description.strip(),
            source_path=f"/app/data/uploads/kb/{kb_id}/seed",
            upload_path=f"/app/data/uploads/kb/{kb_id}/uploads",
            embedding_model_id=request.embedding_model_id,
            collection=f"kb_{kb_id.replace('-', '_')}_chunks",
        )
        self._upsert_knowledge_base(kb, seeded=False)
        return kb

    def update_knowledge_base(self, knowledge_base_id: str, request: UpdateKnowledgeBaseRequest) -> KnowledgeBase:
        current = self.get_knowledge_base(knowledge_base_id)
        self._model_config_by_id(request.embedding_model_id, "embedding")
        updated = current.model_copy(
            update={
                "name": request.name.strip(),
                "description": request.description.strip(),
                "embedding_model_id": request.embedding_model_id,
            }
        )
        self._upsert_knowledge_base(updated, seeded=False)
        return updated

    def delete_knowledge_base(self, knowledge_base_id: str) -> None:
        self.get_knowledge_base(knowledge_base_id)
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            references = [
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM agents WHERE knowledge_base_id=? AND deleted_at IS NULL",
                    (knowledge_base_id,),
                )
            ]
            if references:
                raise ValueError(f"知识库正在被 Agent 引用：{', '.join(references)}。请先切换或删除 Agent 后再删除。")
            now = _now()
            conn.execute(
                "UPDATE knowledge_bases SET deleted_at=?, updated_at=? WHERE id=?",
                (now, now, knowledge_base_id),
            )

    def create_agent(self, request: CreateAgentRequest) -> AgentDefinition:
        self.get_knowledge_base(request.knowledge_base_id)
        self._model_config_by_id(request.llm_model_id, "llm")
        existing_ids = {item.id for item in self.snapshot().agents}
        agent_id = self._unique_id(request.name, existing_ids, "agent")
        agent = AgentDefinition(
            id=agent_id,
            name=request.name.strip(),
            description=request.description.strip(),
            knowledge_base_id=request.knowledge_base_id,
            llm_model_id=request.llm_model_id,
            system_prompt_path=self.settings.agent.system_prompt_path,
            example_questions=[item.strip() for item in request.example_questions if item.strip()],
            top_k=request.top_k or self.settings.rag.top_k,
            min_score=request.min_score if request.min_score is not None else self.settings.rag.min_score,
            max_history_turns=self.settings.agent.max_history_turns,
        )
        self._upsert_agent(agent, seeded=False)
        return agent

    def update_agent(self, agent_id: str, request: UpdateAgentRequest) -> AgentDefinition:
        current = self.get_agent(agent_id)
        self.get_knowledge_base(request.knowledge_base_id)
        self._model_config_by_id(request.llm_model_id, "llm")
        updated = current.model_copy(
            update={
                "name": request.name.strip(),
                "description": request.description.strip(),
                "knowledge_base_id": request.knowledge_base_id,
                "llm_model_id": request.llm_model_id,
                "example_questions": [item.strip() for item in request.example_questions if item.strip()],
                "top_k": request.top_k or current.top_k,
                "min_score": request.min_score if request.min_score is not None else current.min_score,
            }
        )
        self._upsert_agent(updated, seeded=False)
        return updated

    def delete_agent(self, agent_id: str) -> None:
        self.get_agent(agent_id)
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE agents SET deleted_at=?, updated_at=? WHERE id=?",
                (now, now, agent_id),
            )

    def create_model(self, request: CreateModelRequest) -> ModelOption:
        if request.kind == "embedding" and not request.dimension:
            raise KeyError("embedding model dimension is required")
        existing_ids = {item.id for item in self.snapshot().llm_models + self.snapshot().embedding_models}
        model_id = self._unique_id(request.name, existing_ids, request.kind)
        self._upsert_model(model_id, request, seeded=False)
        return self._public_model(self._model_row_by_id(model_id, request.kind))

    def update_model(self, model_id: str, request: UpdateModelRequest) -> ModelOption:
        if request.kind == "embedding" and not request.dimension:
            raise KeyError("embedding model dimension is required")
        current = self._model_row_by_id(model_id, request.kind)
        api_key = request.api_key.strip() or str(current["api_key"] or "")
        self._upsert_model(model_id, request, seeded=False, api_key_override=api_key)
        return self._public_model(self._model_row_by_id(model_id, request.kind))

    def delete_model(self, model_id: str, kind: Literal["llm", "embedding"]) -> None:
        self._model_row_by_id(model_id, kind)
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            if kind == "embedding":
                references = [
                    row["name"]
                    for row in conn.execute(
                        "SELECT name FROM knowledge_bases WHERE embedding_model_id=? AND deleted_at IS NULL",
                        (model_id,),
                    )
                ]
                if references:
                    raise ValueError(f"模型正在被知识库引用：{', '.join(references)}。请先切换知识库模型后再删除。")
            else:
                references = [
                    row["name"]
                    for row in conn.execute(
                        "SELECT name FROM agents WHERE llm_model_id=? AND deleted_at IS NULL",
                        (model_id,),
                    )
                ]
                if references:
                    raise ValueError(f"模型正在被 Agent 引用：{', '.join(references)}。请先切换 Agent 模型后再删除。")
            now = _now()
            conn.execute(
                "UPDATE models SET deleted_at=?, updated_at=? WHERE id=? AND kind=?",
                (now, now, model_id, kind),
            )

    def _db_path(self) -> Path:
        configured = self.settings.catalog.db_path
        return Path(configured)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS models (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK(kind IN ('llm', 'embedding')),
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    api_key TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL,
                    dimension INTEGER,
                    batch_size INTEGER NOT NULL DEFAULT 16,
                    timeout_seconds INTEGER NOT NULL DEFAULT 60,
                    seeded INTEGER NOT NULL DEFAULT 0,
                    deleted_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._ensure_column(conn, "models", "deleted_at", "TEXT")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS knowledge_bases (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    source_path TEXT NOT NULL,
                    upload_path TEXT NOT NULL,
                    patterns_json TEXT NOT NULL,
                    allowed_extensions_json TEXT NOT NULL,
                    embedding_model_id TEXT NOT NULL,
                    collection TEXT NOT NULL,
                    seeded INTEGER NOT NULL DEFAULT 0,
                    deleted_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(embedding_model_id) REFERENCES models(id)
                )
                """
            )
            self._ensure_column(conn, "knowledge_bases", "deleted_at", "TEXT")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    knowledge_base_id TEXT NOT NULL,
                    llm_model_id TEXT NOT NULL,
                    system_prompt_path TEXT NOT NULL,
                    example_questions_json TEXT NOT NULL,
                    top_k INTEGER NOT NULL DEFAULT 5,
                    min_score REAL NOT NULL DEFAULT 0.35,
                    max_history_turns INTEGER NOT NULL DEFAULT 2,
                    seeded INTEGER NOT NULL DEFAULT 0,
                    deleted_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(knowledge_base_id) REFERENCES knowledge_bases(id),
                    FOREIGN KEY(llm_model_id) REFERENCES models(id)
                )
                """
            )
            self._ensure_column(conn, "agents", "deleted_at", "TEXT")

    def _seed_defaults(self) -> None:
        for model in self.settings.model_catalog.llm + self.settings.model_catalog.embedding:
            self._upsert_model_config(model, seeded=True)
        for knowledge_base in self.settings.knowledge_bases:
            self._upsert_knowledge_base(self._kb_from_config(knowledge_base), seeded=True)
        for agent in self.settings.agents:
            self._upsert_agent(self._agent_from_config(agent), seeded=True)

    def _upsert_model(self, model_id: str, request: CreateModelRequest | UpdateModelRequest, *, seeded: bool, api_key_override: str | None = None) -> None:
        self._upsert_model_values(
            model_id=model_id,
            kind=request.kind,
            name=request.name.strip(),
            description=request.description.strip(),
            provider=request.provider.strip(),
            base_url=request.base_url.strip(),
            api_key=api_key_override if api_key_override is not None else request.api_key.strip(),
            model=request.model.strip(),
            dimension=request.dimension,
            batch_size=request.batch_size,
            timeout_seconds=request.timeout_seconds,
            seeded=seeded,
        )

    def _upsert_model_config(self, model: ModelOptionConfig, *, seeded: bool) -> None:
        self._upsert_model_values(
            model_id=model.id,
            kind=model.kind,
            name=model.name,
            description=model.description,
            provider=model.provider,
            base_url=model.base_url,
            api_key=model.api_key,
            model=model.model,
            dimension=model.dimension,
            batch_size=model.batch_size,
            timeout_seconds=model.timeout_seconds,
            seeded=seeded,
            update_seeded_only=True,
        )

    def _upsert_model_values(
        self,
        *,
        model_id: str,
        kind: str,
        name: str,
        description: str,
        provider: str,
        base_url: str,
        api_key: str,
        model: str,
        dimension: int | None,
        batch_size: int,
        timeout_seconds: int,
        seeded: bool,
        update_seeded_only: bool = False,
    ) -> None:
        now = _now()
        with self._connect() as conn:
            current = conn.execute("SELECT seeded, api_key, deleted_at FROM models WHERE id=?", (model_id,)).fetchone()
            if current and update_seeded_only and (not int(current[0]) or current[2]):
                return
            created_at = conn.execute("SELECT created_at FROM models WHERE id=?", (model_id,)).fetchone()
            conn.execute(
                """
                INSERT OR REPLACE INTO models(
                    id, kind, name, description, provider, base_url, api_key, model,
                    dimension, batch_size, timeout_seconds, seeded, deleted_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    model_id,
                    kind,
                    name,
                    description,
                    provider,
                    base_url,
                    api_key if api_key or not current else str(current[1] or ""),
                    model,
                    dimension,
                    batch_size,
                    timeout_seconds,
                    1 if seeded else 0,
                    None,
                    created_at[0] if created_at else now,
                    now,
                ),
            )

    def _upsert_knowledge_base(self, knowledge_base: KnowledgeBase, *, seeded: bool) -> None:
        now = _now()
        with self._connect() as conn:
            current = conn.execute(
                "SELECT seeded, created_at, deleted_at FROM knowledge_bases WHERE id=?",
                (knowledge_base.id,),
            ).fetchone()
            if current and seeded and (not int(current[0]) or current[2]):
                return
            conn.execute(
                """
                INSERT OR REPLACE INTO knowledge_bases(
                    id, name, description, source_path, upload_path, patterns_json, allowed_extensions_json,
                    embedding_model_id, collection, seeded, deleted_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    knowledge_base.id,
                    knowledge_base.name,
                    knowledge_base.description,
                    knowledge_base.source_path,
                    knowledge_base.upload_path,
                    _json(knowledge_base.patterns),
                    _json(knowledge_base.allowed_extensions),
                    knowledge_base.embedding_model_id,
                    knowledge_base.collection,
                    1 if seeded else 0,
                    None,
                    current[1] if current else now,
                    now,
                ),
            )

    def _upsert_agent(self, agent: AgentDefinition, *, seeded: bool) -> None:
        now = _now()
        with self._connect() as conn:
            current = conn.execute("SELECT seeded, created_at, deleted_at FROM agents WHERE id=?", (agent.id,)).fetchone()
            if current and seeded and (not int(current[0]) or current[2]):
                return
            conn.execute(
                """
                INSERT OR REPLACE INTO agents(
                    id, name, description, knowledge_base_id, llm_model_id, system_prompt_path,
                    example_questions_json, top_k, min_score, max_history_turns, seeded, deleted_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent.id,
                    agent.name,
                    agent.description,
                    agent.knowledge_base_id,
                    agent.llm_model_id,
                    agent.system_prompt_path,
                    _json(agent.example_questions),
                    agent.top_k,
                    agent.min_score,
                    agent.max_history_turns,
                    1 if seeded else 0,
                    None,
                    current[1] if current else now,
                    now,
                ),
            )

    def _model_row_by_id(self, model_id: str, kind: str) -> sqlite3.Row:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM models WHERE id=? AND kind=? AND deleted_at IS NULL", (model_id, kind)).fetchone()
        if row is None:
            raise KeyError(f"model not found: {model_id}")
        return row

    def _ensure_column(self, conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _model_config_by_id(self, model_id: str, kind: Literal["llm", "embedding"]) -> sqlite3.Row:
        return self._model_row_by_id(model_id, kind)

    def _unique_id(self, name: str, existing_ids: set[str], prefix: str) -> str:
        base = SAFE_ID_RE.sub("-", name.strip().lower()).strip("-")
        if not base:
            base = uuid.uuid4().hex[:8]
        candidate = f"{prefix}-{base}"[:48].strip("-")
        if candidate not in existing_ids:
            return candidate
        for index in range(2, 100):
            value = f"{candidate}-{index}"
            if value not in existing_ids:
                return value
        return f"{candidate}-{uuid.uuid4().hex[:6]}"

    def _public_model(self, row: sqlite3.Row) -> ModelOption:
        api_key = str(row["api_key"] or "")
        return ModelOption(
            id=row["id"],
            name=row["name"],
            kind=row["kind"],
            provider=row["provider"],
            base_url=row["base_url"],
            api_key_configured=bool(api_key and api_key != "replace-me"),
            model=row["model"],
            dimension=row["dimension"],
            batch_size=int(row["batch_size"]),
            timeout_seconds=int(row["timeout_seconds"]),
            description=row["description"],
        )

    def _kb_from_row(self, row: sqlite3.Row) -> KnowledgeBase:
        return KnowledgeBase(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            source_path=row["source_path"],
            upload_path=row["upload_path"],
            patterns=_loads(row["patterns_json"], ["**/*.md", "**/*.txt"]),
            allowed_extensions=_loads(row["allowed_extensions_json"], [".md", ".txt"]),
            embedding_model_id=row["embedding_model_id"],
            collection=row["collection"],
        )

    def _agent_from_row(self, row: sqlite3.Row) -> AgentDefinition:
        return AgentDefinition(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            knowledge_base_id=row["knowledge_base_id"],
            llm_model_id=row["llm_model_id"],
            system_prompt_path=row["system_prompt_path"],
            example_questions=_loads(row["example_questions_json"], []),
            top_k=int(row["top_k"]),
            min_score=float(row["min_score"]),
            max_history_turns=int(row["max_history_turns"]),
        )

    def _kb_from_config(self, item: KnowledgeBaseConfig) -> KnowledgeBase:
        return KnowledgeBase.model_validate(item.model_dump())

    def _agent_from_config(self, item: AgentDefinitionConfig) -> AgentDefinition:
        return AgentDefinition.model_validate(item.model_dump())


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _loads(value: str, fallback: Any) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _now() -> str:
    return datetime.now(UTC).isoformat()
