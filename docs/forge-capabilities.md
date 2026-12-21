# Forge capabilities that shape the idea (checked 2026-12-08, developer.atlassian.com)

- Teamwork Graph read: requestTeamworkGraph, curated queries + persisted Cypher, Preview. No "decision" type;
  has PRs, commits, builds, deployments (External*). Write = graph:connector, Jira-only.
- MCP server: rovo:mcp module, Preview, endpoint mcp.atlassian.com/forge/<appId>, admin must enable.
- Remote agents: rovo:agentConnector (A2A 1.0), Jira only, assignable on work items, 55 s sync / 900 s stream,
  60 min per work item. Under 1% of entries use it.
- Bitbucket: PR triggers, merge checks, PR UI modules. NOT in cross-product compatibility: needs its own app
  or Global Apps (EAP). Needs shared team workspace.
- Forge LLM: Claude models, paid credits, keeps Runs on Atlassian. External LLM via egress loses badge.
- Limits: 55 s functions, 900 s async; KVS 240 KiB values; Forge SQL 1 GiB.
- Install link needs production deploy; installer must be site admin. Marketplace review about 1 week.
- Demo site (forge install --demo-site): Jira, Confluence, JSM, Rovo, 90 days. Bitbucket separate.
