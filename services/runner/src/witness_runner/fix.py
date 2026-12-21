"""Phase 3 (optional): propose a fix. Accepted only when the runner sees the repro test pass afterwards."""

from __future__ import annotations

from typing import Any

from witness_core import job as J
from witness_runner import gitops
from witness_runner.context import JobContext
from witness_runner.llm import TerminalToolError, Tool, run_loop
from witness_runner.repro import run_test
from witness_runner.tools_common import common_tools

SYSTEM = """You fix a bug that a failing test already reproduces. Make the smallest correct change to the
product code so the test passes. Never edit the test file, never weaken or skip tests. If a commit that caused
the bug is given, read its diff first. When done, call finish with an optional command that runs the
related existing tests."""


async def propose_fix(ctx: JobContext, culprit: J.Culprit | None) -> J.Fix | None:
    assert ctx.test is not None
    test = ctx.test
    result: dict[str, J.Fix] = {}

    async def edit_file(args: dict[str, Any]) -> str:
        rel = str(args["path"]).lstrip("/")
        if rel == test.path:
            raise ValueError("The reproduction test is read-only.")
        p = ctx.safe_path(rel)
        text = p.read_text()
        old, new = args["old"], args["new"]
        n = text.count(old)
        if n != 1:
            raise ValueError(f"'old' must match exactly once, matched {n} times.")
        p.write_text(text.replace(old, new, 1))
        return "edited"

    async def finish(args: dict[str, Any]) -> str:
        ctx.safe_path(test.path).write_text(test.content)  # in case it was touched through run
        run = await run_test(ctx, test, ctx.head + "+fix", setup=False)
        if run.outcome != J.TestOutcome.passed:
            raise TerminalToolError(
                f"The reproduction test still does not pass ({run.outcome.value}):\n{run.output_tail}"
            )
        suite_ok = None
        if args.get("suite_command"):
            r = await ctx.sandbox.exec(args["suite_command"], timeout=900)
            suite_ok = r.exit_code == 0
        diff = await gitops.diff_against(ctx.repo, ctx.head, exclude=[test.path])
        if not diff.strip():
            raise TerminalToolError("No change to product code was made.")
        files = []
        for rel in await gitops.changed_files(ctx.repo, ctx.head, exclude=[test.path]):
            p = ctx.repo / rel
            files.append(J.FileChange(path=rel, content=p.read_text() if p.exists() else None))
        result["fix"] = J.Fix(diff=diff, files=files, repro_passes=True, suite_passes=suite_ok,
                              explanation=args["explanation"])  # fmt: skip
        return "Accepted."

    tools = common_tools(ctx) + [
        Tool(
            "edit_file",
            "Replace one exact snippet in a product file.",
            {
                "type": "object",
                "properties": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
                "required": ["path", "old", "new"],
            },
            edit_file,
        ),  # fmt: skip
        Tool(
            "finish",
            "Final: the fix is in place. The runner checks the reproduction test passes.",
            {
                "type": "object",
                "properties": {
                    "explanation": {"type": "string", "description": "Two sentences on the root cause and fix."},
                    "suite_command": {"type": "string", "description": "Runs the related existing tests."},
                },
                "required": ["explanation"],
            },
            finish,
            terminal=True,
        ),  # fmt: skip
    ]
    ctx_note = ""
    if culprit:
        ctx_note = f"\n\nThe bug was introduced by commit {culprit.commit[:12]} ({culprit.message}). {culprit.reason}"
    await ctx.emit.stage(J.Stage.fix, "Writing a fix")
    issue = ctx.spec.issue
    user = (f"Issue {issue.key}: {issue.summary}\n\n{issue.description}\n\n"
            f"Reproduction test {test.path} (run with: {test.command}):\n{test.content}{ctx_note}")  # fmt: skip
    await run_loop(model=ctx.model, system=SYSTEM, meter=ctx.meter, tools=tools, max_turns=40, user=user)
    fix = result.get("fix")
    if fix:
        await ctx.emit.fix(fix)
    return fix
