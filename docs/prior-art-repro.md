# Prior art: repro agent (2026-12-08)

Direct Codegeist 2026 rival: Bug Origin (github.com/malperk/codegeist-2026). Rovo agent, Java/JUnit only,
runs test on Cloud Run, bisects first-parent history, rule-based confidence. No PR, no fix.
Their numbers: Commons Lang 12/18 exact culprit (run 2, after fixing misses), Closure 3/24.

Atlassian Rovo Dev: plans + codes from Jira, opens Bitbucket PR. No repro-first or bisect found.
Devin: reproduces + patches with regression test. No bisect.

Research: SWT-Bench (Verified 433, Lite 276; metric fail-to-pass S + coverage delta). Leaderboard Verified top
~87-91 (Claude Code Opus 5.5 87.8). Open: Echo 66.3, ReProAgent 70.3. e-Otter++, Issue2Test, AssertFlip,
Google BRT (28% plausible on internal bugs). Bisect: Google flake-aware culprit finding, "Time Travel" LLM bisect.

Eval plan: A) SWT-Bench Verified stratified sample 70, official harness, baselines plain Claude Code + no-retry
ablation, pre-registered list. B) bisect on Commons Lang 18 + Closure 24 (head-to-head with Bug Origin),
baseline plain git bisect with ground-truth test (upper bound). Publish misses.
