"""Runner job contract. Source of truth for contracts/job.schema.json (regenerate with
`uv run python -m witness_core.export_schema`).

A job goes in (JobSpec); a stream of Events comes out. The last event is always a `result`.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class Language(StrEnum):
    python = "python"
    javascript = "javascript"
    typescript = "typescript"
    java = "java"
    unknown = "unknown"


class RepoSpec(BaseModel):
    clone_url: str = Field(description="HTTPS clone URL, no credentials in it.")
    ref: str = Field(description="Commit or branch that shows the bug (usually the default branch head).")
    default_branch: str = "main"
    web_url: str | None = Field(None, description="Browser URL of the repo, for links to commits.")


class IssueComment(BaseModel):
    author: str
    body: str
    created: datetime | None = None


class IssueSpec(BaseModel):
    key: str = Field(description="Jira key, e.g. SHOP-42.")
    summary: str
    description: str = ""
    comments: list[IssueComment] = []
    url: str | None = None


class Hints(BaseModel):
    """Context from Teamwork Graph and Jira that narrows the search. All optional."""

    good_ref: str | None = Field(None, description="A commit believed to be free of the bug (e.g. last good deploy).")
    suspect_commits: list[str] = Field([], description="Commits linked to the issue or recent PRs, most likely first.")
    paths: list[str] = Field([], description="Files or folders the issue likely concerns.")


class JobOptions(BaseModel):
    bisect: bool = True
    fix: bool = False
    max_minutes: int = Field(25, ge=1, le=55)
    model: str | None = Field(None, description="LLM model id; runner default when empty.")
    max_bisect_steps: int = 40


class JobSpec(BaseModel):
    job_id: str
    repo: RepoSpec
    issue: IssueSpec
    hints: Hints = Hints()
    options: JobOptions = JobOptions()


# ---------- events ----------


class Stage(StrEnum):
    clone = "clone"
    explore = "explore"
    setup = "setup"
    write_test = "write_test"
    verify = "verify"
    find_good = "find_good"
    bisect = "bisect"
    fix = "fix"
    done = "done"


class TestOutcome(StrEnum):
    __test__ = False  # not a pytest class
    passed = "passed"
    failed = "failed"  # assertion failure: the test ran and caught the bug
    error = "error"  # could not run (syntax, import, build error)
    timeout = "timeout"


class Confidence(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


class _Event(BaseModel):
    job_id: str
    seq: int
    ts: datetime


class StageEvent(_Event):
    type: Literal["stage"] = "stage"
    stage: Stage
    message: str = ""


class LogEvent(_Event):
    type: Literal["log"] = "log"
    message: str


class TestWrittenEvent(_Event):
    type: Literal["test_written"] = "test_written"
    path: str
    content: str
    command: str = Field(description="Shell command that runs only this test, from the repo root.")
    setup: list[str] = Field([], description="Commands that prepare the repo before the test (install deps, build).")
    language: Language
    framework: str


class TestRunEvent(_Event):
    type: Literal["test_run"] = "test_run"
    commit: str
    outcome: TestOutcome
    exit_code: int | None
    duration_s: float
    output_tail: str = Field(description="Last ~4 KB of combined output.")


class BisectStepEvent(_Event):
    type: Literal["bisect_step"] = "bisect_step"
    commit: str
    outcome: TestOutcome
    remaining: int | None = None
    back: int | None = Field(None, description="How many first-parent commits before repo.ref this one is.")


class Culprit(BaseModel):
    commit: str
    author: str
    date: datetime | None = None
    message: str
    files: list[str] = []
    confidence: Confidence
    steps: int
    reason: str = Field(description="Why this commit: what it changed that the test catches.")


class CulpritEvent(_Event):
    type: Literal["culprit"] = "culprit"
    culprit: Culprit


class FileChange(BaseModel):
    path: str
    content: str | None = Field(description="Full new content; None when the file was deleted.")


class Fix(BaseModel):
    diff: str = Field(description="Unified diff against repo.ref, test file excluded.")
    files: list[FileChange] = Field([], description="Changed files in full, for committing through an API.")
    repro_passes: bool
    suite_passes: bool | None = Field(None, description="None when the suite was not run.")
    explanation: str


class FixEvent(_Event):
    type: Literal["fix"] = "fix"
    fix: Fix


class Status(StrEnum):
    reproduced = "reproduced"
    not_reproduced = "not_reproduced"
    needs_info = "needs_info"
    error = "error"


class Usage(BaseModel):
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class TestArtifact(BaseModel):
    path: str
    content: str
    command: str
    setup: list[str] = []
    language: Language
    framework: str


class Result(BaseModel):
    status: Status
    summary: str = Field(description="Two or three plain sentences for the Jira comment.")
    question: str | None = Field(None, description="When needs_info: what to ask the reporter.")
    test: TestArtifact | None = None
    failing_run: TestRunEvent | None = None
    culprit: Culprit | None = None
    fix: Fix | None = None
    usage: list[Usage] = []
    duration_s: float = 0.0


class ResultEvent(_Event):
    type: Literal["result"] = "result"
    result: Result


class ErrorEvent(_Event):
    type: Literal["error"] = "error"
    message: str
    fatal: bool = True


Event = Annotated[
    StageEvent
    | LogEvent
    | TestWrittenEvent
    | TestRunEvent
    | BisectStepEvent
    | CulpritEvent
    | FixEvent
    | ResultEvent
    | ErrorEvent,
    Field(discriminator="type"),
]


class JobContract(BaseModel):
    """Wrapper used only to export one schema holding both directions."""

    spec: JobSpec
    event: Event
