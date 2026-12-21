"""A stand-in for Bitbucket's REST API over a real local git repo (local smoke test only).

Env: FAKE_BB_ROOT holds <workspace>/<slug>.git bare repos. Commits sent to /src become real commits there.
"""

import os
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI, Request

app = FastAPI()
ROOT = Path(os.environ["FAKE_BB_ROOT"])
prs: list[dict] = []


def git(*args: str, cwd: Path) -> str:
    who = ["-c", "user.name=Witness", "-c", "user.email=witness@example.com"]
    return subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@app.get("/2.0/repositories/{ws}/{slug}")
async def repo(ws: str, slug: str):
    return {"full_name": f"{ws}/{slug}", "language": "python", "mainbranch": {"name": "main"}}


@app.post("/2.0/repositories/{ws}/{slug}/src", status_code=201)
async def src(ws: str, slug: str, request: Request):
    form = await request.form()
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp) / "w"
        git("clone", "-q", str(ROOT / ws / f"{slug}.git"), str(work), cwd=ROOT)
        git("checkout", "-q", "-b", form["branch"], form["parents"], cwd=work)
        for key, value in form.multi_items():
            if key == "files":
                (work / value).unlink()
            elif not isinstance(value, str):
                (work / key).parent.mkdir(parents=True, exist_ok=True)
                (work / key).write_bytes(await value.read())
        git("add", "-A", cwd=work)
        git("commit", "-qm", form["message"], cwd=work)
        git("push", "-q", "origin", form["branch"], cwd=work)


@app.post("/2.0/repositories/{ws}/{slug}/pullrequests", status_code=201)
async def pull_requests(ws: str, slug: str, request: Request):
    body = await request.json()
    branch = body["source"]["branch"]["name"]
    n = len(prs) + 1
    prs.append({"id": n, "branch": branch, "title": body["title"], "description": body["description"],
                "commit": git("rev-parse", "--short=12", branch, cwd=ROOT / ws / f"{slug}.git")})  # fmt: skip
    return {"id": n, "links": {"html": {"href": f"https://bitbucket.org/{ws}/{slug}/pull-requests/{n}"}}}


@app.get("/_recorded")
async def recorded():
    return prs
