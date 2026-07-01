from __future__ import annotations

import logging

from src.agent.ledger import AgentLedger
from src.agent.state import AgentState
from src.catalog import AgentDefinition, CatalogStore, KnowledgeBase
from src.config import get_settings
from src.llm.deepseek import DeepSeekClient
from src.llm.embeddings import EmbeddingClient
from src.observability.langfuse_client import flush_langfuse, trace_generation
from src.rag.citations import build_citations
from src.rag.retriever import Retriever, has_context_overlap, retrieve_from_documents
from src.storage.milvus_store import MilvusChunkStore


logger = logging.getLogger(__name__)


async def normalize_question(state: AgentState) -> AgentState:
    question = " ".join(state["question"].split())
    catalog = CatalogStore()
    agent = catalog.get_agent(state.get("agent_id") or "default-rag-agent")
    knowledge_base = catalog.get_knowledge_base(agent.knowledge_base_id)
    return {
        "question": question,
        "agent_id": agent.id,
        "knowledge_base_id": knowledge_base.id,
        "agent_config": agent.model_dump(),
        "knowledge_base": knowledge_base.model_dump(),
    }


async def rewrite_with_history(state: AgentState) -> AgentState:
    agent = AgentDefinition.model_validate(state["agent_config"])
    history = state.get("history", [])[-agent.max_history_turns * 2 :]
    question = state["question"]
    if not history:
        rewritten = question
    else:
        history_text = "\n".join(f"{item.role}: {item.content}" for item in history[-2:])
        rewritten = f"{history_text}\n当前问题: {question}"
    AgentLedger().event(state["run_id"], "question.rewritten", {"rewritten_query": rewritten})
    return {"rewritten_query": rewritten}


async def retrieve_chunks(state: AgentState) -> AgentState:
    catalog = CatalogStore()
    agent = AgentDefinition.model_validate(state["agent_config"])
    knowledge_base = KnowledgeBase.model_validate(state["knowledge_base"])
    embedding_config = catalog.get_embedding_model_config(knowledge_base.embedding_model_id)
    milvus_config = get_settings().vector_store.milvus.model_copy(
        update={"collection": knowledge_base.collection, "dimension": embedding_config.dimension}
    )
    retriever = Retriever(
        embedder=EmbeddingClient(embedding_config),
        store=MilvusChunkStore(milvus_config),
        top_k=agent.top_k,
        min_score=agent.min_score,
    )
    try:
        retrieved = await retriever.retrieve(state["rewritten_query"])
        if not retrieved:
            retrieved = retrieve_from_documents(state["rewritten_query"], knowledge_base, top_k=agent.top_k)
            if retrieved:
                AgentLedger().event(
                    state["run_id"],
                    "rag.retrieve_fallback",
                    {
                        "knowledge_base_id": knowledge_base.id,
                        "collection": knowledge_base.collection,
                        "reason": "empty_vector_result",
                        "count": len(retrieved),
                    },
                )
    except Exception as exc:
        logger.warning("RAG retrieval failed for run %s: %s", state["run_id"], exc)
        retrieved = retrieve_from_documents(state["rewritten_query"], knowledge_base, top_k=agent.top_k)
        AgentLedger().event(
            state["run_id"],
            "rag.retrieve_fallback",
            {
                "knowledge_base_id": knowledge_base.id,
                "collection": knowledge_base.collection,
                "error": str(exc),
                "count": len(retrieved),
            },
        )
        if not retrieved:
            return {"retrieved": [], "error": "知识库检索暂不可用，请稍后重试。"}
    if retrieved and not has_context_overlap(state["rewritten_query"], retrieved):
        AgentLedger().event(
            state["run_id"],
            "rag.context_rejected",
            {
                "knowledge_base_id": knowledge_base.id,
                "reason": "low_query_context_overlap",
                "count": len(retrieved),
            },
        )
        retrieved = []
    AgentLedger().event(
        state["run_id"],
        "rag.retrieved",
        {
            "count": len(retrieved),
            "chunks": [
                {
                    "id": item.chunk.id,
                    "title": item.chunk.title,
                    "section": item.chunk.section,
                    "score": item.score,
                }
                for item in retrieved
            ],
        },
    )
    return {"retrieved": retrieved}


def decide_answer_or_refuse(state: AgentState) -> str:
    settings = get_settings()
    retrieved = state.get("retrieved", [])
    if settings.agent.refuse_when_no_context and not retrieved:
        return "refuse"
    return "generate"


async def refuse_answer(state: AgentState) -> AgentState:
    answer = state.get("error") or "知识库中未找到"
    ledger = AgentLedger()
    ledger.event(
        state["run_id"],
        "rag.refused",
        {"reason": "retrieval_failed" if state.get("error") else "no_relevant_context"},
    )
    ledger.finish(state["run_id"], "completed", {"answer": answer, "refused": True})
    return {"answer": answer, "citations": [], "refused": True, "used_llm": False}


async def generate_answer_with_deepseek(state: AgentState) -> AgentState:
    catalog = CatalogStore()
    agent = AgentDefinition.model_validate(state["agent_config"])
    citations = build_citations(state.get("retrieved", []))
    prompt = _build_user_prompt(state)
    llm_config = catalog.get_llm_model_config(agent.llm_model_id)
    client = DeepSeekClient(llm_config)
    answer = await client.chat(system_prompt=_read_prompt(agent.system_prompt_path), user_prompt=prompt, history=state.get("history", []))
    if not answer:
        answer = "知识库中未找到"
    refused = answer.strip() == "知识库中未找到"
    if refused:
        citations = []
    trace_id = trace_generation(
        name="deepseek.rag_answer",
        input_payload={"question": state["question"], "rewritten_query": state["rewritten_query"]},
        output_payload={"answer": answer},
        metadata={"run_id": state["run_id"], "citations": [item.model_dump() for item in citations]},
    )
    ledger = AgentLedger()
    ledger.event(
        state["run_id"],
        "llm.generated",
        {
            "model": llm_config.model,
            "model_id": agent.llm_model_id,
            "knowledge_base_id": state.get("knowledge_base_id"),
            "refused": refused,
            "citations": [item.model_dump() for item in citations],
            "trace_id": trace_id,
        },
    )
    ledger.finish(state["run_id"], "completed", {"answer": answer, "refused": refused})
    flush_langfuse()
    return {
        "answer": answer,
        "citations": citations,
        "refused": refused,
        "used_llm": True,
        "langfuse_trace_id": trace_id,
    }


def _read_prompt(path_value: str) -> str:
    settings = get_settings()
    path = settings.root_dir / path_value if not path_value.startswith("/") else path_value
    return open(path, encoding="utf-8").read()


def _build_user_prompt(state: AgentState) -> str:
    parts: list[str] = []
    for index, item in enumerate(state.get("retrieved", []), start=1):
        chunk = item.chunk
        parts.append(
            "\n".join(
                [
                    f"[{index}] 文档：{chunk.title}",
                    f"章节：{chunk.section or '未命名章节'}",
                    f"Object Key：{chunk.object_key}",
                    f"相似度：{item.score:.4f}",
                    "内容：",
                    chunk.text,
                ]
            )
        )
    context = "\n\n".join(parts)
    return "\n\n".join(
        [
            f"问题：{state['question']}",
            f"检索问题：{state['rewritten_query']}",
            "知识库上下文：",
            context,
            "请根据上下文回答。若上下文不足，必须回答：知识库中未找到。",
        ]
    )
