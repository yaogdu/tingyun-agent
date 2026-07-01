from __future__ import annotations

import hashlib
import math
from typing import Iterable

import httpx

from src.config import EmbeddingConfig, get_settings


class EmbeddingClient:
    def __init__(self, config: EmbeddingConfig | None = None) -> None:
        self.settings = get_settings()
        self.config = config or self.settings.embedding
        self.api_key = self.config.api_key

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.config.provider == "hash":
            return [self._hash_embedding(text) for text in texts]
        if self.config.provider == "local_http":
            return await self._embed_with_local_http(texts)
        if not self.api_key or self.api_key == "replace-me":
            raise RuntimeError("missing embedding api key")

        endpoint = self.config.base_url.rstrip("/") + "/embeddings"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        vectors: list[list[float]] = []
        async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
            for batch in _batched(texts, self.config.batch_size):
                response = await client.post(
                    endpoint,
                    headers=headers,
                    json={"model": self.config.model, "input": batch},
                )
                response.raise_for_status()
                payload = response.json()
                rows = sorted(payload["data"], key=lambda item: item["index"])
                vectors.extend([_normalize_vector(item["embedding"], self.config.dimension) for item in rows])
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_texts([text]))[0]

    async def _embed_with_local_http(self, texts: list[str]) -> list[list[float]]:
        endpoint = self.config.base_url.rstrip("/") + "/embed"
        vectors: list[list[float]] = []
        async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
            for batch in _batched(texts, self.config.batch_size):
                response = await client.post(endpoint, json={"texts": batch})
                response.raise_for_status()
                payload = response.json()
                rows = payload.get("embeddings", [])
                vectors.extend([_normalize_vector(item, self.config.dimension) for item in rows])
        return vectors

    def _hash_embedding(self, text: str) -> list[float]:
        # Deterministic fallback for local smoke tests. Real runs should use configured embeddings.
        values = [0.0] * self.config.dimension
        for token in _simple_tokens(text):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.config.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            values[index] += sign
        return _l2_normalize(values)


def _batched(items: list[str], size: int) -> Iterable[list[str]]:
    for start in range(0, len(items), max(size, 1)):
        yield items[start : start + size]


def _normalize_vector(vector: list[float], dimension: int) -> list[float]:
    if len(vector) == dimension:
        return [float(item) for item in vector]
    if len(vector) > dimension:
        return [float(item) for item in vector[:dimension]]
    return [float(item) for item in vector] + [0.0] * (dimension - len(vector))


def _simple_tokens(text: str) -> list[str]:
    compact = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
    words = compact.split()
    chars = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
    return words + chars


def _l2_normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(item * item for item in values)) or 1.0
    return [item / norm for item in values]
