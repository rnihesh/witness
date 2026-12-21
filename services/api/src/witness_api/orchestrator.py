"""Turn one Jira invocation into a Witness run: build the job, run it, report to Jira, Bitbucket and the stream."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import secrets
import socket
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select

from witness_api import a2a
from witness_api import jira as adf
from witness_api.bitbucket import Bitbucket, BitbucketError, RepoRef, git_auth_header
from witness_api.crypto import decrypt
from witness_api.db import Event, Session, Task, Tenant
from witness_api.fit import ForgeContext
from witness_api.jira import Jira, JiraError, adf_to_text
from witness_api.settings import settings
from witness_core import job as J
from witness_runner import run_job

INVOCATION_KEYS = {"invocationType", "invocationContext", "issue", "workItem"}
ISSUE_KEY = re.compile(r"\b([A-Z][A-Z0-9_]+-\d+)\b")
_slots = asyncio.Semaphore(settings.max_concurrent_jobs)
_running: dict[str, asyncio.Task] = {}

STAGE_TEXT = {
    J.Stage.clone: "Cloning the repository",
    J.Stage.explore: "Reading the issue and the code",
    J.Stage.setup: "Installing dependencies",
    J.Stage.write_test: "Writing a reproduction test",
    J.Stage.verify: "Checking the test fails on the reported commit",
    J.Stage.find_good: "Looking back for a commit without the bug",
    J.Stage.bisect: "Bisecting to the commit that broke it",
    J.Stage.fix: "Writing a fix",
}


def public_url(task: Task) -> str:
    return f"{settings.public_base_url}/runs/{task.public_token}"


# ---------- invocation parsing ----------


def parse_invocation(message: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    """(invocation type, work item dict, user text) from an A2A user message."""
    text, data = "", {}
    for p in message.get("parts", []):
        if p.get("text"):
            text += p["text"] + "\n"
        d = p.get("data")
        # Rovo sends several data parts (the invocation, then browsing context); keep the one about the work item.
        if isinstance(d, dict) and (INVOCATION_KEYS & d.keys() or not data):
            data = d
    inv = data.get("invocationContext", data)
    item = inv.get("workItem") or inv.get("issue") or {}
    return inv.get("invocationType") or "CHAT", item, text.strip()


# ---------- tenant, limits ----------


async def upsert_tenant(fctx: ForgeContext) -> Tenant:
    async with Session() as s:
        t = await s.get(Tenant, fctx.installation_id)
        if t is None:
            t = Tenant(installation_id=fctx.installation_id, cloud_id=fctx.cloud_id, api_base_url=fctx.api_base_url)
            s.add(t)
        else:
            t.cloud_id, t.api_base_url = fctx.cloud_id or t.cloud_id, fctx.api_base_url or t.api_base_url
        await s.commit()
        return t


async def over_limits(installation_id: str) -> str | None:
    since = datetime.now(UTC) - timedelta(days=1)
    async with Session() as s:
        site_runs = await s.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.installation_id == installation_id, Task.created_at > since)
        )
        spend = await s.scalar(select(func.coalesce(func.sum(Task.cost_usd), 0.0)).where(Task.created_at > since))
    if site_runs >= settings.daily_jobs_per_site:
        return f"This site has used its {settings.daily_jobs_per_site} runs for today. Try again tomorrow."
    if spend >= settings.daily_spend_usd:
        return "Witness has reached its daily budget. Try again tomorrow."
    return None


_BB_REPO = re.compile(r"(?:https://bitbucket\.org/)?([A-Za-z0-9_-]+)/([A-Za-z0-9_][A-Za-z0-9_.-]*?)(?:\.git)?/?")


def parse_bitbucket_repo(value: str) -> RepoRef | None:
    """Reads "workspace/slug" or a bitbucket.org address."""
    m = _BB_REPO.fullmatch(value.strip())
    return RepoRef(m[1], m[2]) if m else None


def _public_host(url: str) -> bool:
    """True when every address the host resolves to is on the public internet, so a tenant can't point a clone at
    this server's own network."""
    host = urlsplit(url).hostname
    if not host:
        return False
    try:
        addrs = {a[4][0] for a in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError, UnicodeError:
        return False
    return bool(addrs) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addrs)


