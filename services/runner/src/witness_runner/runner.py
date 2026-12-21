"""Run one job end to end: clone, reproduce, bisect, fix. Emits contract events to the caller's sink."""

from __future__ import annotations

import asyncio
import os
import shutil
import time

from witness_core import job as J
from witness_runner import gitops
from witness_runner.bisect import find_culprit
from witness_runner.config import settings
from witness_runner.context import JobContext
from witness_runner.events import Emitter, Sink
from witness_runner.fix import propose_fix
from witness_runner.repro import reproduce
from witness_runner.sandbox import Sandbox


async def run_job(spec: J.JobSpec, sink: Sink, git_auth_header: str | None = None) -> J.Result:
    emit = Emitter(spec.job_id, sink)
    t0 = time.monotonic()
    workdir = settings.work_root / spec.job_id
    repo = workdir / "repo"
    ctx: JobContext | None = None
    try:
        async with asyncio.timeout(spec.options.max_minutes * 60):
            await emit.stage(J.Stage.clone, f"Cloning {spec.repo.web_url or spec.repo.clone_url}")
            shutil.rmtree(workdir, ignore_errors=True)
            workdir.mkdir(parents=True)
            head = await gitops.clone(spec.repo.clone_url, repo, spec.repo.ref, auth_header=git_auth_header)
            os.chmod(repo, 0o777)  # the sandbox user may differ from ours
            async with Sandbox(spec.job_id, repo) as sb:
                ctx = JobContext(spec=spec, repo=repo, head=head, sandbox=sb, emit=emit,
                                 model=spec.options.model or settings.default_model)  # fmt: skip
                status, summary, question, failing = await reproduce(ctx)
                result = J.Result(status=status, summary=summary, question=question, test=ctx.test,
                                  failing_run=failing)  # fmt: skip
                if status == J.Status.reproduced:
                    if spec.options.bisect:
                        result.culprit = await find_culprit(ctx)
                    if spec.options.fix:
                        result.fix = await propose_fix(ctx, result.culprit)
    except TimeoutError:
        result = J.Result(status=J.Status.error, summary=f"Stopped after {spec.options.max_minutes} minutes.",
                          test=ctx.test if ctx else None)  # fmt: skip
        await emit.error(result.summary)
    except Exception as e:  # report every failure as a result, never leave the caller waiting
        result = J.Result(status=J.Status.error, summary=f"{type(e).__name__}: {e}",
                          test=ctx.test if ctx else None)  # fmt: skip
        await emit.error(result.summary)
    finally:
        if not settings.keep_workdir:
            shutil.rmtree(workdir, ignore_errors=True)
    result.usage = ctx.meter.summary() if ctx else []
    result.duration_s = round(time.monotonic() - t0, 1)
    await emit.stage(J.Stage.done, result.status.value)
    await emit.result(result)
    return result
