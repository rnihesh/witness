# Forge remote agent: build notes (2026-12-08)

Starter: github.com/atlassian-labs/explore-forge-remote-agent (Node/Express, Apache-2.0). Port remote half to FastAPI.
Docs: developer.atlassian.com/platform/forge/remote-agents-in-jira/ ; module rovo-agent-connector (GA 2026-09-28, A2A 1.0 only).

- Manifest: rovo:agentConnector (productContexts [jira], agent2Agent 1.0, jsonRpcTransport endpoint, streaming true),
  endpoint -> remote with appSystemToken + appUserToken, scopes read:jira-work, write:jira-work,
  read:app-user-token, read:app-system-token. Deploy needs CLI 13.3+, first deploy interactive.
- Remote: verify FIT (JWKS forge.cdn.prod.atlassian-dev.net/.well-known/jwks.json, iss forge/invocation-token, aud app id).
  Keep app.apiBaseUrl, installationId, cloudId, principal.
- Methods: SendMessage, SendStreamingMessage (SSE), GetTask, CancelTask, SubscribeToTask. Reply result.task at once,
  TASK_STATE_WORKING first. Heartbeat every ~15 s. Stream 900 s then Jira resubscribes; work item hard cap 60 min.
- invocationType: ISSUE_ASSIGNMENT, ISSUE_COMMENT_MENTION, ISSUE_WORKFLOW_ASSIGNMENT, ISSUE_MANUAL_TRIGGER, AUTOMATION.
- Task output is NOT copied to the work item: post comments ourselves via {apiBaseUrl}/rest/api/3 with x-forge-oauth-* token.
- Durable task store required (Postgres/Redis). Terminal tasks never reopen.
- Bitbucket: not reachable from agentConnector. Plan: plain Bitbucket Cloud REST from our server (workspace/repo
  access token or OAuth consumer, set on our admin page) + separate Forge Bitbucket app for merge check / PR panel.
- Judges: site admin installs via production install link; non-production fails unless user is app contributor.
- Allow Atlassian outbound IP ranges on EC2. No 3xx from remote.
