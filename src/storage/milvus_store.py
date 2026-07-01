from __future__ import annotations

import json
import logging
import time
from typing import Any

from pymilvus import DataType, MilvusClient

from src.config import MilvusConfig, get_settings
from src.models import Chunk, RetrievedChunk


logger = logging.getLogger(__name__)


class MilvusChunkStore:
    def __init__(self, config: MilvusConfig | None = None) -> None:
        self.settings = get_settings()
        self.config = config or self.settings.vector_store.milvus
        self.client = MilvusClient(uri=self.config.uri)

    @property
    def collection(self) -> str:
        return self.config.collection

    def ensure_collection(self, *, recreate: bool = False) -> None:
        if recreate and self.client.has_collection(self.collection):
            self.client.drop_collection(self.collection)
        if self.client.has_collection(self.collection):
            return

        schema = self.client.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=128)
        schema.add_field("document_id", DataType.VARCHAR, max_length=128)
        schema.add_field("object_key", DataType.VARCHAR, max_length=512)
        schema.add_field("source_type", DataType.VARCHAR, max_length=64)
        schema.add_field("title", DataType.VARCHAR, max_length=512)
        schema.add_field("section", DataType.VARCHAR, max_length=512)
        schema.add_field("chunk_index", DataType.INT64)
        schema.add_field("text", DataType.VARCHAR, max_length=8192)
        schema.add_field("metadata_json", DataType.VARCHAR, max_length=8192)
        schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=self.config.dimension)

        index_params = self.client.prepare_index_params()
        index_params.add_index(
            field_name="embedding",
            index_type=self.config.index_type,
            metric_type=self.config.metric_type,
        )
        self.client.create_collection(
            collection_name=self.collection,
            schema=schema,
            index_params=index_params,
        )

    def upsert_chunks(self, chunks: list[Chunk], embeddings: list[list[float]]) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings length mismatch")
        self.ensure_collection()
        rows: list[dict[str, Any]] = []
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            rows.append(
                {
                    "id": chunk.id,
                    "document_id": chunk.document_id,
                    "object_key": chunk.object_key,
                    "source_type": chunk.source_type,
                    "title": chunk.title[:512],
                    "section": (chunk.section or "")[:512],
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text[:8192],
                    "metadata_json": json.dumps(chunk.metadata, ensure_ascii=False)[:8192],
                    "embedding": embedding,
                }
            )
        if not rows:
            return 0
        self.client.upsert(collection_name=self.collection, data=rows)
        self.client.flush(collection_name=self.collection)
        return len(rows)

    def search(self, query_embedding: list[float], *, top_k: int) -> list[RetrievedChunk]:
        self.ensure_collection()
        results: list[Any] | None = None
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                self._load_collection()
                results = self.client.search(
                    collection_name=self.collection,
                    data=[query_embedding],
                    anns_field="embedding",
                    limit=top_k,
                    output_fields=[
                        "id",
                        "document_id",
                        "object_key",
                        "source_type",
                        "title",
                        "section",
                        "chunk_index",
                        "text",
                        "metadata_json",
                    ],
                    timeout=5,
                )
                break
            except Exception as exc:
                last_error = exc
                if attempt == 0 and _is_transient_milvus_error(exc):
                    time.sleep(0.8)
                    continue
                logger.warning("Milvus search failed for %s: %s", self.collection, exc)
                raise RuntimeError(f"Milvus collection is not ready: {self.collection}") from exc
        if results is None and last_error is not None:
            raise RuntimeError(f"Milvus collection is not ready: {self.collection}") from last_error
        retrieved: list[RetrievedChunk] = []
        for item in results[0] if results else []:
            entity = item.get("entity", {})
            metadata_raw = entity.get("metadata_json") or "{}"
            try:
                metadata = json.loads(metadata_raw)
            except json.JSONDecodeError:
                metadata = {}
            chunk = Chunk(
                id=str(entity.get("id") or item.get("id")),
                document_id=str(entity.get("document_id") or ""),
                object_key=str(entity.get("object_key") or ""),
                source_type=str(entity.get("source_type") or ""),
                title=str(entity.get("title") or ""),
                section=str(entity.get("section") or "") or None,
                text=str(entity.get("text") or ""),
                chunk_index=int(entity.get("chunk_index") or 0),
                metadata=metadata,
            )
            distance = float(item.get("distance") or 0)
            retrieved.append(RetrievedChunk(chunk=chunk, score=distance))
        return retrieved

    def _load_collection(self) -> None:
        try:
            self.client.load_collection(collection_name=self.collection, timeout=5)
        except Exception as exc:
            if not _is_transient_milvus_error(exc):
                logger.debug("Milvus load_collection skipped for %s: %s", self.collection, exc)

    def count(self) -> int:
        if not self.client.has_collection(self.collection):
            return 0
        stats = self.client.get_collection_stats(self.collection)
        return int(stats.get("row_count") or 0)

    def status(self) -> dict[str, Any]:
        try:
            exists = self.client.has_collection(self.collection)
            return {
                "available": True,
                "uri": self.config.uri,
                "collection": self.collection,
                "exists": exists,
                "chunks": self.count() if exists else 0,
            }
        except Exception as exc:
            return {
                "available": False,
                "uri": self.config.uri,
                "collection": self.collection,
                "exists": False,
                "chunks": 0,
                "error": str(exc),
            }


def _is_transient_milvus_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        token in message
        for token in (
            "recover",
            "not found any channel",
            "not loaded",
            "load collection",
            "deadline exceeded",
            "timeout",
        )
    )
