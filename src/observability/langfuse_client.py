from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from typing import Any

from src.config import get_settings

logger = logging.getLogger(__name__)
_client_error: str | None = None


@lru_cache(maxsize=1)
def langfuse_client() -> Any | None:
    global _client_error
    settings = get_settings()
    config = settings.observability.langfuse
    _client_error = None
    if not config.enabled:
        return None

    public_key = settings.env_value(config.public_key_env)
    secret_key = settings.env_value(config.secret_key_env)
    if not public_key or not secret_key:
        _client_error = "LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY is missing"
        return None
    try:
        os.environ["LANGFUSE_HOST"] = config.host
        os.environ["LANGFUSE_PUBLIC_KEY"] = public_key
        os.environ["LANGFUSE_SECRET_KEY"] = secret_key
        from langfuse import get_client

        return get_client()
    except Exception as exc:
        _client_error = str(exc)
        logger.warning("Langfuse unavailable: %s", exc)
        return None


def trace_event(*, name: str, input_payload: dict[str, Any], metadata: dict[str, Any]) -> str | None:
    client = langfuse_client()
    if client is None:
        return None
    try:
        trace_id = client.create_trace_id(seed=str(metadata.get("run_id") or name))
        client.create_event(
            trace_context={"trace_id": trace_id},
            name=name,
            input=_json_safe(input_payload),
            metadata=_json_safe(metadata),
        )
        return str(trace_id)
    except Exception as exc:
        logger.warning("Langfuse event failed: %s", exc)
        return None


def trace_generation(
    *,
    name: str,
    input_payload: dict[str, Any],
    output_payload: dict[str, Any],
    metadata: dict[str, Any],
) -> str | None:
    client = langfuse_client()
    if client is None:
        return None
    try:
        trace_id = client.create_trace_id(seed=str(metadata.get("run_id") or name))
        client.generation(
            trace_id=trace_id,
            name=name,
            input=_json_safe(input_payload),
            output=_json_safe(output_payload),
            metadata=_json_safe(metadata),
        )
        return str(trace_id)
    except Exception as exc:
        logger.warning("Langfuse generation failed: %s", exc)
        return None


def langfuse_status() -> dict[str, Any]:
    settings = get_settings()
    client = langfuse_client()
    return {
        "enabled": settings.observability.langfuse.enabled,
        "configured": bool(
            settings.env_value(settings.observability.langfuse.public_key_env)
            and settings.env_value(settings.observability.langfuse.secret_key_env)
        ),
        "connected": client is not None,
        "host": settings.observability.langfuse.host,
        "error": _client_error,
    }


def flush_langfuse() -> None:
    client = langfuse_client()
    if client is None or not hasattr(client, "flush"):
        return
    try:
        client.flush()
    except Exception as exc:
        logger.warning("Langfuse flush failed: %s", exc)


def _json_safe(value: Any) -> dict[str, Any]:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, default=str))
    except Exception:
        return {"value": str(value)}
