"""A tiny stand-in for Jira's REST API that records comments (local smoke test only)."""

from fastapi import FastAPI, HTTPException, Request

app = FastAPI()
comments: list[dict] = []
links: list[dict] = []


@app.get("/rest/api/3/issue/{issue_id}")
async def issue(issue_id: str):
    if issue_id not in ("10042", "SHOP-42"):
        raise HTTPException(404)
    return {
        "id": "10042",
        "key": "SHOP-42",
        "fields": {
            "summary": "Discounted prices are a cent off",
            "description": {
                "type": "doc",
                "version": 1,
                "content": [
                    {
                        "type": "paragraph",
                        "content": [
                            {
                                "type": "text",
                                "text": "An item priced 2.675 with a 0% discount shows 2.67 in the cart, but it should be 2.68 "
                                "(we round half-up to cents, same as invoices). It used to be right.",
                            }
                        ],
                    }
                ],
            },  # fmt: skip
            "comment": {"comments": []},
        },
    }


@app.post("/rest/api/3/issue/{issue_id}/comment")
async def comment(issue_id: str, request: Request):
    comments.append(
        {"issue": issue_id, "auth": request.headers.get("authorization", "")[:12], **(await request.json())}
    )
    return {"id": str(len(comments))}


@app.post("/rest/api/3/issue/{issue_id}/remotelink")
async def remotelink(issue_id: str, request: Request):
    links.append(await request.json())
    return {"id": 1}


@app.get("/rest/api/3/mypermissions")
async def permissions(request: Request):
    admin = request.headers.get("authorization") == "Bearer admin-token"
    return {"permissions": {"ADMINISTER": {"havePermission": admin}}}


@app.get("/_recorded")
async def recorded():
    return {"comments": comments, "links": links}
