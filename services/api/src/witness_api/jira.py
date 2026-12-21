"""Jira Cloud REST calls through the Forge API base URL, as the invoking user (or the app)."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

ISSUE_REF = re.compile(r"[A-Z][A-Z0-9_]+-\d+|\d+")


def _ref(issue: str) -> str:
    """An issue key or numeric id, as one path segment. Anything else never reaches Jira."""
    if not ISSUE_REF.fullmatch(issue or ""):
        raise JiraError(400, "not an issue key")
    return quote(issue, safe="")


class JiraError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"Jira {status}: {message}")
        self.status = status


class Jira:
    def __init__(self, api_base_url: str, token: str):
        self.base = api_base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    async def _req(self, method: str, path: str, **kw: Any) -> Any:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request(method, f"{self.base}/rest/api/3{path}", headers=self.headers, **kw)
        if r.status_code >= 400:
            raise JiraError(r.status_code, r.text[:300])
        return r.json() if r.content else None

    async def issue(self, issue_id: str) -> dict[str, Any]:
        fields = "summary,description,comment,project"
        return await self._req("GET", f"/issue/{_ref(issue_id)}", params={"fields": fields})

    async def is_admin(self) -> bool:
        r = await self._req("GET", "/mypermissions", params={"permissions": "ADMINISTER"})
        return bool(r["permissions"]["ADMINISTER"]["havePermission"])

    async def comment(self, issue_id: str, adf: dict[str, Any]) -> None:
        await self._req("POST", f"/issue/{_ref(issue_id)}/comment", json={"body": adf})

    async def remote_link(self, issue_id: str, url: str, title: str) -> None:
        await self._req("POST", f"/issue/{_ref(issue_id)}/remotelink", json={"object": {"url": url, "title": title}})


def adf_to_text(node: Any) -> str:
    """Flatten Atlassian Document Format to plain text (descriptions and comments)."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    t = node.get("type")
    if t == "text":
        return node.get("text", "")
    if t == "hardBreak":
        return "\n"
    inner = "".join(adf_to_text(c) for c in node.get("content", []))
    if t in ("paragraph", "heading", "codeBlock", "listItem", "blockquote"):
        return inner.rstrip() + "\n"
    return inner


# ---- ADF builders for our comments ----


def doc(*blocks: dict[str, Any]) -> dict[str, Any]:
    return {"type": "doc", "version": 1, "content": [b for b in blocks if b]}


def txt(text: str, bold: bool = False, link: str | None = None, code: bool = False) -> dict[str, Any]:
    marks = []
    if bold:
        marks.append({"type": "strong"})
    if code:
        marks.append({"type": "code"})
    if link:
        marks.append({"type": "link", "attrs": {"href": link}})
    n: dict[str, Any] = {"type": "text", "text": text}
    if marks:
        n["marks"] = marks
    return n


def para(*parts: dict[str, Any] | str) -> dict[str, Any]:
    return {"type": "paragraph", "content": [txt(p) if isinstance(p, str) else p for p in parts if p]}


def rich(text: str) -> list[dict[str, Any]]:
    """Model text with `backticks` as Jira inline code."""
    return [txt(s, code=bool(i % 2)) for i, s in enumerate(text.split("`")) if s]


def heading(text: str, level: int = 3) -> dict[str, Any]:
    return {"type": "heading", "attrs": {"level": level}, "content": [txt(text)]}


def code(text: str, language: str = "") -> dict[str, Any]:
    return {"type": "codeBlock", "attrs": {"language": language} if language else {}, "content": [txt(text)]}


def bullets(*items: list[dict[str, Any] | str]) -> dict[str, Any]:
    return {"type": "bulletList", "content": [{"type": "listItem", "content": [para(*i)]} for i in items]}


def mention(account_id: str) -> dict[str, Any]:
    return {"type": "mention", "attrs": {"id": account_id}}
