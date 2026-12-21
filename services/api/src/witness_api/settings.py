"""API settings from the environment. Every variable is listed in contracts/env.md."""

import os
from dataclasses import dataclass, field

from witness_core.env import load_env

load_env()  # local dev only; deployed processes get real environment variables


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: _env("DATABASE_URL", "postgresql+asyncpg://localhost:5432/witness")
    )
    forge_app_id: str = field(default_factory=lambda: _env("FORGE_APP_ID"))  # uuid part of the app ARI
    forge_bitbucket_app_id: str = field(default_factory=lambda: _env("FORGE_BITBUCKET_APP_ID"))
    forge_jwks_url: str = field(
        default_factory=lambda: _env("FORGE_JWKS_URL", "https://forge.cdn.prod.atlassian-dev.net/.well-known/jwks.json")
    )
    bitbucket_api_url: str = field(default_factory=lambda: _env("BITBUCKET_API_URL", "https://api.bitbucket.org/2.0"))
    bitbucket_git_url: str = field(default_factory=lambda: _env("BITBUCKET_GIT_URL", "https://bitbucket.org"))
    public_base_url: str = field(default_factory=lambda: _env("PUBLIC_BASE_URL", "http://localhost:8080"))
    secret_key: str = field(default_factory=lambda: _env("WITNESS_SECRET_KEY"))  # Fernet key for stored tokens
    max_concurrent_jobs: int = field(default_factory=lambda: int(_env("WITNESS_MAX_JOBS", "2")))
    daily_jobs_per_site: int = field(default_factory=lambda: int(_env("WITNESS_DAILY_JOBS_PER_SITE", "25")))
    daily_spend_usd: float = field(default_factory=lambda: float(_env("WITNESS_DAILY_SPEND_USD", "5")))
    admin_token: str = field(default_factory=lambda: _env("WITNESS_ADMIN_TOKEN"))
    dev_skip_fit: bool = field(default_factory=lambda: _env("WITNESS_DEV_SKIP_FIT") == "1")

    def __post_init__(self) -> None:
        if self.dev_skip_fit and not self.public_base_url.startswith("http://localhost"):
            raise RuntimeError("WITNESS_DEV_SKIP_FIT turns sign-in checks off and only works on localhost")

    def app_ari(self, product: str) -> str:
        """Expected token audience. Raises when the app id is unset, so an empty setting can never match."""
        app_id = self.forge_bitbucket_app_id if product == "bitbucket" else self.forge_app_id
        if not app_id:
            raise RuntimeError(f"the Forge app id for {product} is not set")
        return f"ari:cloud:ecosystem::app/{app_id}"


settings = Settings()
