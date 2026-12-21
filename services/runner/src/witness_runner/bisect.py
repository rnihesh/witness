"""Phase 2: find the first commit where the reproduction test starts failing.

Walks the first-parent line (so a merged pull request shows up as one step), probes backwards to find a
commit where the test passes, then binary-searches. Commits where the test cannot run (old API, broken build)
are skipped, never counted as good or bad.
"""

from __future__ import annotations

import re

from witness_core import job as J
from witness_runner import gitops
from witness_runner.context import JobContext
from witness_runner.llm import ask_json
from witness_runner.repro import run_test

MAX_HISTORY = 5000
DEP_FILES = re.compile(
    r"(^|/)(pyproject\.toml|setup\.py|setup\.cfg|requirements[^/]*\.txt|uv\.lock|poetry\.lock|Pipfile(\.lock)?|"
    r"package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|pom\.xml|build\.gradle(\.kts)?|"
    r"settings\.gradle(\.kts)?|go\.mod|go\.sum|Cargo\.toml|Cargo\.lock)$"
)


class Bisector:
    def __init__(self, ctx: JobContext, max_steps: int):
        assert ctx.test is not None
        self.ctx = ctx
        self.test = ctx.test
        self.max_steps = max_steps
        self.steps = 0
        self.skips = 0
        self.cache: dict[str, J.TestOutcome] = {}
        self.known_bad = 0  # furthest index from head seen failing before the good commit
        self.index: dict[str, int] = {}  # sha -> commits before head, for progress events
        self.deps_at: str | None = getattr(ctx, "head", None)  # commit whose dependencies are installed

    async def probe(self, sha: str, remaining: int | None = None) -> J.TestOutcome:
        if sha in self.cache:
            return self.cache[sha]
        self.steps += 1
        await gitops.checkout(self.ctx.repo, sha, keep=[self.test.path])
        run = await run_test(self.ctx, self.test, sha, setup=await self._deps_changed(sha))
        self.cache[sha] = run.outcome
        if run.outcome in (J.TestOutcome.error, J.TestOutcome.timeout):
            self.skips += 1
        await self.ctx.emit.bisect_step(sha, run.outcome, remaining, self.index.get(sha))
        return run.outcome

    async def _deps_changed(self, sha: str) -> bool:
        if self.deps_at is None:
            self.deps_at = sha
            return True
        changed = (await gitops.git(self.ctx.repo, "diff", "--name-only", self.deps_at, sha)).split()
        if any(DEP_FILES.search(f) for f in changed):
            self.deps_at = sha
            return True
        return False

    async def find_good(self, chain: list[str], hint: str | None = None) -> int | None:
        """Index in chain (0 = head) of a commit where the test passes. Tries the hint (e.g. last good deploy),
        then probes 1, 2, 4, 8 ... commits back."""
        if hint and hint in chain and await self.probe(hint) == J.TestOutcome.passed:
            return chain.index(hint)
        i, step = 1, 1
        while i < len(chain) and self.steps < self.max_steps:
            outcome = await self.probe(chain[i])
            if outcome == J.TestOutcome.passed:
                return i
            if outcome == J.TestOutcome.failed:
                self.known_bad = i
            step *= 2
            i += step
        if len(chain) > 1 and self.steps < self.max_steps and await self.probe(chain[-1]) == J.TestOutcome.passed:
            return len(chain) - 1
        return None

    async def search(self, chain: list[str], bad: int, good: int) -> tuple[int, int]:
        """Narrow (bad, good) to adjacent usable indices. bad < good; test fails at bad, passes at good."""
        while good - bad > 1 and self.steps < self.max_steps:
            mid = (bad + good) // 2
            # try mid, then its neighbours, when a commit cannot run the test
            order = [mid] + [x for d in range(1, good - bad) for x in (mid - d, mid + d) if bad < x < good]
            decided = False
            for idx in order:
                if self.steps >= self.max_steps:
                    break
                o = await self.probe(chain[idx], remaining=good - bad - 1)
                if o == J.TestOutcome.failed:
                    bad, decided = idx, True
                    break
                if o == J.TestOutcome.passed:
                    good, decided = idx, True
                    break
            if not decided:
                break  # every commit between bad and good is unusable
        return bad, good


EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {
            "type": "string",
            "description": "Two sentences: what this commit changed that "
            "makes the test fail. Name the function or line.",
        }
    },
    "required": ["reason"],
}


async def find_culprit(ctx: JobContext) -> J.Culprit | None:
    opts = ctx.spec.options
    b = Bisector(ctx, opts.max_bisect_steps)
    chain = await gitops.first_parent_chain(ctx.repo, ctx.head, MAX_HISTORY)
    await ctx.emit.stage(J.Stage.find_good, f"Looking back through {len(chain)} commits for one without the bug")
    b.index = {sha: i for i, sha in enumerate(chain)}
    hint = None
    if ctx.spec.hints.good_ref:
        try:
            hint = (await gitops.git(ctx.repo, "rev-parse", ctx.spec.hints.good_ref)).strip()
        except gitops.GitError:
            await ctx.emit.log(f"Ignoring unknown good commit {ctx.spec.hints.good_ref}")
    good = await b.find_good(chain, hint)
    if good is None:
        await ctx.emit.log("No earlier commit passes the test: the bug may be as old as the code it tests.")
        await gitops.checkout(ctx.repo, ctx.head, keep=[ctx.test.path])
        return None
    await ctx.emit.stage(J.Stage.bisect, f"Binary search over {good - b.known_bad} commits")
    bad, good = await b.search(chain, b.known_bad, good)
    culprit_sha = chain[bad]

    # confirm: the culprit fails and its parent passes, run fresh
    b.cache.pop(culprit_sha, None)
    b.cache.pop(chain[good], None)
    confirm_bad = await b.probe(culprit_sha)
    confirm_good = await b.probe(chain[good])
    await gitops.checkout(ctx.repo, ctx.head, keep=[ctx.test.path])

    adjacent = good - bad == 1
    stable = confirm_bad == J.TestOutcome.failed and confirm_good == J.TestOutcome.passed
    if adjacent and stable and b.skips == 0:
        conf = J.Confidence.high
    elif adjacent and stable:
        conf = J.Confidence.medium
    else:
        conf = J.Confidence.low

    info = await gitops.commit_info(ctx.repo, culprit_sha)
    diff = await gitops.commit_diff(ctx.repo, culprit_sha)
    explained = await ask_json(
        model=ctx.model, meter=ctx.meter, schema=EXPLAIN_SCHEMA,
        system="You explain regressions precisely and briefly, citing code from the diff.",
        user=f"Issue: {ctx.spec.issue.summary}\n\nTest:\n{ctx.test.content}\n\nThe test passes on the parent "
             f"and fails on this commit:\n{diff}",
    )  # fmt: skip
    reason = explained.get("reason", "")
    if not adjacent:
        reason = f"Narrowed to {good - bad} commits ending at this one; the ones between could not run the test."
    culprit = J.Culprit(commit=info.sha, author=info.author, date=info.date, message=info.subject,
                        files=info.files[:50], confidence=conf, steps=b.steps, reason=reason)  # fmt: skip
    await ctx.emit.culprit(culprit)
    return culprit
