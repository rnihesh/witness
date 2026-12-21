# Codegeist 2026 plan: Witness

Deadline Wed 2026-12-23 01:30 IST. Target submit Tue 2026-12-22 by 20:00 IST. Today 2026-12-08: 14 working days.

## Pitch

Assign a Jira bug to the agent. It proves the bug before anyone touches it: clones the real repo, writes a test that
fails exactly the way the ticket says, finds the commit that broke it, opens a Bitbucket PR with the failing test and a
fix, and blocks merge until the repro test passes. Every claim links to a re-runnable proof.

Track: Apps for Software Teams. Bonuses: Best Agents (rovo:agentConnector + rovo:action/skill), Best MCP app (rovo:mcp),
Best Teamwork Graph (read deployments/PRs to narrow bisect; connector writes repro runs), Best Marketplace (submit listing).
Rules: one grand + at most one bonus per submission. Primary bonus = Best Agents (agentConnector, almost no rivals).
TWG read stays (it is the "context" story judges want). MCP, connector and Marketplace are extra entries only, built
after the core, cut first if time runs short. Tie-break is Technological Implementation: depth beats breadth.
Judge setup must be dead simple: one install link + paste a Bitbucket access token on the admin page, with a
fallback demo site we control.

## Why it can win (criteria, 20% each)

- Tech: real sandboxed execution, git bisect, multi-language, A2A streaming. Not a wrapper.
- Design: full loop inside Jira + Bitbucket (agent, issue panel, PR panel, merge check, admin page).
- Impact: "cannot reproduce" is the classic bug-ticket dead end; teams lose days on it.
- Innovation: repro-first plus culprit commit plus enforced merge gate. Rival Bug Origin is Java-only, no PR, no gate.
- Presentation: live assign-to-PR in under 3 minutes on a real open source bug, plus benchmark.

## Architecture

1. Forge app A (Jira, + Confluence optional): rovo:agentConnector "Witness"; rovo:action + rovo:skill (reproduce,
   status, culprit) reused by rovo:mcp; jira:issuePanel (status, failing test, culprit, PR, proof link);
   jira:adminPage (connect Bitbucket workspace, map project to repo, limits); graph:connector (repro runs as External
   builds/tests linked to the issue). TWG read: last good deployment and recent PRs for the bisect range.
2. Forge app B (Bitbucket): bitbucket:mergeCheck (PR linked to a reproduced bug must pass its repro test) and PR
   overview panel with the proof.
3. Runner (FastAPI, uv, Postgres, Docker Compose, Caddy, EC2 ap-south-2 (Hyderabad), witness.niheshr.com):
   - A2A endpoint, FIT verify, durable task store, job queue.
   - Sandbox per job: Docker with gVisor, no outbound net except package mirrors, CPU/mem/time caps, wiped after.
   - Agent loop (Claude via Anthropic SDK, provider adapter): detect stack (Python/pytest, JS/TS vitest/jest, Java
     JUnit), write test, run, retry until it fails for the reported reason (assert checks the symptom, not any error).
   - Bisect: git bisect run with the test over the TWG-narrowed range; LLM marks unbuildable commits skip.
   - Fix: patch, repro test passes, existing suite still passes. Optional; PR always carries the test.
   - Bitbucket REST: branch repro/<KEY>, commits, PR, comment. Jira REST: progress + final comment.
   - Public proof page per run: test, logs, bisect steps, hashes, "re-run" button.
4. Site (Next.js, light/dark): landing, install guide, proof pages, benchmark page.

## Real data, no fakes

- Demo repos: real open source projects mirrored to our Bitbucket workspace at the commit before a real fix; Jira
  tickets copied from the real upstream issue text (linked).
- Judges: install link on their own site, connect their own Bitbucket repo, assign any bug.
- Public cost guard: per-site daily run cap, concurrency cap, daily spend breaker, admin usage panel.

## Benchmark

- A: SWT-Bench Verified, 70 instances stratified, list pre-registered, official harness. Metrics fail-to-pass rate,
  coverage delta, cost and time per instance, wrong-reason check on 20. Baselines: plain Claude Code same model,
  our agent without verify loop.
