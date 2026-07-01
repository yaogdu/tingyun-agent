from __future__ import annotations

import hashlib
from pathlib import Path

from src.config import get_settings
from src.catalog import KnowledgeBase
from src.models import Document
from src.storage.minio_store import MinioDocumentStore


def load_local_documents(store: MinioDocumentStore | None = None, knowledge_base: KnowledgeBase | None = None) -> list[Document]:
    settings = get_settings()
    docs: list[Document] = []
    if not settings.sources.local.enabled:
        return docs
    minio_store = store or MinioDocumentStore()
    root = Path(knowledge_base.source_path if knowledge_base else settings.sources.local.path)
    patterns = knowledge_base.patterns if knowledge_base else settings.sources.local.patterns
    prefix = knowledge_base.id if knowledge_base else "local"
    for pattern in patterns:
        for path in root.glob(pattern):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            relative = path.relative_to(root).as_posix()
            object_key = f"{prefix}/local/{relative}"
            minio_store.put_text(object_key, text, content_type=_content_type(path))
            docs.append(
                Document(
                    id=_stable_id(prefix, relative),
                    source_type="local",
                    source_uri=str(path),
                    object_key=object_key,
                    title=path.name,
                    content=text,
                    metadata={"relative_path": relative, "knowledge_base_id": prefix},
                )
            )
    return docs


def load_uploaded_documents(store: MinioDocumentStore | None = None, knowledge_base: KnowledgeBase | None = None) -> list[Document]:
    settings = get_settings()
    docs: list[Document] = []
    if not settings.sources.upload.enabled:
        return docs
    minio_store = store or MinioDocumentStore()
    root = Path(knowledge_base.upload_path if knowledge_base else settings.sources.upload.path)
    root.mkdir(parents=True, exist_ok=True)
    allowed = set(knowledge_base.allowed_extensions if knowledge_base else settings.sources.upload.allowed_extensions)
    prefix = knowledge_base.id if knowledge_base else "upload"
    for path in sorted(root.iterdir()):
        if not path.is_file() or path.suffix.lower() not in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        object_key = f"{prefix}/uploads/{path.name}"
        minio_store.put_text(object_key, text, content_type=_content_type(path))
        docs.append(
            Document(
                id=_stable_id(f"{prefix}-upload", path.name),
                source_type="upload",
                source_uri=str(path),
                object_key=object_key,
                title=path.name,
                content=text,
                metadata={"filename": path.name, "knowledge_base_id": prefix},
            )
        )
    return docs


def load_all_documents(knowledge_base: KnowledgeBase | None = None) -> list[Document]:
    store = MinioDocumentStore()
    return load_local_documents(store, knowledge_base) + load_uploaded_documents(store, knowledge_base)


def _stable_id(prefix: str, value: str) -> str:
    return f"{prefix}-{hashlib.sha1(value.encode('utf-8')).hexdigest()[:16]}"


def _content_type(path: Path) -> str:
    if path.suffix.lower() == ".md":
        return "text/markdown"
    return "text/plain"
