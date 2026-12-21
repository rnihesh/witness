"""Builds contract events with sequence numbers and timestamps, and hands them to the caller's sink."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from witness_core import job as J

Sink = Callable[[J.Event], Awaitable[None]]


class Emitter:
    def __init__(self, job_id: str, sink: Sink):
        self.job_id = job_id
        self.sink = sink
        self.seq = 0

    async def _send(self, cls, **fields) -> None:
        self.seq += 1
        await self.sink(cls(job_id=self.job_id, seq=self.seq, ts=datetime.now(UTC), **fields))

    async def stage(self, stage: J.Stage, message: str = "") -> None:
        await self._send(J.StageEvent, stage=stage, message=message)

    async def log(self, message: str) -> None:
        await self._send(J.LogEvent, message=message[:4000])

    async def test_written(self, t: J.TestArtifact) -> None:
        await self._send(J.TestWrittenEvent, **t.model_dump())

    async def test_run(self, commit: str, outcome: J.TestOutcome, exit_code: int | None, duration_s: float,
                       output_tail: str) -> J.TestRunEvent:  # fmt: skip
        self.seq += 1
        ev = J.TestRunEvent(job_id=self.job_id, seq=self.seq, ts=datetime.now(UTC), commit=commit,
                            outcome=outcome, exit_code=exit_code, duration_s=round(duration_s, 2),
                            output_tail=output_tail)  # fmt: skip
        await self.sink(ev)
        return ev

    async def bisect_step(
        self, commit: str, outcome: J.TestOutcome, remaining: int | None, back: int | None = None
    ) -> None:
        await self._send(J.BisectStepEvent, commit=commit, outcome=outcome, remaining=remaining, back=back)

    async def culprit(self, c: J.Culprit) -> None:
        await self._send(J.CulpritEvent, culprit=c)

    async def fix(self, f: J.Fix) -> None:
        await self._send(J.FixEvent, fix=f)

    async def result(self, r: J.Result) -> None:
        await self._send(J.ResultEvent, result=r)

    async def error(self, message: str, fatal: bool = True) -> None:
        await self._send(J.ErrorEvent, message=message[:4000], fatal=fatal)
