"""Everything one job needs, passed to each phase."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from witness_core import job as J
from witness_runner.events import Emitter
from witness_runner.llm import UsageMeter
from witness_runner.sandbox import Sandbox


@dataclass
class JobContext:
    spec: J.JobSpec
    repo: Path  # host path of the checkout, mounted at /work in the sandbox
    head: str  # full sha of the commit that shows the bug
    sandbox: Sandbox
    emit: Emitter
    model: str
    meter: UsageMeter = field(default_factory=UsageMeter)
    test: J.TestArtifact | None = None

    def safe_path(self, rel: str) -> Path:
        """Resolve a repo-relative path and refuse anything outside the repo (or inside .git)."""
        p = (self.repo / rel.lstrip("/")).resolve()
        if not p.is_relative_to(self.repo) or ".git" in p.relative_to(self.repo).parts:
            raise ValueError(f"path outside the repo: {rel}")
        return p
