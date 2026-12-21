"""Run an already accepted reproduction test on one commit (the Bitbucket merge check). No model is involved.

The stored copy of the test always replaces whatever the commit holds, so a pull request cannot pass by weakening it.
"""

from __future__ import annotations

import asyncio
import os
import shutil

from witness_core import job as J
from witness_runner import gitops
from witness_runner.config import settings
from witness_runner.context import JobContext
from witness_runner.events import Emitter
from witness_runner.repro import run_test
from witness_runner.sandbox import Sandbox


async def _drop(_: J.Event) -> None:
    return None


async def verify_commit(
    job_id: str, repo: J.RepoSpec, commit: str, test: J.TestArtifact, git_auth_header: str | None = None,
    max_minutes: int = 15, patch: str | None = None,
) -> J.TestRunEvent:  # fmt: skip
    """patch: a diff applied on top of the commit first (the benchmark checks a test against the known fix this way).
    Raises GitError, TimeoutError or RuntimeError when the test could not be run at all."""
    workdir = settings.work_root / job_id
    path = workdir / "repo"
    spec = J.JobSpec(job_id=job_id, repo=repo, issue=J.IssueSpec(key=job_id, summary=""))
    try:
        async with asyncio.timeout(max_minutes * 60):
            shutil.rmtree(workdir, ignore_errors=True)
            workdir.mkdir(parents=True)
            head = await gitops.clone(repo.clone_url, path, commit, auth_header=git_auth_header)
            if patch:
                diff = workdir / "fix.patch"
                diff.write_text(patch)
                await gitops.git(path, "apply", "--whitespace=nowarn", str(diff))
            os.chmod(path, 0o777)
            async with Sandbox(job_id, path) as sb:
                ctx = JobContext(spec=spec, repo=path, head=head, sandbox=sb, emit=Emitter(job_id, _drop), model="")
                target = ctx.safe_path(test.path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(test.content)
                return await run_test(ctx, test, head, setup=True)
    finally:
        if not settings.keep_workdir:
            shutil.rmtree(workdir, ignore_errors=True)
