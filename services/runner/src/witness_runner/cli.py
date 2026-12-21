"""Run a job from the command line: witness-runner job.json  (events as JSON lines on stdout)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

from witness_core import job as J
from witness_core.env import load_env
from witness_runner.runner import run_job


def main() -> None:
    ap = argparse.ArgumentParser(prog="witness-runner")
    ap.add_argument("job", help="JobSpec JSON file (job_id optional)")
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--no-bisect", action="store_true")
    ap.add_argument("--model")
    ap.add_argument("--env", default=".env")
    a = ap.parse_args()
    load_env(a.env)
    raw = json.loads(Path(a.job).read_text())
    raw.setdefault("job_id", uuid.uuid4().hex[:12])
    spec = J.JobSpec.model_validate(raw)
    if a.fix:
        spec.options.fix = True
    if a.no_bisect:
        spec.options.bisect = False
    if a.model:
        spec.options.model = a.model

    async def sink(ev: J.Event) -> None:
        print(ev.model_dump_json(), flush=True)

    result = asyncio.run(run_job(spec, sink))
    sys.exit(0 if result.status == J.Status.reproduced else 1)
