"""Bisect search logic against a fake history (no git, no docker)."""

from witness_core.job import TestOutcome as O
from witness_runner.bisect import Bisector


class FakeBisector(Bisector):
    def __init__(self, outcomes: dict[str, O], max_steps: int = 50):
        self.outcomes = outcomes
        self.max_steps = max_steps
        self.steps = 0
        self.skips = 0
        self.cache = {}

    async def probe(self, sha, remaining=None):
        self.steps += 1
        o = self.outcomes[sha]
        if o == O.error:
            self.skips += 1
        return o


def history(n: int, culprit: int, broken: set[int] = frozenset()) -> tuple[list[str], dict[str, O]]:
    """chain[0] = head. Commits with index <= culprit contain the bug."""
    chain = [f"c{i}" for i in range(n)]
    out = {}
    for i, sha in enumerate(chain):
        out[sha] = O.error if i in broken else (O.failed if i <= culprit else O.passed)
    return chain, out


async def test_finds_exact_culprit():
    chain, out = history(200, culprit=137)
    b = FakeBisector(out)
    good = await b.find_good(chain)
    assert good is not None and good > 137
    bad, good = await b.search(chain, 0, good)
    assert (bad, good) == (137, 138)
    assert b.steps < 20


async def test_skips_unbuildable_commits():
    chain, out = history(64, culprit=20, broken={10, 11, 12, 30, 31})
    b = FakeBisector(out)
    good = await b.find_good(chain)
    bad, good = await b.search(chain, 0, good)
    assert (bad, good) == (20, 21)


async def test_unbuildable_range_returns_range():
    chain, out = history(40, culprit=20, broken={19, 20, 21, 22})
    b = FakeBisector(out)
    good = await b.find_good(chain)
    bad, good = await b.search(chain, 0, good)
    assert bad <= 20 < good and good - bad > 1


async def test_bug_as_old_as_history():
    chain, out = history(30, culprit=29)
    b = FakeBisector(out)
    assert await b.find_good(chain) is None
