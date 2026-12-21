"""Runner settings, read from the environment once."""

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    work_root: Path = field(
        default_factory=lambda: Path(_env("WITNESS_WORK_ROOT", str(Path.cwd() / "tmp" / "jobs"))).resolve()
    )
    sandbox_image: str = field(default_factory=lambda: _env("WITNESS_SANDBOX_IMAGE", "witness-sandbox:latest"))
    sandbox_cpus: str = field(default_factory=lambda: _env("WITNESS_SANDBOX_CPUS", "2"))
    sandbox_memory: str = field(default_factory=lambda: _env("WITNESS_SANDBOX_MEMORY", "4g"))
    sandbox_network: str = field(default_factory=lambda: _env("WITNESS_SANDBOX_NETWORK", "bridge"))
    default_model: str = field(default_factory=lambda: _env("LLM_DEFAULT_MODEL", "gpt-6-luna"))
    keep_workdir: bool = field(default_factory=lambda: _env("WITNESS_KEEP_WORKDIR", "") == "1")


settings = Settings()
