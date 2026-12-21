# A2A 1.0 contract (Jira remote agent <-> services/api)

Owner: S3. Source: atlassian-labs/explore-forge-remote-agent (read 2026-12-08) + Forge docs.
Implemented by hand in `services/api/src/witness_api/{a2a,routes_a2a}.py`: five methods, and Jira's shapes differ from
the SDK's in places. Durable task store (Postgres), never in-memory.

## Endpoint
`POST /a2a/json-rpc`. Always HTTP 200 for JSON-RPC errors; 401 for bad FIT; 400 + -32700 for malformed JSON.
Headers in: `authorization: Bearer <FIT>`, `a2a-version: 1.0`, `x-forge-oauth-user`, `x-forge-oauth-system`, `x-b3-traceid`.

## FIT
RS256 JWT. JWKS `https://forge.cdn.prod.atlassian-dev.net/.well-known/jwks.json` (verify against Forge remote docs),
iss `forge/invocation-token`, aud `ari:cloud:ecosystem::app/<FORGE_APP_ID>`.
Claims used: `app.apiBaseUrl` (or `apiBaseURL`), `app.installationId`, `principal` (fallback `sub`) = invoking
account, `context.cloudId` = tenant. Identity only from FIT, never from the message data part.

## Methods
| Method | Result |
|---|---|
| SendMessage | `result.task` (wrapper). With `params.configuration.returnImmediately` return first event (WORKING) at once |
| SendStreamingMessage | SSE; first event `result.task`, then `result.statusUpdate` / `result.artifactUpdate`; close on terminal or INPUT_REQUIRED statusUpdate |
| GetTask | `result` = Task directly (no wrapper) |
| CancelTask | `result` = Task, state TASK_STATE_CANCELED, keep artifacts |
| SubscribeToTask | SSE: current task first, then later events |
Errors: -32700 parse, -32601 invalid method, -32602 invalid params, -32001 task not found.

## Message in (assignment)
`params.message`: `{messageId, contextId?, taskId?, role: ROLE_USER, parts: [{text}, {data: {...}}]}`.
Data part: `invocationType` (ISSUE_ASSIGNMENT | ISSUE_COMMENT_MENTION | ISSUE_WORKFLOW_ASSIGNMENT |
ISSUE_MANUAL_TRIGGER | AUTOMATION), `issue` or `workItem` (`.id`, `.fields.key/summary/description` plain text),
`userAccountId`, `agentAccountId`; may be nested under `invocationContext`. Rovo chat: text only, no data part.
Resume: same `contextId`, `message.taskId` set. Terminal tasks never reopen: new task same contextId.

## Message out
Parts flat: `{text, mediaType: "text/markdown", metadata: {}}`. Role ROLE_AGENT, `messageId` uuid, `taskId`, `contextId`.
States: TASK_STATE_{SUBMITTED,WORKING,INPUT_REQUIRED,AUTH_REQUIRED,COMPLETED,FAILED,CANCELED,REJECTED,UNSPECIFIED}.
Status: `{state, message, timestamp ISO}`. Artifact: `{artifactId, name, description, parts, metadata, extensions: []}`
with `append`, `lastChunk` on artifactUpdate. Markdown; long output in `<details><summary>`.

## Timing
Jira cuts an open request at ~125 s in practice (docs say 55 s sync / 900 s stream). Stream: heartbeat statusUpdate
every ~15 s; expect SubscribeToTask after drop. Work item hard cap 60 min. Run jobs off the request.

## Jira callbacks
Base `app.apiBaseUrl` + `/rest/api/3/issue/{issue.id}/...`, `Authorization: Bearer <x-forge-oauth-user>`.
Task output is NOT copied to the work item: post comments ourselves (ADF). 401/403 -> AUTH_REQUIRED.

## Manifest (S1)
rovo:agentConnector with `productContexts: [jira]`, agent2Agent version "1.0", jsonRpcTransport endpoint
`a2a-json-rpc`, streaming true; endpoint -> remote with appSystemToken + appUserToken enabled; scopes
read:jira-work, write:jira-work, read:app-user-token, read:app-system-token.