def is_git_url(value: str) -> bool:
    """A public git address elsewhere. Local paths are for the local simulator only: on a server they would let a
    tenant read our own disk."""
    if parse_bitbucket_repo(value):
        return False
    if settings.dev_skip_fit and value.startswith("file://"):
        return True
    return value.startswith("https://") and _public_host(value)


def resolve_repo(tenant: Tenant, issue_key: str) -> tuple[J.RepoSpec, RepoRef | None, str | None] | None:
    """Repo for the issue's project: (spec, bitbucket ref or None, git auth header or None)."""
    project = issue_key.split("-")[0]
    target = (tenant.project_repos or {}).get(project) or tenant.default_repo
    if not target:
        return None
    if is_git_url(target):
        return J.RepoSpec(clone_url=target, ref="HEAD", web_url=target), None, None
    ref = parse_bitbucket_repo(target)
    if ref is None:
        return None
    token = decrypt(tenant.bitbucket_token_enc) if tenant.bitbucket_token_enc else None
    return (
        J.RepoSpec(clone_url=ref.clone_url, ref="HEAD", web_url=ref.web_url),
        ref,
        git_auth_header(token) if token else None,
    )


# ---------- task state ----------


async def set_state(task_id: str, state: str, text: str, **fields: Any) -> Task:
    async with Session() as s:
        t = await s.get(Task, task_id)
        t.state, t.status_text = state, text
        for k, v in fields.items():
            setattr(t, k, v)
        await s.commit()
    a2a.hub.publish(
        task_id, {"statusUpdate": {"taskId": t.id, "contextId": t.context_id,
                                   "status": a2a.status(t.id, t.context_id, state, text), "metadata": {}}}
    )  # fmt: skip
    return t


async def add_artifact(task_id: str, name: str, text: str) -> None:
    art = a2a.artifact(str(uuid.uuid4()), name, text)
    async with Session() as s:
        t = await s.get(Task, task_id)
        t.artifacts = [*t.artifacts, art]
        await s.commit()
    a2a.hub.publish(task_id, {"artifactUpdate": {"taskId": t.id, "contextId": t.context_id, "artifact": art,
                                                 "append": False, "lastChunk": True, "metadata": {}}})  # fmt: skip


async def new_task(context_id: str, fctx: ForgeContext, invocation: str, item: dict[str, Any],
                   state: str, text: str, repo: str | None = None) -> Task:  # fmt: skip
    fields = item.get("fields") or {}
    t = Task(
        id=str(uuid.uuid4()),
        context_id=context_id,
        installation_id=fctx.installation_id or None,
        issue_id=str(item.get("id") or "") or None,
        issue_key=fields.get("key") or item.get("key"),
        invocation=invocation,
        principal=None,  # Atlassian account ids are personal data; Witness does not keep them
        state=state,
        status_text=text,
        repo=repo,
        public_token=secrets.token_urlsafe(16),
    )
    async with Session() as s:
        s.add(t)
        await s.commit()
    return t


# ---------- start ----------

HELP = (
    "I reproduce bugs. Assign a Jira bug to me (or mention me on it, or name an issue key here like SHOP-42) "
    "and I will write a failing test, find the commit that broke it, and open a pull request with the test "
    "and a fix."
)


