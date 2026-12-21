"""Bitbucket Cloud REST 2.0 with a workspace or repository access token."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import httpx

from witness_api.settings import settings


class BitbucketError(RuntimeError):
    pass


@dataclass
class RepoRef:
    workspace: str
    slug: str

    @property
    def clone_url(self) -> str:
        return f"{settings.bitbucket_git_url}/{self.workspace}/{self.slug}.git"

    @property
    def web_url(self) -> str:
        return f"https://bitbucket.org/{self.workspace}/{self.slug}"


def git_auth_header(token: str) -> str:
    """Header for git over HTTPS with an access token (user name x-token-auth)."""
    return "Authorization: Basic " + base64.b64encode(f"x-token-auth:{token}".encode()).decode()


class Bitbucket:
    def __init__(self, token: str):
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    async def _req(self, method: str, path: str, **kw: Any) -> Any:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.request(method, f"{settings.bitbucket_api_url}{path}", headers=self.headers, **kw)
        if r.status_code >= 400:
            raise BitbucketError(f"Bitbucket {r.status_code} on {path}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    async def repo(self, ref: RepoRef) -> dict[str, Any]:
        return await self._req("GET", f"/repositories/{ref.workspace}/{ref.slug}")

    async def commit_files(
        self, ref: RepoRef, branch: str, parent: str, message: str, files: dict[str, str | None]
    ) -> None:
        """One commit on branch (created from parent). files: path -> content, None deletes the path."""
        data: dict[str, Any] = {"branch": branch, "message": message, "parents": parent}
        deleted = [p for p, c in files.items() if c is None]
        if deleted:
            data["files"] = deleted
        uploads = [(p, (p, c.encode(), "application/octet-stream")) for p, c in files.items() if c is not None]
        await self._req("POST", f"/repositories/{ref.workspace}/{ref.slug}/src", data=data, files=uploads)

    async def open_pr(self, ref: RepoRef, branch: str, dest: str, title: str, description: str) -> dict[str, Any]:
        body = {
            "title": title[:255],
            "description": description,
            "source": {"branch": {"name": branch}},
            "destination": {"branch": {"name": dest}},
            "close_source_branch": True,
        }
        return await self._req("POST", f"/repositories/{ref.workspace}/{ref.slug}/pullrequests", json=body)
