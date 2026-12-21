"""POST /a2a/json-rpc: the A2A 1.0 endpoint Jira calls (contracts/a2a.md)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from witness_api import a2a, orchestrator
from witness_api.db import Session, Task
from witness_api.fit import Forge, ForgeContext

router = APIRouter()
HEARTBEAT_S = 15
STREAM_MAX_S = 840  # Jira re-subscribes after ~900 s; close cleanly before that


def _task_json(t: Task) -> dict[str, Any]:
    return a2a.task_obj(t.id, t.context_id, t.state, t.status_text, t.artifacts)


async def _load(task_id: str, fctx: ForgeContext) -> Task | None:
    async with Session() as s:
        t = await s.get(Task, task_id)
    if t is None or (t.installation_id and t.installation_id != fctx.installation_id):
        return None  # another site's task is invisible
    return t


def _sse(obj: dict[str, Any]) -> str:
    return f"data: {json.dumps(obj, separators=(',', ':'))}\n\n"


async def _stream(req_id: Any, task: Task, first_is_task: bool = True) -> AsyncIterator[str]:
    q = a2a.hub.subscribe(task.id)
    try:
        current = await _load_any(task.id)
        yield _sse(a2a.ok(req_id, {"task": _task_json(current)}))
        if current.state in a2a.CLOSES_STREAM:
            return
        loop = asyncio.get_running_loop()
        deadline = loop.time() + STREAM_MAX_S
        while loop.time() < deadline:
            try:
                upd = await asyncio.wait_for(q.get(), timeout=HEARTBEAT_S)
            except TimeoutError:
                t = await _load_any(task.id)
                upd = _status_update(t, t.state if t.state in a2a.CLOSES_STREAM else a2a.WORKING)
            yield _sse(a2a.ok(req_id, upd))
            st = upd.get("statusUpdate", {}).get("status", {}).get("state")
            if st in a2a.CLOSES_STREAM:
                return
    finally:
        a2a.hub.unsubscribe(task.id, q)


def _status_update(t: Task, state: str) -> dict[str, Any]:
    status = a2a.status(t.id, t.context_id, state, t.status_text)
    return {"statusUpdate": {"taskId": t.id, "contextId": t.context_id, "status": status, "metadata": {}}}


async def _load_any(task_id: str) -> Task:
    async with Session() as s:
        return await s.get(Task, task_id)


@router.post("/a2a/json-rpc")
async def json_rpc(request: Request, fctx: Forge):
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse(a2a.err(None, a2a.PARSE_ERROR, "Parse error"), status_code=400)
    if not isinstance(body, dict) or body.get("jsonrpc") != "2.0" or "method" not in body:
        return JSONResponse(a2a.err(body.get("id") if isinstance(body, dict) else None,
                                    a2a.INVALID_REQUEST, "Invalid request"))  # fmt: skip
    rid, method, params = body.get("id"), body["method"], body.get("params") or {}

    if method in ("SendMessage", "SendStreamingMessage"):
        msg = params.get("message")
        if not isinstance(msg, dict):
            return JSONResponse(a2a.err(rid, a2a.INVALID_PARAMS, "params.message is required"))
        prior = msg.get("taskId")
        if prior:  # follow-up on an existing task
            t = await _load(prior, fctx)
            if t and t.state not in a2a.TERMINAL:
                return JSONResponse(a2a.ok(rid, {"task": _task_json(t)}))
        task = await orchestrator.start(fctx, msg)
        if method == "SendStreamingMessage":
            return StreamingResponse(_stream(rid, task), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})  # fmt: skip
        return JSONResponse(a2a.ok(rid, {"task": _task_json(task)}))

    if method in ("GetTask", "CancelTask", "SubscribeToTask"):
        t = await _load(str(params.get("id", "")), fctx)
        if t is None:
            return JSONResponse(a2a.err(rid, a2a.TASK_NOT_FOUND, "Task not found"))
        if method == "GetTask":
            return JSONResponse(a2a.ok(rid, _task_json(t)))
        if method == "CancelTask":
            if t.state in a2a.TERMINAL:
                return JSONResponse(a2a.err(rid, a2a.TASK_NOT_CANCELABLE, "Task already finished"))
            await orchestrator.cancel(t.id)
            t = await orchestrator.set_state(t.id, a2a.CANCELED, "Task canceled.")
            return JSONResponse(a2a.ok(rid, _task_json(t)))
        return StreamingResponse(_stream(rid, t), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})  # fmt: skip

    return JSONResponse(a2a.err(rid, a2a.METHOD_NOT_FOUND, "Invalid method."))
