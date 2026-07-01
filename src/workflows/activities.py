from __future__ import annotations

from typing import Any

from temporalio import activity

from src.agent.ledger import AgentLedger
from src.catalog import CatalogStore
from src.config import get_settings
from src.llm.embeddings import EmbeddingClient
from src.rag.embedder import embed_chunks
from src.rag.loader import load_all_documents
from src.rag.splitter import split_documents
from src.storage.milvus_store import MilvusChunkStore
from src.storage.minio_store import MinioDocumentStore


@activity.defn
async def run_indexing_activity(payload: dict[str, Any]) -> dict[str, Any]:
    knowledge_base_id = str(payload.get("knowledge_base_id") or "sample-kb")
    try:
        return await run_indexing(
            knowledge_base_id=knowledge_base_id,
            recreate=bool(payload.get("recreate", True)),
        )
    except KeyError as exc:
        return {
            "status": "skipped",
            "reason": str(exc),
            "knowledge_base_id": knowledge_base_id,
            "documents": 0,
            "chunks": 0,
            "inserted": 0,
            "collection": "",
            "embedding_model_id": "",
        }


async def run_indexing(*, knowledge_base_id: str = "sample-kb", recreate: bool = True) -> dict[str, Any]:
    catalog = CatalogStore()
    knowledge_base = catalog.get_knowledge_base(knowledge_base_id)
    embedding_config = catalog.get_embedding_model_config(knowledge_base.embedding_model_id)
    milvus_config = get_settings().vector_store.milvus.model_copy(
        update={"collection": knowledge_base.collection, "dimension": embedding_config.dimension}
    )
    ledger = AgentLedger()
    run_id = ledger.create_run("indexing", {"recreate": recreate, "knowledge_base_id": knowledge_base.id})
    try:
        minio = MinioDocumentStore()
        minio.ensure_bucket()
        documents = load_all_documents(knowledge_base)
        chunks = split_documents(documents)
        embeddings = await embed_chunks(chunks, EmbeddingClient(embedding_config))
        store = MilvusChunkStore(milvus_config)
        store.ensure_collection(recreate=recreate)
        inserted = store.upsert_chunks(chunks, embeddings)
        result = {
            "status": "completed",
            "run_id": run_id,
            "knowledge_base_id": knowledge_base.id,
            "documents": len(documents),
            "chunks": len(chunks),
            "inserted": inserted,
            "collection": store.collection,
            "embedding_model_id": knowledge_base.embedding_model_id,
        }
        ledger.finish(run_id, "completed", result)
        return result
    except Exception as exc:
        ledger.finish(run_id, "failed", {"error": str(exc)})
        raise
