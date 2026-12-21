"""SWE-bench Verified: real issues from open source Python projects, each with the commit and the accepted fix."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx

ROWS = "https://datasets-server.huggingface.co/rows"
NAME = "princeton-nlp/SWE-bench_Verified"
KEEP = ("instance_id", "repo", "base_commit", "problem_statement", "patch", "version")


def load(cache: Path) -> list[dict[str, Any]]:
    if cache.exists():
        return json.loads(cache.read_text())
    rows: list[dict[str, Any]] = []
    with httpx.Client(timeout=60) as c:
        while True:
            q = {"dataset": NAME, "config": "default", "split": "test", "offset": len(rows), "length": 100}
            r = c.get(ROWS, params=q).raise_for_status().json()
            rows += [{k: x["row"][k] for k in KEEP} for x in r["rows"]]
            if not r["rows"] or len(rows) >= r["num_rows_total"]:
                break
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(rows))
    return rows


def sample(rows: list[dict[str, Any]], n: int, seed: int) -> list[str]:
    """Instance ids spread over projects in proportion to their size, at least one each. Same seed, same list."""
    by_repo: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_repo[r["repo"]].append(r["instance_id"])
    rng = random.Random(seed)
    for ids in by_repo.values():
        ids.sort()
        rng.shuffle(ids)
    share = {repo: max(1, round(n * len(ids) / len(rows))) for repo, ids in by_repo.items()}
    while sum(share.values()) != n:  # rounding: adjust the largest projects
        step = 1 if sum(share.values()) < n else -1
        share[max(share, key=lambda r: share[r])] += step
    return sorted(i for repo, k in share.items() for i in by_repo[repo][:k])
