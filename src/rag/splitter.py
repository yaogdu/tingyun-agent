from __future__ import annotations

import hashlib
import re

from src.config import get_settings
from src.models import Chunk, Document


HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")


def split_documents(documents: list[Document]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for document in documents:
        chunks.extend(split_document(document))
    return chunks


def split_document(document: Document) -> list[Chunk]:
    settings = get_settings()
    sections = _markdown_sections(document.content)
    chunks: list[Chunk] = []
    chunk_index = 0
    for section, text in sections:
        for piece in _window_text(text, settings.rag.chunk_size, settings.rag.chunk_overlap):
            chunk_id = _chunk_id(document.id, chunk_index, piece)
            chunks.append(
                Chunk(
                    id=chunk_id,
                    document_id=document.id,
                    object_key=document.object_key,
                    source_type=document.source_type,
                    title=document.title,
                    section=section,
                    text=piece,
                    chunk_index=chunk_index,
                    metadata=document.metadata | {"source_uri": document.source_uri},
                )
            )
            chunk_index += 1
    return chunks


def _markdown_sections(text: str) -> list[tuple[str | None, str]]:
    current_title: str | None = None
    current_lines: list[str] = []
    sections: list[tuple[str | None, str]] = []

    for line in text.splitlines():
        match = HEADING_RE.match(line.strip())
        if match:
            if current_lines:
                sections.append((current_title, "\n".join(current_lines).strip()))
                current_lines = []
            current_title = match.group(2).strip()
            current_lines.append(line)
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_title, "\n".join(current_lines).strip()))
    return [(section, body) for section, body in sections if body]


def _window_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    compact = text.strip()
    if len(compact) <= chunk_size:
        return [compact]
    chunks: list[str] = []
    start = 0
    while start < len(compact):
        end = min(start + chunk_size, len(compact))
        chunks.append(compact[start:end].strip())
        if end >= len(compact):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _chunk_id(document_id: str, index: int, text: str) -> str:
    digest = hashlib.sha1(f"{document_id}:{index}:{text}".encode("utf-8")).hexdigest()[:16]
    return f"chk-{digest}"
