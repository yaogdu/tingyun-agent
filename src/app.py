from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from temporalio.client import Client

from src.agent.graph import ask_with_agent
from src.agent.ledger import AgentLedger
from src.catalog import (
    CatalogSnapshot,
    CatalogStore,
    CreateAgentRequest,
    CreateKnowledgeBaseRequest,
    CreateModelRequest,
    UpdateAgentRequest,
    UpdateKnowledgeBaseRequest,
    UpdateModelRequest,
)
from src.config import get_settings
from src.models import AskRequest, AskResponse, IndexRunResponse, ReindexRequest, ReindexResponse, StatusResponse, UploadResponse
from src.observability.langfuse_client import langfuse_status
from src.storage.milvus_store import MilvusChunkStore
from src.storage.minio_store import MinioDocumentStore
from src.workflows.activities import run_indexing
from src.workflows.indexing import IndexingWorkflow

settings = get_settings()
app = FastAPI(title="RAG Agent", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

_INDEX_RUNS: dict[str, dict[str, Any]] = {}


@app.get("/")
async def index() -> FileResponse:
    index_file = WEB_DIST / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="web dist not built")
    return FileResponse(index_file)


@app.get("/api/status", response_model=StatusResponse)
async def status(knowledge_base_id: str | None = None) -> StatusResponse:
    catalog = CatalogStore()
    snapshot = catalog.snapshot()
    selected_kb = _select_knowledge_base(snapshot, knowledge_base_id)
    vector_status = _vector_status(selected_kb.id if selected_kb else "sample-kb")
    minio_status = MinioDocumentStore().status()
    chunks = int(vector_status.get("chunks") or 0)
    documents = _count_docs(selected_kb.id if selected_kb else "sample-kb")
    last_index_status = _last_index_status(selected_kb.id if selected_kb else None)
    if chunks > 0 and last_index_status == "started":
        last_index_status = "completed"
    selected_agent = next((item for item in snapshot.agents if item.knowledge_base_id == (selected_kb.id if selected_kb else "")), None)
    embedding_model = selected_kb.embedding_model_id if selected_kb else settings.embedding.model
    llm_model = selected_agent.llm_model_id if selected_agent else settings.llm.model
    return StatusResponse(
        knowledge_base_id=selected_kb.id if selected_kb else "",
        documents=documents,
        chunks=chunks,
        milvus_collection=str(vector_status.get("collection") or settings.vector_store.milvus.collection),
        llm_model=llm_model,
        embedding_model=embedding_model,
        last_index_status=last_index_status,
        temporal_enabled=settings.temporal.enabled,
        langfuse=langfuse_status(),
        agentledger=AgentLedger().status() | {"minio": minio_status, "milvus": vector_status},
    )


@app.get("/api/catalog", response_model=CatalogSnapshot)
async def catalog() -> CatalogSnapshot:
    return CatalogStore().snapshot()


@app.post("/api/knowledge-bases")
async def create_knowledge_base(request: CreateKnowledgeBaseRequest):
    try:
        return CatalogStore().create_knowledge_base(request)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/knowledge-bases/{knowledge_base_id}")
