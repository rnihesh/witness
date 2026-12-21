"""Drive the API the way Jira and Bitbucket do, end to end, with real sandboxes and a real model.

Run through scripts/smoke.sh, which builds the fixture repo and starts the stand-in Jira and Bitbucket.
argv[1]: folder with acme/shop.git. argv[2] (optional): where to save the public run JSON.
"""

import asyncio
import json
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import jwt

API = "http://127.0.0.1:8080"
SIMULATOR_KEY = secrets.token_hex(32)  # the API does not check signatures in simulator mode
FAKE_JIRA, FAKE_BB = "http://127.0.0.1:8091", "http://127.0.0.1:8092"


def headers(user: str, installation: str = "inst-dev") -> dict[str, str]:
    claims = {"exp": int(time.time()) + 3600, "principal": "user-1",
              "app": {"installationId": installation, "apiBaseUrl": FAKE_JIRA}, "context": {"cloudId": "cloud-dev"}}  # fmt: skip
    token = jwt.encode(claims, SIMULATOR_KEY, algorithm="HS256")
    return {"authorization": f"Bearer {token}", "x-forge-oauth-user": user, "a2a-version": "1.0"}


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail, flush=True)
    if not ok:
        sys.exit(1)


def weakened_commit(bare: Path) -> str:
    """Someone pushes a branch that keeps the bug but empties the reproduction test."""
    with tempfile.TemporaryDirectory(dir=bare.parent) as tmp:

        def git(*a: str) -> str:
            who = ["-c", "user.name=Dev", "-c", "user.email=dev@example.com"]
            return subprocess.run(["git", *who, *a], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip()

        git("clone", "-q", str(bare), ".")
        git("checkout", "-q", "-b", "SHOP-42-quick-fix", "origin/main")
        for p in json.loads(Path(bare.parent / "test_path.json").read_text()):
            (Path(tmp) / p).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / p).write_text("def test_nothing():\n    assert True\n")
        git("add", "-A")
        git("commit", "-qm", "SHOP-42 quick fix")
        git("push", "-q", "origin", "SHOP-42-quick-fix")
        return git("rev-parse", "--short=12", "HEAD")


async def merge_check(c: httpx.AsyncClient, pr: dict) -> dict:
    for _ in range(12):
        r = (await c.post(f"{API}/bitbucket/merge-check", headers=headers("bb"), json=pr)).json()
        if "still running" not in r["message"]:
            return r
    return r


async def main(root: Path, save: Path | None) -> None:
    admin, user = headers("admin-token"), headers("user-token")
    async with httpx.AsyncClient(timeout=None) as c:
        r = await c.post(f"{API}/a2a/json-rpc", json={})
        check("no token is refused", r.status_code == 401, r.text)
        cfg = {"default_repo": "acme/shop", "bitbucket_token": "fake-token", "fix": True}
        r = await c.post(f"{API}/forge/config/save", headers=user, json=cfg)
        check("a normal user cannot change settings", r.status_code == 403, r.text)
        r = await c.post(f"{API}/forge/config/save", headers=admin, json={**cfg, "default_repo": "../etc"})
        check("a bad repository name is refused", r.status_code == 422, r.text)
        r = await c.post(f"{API}/forge/config/save", headers=admin, json=cfg)
        check("an admin can, and the token is not echoed", r.status_code == 200 and "fake-token" not in r.text, r.text)
        r = await c.post(f"{API}/forge/config/check-repo", headers=admin, json={"repo": "acme/shop"})
        check("repository check", r.json()["ok"], r.text)
        r = await c.post(f"{API}/forge/issue-runs", headers=user, json={"issue_key": "SECRET-1"})
        check("runs of an issue the user cannot see are hidden", r.status_code == 404, r.text)

        msg = {"messageId": "m1", "contextId": "ctx-1", "role": "ROLE_USER", "parts": [
            {"text": "Please look at this work item."},
            {"data": {"invocationType": "ISSUE_ASSIGNMENT",
                      "issue": {"id": "10042", "fields": {"key": "SHOP-42", "summary": "Discounted prices are a cent off"}}}}]}  # fmt: skip
        body = {"jsonrpc": "2.0", "id": "r1", "method": "SendStreamingMessage", "params": {"message": msg}}
        t0, state, joined = time.time(), None, None
        async with c.stream("POST", f"{API}/a2a/json-rpc", headers=user, json=body) as resp:
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                res = json.loads(line[6:])["result"]
                if "statusUpdate" in res:
                    st = res["statusUpdate"]["status"]
                    state = st["state"]
                    print(
                        f"{time.time() - t0:6.1f}s",
                        st["message"]["parts"][0]["text"][:90].replace("\n", " "),
                        flush=True,
                    )
                    if joined is None:  # the issue panel's button while a run is going joins that run
                        joined = (
                            await c.post(f"{API}/forge/start-run", headers=user, json={"issue_key": "SHOP-42"})
                        ).json()
        check("assigned bug runs to completion", state == "TASK_STATE_COMPLETED", state)

        runs = (await c.post(f"{API}/forge/issue-runs", headers=user, json={"issue_key": "shop-42"})).json()
        run = runs[0]
        check("a second start joins the running one", len(runs) == 1 and joined["id"] == run["id"], runs)
        check("reproduced with culprit, fix and pull request",
              bool(run["status"] == "reproduced" and run["culprit"] and run["fix"] and run["pr_url"]), run)  # fmt: skip
        culprit = (root / "culprit.txt").read_text().strip()
        check("culprit is the planted commit", run["culprit"]["commit"] == culprit, run["culprit"])
        r = (await c.post(f"{API}/forge/actions/status", headers=user, json={"issueKey": "SHOP-42"})).json()
        check("Rovo action reads the run", r["id"] == run["id"], r)
        jira = (await c.get(f"{FAKE_JIRA}/_recorded")).json()
        check("Jira has two comments and the link", (len(jira["comments"]), len(jira["links"])) == (2, 1), jira)

        pr = (await c.get(f"{FAKE_BB}/_recorded")).json()[0]
        facts = {"repo": "acme/shop", "source_repo": "acme/shop", "pr_id": 1, "branch": pr["branch"],
                 "commit": pr["commit"], "title": pr["title"]}  # fmt: skip
        r = await merge_check(c, facts)
        check("merge check passes on the fix", r["success"], r)
        (root / "acme" / "test_path.json").write_text(json.dumps([run["test"]["path"]]))
        bad = {**facts, "pr_id": 2, "branch": "SHOP-42-quick-fix", "title": "Quick fix",
               "commit": weakened_commit(root / "acme" / "shop.git")}  # fmt: skip
        r = await merge_check(c, bad)
        check(
            "merge check blocks a pull request that empties the test",
            not r["success"] and "still happens" in r["message"],
            r,
        )
        print("     ", r["message"])
        r = await merge_check(c, {**facts, "repo": "other/shop"})
        check("another repository is not affected", r["success"] and "No reproduced bug" in r["message"], r)
        r = (await c.post(f"{API}/bitbucket/pull-request", headers=headers("bb"), json=facts)).json()
        check("pull request panel data", r["check"]["state"] == "passed" and r["run"]["issue_key"] == "SHOP-42", r)

        public = (await c.get(f"{API}/api/runs/{run['id']}")).json()
        check("public run page data", len(public["events"]) > 10 and "fake-token" not in json.dumps(public))
        print(f"cost ${public['cost_usd']}, {public['duration_s']}s, {public['culprit']['steps']} bisect runs")
        if save:
            save.write_text(json.dumps(public, indent=1))


asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None))
