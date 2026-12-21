"""One throwaway Docker container per job. The repo lives on the host and is mounted at /work.

Untrusted code (the customer's repo and its tests) only ever runs inside the container. The container gets no
credentials, no extra capabilities, capped CPU, memory and process count, and is removed at the end.
"""

from __future__ import annotations

import asyncio
import shlex
import time
from dataclasses import dataclass
from pathlib import Path

from witness_runner.config import settings

OUTPUT_LIMIT = 200_000  # bytes kept per command


@dataclass
class ExecResult:
    exit_code: int | None
    output: str
    duration_s: float
    timed_out: bool

    def tail(self, n: int = 4000) -> str:
        return self.output[-n:]


async def _run(*args: str, timeout: float | None = None) -> tuple[int | None, str, bool]:
    proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return proc.returncode, out.decode(errors="replace").replace("\0", ""), False
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return None, "", True


class Sandbox:
    def __init__(self, job_id: str, workdir: Path):
        self.name = f"witness-{job_id}"[:63]
        self.workdir = workdir

    async def start(self) -> None:
        await _run("docker", "rm", "-f", self.name)
        code, out, _ = await _run(
            "docker", "run", "-d", "--rm",
            "--name", self.name,
            "--network", settings.sandbox_network,
            "--cpus", settings.sandbox_cpus,
            "--memory", settings.sandbox_memory,
            "--pids-limit", "1024",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "-e", "CI=1", "-e", "HOME=/tmp/home", "-e", "UV_VENV_CLEAR=1",
            "-v", f"{self.workdir}:/work",
            "-w", "/work",
            settings.sandbox_image,
            "sleep", "infinity",
            timeout=120,
        )  # fmt: skip
        if code != 0:
            raise RuntimeError(f"sandbox failed to start: {out.strip()[-500:]}")

    async def exec(self, command: str, timeout: float = 300, cwd: str = "/work") -> ExecResult:
        """Run a shell command inside the container. The timeout also kills the process tree inside."""
        t0 = time.monotonic()
        wrapped = f"cd {shlex.quote(cwd)} && timeout -s KILL {int(timeout)} bash -lc {shlex.quote(command)}"
        code, out, timed_out = await _run("docker", "exec", self.name, "bash", "-c", wrapped, timeout=timeout + 15)
        if code == 137 and time.monotonic() - t0 >= timeout - 1:
            timed_out = True
        if len(out) > OUTPUT_LIMIT:
            out = out[:20_000] + "\n...[output cut]...\n" + out[-(OUTPUT_LIMIT - 20_000) :]
        return ExecResult(None if timed_out else code, out, time.monotonic() - t0, timed_out)

    async def stop(self) -> None:
        await _run("docker", "rm", "-f", self.name, timeout=60)

    async def __aenter__(self) -> Sandbox:
        await self.start()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.stop()
