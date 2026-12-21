"""A2A 1.0 wire shapes (contracts/a2a.md) and a small hub that fans task updates out to open streams."""

from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

WORKING = "TASK_STATE_WORKING"
COMPLETED = "TASK_STATE_COMPLETED"
FAILED = "TASK_STATE_FAILED"
CANCELED = "TASK_STATE_CANCELED"
REJECTED = "TASK_STATE_REJECTED"
INPUT_REQUIRED = "TASK_STATE_INPUT_REQUIRED"
AUTH_REQUIRED = "TASK_STATE_AUTH_REQUIRED"
TERMINAL = {COMPLETED, FAILED, CANCELED, REJECTED}
CLOSES_STREAM = TERMINAL | {INPUT_REQUIRED, AUTH_REQUIRED}

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
TASK_NOT_FOUND = -32001
TASK_NOT_CANCELABLE = -32002


def ts() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def text_part(text: str) -> dict[str, Any]:
    return {"text": text, "mediaType": "text/markdown", "metadata": {}}


def agent_message(task_id: str, context_id: str, text: str) -> dict[str, Any]:
    return {
        "role": "ROLE_AGENT",
        "messageId": str(uuid.uuid4()),
        "taskId": task_id,
        "contextId": context_id,
        "parts": [text_part(text)],
        "extensions": [],
        "referenceTaskIds": [],
        "metadata": {},
    }


def status(task_id: str, context_id: str, state: str, text: str) -> dict[str, Any]:
    return {"state": state, "message": agent_message(task_id, context_id, text), "timestamp": ts()}


def task_obj(task_id: str, context_id: str, state: str, text: str, artifacts: list[Any]) -> dict[str, Any]:
    return {
        "id": task_id,
        "contextId": context_id,
        "status": status(task_id, context_id, state, text),
        "artifacts": artifacts,
        "history": [],
        "metadata": {},
    }


def artifact(artifact_id: str, name: str, text: str) -> dict[str, Any]:
    return {
        "artifactId": artifact_id,
        "name": name,
        "description": "",
        "parts": [text_part(text)],
        "metadata": {},
        "extensions": [],
    }


def ok(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def err(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


class Hub:
    """In-process fan-out of stream events per task. The DB holds the truth; this only feeds open SSE streams."""

    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, task_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subs[task_id].add(q)
        return q

    def unsubscribe(self, task_id: str, q: asyncio.Queue) -> None:
        self._subs[task_id].discard(q)
        if not self._subs[task_id]:
            self._subs.pop(task_id, None)

    def publish(self, task_id: str, result: dict[str, Any]) -> None:
        for q in list(self._subs.get(task_id, ())):
            try:
                q.put_nowait(result)
            except asyncio.QueueFull:
                pass  # a stuck client loses intermediate updates; the final state is still in the DB


hub = Hub()