async def start(fctx: ForgeContext, message: dict[str, Any]) -> Task:
    invocation, item, text = parse_invocation(message)
    context_id = message.get("contextId") or str(uuid.uuid4())
    tenant = await upsert_tenant(fctx) if fctx.installation_id else None

    if item:
        wanted = (item.get("fields") or {}).get("key") or item.get("key") or str(item.get("id") or "")
    else:  # Rovo chat: look for an issue key in the text
        m = ISSUE_KEY.search(text.upper())
        if not m:
            return await new_task(context_id, fctx, invocation, {}, a2a.COMPLETED, HELP)
        wanted = m.group(1)
    # Jira decides which issue this is and whether the caller can see it; the message body is never trusted for that.
    try:
        found = await jira_for(fctx).issue(wanted)
    except JiraError:
        return await new_task(context_id, fctx, invocation, {}, a2a.REJECTED,
                              f"I can't open {wanted}. Check the key and your access to it.")  # fmt: skip
    key, issue_id = str(found.get("key", "")), str(found.get("id", ""))
    if not (adf.ISSUE_REF.fullmatch(key) and issue_id.isdigit() and "project" in (found.get("fields") or {})):
        return await new_task(context_id, fctx, invocation, {}, a2a.REJECTED, f"I can't open {wanted}.")
    item = {"id": issue_id, "key": key, "fields": {}}

    limit = await over_limits(fctx.installation_id)
    if limit:
        return await new_task(context_id, fctx, invocation, item, a2a.REJECTED, limit)
    repo = resolve_repo(tenant, key) if tenant else None
    if repo is None:
        return await new_task(context_id, fctx, invocation, item, a2a.AUTH_REQUIRED,
                              "No repository is connected for this project yet. A Jira admin can connect one in "
                              "Apps > Manage apps > Witness settings.")  # fmt: skip

    task = await new_task(
        context_id,
        fctx,
        invocation,
        item,
        a2a.WORKING,
        f"Starting on {key}",
        repo=f"{repo[1].workspace}/{repo[1].slug}".lower() if repo[1] else None,
    )
    _running[task.id] = asyncio.create_task(_run(task, fctx, tenant, item, repo))
    return task


def jira_for(fctx: ForgeContext) -> Jira:
    """Reads as the invoking user, so Jira's own permissions decide what Witness can see."""
    return Jira(fctx.api_base_url, fctx.user_token or fctx.system_token or "")


def jira_as_app(fctx: ForgeContext) -> Jira:
    """Writes as the app, so comments and links show up from Witness, not from the person who asked."""
    return Jira(fctx.api_base_url, fctx.system_token or fctx.user_token or "")


async def start_issue(fctx: ForgeContext, issue_key: str, invocation: str) -> Task:
    """Start from the issue panel or a Rovo action. The caller must be able to see the issue; a run that is still
    going is returned instead of starting a second one."""
    issue = await jira_for(fctx).issue(issue_key)
    async with Session() as s:
        current = await s.scalar(
            select(Task)
            .where(Task.installation_id == fctx.installation_id, Task.issue_key == issue["key"],
                   Task.state == a2a.WORKING)
            .order_by(Task.created_at.desc())
            .limit(1)
        )  # fmt: skip
    if current:
        return current
    data = {"invocationType": invocation, "issue": {"id": issue["id"], "fields": {"key": issue["key"]}}}
    return await start(fctx, {"parts": [{"data": data}]})


async def cancel(task_id: str) -> None:
    job = _running.pop(task_id, None)
    if job:
        job.cancel()


# ---------- the run ----------


async def _issue_spec(jira: Jira, item: dict[str, Any], key: str) -> J.IssueSpec:
    fields = item.get("fields") or {}
    summary, description, comments = fields.get("summary", ""), fields.get("description", ""), []
    try:
        full = await jira.issue(str(item.get("id") or key))
        f = full["fields"]
        summary = f.get("summary") or summary
        description = adf_to_text(f.get("description")) or description
        for c in (f.get("comment") or {}).get("comments", [])[-15:]:
            comments.append(J.IssueComment(author=c.get("author", {}).get("displayName", "someone"),
                                           body=adf_to_text(c.get("body")), created=c.get("created")))  # fmt: skip
        key = full.get("key", key)
    except JiraError:
        pass  # fall back to what the invocation carried
    if not isinstance(description, str):
        description = adf_to_text(description)
    return J.IssueSpec(key=key, summary=summary, description=description, comments=comments)


