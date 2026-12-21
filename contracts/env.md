# Environment variables

| Variable | Used by | Meaning |
|---|---|---|
| ANTHROPIC_API_KEY, OPENAI_API_KEY | runner | Model keys. Only the chosen provider's key is needed |
| LLM_DEFAULT_MODEL | runner | Default `gpt-6-luna`. `claude-haiku-5-5` uses Anthropic instead |
| OPENAI_BASE_URL | runner | OpenAI-compatible gateway. Leave the line out to use OpenAI directly |
| OPENAI_MODEL | runner | OpenAI model name, `gpt-6-luna` |
| WITNESS_WORK_ROOT | runner | Where repos are cloned. Docker must be able to mount it |
| WITNESS_KEEP_WORKDIR | runner | `1` keeps the clone after a run, for debugging |
| DATABASE_URL | api | Postgres, default `postgresql+asyncpg://localhost:5432/witness` |
| WITNESS_SECRET_KEY | api | Fernet key that encrypts Bitbucket tokens. Losing it loses the tokens |
| FORGE_APP_ID | api | Id part of the Jira app's ARI |
| FORGE_BITBUCKET_APP_ID | api | Id part of the Bitbucket app's ARI |
| PUBLIC_BASE_URL | api | Website address, used for run page links |
| WITNESS_MAX_JOBS | api | Runs at once, default 2 |
| WITNESS_DAILY_JOBS_PER_SITE, WITNESS_DAILY_SPEND_USD | api | Daily limits, default 25 runs and 5 dollars |
| WITNESS_DEV_SKIP_FIT | api | `1` turns sign-in checks off for the simulator. Refused unless on localhost |
| BITBUCKET_API_URL, BITBUCKET_GIT_URL | api | Only changed by the simulator |
| WITNESS_API_URL | web, Forge apps | Address of services/api |
| NEXT_PUBLIC_SITE_URL, NEXT_PUBLIC_JIRA_INSTALL_URL, NEXT_PUBLIC_BITBUCKET_INSTALL_URL | web | Set at build time |
