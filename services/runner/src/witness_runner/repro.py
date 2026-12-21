"""Phase 1: write a test that fails on the buggy commit for the reason the issue describes.

A test is accepted only when the runner itself (not the model) sees it fail twice with an assertion or the
reported error, and a separate judge call agrees the failure matches the issue and the test is not rigged.
"""

from __future__ import annotations

import subprocess
from typing import Any

from witness_core import job as J
from witness_runner.context import JobContext
from witness_runner.llm import TerminalToolError, Tool, ask_json, run_loop
from witness_runner.outcome import classify
from witness_runner.tools_common import common_tools

SYSTEM = """You are Witness, an engineer who reproduces bug reports as automated tests.

Goal: add ONE new test file to the repository that fails on the current commit because of the bug in the
issue, and would pass once the bug is fixed. You do not fix the bug.

How to work:
- Explore first: find the project's language, test framework and the code the issue is about.
- Install what the tests need with the run tool (pip/uv, npm/pnpm, mvn). uv is installed and can create a
  virtualenv for any Python version (uv venv -p 3.12). Prefer the project's own test setup.
- Match the Python version to the project's age. Check python_requires, setup.py classifiers, tox.ini or CI
  config, and the commit date (git log -1 --format=%cd). Code from before 2023 usually needs 3.8 or 3.9
  (uv venv -p 3.9), and may need older pins (numpy<1.24, setuptools<60) when imports break. A setup problem
  is never a reason to give up: try another Python version or pin first.
- Write the test with write_test. It must be a NEW file in the project's usual test location, using the
  project's own framework and style. Keep it small: set up the case from the issue, call the real code, assert
  the correct behaviour. Never assert something that is always false, never mock the code under test, never
  edit existing files.
- Run it yourself. It should fail, and the failure must show the issue's symptom (wrong value, exception,
  wrong output), not an import, syntax or setup error.
- Then call submit with the exact command that runs only this test from the repo root, plus the setup
  commands that install dependencies. Setup commands are re-run on older commits, so they must be safe to run
  twice (use flags like --clear, install into an existing env). The runner re-checks your claim; if it
  rejects it, read why and try again.
- If after real effort the bug does not reproduce, or the issue lacks details needed to reproduce it, call
  give_up. Ask a precise question when information is missing.
Be efficient: short commands, read only what you need."""


def _tracked(ctx: JobContext, rel: str) -> bool:
    r = subprocess.run(["git", "-C", str(ctx.repo), "ls-files", "--error-unmatch", rel],
                       capture_output=True, check=False)  # fmt: skip
    return r.returncode == 0


def _issue_text(spec: J.JobSpec) -> str:
    i = spec.issue
    parts = [f"Issue {i.key}: {i.summary}", "", i.description.strip() or "(no description)"]
    for c in i.comments[-10:]:
        parts += ["", f"Comment by {c.author}:", c.body.strip()]
    if spec.hints.paths:
        parts += ["", "Likely relevant paths: " + ", ".join(spec.hints.paths)]
    return "\n".join(parts)


async def run_test(ctx: JobContext, test: J.TestArtifact, commit: str, setup: bool) -> J.TestRunEvent:
    """Run the repro test. With setup=True the setup commands run first; a failing setup step is noted but the
    test still runs (dependencies are often already in place), so only the test's own result decides."""
    notes = ""
    if setup:
        for cmd in test.setup:
            r = await ctx.sandbox.exec(cmd, timeout=600)
            if r.exit_code != 0:
                notes += f"[setup step failed, continuing: {cmd}]\n{r.tail(600)}\n"
    r = await ctx.sandbox.exec(test.command, timeout=600)
    outcome = classify(test.framework, r.exit_code, r.output, r.timed_out)
    return await ctx.emit.test_run(commit, outcome, r.exit_code, r.duration_s, (notes + r.output)[-4000:])


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "matches_issue": {"type": "boolean", "description": "The failure shows the symptom the issue reports."},
        "rigged": {
            "type": "boolean",
            "description": "The test fails for a reason unrelated to the product code "
            "(always-false assert, mocks the code under test, tests its own helper, wrong expectation).",
        },
        "explanation": {"type": "string"},
    },
    "required": ["matches_issue", "rigged", "explanation"],
}


