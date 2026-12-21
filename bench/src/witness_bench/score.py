"""Run Witness on one instance and score the test it wrote.

Success (fail-to-pass, as in SWT-Bench): the test fails on the buggy commit and passes once the project's own accepted
fix is applied. The model never sees that fix.
"""

from __future__ import annotations

import re
from typing import Any

from witness_core import job as J
from witness_runner import run_job, verify_commit


async def _quiet(_: J.Event) -> None:
    return None


async def run_instance(row: dict[str, Any], model: str | None, max_minutes: int) -> dict[str, Any]:
    iid = row["instance_id"]
    job_id = "bench-" + re.sub(r"[^a-z0-9]+", "-", iid.lower())
    repo = J.RepoSpec(clone_url=f"https://github.com/{row['repo']}.git", ref=row["base_commit"])
    title, _, body = row["problem_statement"].strip().partition("\n")
    spec = J.JobSpec(
        job_id=job_id, repo=repo, issue=J.IssueSpec(key=iid, summary=title[:300], description=body),
        options=J.JobOptions(bisect=False, fix=False, max_minutes=max_minutes, model=model),
    )  # fmt: skip
    r = await run_job(spec, _quiet)
    out: dict[str, Any] = {
        "instance_id": iid, "status": r.status.value, "summary": r.summary, "seconds": r.duration_s,
        "cost_usd": round(sum(u.cost_usd for u in r.usage), 5), "models": [u.model for u in r.usage],
        "test": r.test.model_dump(mode="json") if r.test else None, "with_fix": None, "success": False,
    }  # fmt: skip
    if r.status == J.Status.reproduced and r.test:
        try:
            run = await verify_commit(job_id, repo, row["base_commit"], r.test, patch=row["patch"])
            out |= {"with_fix": run.outcome.value, "with_fix_output": run.output_tail[-1500:]}
            out["success"] = run.outcome == J.TestOutcome.passed
        except (RuntimeError, TimeoutError) as e:
            out |= {"with_fix": "error", "with_fix_output": str(e)[:1500]}
    return out


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(results)
    claimed = [r for r in results if r["status"] == "reproduced"]
    good = [r for r in results if r["success"]]
    seconds = sorted(r["seconds"] for r in results)
    return {
        "instances": n,
        "claimed": len(claimed),
        "successes": len(good),
        "success_rate": round(len(good) / n, 3) if n else None,
        "precision": round(len(good) / len(claimed), 3) if claimed else None,
        "median_seconds": seconds[n // 2] if n else None,
        "cost_usd": round(sum(r["cost_usd"] for r in results), 4),
        "misses": [{"instance_id": r["instance_id"], "status": r["status"], "with_fix": r["with_fix"]}
                   for r in results if not r["success"]],
    }  # fmt: skip
