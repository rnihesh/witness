"""Public, read-only run pages (unguessable token), and the runs the issue panel and Rovo actions show or start."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from witness_api import a2a
from witness_api.db import Event, Session, Task
from witness_api.fit import Forge
from witness_api.jira import JiraError
from witness_api.orchestrator import ISSUE_KEY, jira_for, public_url, start_issue

router = APIRouter()


def _no_email(culprit: dict | None) -> dict | None:
    """Run pages can be opened by anyone with the link, so show the author's name only."""
    return {**culprit, "author": re.sub(r"\s*<[^>]*>", "", culprit["author"])} if culprit else None


def _public_event(body: dict) -> dict:
    """Drop what the page does not show: the whole result (it repeats everything) and the culprit's email."""
    return {k: v for k, v in body.items() if k not in ("result", "culprit", "fix")}


def summary(t: Task) -> dict:
    r = t.result or {}
    return {
        "id": t.public_token,
        "issue_key": t.issue_key,
        "state": t.state,
        "status_text": t.status_text,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
        "pr_url": t.pr_url,
        "status": r.get("status"),
        "summary": r.get("summary"),
        "question": r.get("question"),
        "test": r.get("test"),
        "culprit": _no_email(r.get("culprit")),
        "fix": {k: v for k, v in (r.get("fix") or {}).items() if k != "files"} or None,
        "duration_s": r.get("duration_s"),
        "cost_usd": round(t.cost_usd, 4),
        "url": public_url(t),
    }


@router.get("/api/runs/{token}")
async def run(token: str) -> dict:
    async with Session() as s:
        t = await s.scalar(select(Task).where(Task.public_token == token))
        if t is None:
            raise HTTPException(404, "Run not found")
        evs = (await s.scalars(select(Event).where(Event.task_id == t.id).order_by(Event.seq))).all()
    return {**summary(t), "events": [_public_event(e.body) for e in evs]}


class IssueIn(BaseModel):
    issue_key: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]+-\d+$")


class ActionIn(BaseModel):
    """Rovo sends the action inputs at the top level, or under "payload" depending on the caller."""

    issueKey: str | None = None
    payload: dict = {}

    def issue_key(self) -> str:
        m = ISSUE_KEY.search(str(self.issueKey or self.payload.get("issueKey") or "").upper())
        if not m:
            raise HTTPException(422, "Give a Jira issue key such as SHOP-42.")
        return m.group(1)


async def _visible_key(fctx: Forge, key: str) -> str:
    """The issue's key if the calling user can see it in Jira. Request bodies are user input, so Jira decides."""
    try:
        return (await jira_for(fctx).issue(key))["key"]
    except JiraError as e:
        raise HTTPException(404, f"{key} does not exist or you cannot see it.") from e


@router.post("/forge/start-run")
async def start_run(body: IssueIn, fctx: Forge) -> dict:
    try:
        t = await start_issue(fctx, body.issue_key.upper(), "ISSUE_PANEL")
    except JiraError as e:
        raise HTTPException(404, f"{body.issue_key} does not exist or you cannot see it.") from e
    if t.state in (a2a.REJECTED, a2a.AUTH_REQUIRED):
        raise HTTPException(409, t.status_text)
    return summary(t)


@router.post("/forge/actions/reproduce")
async def action_reproduce(body: ActionIn, fctx: Forge) -> dict:
    key = body.issue_key()
    try:
        t = await start_issue(fctx, key, "ROVO_ACTION")
    except JiraError:
        return {"message": f"{key} does not exist or you cannot see it."}
    return {"issue_key": t.issue_key, "state": t.state, "message": t.status_text, "live_progress": public_url(t)}


@router.post("/forge/actions/status")
async def action_status(body: ActionIn, fctx: Forge) -> dict:
    key = body.issue_key()
    runs = await issue_runs(IssueIn(issue_key=key), fctx)
    return runs[0] if runs else {"message": f"Witness has not run on {key} yet."}


@router.post("/forge/issue-runs")
async def issue_runs(body: IssueIn, fctx: Forge) -> list[dict]:
    """Runs for one issue on the caller's site, newest first."""
    key = await _visible_key(fctx, body.issue_key.upper())
    q = (
        select(Task)
        .where(Task.installation_id == fctx.installation_id, Task.issue_key == key)
        .order_by(Task.created_at.desc())
        .limit(10)
    )
    async with Session() as s:
        rows = (await s.scalars(q)).all()
    return [summary(t) for t in rows]
