"""The Bitbucket Forge app: merge check and pull request panel.

The app's own functions read the pull request from Bitbucket and send the facts here (apps/forge-bitbucket).
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from witness_api.bitbucket import git_auth_header
from witness_api.crypto import decrypt
from witness_api.db import Check, Session, Task, Tenant
from witness_api.fit import BitbucketForge
from witness_api.orchestrator import ISSUE_KEY, parse_bitbucket_repo
from witness_api.routes_public import summary
from witness_core import job as J
from witness_runner import verify_commit

router = APIRouter(prefix="/bitbucket")
WAIT_S = 15  # answer inside Forge's 25 s function limit; the run itself goes on
_slots = asyncio.Semaphore(2)  # apart from the agent's slots, so a long reproduction never holds up a merge
_running: dict[int, asyncio.Task] = {}


class PullRequestIn(BaseModel):
    repo: str
    source_repo: str
    pr_id: int
    commit: str = Field(pattern=r"^[0-9a-f]{7,40}$")
    branch: str
    title: str


async def linked_task(pr: PullRequestIn) -> Task | None:
    """The newest reproduced run for this pull request: the one Witness opened it from, or one for an issue key in
    the branch or title. Only runs that opened a pull request count, because that proves the Jira site has write
    access to this repository; otherwise any site could attach its tests to someone else's code."""
    keys = set(ISSUE_KEY.findall(f"{pr.branch} {pr.title}".upper()))
    q = select(Task).where(Task.repo == pr.repo.lower(), Task.pr_url.is_not(None)).order_by(Task.created_at.desc())
    async with Session() as s:
        tasks = (await s.scalars(q)).all()
    opened = [t for t in tasks if t.pr_url.rstrip("/").endswith(f"/pull-requests/{pr.pr_id}")]
    named = [t for t in tasks if t.issue_key in keys]
    return next(iter(opened or named), None)


async def _get(task_id: str, commit: str) -> Check | None:
    async with Session() as s:
        return await s.scalar(select(Check).where(Check.task_id == task_id, Check.commit == commit))


async def _run(check_id: int, task: Task, pr: PullRequestIn) -> None:
    state, output = "error", ""
    try:
        async with Session() as s:
            tenant = await s.get(Tenant, task.installation_id)
        auth = git_auth_header(decrypt(tenant.bitbucket_token_enc)) if tenant.bitbucket_token_enc else None
        ref = parse_bitbucket_repo(pr.source_repo)
        test = J.TestArtifact.model_validate(task.result["test"])
        async with _slots:
            run = await verify_commit(f"check-{check_id}", J.RepoSpec(clone_url=ref.clone_url, ref=pr.commit),
                                      pr.commit, test, auth)  # fmt: skip
        output = run.output_tail
        state = {J.TestOutcome.passed: "passed", J.TestOutcome.failed: "failed"}.get(run.outcome, "error")
    except Exception as e:  # recorded on the check; the caller only sees that it could not run
        output = f"{type(e).__name__}: {e}"[:4000]
    finally:
        _running.pop(check_id, None)
        async with Session() as s:
            row = await s.get(Check, check_id)
            row.state, row.output = state, output
            await s.commit()


async def ensure_check(task: Task, pr: PullRequestIn) -> Check:
    """The check for this commit, started when there is none. One that could not run is tried again."""
    async with Session() as s:
        await s.execute(
            delete(Check).where(Check.task_id == task.id, Check.commit == pr.commit, Check.state == "error")
        )
        row = Check(task_id=task.id, commit=pr.commit, state="running")
        s.add(row)
        try:
            await s.commit()
        except IntegrityError:  # already running or decided
            await s.rollback()
            return await _get(task.id, pr.commit)
    _running[row.id] = asyncio.create_task(_run(row.id, task, pr))
    return row


@router.post("/merge-check")
async def merge_check(pr: PullRequestIn, _: BitbucketForge) -> dict:
    task = await linked_task(pr)
    if task is None:
        return {"success": True, "message": "No reproduced bug is linked to this pull request."}
    check = await ensure_check(task, pr)
    if job := _running.get(check.id):
        await asyncio.wait({job}, timeout=WAIT_S)
        check = await _get(task.id, pr.commit)
    short, name = pr.commit[:10], task.result["test"]["path"]
    return {
        "success": check.state == "passed",
        "message": {
            "passed": f"{task.issue_key} is fixed: {name} passes on {short}.",
            "failed": f"{task.issue_key} still happens: {name} fails on {short}.",
            "running": f"{name} is still running on {short}. Re-run this check in a minute.",
            "error": f"{name} could not run on {short}. Re-run this check to try again.",
        }[check.state],
    }


@router.post("/pull-request")
async def pull_request(pr: PullRequestIn, _: BitbucketForge) -> dict:
    task = await linked_task(pr)
    if task is None:
        return {"run": None, "check": None}
    check = await _get(task.id, pr.commit)
    return {"run": summary(task), "check": {"state": check.state, "commit": check.commit} if check else None}