- B: culprit commit on Commons Lang 18 + Closure 24 (Bug Origin's set) head-to-head; upper bound = git bisect with
  ground-truth test. Publish misses.
- Cost estimate to confirm before running: roughly 70 x ~$1 = ~$70 for A, ~$40 for B.

## Tiers

- Must (by Dec 13): agentConnector end to end, Python repro + bisect, Bitbucket PR, Jira comments, issue panel,
  admin page, EC2 deploy, production install link.
- Should (by Dec 17): merge check app, TWG read + connector, rovo:mcp, JS/TS + Java, fix step, proof page,
  benchmark, Marketplace submission (review ~1 week, so submit by Dec 15 if possible).
- Nice: Confluence runbook context, Rovo chat follow-ups ("why that commit?"), flaky-test detection.

## Schedule

| Date | Work |
|---|---|
| Dec 8 | Contracts frozen, repo skeleton, Forge CLI + demo site, Bitbucket workspace, starter agent assign -> reply |
| Dec 9-10 | Sandbox runner, agent loop, Python repro on 3 real bugs |
| Dec 11 | Bisect, Bitbucket PR, Jira comments |
| Dec 12-13 | Issue panel, admin page, multi-tenant store, production deploy, install link. Must-have done |
| Dec 14 | Merge check app, TWG read + connector |
| Dec 15 | rovo:mcp + skill, Marketplace listing submitted |
| Dec 16 | JS/TS + Java, fix step |
| Dec 17 | Benchmark runs, proof page, site |
| Dec 18 | Feature freeze, bug bash, limits |
| Dec 19-20 | Video (under 5 min, YouTube public), README, blog |
| Dec 21 | Submission draft, repo public, logged-out checks |
| Dec 22 | Submit by 20:00 IST. Buffer |

## Risks

- Remote agents in non-production fail for non-contributors: deploy production early (Dec 12).
- Sandbox escape / abuse: gVisor, no secrets in sandbox, egress allow-list, caps.
- Bitbucket auth across tenants: workspace access token pasted on admin page (simplest), OAuth later.
- Java builds slow: cache Maven/Gradle per repo image.
- Marketplace review may not finish: the review ticket link is enough for the bonus.
- TWG and rovo:mcp are Preview: keep them additive, core works without them.

## Models

- Default: Claude Haiku 5.5 (`claude-haiku-5-5`). OpenAI `gpt-6-luna` as second provider behind the same adapter.
- Any bigger model (Sonnet, Opus) only after asking Nihesh. Benchmark baselines run on the same model as ours.
- Keys live in `.env` (gitignored). Rotate both keys after the hackathon (they were pasted in chat).

## Workstreams (built so people and subagents never collide)

One monorepo. Each stream owns exactly one top-level folder and writes nowhere else. Streams talk only through
`contracts/`. A contract change is its own small commit, made by the contract owner, before code that uses it.

| # | Stream | Owns | Depends on (read only) | Contract it owns |
|---|---|---|---|---|
| S1 | Jira Forge app: agentConnector, issue panel, admin page, TWG read, rovo:action/skill/mcp, graph connector | `apps/forge-jira/` | `contracts/api.yaml` | `contracts/forge-jira.md` (module list, scopes) |
| S2 | Bitbucket Forge app: merge check, PR panel | `apps/forge-bitbucket/` | `contracts/api.yaml` | none |
| S3 | API server: A2A endpoint, FIT verify, task store, tenants, Jira + Bitbucket REST, public REST, DB schema | `services/api/` | `contracts/job.schema.json` | `contracts/a2a.md`, `contracts/api.yaml` (OpenAPI), DB migrations |
| S4 | Runner: sandbox, agent loop, repro test, bisect, fix, LLM adapter | `services/runner/` | none | `contracts/job.schema.json` (JobSpec in, Event stream out) |
| S5 | Web: landing, install guide, proof pages, benchmark page | `apps/web/` | `contracts/api.yaml` | none |
| S6 | Benchmark: SWT-Bench + culprit sets, scoring, reports | `bench/` | runner as a library via `job.schema.json` | `bench/README.md` |
| S7 | Infra: compose, Caddy, EC2 (ap-south-2), CI, deploy | `infra/`, `.github/` | all images | `contracts/env.md` (every env var) |
| S0 | Lead (me): contracts, plan, docs, demo data, video, submission | `contracts/`, `docs/`, `README.md`, `demo/` | everything | merges, freezes contracts |

Rules:
- Root files (`package.json`, `pnpm-workspace.yaml`, `pyproject.toml` workspace) are S0 only.
- Contracts are frozen first (day 1) so S1 to S6 start in parallel against mocks: S3 ships a mock server from
  `api.yaml`, S4 ships a fake runner that replays a recorded event stream.
- One git branch per stream (`ws/s3-api` ...), merged by S0. A stream never edits another stream's folder; it opens
  a note in `docs/requests.md` instead.
- Shared Python code goes in `packages/witness-core/` (S0 owns, others request).

Dependency order: contracts (day 1) -> S4 + S3 + S1 in parallel -> S2, S5 -> S6 -> S7 deploy from day 3 onward.

## Open questions

1. AWS: profile `ml-2026` (has EC2 rights per kickoff skill), region ap-south-2.
2. Solo or team: plan works either way; if a teammate joins, hand them one stream row.