async def update_knowledge_base(knowledge_base_id: str, request: UpdateKnowledgeBaseRequest):
    try:
        return CatalogStore().update_knowledge_base(knowledge_base_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/knowledge-bases/{knowledge_base_id}")
async def delete_knowledge_base(knowledge_base_id: str) -> dict[str, bool]:
    try:
        CatalogStore().delete_knowledge_base(knowledge_base_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True}


@app.post("/api/agents")
async def create_agent(request: CreateAgentRequest):
    try:
        return CatalogStore().create_agent(request)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/agents/{agent_id}")
async def update_agent(agent_id: str, request: UpdateAgentRequest):
    try:
        return CatalogStore().update_agent(agent_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/agents/{agent_id}")
async def delete_agent(agent_id: str) -> dict[str, bool]:
    try:
        CatalogStore().delete_agent(agent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"deleted": True}


@app.post("/api/models")
async def create_model(request: CreateModelRequest):
    try:
        return CatalogStore().create_model(request)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/models/{model_id}")
async def update_model(model_id: str, request: UpdateModelRequest):
    try:
        return CatalogStore().update_model(model_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/models/{model_id}")
async def delete_model(model_id: str, kind: Literal["llm", "embedding"]) -> dict[str, bool]:
    try:
        CatalogStore().delete_model(model_id, kind)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True}


@app.get("/api/knowledge-bases/{knowledge_base_id}/documents")
async def knowledge_base_documents(knowledge_base_id: str) -> dict[str, Any]:
    try:
        knowledge_base = CatalogStore().get_knowledge_base(knowledge_base_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "knowledge_base_id": knowledge_base.id,
        "documents": _list_knowledge_documents(knowledge_base),
    }


@app.post("/api/upload", response_model=UploadResponse)
async def upload(file: UploadFile = File(...), knowledge_base_id: str = "sample-kb") -> UploadResponse:
    try:
        knowledge_base = CatalogStore().get_knowledge_base(knowledge_base_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not settings.sources.upload.enabled:
        raise HTTPException(status_code=400, detail="upload source disabled")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in knowledge_base.allowed_extensions:
        raise HTTPException(status_code=400, detail=f"unsupported file type: {suffix}")
    content = await file.read()
    max_bytes = settings.sources.upload.max_file_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail="file too large")

    upload_dir = Path(knowledge_base.upload_path)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:8]}-{Path(file.filename or 'upload.txt').name}"
    local_path = upload_dir / safe_name
    local_path.write_bytes(content)

    object_key = f"{knowledge_base.id}/uploads/{safe_name}"
    MinioDocumentStore().put_file(object_key, local_path, content_type="text/markdown" if suffix == ".md" else "text/plain")
    index_response = await _start_indexing(knowledge_base.id)
    return UploadResponse(
        filename=safe_name,
        object_key=object_key,
        size=len(content),
        knowledge_base_id=knowledge_base.id,
        index_workflow_id=index_response.workflow_id,
        index_status=index_response.status,
        index_mode=index_response.mode,
    )


