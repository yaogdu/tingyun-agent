from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field


@dataclass
class Document:
    id: str
    source_type: str
    source_uri: str
    object_key: str
    title: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Chunk:
    id: str
    document_id: str
    object_key: str
    source_type: str
    title: str
    section: str | None
    text: str
    chunk_index: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetrievedChunk:
    chunk: Chunk
    score: float


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    agent_id: str = "default-rag-agent"
    history: list[ChatMessage] = Field(default_factory=list)


class Citation(BaseModel):
    source: str
    section: str | None = None
    object_key: str
    snippet: str
    score: float


class AskResponse(BaseModel):
    run_id: str
    answer: str
    citations: list[Citation]
    used_llm: bool
    refused: bool
    langfuse_trace_id: str | None = None
    agentledger_run_id: str | None = None
    rewritten_query: str | None = None


class StatusResponse(BaseModel):
    knowledge_base_id: str
    documents: int
    chunks: int
    milvus_collection: str
    llm_model: str
    embedding_model: str
    last_index_status: str
    temporal_enabled: bool
    langfuse: dict[str, Any]
    agentledger: dict[str, Any]


class UploadResponse(BaseModel):
    filename: str
    object_key: str
    size: int
    knowledge_base_id: str = "sample-kb"
    index_workflow_id: str | None = None
    index_status: str | None = None
    index_mode: Literal["temporal", "inline"] | None = None


class ReindexResponse(BaseModel):
    workflow_id: str
    status: str
    mode: Literal["temporal", "inline"]
    knowledge_base_id: str = "sample-kb"


class ReindexRequest(BaseModel):
    knowledge_base_id: str = "sample-kb"


class IndexRunResponse(BaseModel):
    workflow_id: str
    status: str
    result: dict[str, Any] | None = None
