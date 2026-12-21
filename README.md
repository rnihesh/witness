# Witness

Assign a Jira bug to Witness. It writes a test that fails because of the bug, finds the commit that broke it, and opens a Bitbucket pull request with the test and a fix. A merge check then blocks the pull request until that test passes.

## How it works

1. **Reproduce.** An agent reads the issue and the code in a locked-down container and writes one new test. Witness runs it twice itself and rejects it unless it fails for the reported reason.
2. **Find the commit.** It looks back through history for a commit where the test passes, narrows down to the one that broke it, then confirms with fresh runs.
3. **Fix.** The fix counts only if the test now passes. The existing tests run too, and the result is reported.
4. **Guard.** The merge check runs Witness's own copy of the test, so a pull request cannot pass by editing or deleting it.

Works with Python, JavaScript, TypeScript and Java.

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