async def _run(task: Task, fctx: ForgeContext, tenant: Tenant, item: dict[str, Any],
               repo: tuple[J.RepoSpec, RepoRef | None, str | None]) -> None:  # fmt: skip
    spec_repo, bb_ref, auth = repo
    jira, app = jira_for(fctx), jira_as_app(fctx)
    issue_id = task.issue_id or task.issue_key
    try:
        if _slots.locked():
            await set_state(task.id, a2a.WORKING, "Waiting for a free runner")
        async with _slots:
            issue = await _issue_spec(jira, item, task.issue_key or "")
            await _try(app.comment(issue_id, adf.doc(adf.para(
                "Witness is reproducing this bug. Live progress: ", adf.txt("run page", link=public_url(task)))))
            )  # fmt: skip
            opts = tenant.options or {}
            job_opts = J.JobOptions(fix=opts.get("fix", True), bisect=opts.get("bisect", True))
            spec = J.JobSpec(job_id=task.id.replace("-", "")[:16], repo=spec_repo, issue=issue, options=job_opts)

            async def sink(ev: J.Event) -> None:
                async with Session() as s:
                    s.add(Event(task_id=task.id, seq=ev.seq, type=ev.type, body=ev.model_dump(mode="json")))
                    await s.commit()
                if isinstance(ev, J.StageEvent) and ev.stage in STAGE_TEXT:
                    await set_state(task.id, a2a.WORKING, STAGE_TEXT[ev.stage])
                elif isinstance(ev, J.BisectStepEvent):
                    await set_state(task.id, a2a.WORKING, f"Bisecting: {ev.commit[:8]} {ev.outcome.value}")

            result = await run_job(spec, sink, git_auth_header=auth)

        pr_url = None
        if result.status == J.Status.reproduced and bb_ref and tenant.bitbucket_token_enc and opts.get("open_pr", True):
            pr_url = await _try(_open_pr(tenant, bb_ref, issue, result))
        summary_md = render_markdown(issue, result, pr_url, public_url(task))
        await _try(app.comment(issue_id, render_adf(issue, result, pr_url, public_url(task))))
        if pr_url:
            await _try(app.remote_link(issue_id, pr_url, f"Witness: reproduction for {issue.key}"))
        await add_artifact(task.id, "Witness report", summary_md)
        state = a2a.FAILED if result.status == J.Status.error else a2a.COMPLETED
        cost = sum(u.cost_usd for u in result.usage)
        await set_state(task.id, state, summary_md, result=result.model_dump(mode="json"), pr_url=pr_url,
                        cost_usd=cost)  # fmt: skip
    except asyncio.CancelledError:
        await set_state(task.id, a2a.CANCELED, "Task canceled.")
        raise
    except Exception as e:
        await set_state(task.id, a2a.FAILED, f"Witness hit an error: {type(e).__name__}")
        raise
    finally:
        _running.pop(task.id, None)


async def _try(coro):
    """Side effects (comments, links, PRs) must never fail the run."""
    try:
        return await coro
    except (JiraError, BitbucketError, OSError) as e:
        print(f"side effect failed: {e}")  # noqa: T201
        return None


async def _open_pr(tenant: Tenant, ref: RepoRef, issue: J.IssueSpec, result: J.Result) -> str:
    bb = Bitbucket(decrypt(tenant.bitbucket_token_enc))
    info = await bb.repo(ref)
    dest = (info.get("mainbranch") or {}).get("name", "main")
    parent = result.failing_run.commit if result.failing_run else None
    branch = f"witness/{issue.key.lower()}-{secrets.token_hex(3)}"
    files: dict[str, str | None] = {result.test.path: result.test.content}
    if result.fix:
        files.update({f.path: f.content for f in result.fix.files})
    title = pr_title(issue, bool(result.fix))
    await bb.commit_files(ref, branch, parent, f"{title}\n\nReproduction test by Witness.", files)
    pr = await bb.open_pr(ref, branch, dest, title, render_markdown(issue, result, None, None))
    return pr["links"]["html"]["href"]


