from __future__ import annotations

import hashlib
import math
import os

from fastapi import FastAPI
from pydantic import BaseModel, Field


app = FastAPI(title="Tingyun Local Embedding Service")


class EmbedRequest(BaseModel):
    texts: list[str] = Field(default_factory=list)


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]
    dimension: int


@app.get("/health")
async def health() -> dict[str, int | bool]:
    return {"ok": True, "dimension": _dimension()}


@app.post("/embed", response_model=EmbedResponse)
async def embed(request: EmbedRequest) -> EmbedResponse:
    dimension = _dimension()
    return EmbedResponse(
        embeddings=[_hash_embedding(text, dimension) for text in request.texts],
        dimension=dimension,
    )


def _dimension() -> int:
    raw = os.getenv("EMBEDDING_DIMENSION", "512")
    try:
        return max(int(raw), 1)
    except ValueError:
        return 512


def _hash_embedding(text: str, dimension: int) -> list[float]:
    values = [0.0] * dimension
    for token in _simple_tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dimension
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        values[index] += sign
    return _l2_normalize(values)


def _simple_tokens(text: str) -> list[str]:
    compact = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
    words = compact.split()
    chars = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
    return words + chars


def _l2_normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(item * item for item in values)) or 1.0
    return [item / norm for item in values]
