"""Postgres through SQLAlchemy async. Tables are created at boot (no migrations yet)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, delete, func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from witness_api.settings import settings


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class Tenant(Base):
    """One Forge installation (one Jira site)."""

    __tablename__ = "tenants"
    installation_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    cloud_id: Mapped[str] = mapped_column(String(100), index=True)
    api_base_url: Mapped[str] = mapped_column(String(300))
    bitbucket_workspace: Mapped[str | None] = mapped_column(String(100))
    bitbucket_token_enc: Mapped[str | None] = mapped_column(Text)  # Fernet-encrypted access token
    default_repo: Mapped[str | None] = mapped_column(String(200))  # "workspace/repo" or a public git URL
    project_repos: Mapped[dict[str, Any]] = mapped_column(default=dict)  # {"SHOP": "ws/shop"}
    options: Mapped[dict[str, Any]] = mapped_column(default=dict)  # {"fix": true, "open_pr": true}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Task(Base):
    """One A2A task = one Witness run on one Jira work item."""

    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    context_id: Mapped[str] = mapped_column(String(200), index=True)
    installation_id: Mapped[str | None] = mapped_column(ForeignKey("tenants.installation_id"), index=True)
    issue_id: Mapped[str | None] = mapped_column(String(50))
    issue_key: Mapped[str | None] = mapped_column(String(50), index=True)
    invocation: Mapped[str | None] = mapped_column(String(50))
    principal: Mapped[str | None] = mapped_column(String(200))
    state: Mapped[str] = mapped_column(String(40))
    status_text: Mapped[str] = mapped_column(Text, default="")
    artifacts: Mapped[list[Any]] = mapped_column(default=list)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    repo: Mapped[str | None] = mapped_column(String(300), index=True)  # lower-case "workspace/slug" on Bitbucket
    pr_url: Mapped[str | None] = mapped_column(String(500))
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    public_token: Mapped[str] = mapped_column(String(64), unique=True)  # unguessable id for the public run page
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Event(Base):
    """Runner events (contracts/job.schema.json) for the live and public run pages."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(30))
    body: Mapped[dict[str, Any]] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SupportMessage(Base):
    """A message sent from the public support page."""

    __tablename__ = "support_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message: Mapped[str] = mapped_column(Text)
    reply_to: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Check(Base):
    """One merge-check run: the task's reproduction test on one pull request commit."""

    __tablename__ = "checks"
    __table_args__ = (UniqueConstraint("task_id", "commit"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True)
    commit: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(10))  # running, passed, failed, error
    output: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Runs live in this process, so anything still open at boot was cut off by the restart.
        await conn.execute(
            update(Task)
            .where(Task.state == "TASK_STATE_WORKING")
            .values(state="TASK_STATE_FAILED", status_text="Witness restarted during this run. Start it again.")
        )
        await conn.execute(delete(Check).where(Check.state == "running"))
