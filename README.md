# Witness

Assign a Jira bug to Witness. It writes a test that fails because of the bug, finds the commit that broke it, and opens a Bitbucket pull request with the test and a fix. A Bitbucket merge check reruns that test on the pull request (and blocks the merge on Bitbucket Premium, where checks can be required).

**Try it:** [witness.niheshr.com/install](https://witness.niheshr.com/install)

## How it works

1. **Reproduce.** An agent reads the issue and the code in a locked-down container and writes one new test. Witness runs it twice itself and rejects it unless it fails for the reported reason.
2. **Find the commit.** It looks back through history for a commit where the test passes, narrows down to the one that broke it, then confirms with fresh runs.
3. **Fix.** The fix counts only if the test now passes. The existing tests run too, and the result is reported.
4. **Guard.** The merge check runs Witness's own copy of the test, so a pull request cannot pass by editing or deleting it.

Works with Python, JavaScript, TypeScript and Java.

## Results on real Jira and Bitbucket

| Issue | What was wrong | Commit Witness found | Pull request |
|---|---|---|---|
| SHOP-2 | Orders of exactly $50 were charged shipping | `de94dacd74` "Tidy shipping rules" (`>=` became `>`) | [#4](https://bitbucket.org/niheshr/witness-demo/pull-requests/4) |
| SHOP-1 | Discounted prices were a cent off | `657637be67` "Simplify discount math" (Decimal became float and `round`) | [#3](https://bitbucket.org/niheshr/witness-demo/pull-requests/3) |
| KAN-2 | Same shipping bug, started from the issue panel | `de94dacd74` | [#2](https://bitbucket.org/niheshr/witness-demo/pull-requests/2) |

SHOP-2 took about a minute from assignment to pull request and cost under one cent in model calls. Every run has a public page with each test run Witness made, for example [SHOP-2](https://witness.niheshr.com/runs/V-xN_AoP7feES7X_7mCZTQ).

## Benchmark

70 issues from SWE-bench Verified, picked before the first run. Witness gets only the issue text and the buggy commit. A run counts as a success when its test fails on the buggy commit and passes once the project's accepted fix is applied, which Witness never sees.

| | |
|---|---|
| Success | 26 of 70 (37%) |
| Precision (of bugs Witness said it reproduced) | 26 of 41 (63%) |
| Median time per issue | 3.6 minutes |
| Model cost for all 70 | $0.40 (gpt-6-luna) |

Scored in our own sandbox, not the official SWT-Bench harness. Every miss is listed in `bench/results/swt.summary.json`. Details in [bench/README.md](bench/README.md).

## How it fits together

```
Jira (assign, or panel button)
   │  A2A message, signed by Forge
   ▼
services/api  ──►  Postgres (tasks, events, settings; tokens encrypted)
   │
   ▼
services/runner ──► Docker sandbox per run (no credentials, capped CPU, memory, processes)
   │                 reproduce → bisect → fix
   ▼
Bitbucket (branch, pull request)   Jira (comments as the Witness app)
   ▲
Bitbucket merge check reruns the stored test on the pull request
```

- Comments and links are posted with the app's own token, so they show as Witness, not the person who assigned the bug.
- Repository addresses must resolve to public hosts, the clone is pinned to the checked address and redirects are refused.
- Account IDs of people who start runs are not stored.

## Deploy

`deploy/` has the API and website images and a compose file for one small server behind a shared Caddy. The sandbox image is built from `services/runner/sandbox`.

## Parts

| Folder | What |
|---|---|
| `apps/forge-jira` | Jira app: agent, issue panel, settings page, Rovo actions and MCP tools |
| `apps/forge-bitbucket` | Bitbucket app: merge check and pull request panel |
| `apps/web` | Website and public run pages |
| `services/api` | Agent endpoint (A2A 1.0), Jira and Bitbucket calls, storage |
| `services/runner` | Sandbox, agent loop, bisect, fix |
| `bench` | Benchmark on real open source bugs |
| `contracts` | What the parts agree on |

## Run it locally

Needs Docker, Postgres, uv, pnpm and a key in `.env` (see `.env.example`).

```bash
uv sync --all-packages && pnpm install
docker build -t witness-sandbox:latest services/runner/sandbox
createdb witness
scripts/smoke.sh        # whole flow against stand-in Jira and Bitbucket
pnpm --dir apps/web dev # website on :3100
```

Checks: `uv run ruff check .`, `uv run pytest`, `pnpm typecheck`, `pnpm lint`.
