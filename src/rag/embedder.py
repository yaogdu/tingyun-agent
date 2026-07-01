from __future__ import annotations

from src.llm.embeddings import EmbeddingClient
from src.models import Chunk


async def embed_chunks(chunks: list[Chunk], client: EmbeddingClient | None = None) -> list[list[float]]:
    embedder = client or EmbeddingClient()
    return await embedder.embed_texts([chunk.text for chunk in chunks])
