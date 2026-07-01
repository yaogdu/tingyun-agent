from __future__ import annotations

import re

from src.catalog import KnowledgeBase
from src.llm.embeddings import EmbeddingClient
from src.models import RetrievedChunk
from src.rag.loader import load_all_documents
from src.rag.splitter import split_documents
from src.storage.milvus_store import MilvusChunkStore


class Retriever:
    def __init__(
        self,
        *,
        embedder: EmbeddingClient | None = None,
        store: MilvusChunkStore | None = None,
        top_k: int = 5,
        min_score: float = 0.35,
    ) -> None:
        self.embedder = embedder or EmbeddingClient()
        self.store = store or MilvusChunkStore()
        self.top_k = top_k
        self.min_score = min_score

    async def retrieve(self, query: str) -> list[RetrievedChunk]:
        embedding = await self.embedder.embed_query(query)
        rows = self.store.search(embedding, top_k=self.top_k)
        return [item for item in rows if item.score >= self.min_score]


def retrieve_from_documents(query: str, knowledge_base: KnowledgeBase, *, top_k: int = 5) -> list[RetrievedChunk]:
    tokens = _query_tokens(query)
    if not tokens:
        return []
    chunks = split_documents(load_all_documents(knowledge_base))
    ranked: list[RetrievedChunk] = []
    for chunk in chunks:
        haystack = f"{chunk.title}\n{chunk.section or ''}\n{chunk.text}".lower()
        hits = sum(1 for token in tokens if token in haystack)
        if hits <= 0:
            continue
        title_bonus = 0.1 if any(token in chunk.title.lower() for token in tokens) else 0
        section_bonus = 0.05 if chunk.section and any(token in chunk.section.lower() for token in tokens) else 0
        score = min(1.0, hits / max(len(tokens), 1) + title_bonus + section_bonus)
        ranked.append(RetrievedChunk(chunk=chunk, score=score))
    ranked.sort(key=lambda item: item.score, reverse=True)
    return ranked[:top_k]


def _query_tokens(query: str) -> list[str]:
    words: list[str] = []
    for item in re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]{2,}", query):
        normalized = item.lower()
        words.append(normalized)
        if re.fullmatch(r"[\u4e00-\u9fff]+", normalized):
            words.extend(normalized[index : index + 2] for index in range(max(len(normalized) - 1, 0)))
    stop_words = {
        "应该",
        "怎么",
        "哪些",
        "需要",
        "一个",
        "直接",
        "输入",
        "根据",
        "知识库",
    }
    return [word for word in words if word not in stop_words]
