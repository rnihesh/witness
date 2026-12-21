"""Git on the host side (the repo dir is mounted into the sandbox). No repo code runs here."""

from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


class GitError(RuntimeError):
    pass


async def git(repo: Path | None, *args: str, env: dict[str, str] | None = None, timeout: float = 300) -> str:
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "advice.detachedHead=false"]
    if repo is not None:
        cmd += ["-C", str(repo)]
    proc = await asyncio.create_subprocess_exec(
        *cmd, *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})},
    )  # fmt: skip
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError as e:
        proc.kill()
        raise GitError(f"git {args[0]} timed out") from e
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args[:2])} failed: {err.decode(errors='replace').strip()[-400:]}")
    return out.decode(errors="replace")


async def _pinned(url: str) -> str:
    """The "host:port:address" pin for curl, after checking the host resolves only to public addresses."""
    parts = urlsplit(url)
    host, port = parts.hostname or "", parts.port or (443 if parts.scheme == "https" else 80)
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    addrs = [i[4][0] for i in infos]
    if not addrs or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addrs):
        raise GitError(f"{host} is not a public address")
    a = sorted(addrs, key=lambda x: ":" in x)[0]  # IPv4 first: not every host has an IPv6 route
    return f"{host}:{port}:{'[' + a + ']' if ':' in a else a}"


async def clone(url: str, dest: Path, ref: str, auth_header: str | None = None) -> str:
    """Full-history clone (bisect needs history). auth_header (e.g. "Authorization: Basic ...") is passed for
    this command only and never written to .git/config."""
    config: list[tuple[str, str]] = []
    if auth_header:
        config.append(("http.extraHeader", auth_header))
    if url.startswith(("https://", "http://")):
        # Connect only to the public address checked here: no redirects, and no second DNS lookup by git that
        # could answer with a private address.
        config += [("http.followRedirects", "false"), ("http.curloptResolve", await _pinned(url))]
    env = {"GIT_CONFIG_COUNT": str(len(config))}
    for i, (k, v) in enumerate(config):
        env |= {f"GIT_CONFIG_KEY_{i}": k, f"GIT_CONFIG_VALUE_{i}": v}
    await git(None, "clone", "--no-tags", url, str(dest), env=env, timeout=900)
    await git(dest, "checkout", "--force", ref)
    return (await git(dest, "rev-parse", "HEAD")).strip()


async def checkout(repo: Path, commit: str, keep: list[str]) -> None:
    """Check out a commit, keeping our own files (the repro test) in place."""
    saved = {p: (repo / p).read_bytes() for p in keep if (repo / p).exists()}
    await git(repo, "checkout", "--force", "--quiet", commit)
    await git(repo, "clean", "-fdq", "-e", ".witness")
    for p, data in saved.items():
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_bytes(data)


async def first_parent_chain(repo: Path, head: str, limit: int) -> list[str]:
    """Commits on the first-parent line from head backwards, head first."""
    out = await git(repo, "rev-list", "--first-parent", f"--max-count={limit}", head)
    return out.split()


async def is_ancestor(repo: Path, a: str, b: str) -> bool:
    try:
        await git(repo, "merge-base", "--is-ancestor", a, b)
        return True
    except GitError:
        return False


@dataclass
class CommitInfo:
    sha: str
    author: str
    date: str
    subject: str
    files: list[str]


async def commit_info(repo: Path, sha: str) -> CommitInfo:
    out = await git(repo, "show", "--no-patch", "--format=%H%x1f%an <%ae>%x1f%aI%x1f%s", sha)
    full, author, date, subject = out.strip().split("\x1f", 3)
    files = (await git(repo, "show", "--name-only", "--format=", sha)).split()
    return CommitInfo(full, author, date, subject, files)


async def commit_diff(repo: Path, sha: str, max_chars: int = 30_000) -> str:
    out = await git(repo, "show", "--format=%H %s", "--stat", "--patch", sha)
    return out if len(out) <= max_chars else out[:max_chars] + "\n...[diff cut]..."


async def changed_files(repo: Path, base: str, exclude: list[str]) -> list[str]:
    """Tracked files changed since base plus new untracked files, minus exclude and lockfiles the setup generated."""
    tracked = (await git(repo, "diff", "--name-only", base)).split()
    new = (await git(repo, "ls-files", "--others", "--exclude-standard")).split()
    out = []
    for p in dict.fromkeys(tracked + new):
        if p in exclude or any(part in GENERATED_DIRS for part in Path(p).parts):
            continue
        if p not in tracked and Path(p).name in LOCKFILES:
            continue
        f = repo / p
        if f.exists() and (f.stat().st_size > 300_000 or b"\0" in f.read_bytes()[:8000]):
            continue  # build output or binaries never belong in a fix
        out.append(p)
    return out


GENERATED_DIRS = {".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "target", "build", "dist",
                  ".gradle", ".mypy_cache", ".ruff_cache", ".tox", ".next", "coverage"}  # fmt: skip


# Installing dependencies writes these. One the repository does not track is not part of a fix.
LOCKFILES = {"uv.lock", "poetry.lock", "Pipfile.lock", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock"}


async def diff_against(repo: Path, base: str, exclude: list[str]) -> str:
    args = ["diff", base, "--", "."] + [f":(exclude){p}" for p in exclude]
    return await git(repo, *args)