async def reproduce(ctx: JobContext) -> tuple[J.Status, str, str | None, J.TestRunEvent | None]:
    """Returns (status, summary, question, failing_run). On success ctx.test is set."""
    written: dict[str, str] = {}
    outcome: dict[str, Any] = {}
    failing: dict[str, J.TestRunEvent] = {}

    async def write_test(args: dict[str, Any]) -> str:
        rel = str(args["path"]).lstrip("/")
        p = ctx.safe_path(rel)
        if _tracked(ctx, rel) and rel not in written:
            raise ValueError("That file already exists in the repo. Write a new test file instead.")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(args["content"])
        written[rel] = args["content"]
        return f"wrote {rel} ({len(args['content'])} chars)"

    async def submit(args: dict[str, Any]) -> str:
        rel = str(args["path"]).lstrip("/")
        if rel not in written:
            raise TerminalToolError("Submit a file you wrote with write_test.")
        test = J.TestArtifact(path=rel, content=ctx.safe_path(rel).read_text(), command=args["command"],
                              setup=list(args.get("setup", [])), language=J.Language(args["language"]),
                              framework=args["framework"])  # fmt: skip
        await ctx.emit.stage(J.Stage.verify, "Checking that the test fails on the reported commit")
        runs = [await run_test(ctx, test, ctx.head, setup=False) for _ in range(2)]
        if any(r.outcome != J.TestOutcome.failed for r in runs):
            got = ", ".join(r.outcome.value for r in runs)
            raise TerminalToolError(
                f"Rejected: two runs gave [{got}], both must be 'failed' (an assertion or "
                f"the reported error, not a setup/import error).\n{runs[-1].output_tail}"
            )
        verdict = await ask_json(
            model=ctx.model, meter=ctx.meter, schema=JUDGE_SCHEMA,
            system="You review bug reproduction tests strictly. Reject tests that would fail even without the bug.",
            user=f"{_issue_text(ctx.spec)}\n\n--- test file {rel} ---\n{test.content}\n\n"
                 f"--- failing output ---\n{runs[-1].output_tail}",
        )  # fmt: skip
        if not verdict.get("matches_issue") or verdict.get("rigged", True):
            raise TerminalToolError(f"Rejected by review: {verdict.get('explanation', 'no reason')}. Fix the test.")
        ctx.test = test
        failing["run"] = runs[-1]
        outcome.update(status=J.Status.reproduced, summary=args.get("summary", ""))
        await ctx.emit.test_written(test)
        return "Accepted."

    async def give_up(args: dict[str, Any]) -> str:
        q = args.get("question")
        outcome.update(status=J.Status.needs_info if q else J.Status.not_reproduced,
                       summary=args["reason"], question=q)  # fmt: skip
        return "ok"

    tools = common_tools(ctx) + [
        Tool(
            "write_test",
            "Create or overwrite YOUR new test file (never an existing repo file).",
            {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
            write_test,
        ),  # fmt: skip
        Tool(
            "submit",
            "Final: submit the reproduction test. The runner re-runs it and may reject it.",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "command": {"type": "string", "description": "Runs only this test, from the repo root."},
                    "setup": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Commands to prepare a fresh checkout (install deps, build).",
                    },
                    "language": {"type": "string", "enum": [x.value for x in J.Language]},
                    "framework": {"type": "string", "description": "pytest, unittest, jest, vitest, mocha, junit, ..."},
                    "summary": {"type": "string", "description": "One or two sentences: what the test shows."},
                },
                "required": ["path", "command", "setup", "language", "framework", "summary"],
            },
            submit,
            terminal=True,
        ),  # fmt: skip
        Tool(
            "give_up",
            "Final: the bug does not reproduce, or details are missing.",
            {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "question": {"type": "string", "description": "What to ask the reporter, if info is missing."},
                },
                "required": ["reason"],
            },
            give_up,
            terminal=True,
        ),  # fmt: skip
    ]

    async def on_text(t: str) -> None:
        await ctx.emit.log(t)

    await ctx.emit.stage(J.Stage.explore, "Reading the code and the issue")
    res = await run_loop(model=ctx.model, system=SYSTEM, user=_issue_text(ctx.spec), tools=tools,
                         meter=ctx.meter, max_turns=60, on_text=on_text)  # fmt: skip
    if not outcome:
        return J.Status.not_reproduced, res.final_text or "Ran out of steps before reproducing the bug.", None, None
    return outcome["status"], outcome.get("summary", ""), outcome.get("question"), failing.get("run")
