from __future__ import annotations

from typing import Any, TypedDict

from src.models import ChatMessage, Citation, RetrievedChunk


class AgentState(TypedDict, total=False):
    run_id: str
    agent_id: str
    knowledge_base_id: str
    agent_config: dict[str, Any]
    knowledge_base: dict[str, Any]
    question: str
    history: list[ChatMessage]
    rewritten_query: str
    retrieved: list[RetrievedChunk]
    citations: list[Citation]
    answer: str
    refused: bool
    used_llm: bool
    langfuse_trace_id: str | None
    error: str | None
    metadata: dict[str, Any]