# ---------- rendering ----------


def pr_title(issue: J.IssueSpec, fixed: bool) -> str:
    """Reads like "Fix KAN-1: discounted prices are a cent off", keeping words like "API" capitalised."""
    s = issue.summary.strip().rstrip(".")
    if len(s) > 1 and s[0].isupper() and not s[1].isupper():
        s = s[0].lower() + s[1:]
    return f"{'Fix' if fixed else 'Reproduce'} {issue.key}: {s}"[:200]


def render_markdown(issue: J.IssueSpec, r: J.Result, pr_url: str | None, run_url: str | None) -> str:
    out = []
    if r.status == J.Status.reproduced:
        out.append(f"**Reproduced {issue.key}.** {r.summary}")
        if r.test:
            out.append(f"Failing test `{r.test.path}` (run: `{r.test.command}`)")
            out.append(f"```\n{r.test.content.strip()[:3000]}\n```")
        if r.culprit:
            c = r.culprit
            out.append(f"**Broken by** `{c.commit[:10]}` \"{c.message}\" by {c.author.split(' <')[0]} "
                       f"({c.confidence.value} confidence, {c.steps} test runs). {c.reason}")  # fmt: skip
        elif r.status == J.Status.reproduced:
            out.append("No earlier commit passes the test, so the bug may be as old as the code it tests.")
        if r.fix:
            suite = {True: "existing tests pass", False: "some existing tests fail", None: "suite not run"}
            out.append(f"**Fix:** {r.fix.explanation} (repro test passes, {suite[r.fix.suite_passes]})")
    elif r.status == J.Status.needs_info:
        out.append(f"**Could not reproduce {issue.key} yet.** {r.summary}")
        if r.question:
            out.append(f"Question for the reporter: {r.question}")
    elif r.status == J.Status.not_reproduced:
        out.append(f"**Could not reproduce {issue.key}.** {r.summary}")
    else:
        out.append(f"**Witness could not finish.** {r.summary}")
    if pr_url:
        out.append(f"Pull request: {pr_url}")
    if run_url:
        out.append(f"Full run with every test result: {run_url}")
    return "\n\n".join(out)


def render_adf(issue: J.IssueSpec, r: J.Result, pr_url: str | None, run_url: str) -> dict[str, Any]:
    blocks: list[dict[str, Any]] = []
    if r.status == J.Status.reproduced:
        blocks.append(adf.para(adf.txt("Reproduced. ", bold=True), *adf.rich(r.summary)))
        if r.test:
            blocks.append(adf.para("Failing test ", adf.txt(r.test.path, code=True)))
            blocks.append(adf.code(r.test.content.strip()[:3000], r.test.language.value))
        if r.culprit:
            c = r.culprit
            who = f' "{c.message}" by {c.author.split(" <")[0]}, {c.confidence.value} confidence. '
            blocks.append(
                adf.para(adf.txt("Broken by ", bold=True), adf.txt(c.commit[:10], code=True), who, *adf.rich(c.reason))
            )
        if r.fix:
            blocks.append(adf.para(adf.txt("Fix: ", bold=True), *adf.rich(r.fix.explanation)))
    else:
        title = {J.Status.needs_info: "Need more detail. ", J.Status.not_reproduced: "Could not reproduce. "}
        blocks.append(adf.para(adf.txt(title.get(r.status, "Witness could not finish. "), bold=True), r.summary))
        if r.question:
            blocks.append(adf.para(adf.txt("Question: ", bold=True), r.question))
    if pr_url:
        blocks.append(adf.para("Review the ", adf.txt("pull request", link=pr_url), " or see ",
                               adf.txt("every test run", link=run_url), "."))  # fmt: skip
    else:
        blocks.append(adf.para("See ", adf.txt("every test run", link=run_url), "."))
    return adf.doc(*blocks)
