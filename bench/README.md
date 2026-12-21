# Benchmark

Question: given only the issue text and the buggy commit, how often does Witness write a test that really captures the bug?

- **Data:** 70 issues from SWE-bench Verified, spread over its projects by size. `instances.json` is fixed before the first run (seed 2026).
- **Success:** the test fails on the buggy commit and passes once the project's accepted fix is applied (fail-to-pass, as in SWT-Bench). The model never sees that fix.
- **Precision:** of the bugs Witness says it reproduced, the share that succeed.
- Every miss is listed in the report.

Our own sandbox scores the runs, not the official SWT-Bench harness, so do not compare the numbers one to one with its leaderboard.

```bash
uv run witness-bench pick                  # once
uv run witness-bench run --max-cost 2      # resumes where it stopped
uv run witness-bench report
```
