# Contracts

The only place streams meet. Each file has one owner (see docs/plan.md, Workstreams). Change a contract in its own
commit, before any code that depends on the change, and note it in CHANGELOG below.

| File | Owner | Read by |
|---|---|---|
| job.schema.json | S4 runner | S3 api, S6 bench |
| api.yaml | S3 api | S1 forge-jira, S2 forge-bitbucket, S5 web |
| a2a.md | S3 api | S1 forge-jira |
| forge-jira.md | S1 forge-jira | S3 api |
| env.md | S7 infra | everyone |

Python types for job.schema.json live in packages/witness-core (witness_core.job). Keep them in sync.

## Changelog
- 2026-12-16: api.yaml, env.md and forge-jira.md added; bisect_step events carry `back`.
- 2026-12-08: first version.
