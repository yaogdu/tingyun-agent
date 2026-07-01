from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.config import get_settings
from src.observability.langfuse_client import trace_event


class AgentLedger:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.db_path = self._sqlite_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def create_run(self, run_type: str, payload: dict[str, Any]) -> str:
        run_id = f"run_{uuid.uuid4().hex[:16]}"
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO runs(run_id, run_type, status, input_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, run_type, "running", _json(payload), now, now),
            )
        self.event(run_id, f"{run_type}.started", payload)
        return run_id

    def event(self, run_id: str, event_type: str, payload: dict[str, Any]) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events(event_id, run_id, event_type, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, run_id, event_type, _json(payload), now),
            )
            conn.execute("UPDATE runs SET updated_at=? WHERE run_id=?", (now, run_id))
        trace_event(name=f"agentledger.{event_type}", input_payload=payload, metadata={"run_id": run_id})

    def finish(self, run_id: str, status: str, output: dict[str, Any]) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET status=?, output_json=?, updated_at=? WHERE run_id=?",
                (status, _json(output), now, run_id),
            )
        self.event(run_id, f"run.{status}", output)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                return None
            events = conn.execute(
                "SELECT event_type, payload_json, created_at FROM events WHERE run_id=? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        result = dict(row)
        result["input"] = _loads(result.pop("input_json") or "{}")
        result["output"] = _loads(result.pop("output_json") or "{}")
        result["events"] = [
            {"event_type": event["event_type"], "payload": _loads(event["payload_json"]), "created_at": event["created_at"]}
            for event in events
        ]
        return result

    def status(self) -> dict[str, Any]:
        try:
            with self._connect() as conn:
                runs = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
            return {"enabled": self.settings.agentledger.enabled, "backend": "sqlite", "runs": runs, "path": str(self.db_path)}
        except Exception as exc:
            return {"enabled": self.settings.agentledger.enabled, "backend": "sqlite", "runs": 0, "path": str(self.db_path), "error": str(exc)}

    def _sqlite_path(self) -> Path:
        url = self.settings.agentledger.storage_url
        if url.startswith("sqlite:///"):
            return Path(url.replace("sqlite:///", "", 1))
        return Path("/app/data/storage/agentledger/ledger.db")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    run_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    output_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _loads(value: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {}


def _now() -> str:
    return datetime.now(UTC).isoformat()
