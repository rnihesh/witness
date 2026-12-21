"""Settings for one Jira site, called by the Forge admin page through invokeRemote (FIT-protected)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from witness_api.bitbucket import Bitbucket, BitbucketError
from witness_api.crypto import decrypt, encrypt
from witness_api.db import Session, Tenant
from witness_api.fit import Forge, ForgeContext
from witness_api.jira import Jira, JiraError
from witness_api.orchestrator import is_git_url, parse_bitbucket_repo, upsert_tenant


async def _admin(fctx: Forge) -> ForgeContext:
    """Any Jira user can send a bridge call, so ask Jira whether this one is an admin."""
    try:
        if fctx.user_token and await Jira(fctx.api_base_url, fctx.user_token).is_admin():
            return fctx
    except JiraError:
        pass
    raise HTTPException(403, "Only a Jira admin can change Witness settings.")


Admin = Annotated[ForgeContext, Depends(_admin)]
router = APIRouter(prefix="/forge")


class ConfigOut(BaseModel):
    bitbucket_workspace: str | None
    has_bitbucket_token: bool
    default_repo: str | None
    project_repos: dict[str, str]
    fix: bool
    open_pr: bool


class ConfigIn(BaseModel):
    bitbucket_workspace: str | None = None
    bitbucket_token: str | None = Field(None, description="Only sent when changed; never returned.")
    default_repo: str | None = None
    project_repos: dict[str, str] = {}
    fix: bool = True
    open_pr: bool = True


def _out(t: Tenant) -> ConfigOut:
    o = t.options or {}
    return ConfigOut(bitbucket_workspace=t.bitbucket_workspace, has_bitbucket_token=bool(t.bitbucket_token_enc),
                     default_repo=t.default_repo, project_repos=t.project_repos or {},
                     fix=o.get("fix", True), open_pr=o.get("open_pr", True))  # fmt: skip


@router.post("/config/get")
async def get_config(fctx: Admin) -> ConfigOut:
    return _out(await upsert_tenant(fctx))


@router.post("/config/save")
async def save_config(body: ConfigIn, fctx: Admin) -> ConfigOut:
    await upsert_tenant(fctx)
    for repo in [body.default_repo, *body.project_repos.values()]:
        if repo and repo.strip() and not is_git_url(repo.strip()) and not parse_bitbucket_repo(repo.strip()):
            raise HTTPException(422, f"{repo} is not a repository. Use workspace/repository or an https address.")
    async with Session() as s:
        t = await s.get(Tenant, fctx.installation_id)
        t.bitbucket_workspace = (body.bitbucket_workspace or "").strip() or None
        if body.bitbucket_token:
            t.bitbucket_token_enc = encrypt(body.bitbucket_token.strip())
        t.default_repo = (body.default_repo or "").strip() or None
        t.project_repos = {
            k.strip().upper(): v.strip() for k, v in body.project_repos.items() if k.strip() and v.strip()
        }
        t.options = {"fix": body.fix, "open_pr": body.open_pr}
        await s.commit()
        return _out(t)


class CheckIn(BaseModel):
    repo: str  # "workspace/slug"
    bitbucket_token: str | None = None


@router.post("/config/check-repo")
async def check_repo(body: CheckIn, fctx: Admin) -> dict:
    """Confirm the token can read the repo, before saving."""
    if is_git_url(body.repo):
        return {"ok": True, "message": "Public address. Witness can read it but cannot open pull requests."}
    ref = parse_bitbucket_repo(body.repo)
    if not ref:
        return {"ok": False, "message": "Use workspace/repository or an https address."}
    token = body.bitbucket_token
    if not token:
        async with Session() as s:
            t = await s.get(Tenant, fctx.installation_id)
            token = decrypt(t.bitbucket_token_enc) if t and t.bitbucket_token_enc else None
    if not token:
        raise HTTPException(400, "Add a Bitbucket access token first.")
    try:
        info = await Bitbucket(token).repo(ref)
    except BitbucketError as e:
        return {"ok": False, "message": str(e)[:200]}
    return {"ok": True, "message": f"Connected to {info.get('full_name')} ({info.get('language') or 'unknown'})"}
