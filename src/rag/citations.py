from __future__ import annotations

from src.models import Citation, RetrievedChunk


def build_citations(retrieved: list[RetrievedChunk]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[str] = set()
    for item in retrieved:
        chunk = item.chunk
        if chunk.id in seen:
            continue
        seen.add(chunk.id)
        citations.append(
            Citation(
                source=chunk.title,
                section=chunk.section,
                object_key=chunk.object_key,
                snippet=_snippet(chunk.text),
                score=round(float(item.score), 4),
            )
        )
    return citations


def _snippet(text: str, length: int = 180) -> str:
    compact = " ".join(text.split())
    if len(compact) <= length:
        return compact
    return compact[: length - 3] + "..."