@app.post("/api/reindex", response_model=ReindexResponse)
async def reindex(request: ReindexRequest | None = None) -> ReindexResponse:
    knowledge_base_id = (request.knowledge_base_id if request else "sample-kb") or "sample-kb"
    try:
        CatalogStore().get_knowledge_base(knowledge_base_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await _start_indexing(knowledge_base_id)


async def _start_indexing(knowledge_base_id: str) -> ReindexResponse:
    workflow_id = f"index-{uuid.uuid4().hex[:12]}"
    if settings.temporal.enabled:
        try:
            client = await Client.connect(settings.temporal.target_host, namespace=settings.temporal.namespace)
            await client.start_workflow(
                IndexingWorkflow.run,
                {"knowledge_base_id": knowledge_base_id, "recreate": True},
                id=workflow_id,
                task_queue=settings.temporal.task_queue,
            )
            _INDEX_RUNS[workflow_id] = {"status": "started", "result": None, "mode": "temporal", "knowledge_base_id": knowledge_base_id}
            return ReindexResponse(workflow_id=workflow_id, status="started", mode="temporal", knowledge_base_id=knowledge_base_id)
        except Exception as exc:
            _INDEX_RUNS[workflow_id] = {"status": "temporal_unavailable", "result": {"error": str(exc)}, "mode": "inline", "knowledge_base_id": knowledge_base_id}

    result = await run_indexing(knowledge_base_id=knowledge_base_id, recreate=True)
    _INDEX_RUNS[workflow_id] = {"status": "completed", "result": result, "mode": "inline", "knowledge_base_id": knowledge_base_id}
    return ReindexResponse(workflow_id=workflow_id, status="completed", mode="inline", knowledge_base_id=knowledge_base_id)


@app.get("/api/index-runs/{workflow_id}", response_model=IndexRunResponse)
async def index_run(workflow_id: str) -> IndexRunResponse:
    if workflow_id in _INDEX_RUNS and _INDEX_RUNS[workflow_id].get("mode") == "inline":
        row = _INDEX_RUNS[workflow_id]
        return IndexRunResponse(workflow_id=workflow_id, status=row["status"], result=row.get("result"))
    try:
        client = await Client.connect(settings.temporal.target_host, namespace=settings.temporal.namespace)
        handle = client.get_workflow_handle(workflow_id)
        desc = await handle.describe()
        result = None
        status_value = desc.status.name.lower()
        if status_value == "completed":
            result = await handle.result()
        return IndexRunResponse(workflow_id=workflow_id, status=status_value, result=result)
    except Exception as exc:
        row = _INDEX_RUNS.get(workflow_id)
        return IndexRunResponse(workflow_id=workflow_id, status=row.get("status", "unknown") if row else "unknown", result={"error": str(exc)})


@app.post("/api/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
    ledger = AgentLedger()
    try:
        agent = CatalogStore().get_agent(request.agent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    run_id = ledger.create_run(
        "rag_ask",
        {
            "question": request.question,
            "history_turns": len(request.history),
            "agent_id": agent.id,
            "knowledge_base_id": agent.knowledge_base_id,
            "llm_model_id": agent.llm_model_id,
        },
    )
    try:
        result = await ask_with_agent(
            {"run_id": run_id, "agent_id": agent.id, "question": request.question, "history": request.history}
        )
        return AskResponse(
            run_id=run_id,
            agentledger_run_id=run_id,
            answer=result.get("answer", "知识库中未找到"),
            citations=result.get("citations", []),
            used_llm=bool(result.get("used_llm", False)),
            refused=bool(result.get("refused", False)),
            langfuse_trace_id=result.get("langfuse_trace_id"),
            rewritten_query=result.get("rewritten_query"),
        )
    except Exception as exc:
        ledger.finish(run_id, "failed", {"error": str(exc)})
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/agentledger/runs/{run_id}")
async def agentledger_run(run_id: str) -> dict[str, Any]:
    run = AgentLedger().get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run


@app.get("/{path:path}")
async def spa_fallback(path: str) -> FileResponse:
    index_file = WEB_DIST / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    raise HTTPException(status_code=404, detail="not found")


def _count_docs(knowledge_base_id: str = "sample-kb") -> int:
    try:
        knowledge_base = CatalogStore().get_knowledge_base(knowledge_base_id)
    except KeyError:
        return 0
    total = 0
    local_root = Path(knowledge_base.source_path)
    if local_root.exists():
        for pattern in knowledge_base.patterns:
            total += sum(1 for item in local_root.glob(pattern) if item.is_file())
    upload_root = Path(knowledge_base.upload_path)
    if upload_root.exists():
        allowed = set(knowledge_base.allowed_extensions)
        total += sum(1 for item in upload_root.iterdir() if item.is_file() and item.suffix.lower() in allowed)
    return total


def _vector_status(knowledge_base_id: str) -> dict[str, Any]:
    try:
        catalog = CatalogStore()
        knowledge_base = catalog.get_knowledge_base(knowledge_base_id)
        embedding_config = catalog.get_embedding_model_config(knowledge_base.embedding_model_id)
        milvus_config = settings.vector_store.milvus.model_copy(
            update={"collection": knowledge_base.collection, "dimension": embedding_config.dimension}
        )
        return MilvusChunkStore(milvus_config).status()
    except Exception as exc:
        return {
            "available": False,
            "uri": settings.vector_store.milvus.uri,
            "collection": settings.vector_store.milvus.collection,
            "exists": False,
            "chunks": 0,
            "error": str(exc),
        }


def _select_knowledge_base(snapshot: CatalogSnapshot, knowledge_base_id: str | None):
    if knowledge_base_id:
        found = next((item for item in snapshot.knowledge_bases if item.id == knowledge_base_id), None)
        if found:
            return found
    return snapshot.knowledge_bases[0] if snapshot.knowledge_bases else None


def _last_index_status(knowledge_base_id: str | None = None) -> str:
    if not _INDEX_RUNS:
        return "not_started"
    for row in reversed(_INDEX_RUNS.values()):
        if knowledge_base_id is None or row.get("knowledge_base_id") == knowledge_base_id:
            return row.get("status", "unknown")
    return "not_started"


def _list_knowledge_documents(knowledge_base) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    local_root = Path(knowledge_base.source_path)
    if local_root.exists():
        for pattern in knowledge_base.patterns:
            for path in sorted(local_root.glob(pattern)):
                if path.is_file():
                    relative = path.relative_to(local_root).as_posix()
                    rows.append(
                        {
                            "id": f"{knowledge_base.id}:local:{relative}",
                            "title": path.name,
                            "source_type": "local",
                            "source_uri": str(path),
                            "object_key": f"{knowledge_base.id}/local/{relative}",
                            "size": path.stat().st_size,
                            "metadata": {"relative_path": relative, "knowledge_base_id": knowledge_base.id},
                        }
                    )
    upload_root = Path(knowledge_base.upload_path)
    allowed = set(knowledge_base.allowed_extensions)
    if upload_root.exists():
        for path in sorted(upload_root.iterdir()):
            if path.is_file() and path.suffix.lower() in allowed:
                rows.append(
                    {
                        "id": f"{knowledge_base.id}:upload:{path.name}",
                        "title": path.name,
                        "source_type": "upload",
                        "source_uri": str(path),
                        "object_key": f"{knowledge_base.id}/uploads/{path.name}",
                        "size": path.stat().st_size,
                        "metadata": {"filename": path.name, "knowledge_base_id": knowledge_base.id},
                    }
                )
    return rows
