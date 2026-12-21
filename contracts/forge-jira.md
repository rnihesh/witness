# Forge apps

Two apps, because Bitbucket modules cannot share an app with Jira ones.

## Jira: `apps/forge-jira`

| Module | Calls on services/api |
|---|---|
| rovo:agentConnector `witness-agent` | `POST /a2a/json-rpc` (a2a.md) |
| jira:issuePanel `witness-panel` | `/forge/issue-runs`, `/forge/start-run` |
| jira:adminPage `witness-admin` | `/forge/config/get`, `/save`, `/check-repo` (the API asks Jira if the caller is an admin) |
| action `reproduce-bug`, `get-reproduction`, exposed by rovo:mcp `witness-mcp` | `/forge/actions/reproduce`, `/forge/actions/status` |

Scopes: read:jira-work, write:jira-work, read:app-user-token, read:app-system-token.

## Bitbucket: `apps/forge-bitbucket`

| Module | Calls on services/api |
|---|---|
| bitbucket:mergeCheck `witness-merge-check` (on-code-pushed, on-merge) | `/bitbucket/merge-check` |
| bitbucket:repoPullRequestOverviewPanel `witness-pr-panel` | `/bitbucket/pull-request` |

The app's functions read the pull request from Bitbucket and send the facts, so users cannot forge them.
Scopes: read:pullrequest:bitbucket, read:repository:bitbucket.

Both apps read `WITNESS_API_URL` at deploy time. Errors are `{"detail": "text for the user"}`; 401 is reserved by Forge for a
bad invocation token, so permission errors are 403.
