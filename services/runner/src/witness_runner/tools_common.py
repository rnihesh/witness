"""Tools every agent phase shares: run a command in the sandbox, read files, search."""

from __future__ import annotations

import shlex
from typing import Any

from witness_runner.context import JobContext
from witness_runner.llm import Tool

MAX_READ = 60_000


def common_tools(ctx: JobContext) -> list[Tool]:
    async def run(args: dict[str, Any]) -> str:
        cmd = str(args["command"])
        timeout = min(int(args.get("timeout_s", 300)), 900)
        r = await ctx.sandbox.exec(cmd, timeout=timeout)
        await ctx.emit.log(f"$ {cmd[:300]}  -> exit {r.exit_code}{' (timeout)' if r.timed_out else ''}")
        return f"exit_code: {r.exit_code}{' (timed out)' if r.timed_out else ''}\n{r.tail(8000)}"

    async def read_file(args: dict[str, Any]) -> str:
        p = ctx.safe_path(args["path"])
        if p.is_dir():
            return "\n".join(sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())[:500])
        text = p.read_text(errors="replace")
        lines = text.splitlines()
        start = max(int(args.get("start_line", 1)), 1)
        end = min(int(args.get("end_line", start + 399)), len(lines))
        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
        more = f"\n[{len(lines)} lines total]" if end < len(lines) else ""
        return body[:MAX_READ] + more

    async def search(args: dict[str, Any]) -> str:
        pattern = str(args["pattern"])
        path = str(args.get("path", "."))
        ctx.safe_path(path)
        cmd = f"rg -n --no-heading -S --max-count 20 -g '!.git' {shlex.quote(pattern)} {shlex.quote(path)} | head -200"
        r = await ctx.sandbox.exec(cmd, timeout=60)
        return r.output.strip() or "no matches"

    return [
        Tool(
            "run",
            "Run a shell command in the repo's sandbox (Linux, cwd = repo root). Use it to install "
            "dependencies, list files, run tests. Output is the exit code and the last 8000 characters.",
            {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout_s": {"type": "integer", "description": "Default 300, max 900."},
                },
                "required": ["command"],
            },
            run,
        ),  # fmt: skip
        Tool(
            "read_file",
            "Read a file (or list a folder) from the repo, with line numbers.",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Repo-relative path."},
                    "start_line": {"type": "integer"},
                    "end_line": {"type": "integer"},
                },
                "required": ["path"],
            },
            read_file,
        ),  # fmt: skip
        Tool(
            "search",
            "Search the repo with ripgrep (regex, smart case). Returns file:line:text.",
            {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "path": {"type": "string", "description": "Folder, default repo root."},
                },
                "required": ["pattern"],
            },
            search,
        ),  # fmt: skip
    ]
