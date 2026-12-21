"""The public support form. Messages are stored for the maintainer to read; nothing is sent anywhere."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from witness_api.db import Session, SupportMessage

router = APIRouter()

PER_HOUR = 5
_recent: dict[str, deque[float]] = defaultdict(deque)


class SupportIn(BaseModel):
    message: str = Field(min_length=10, max_length=4000)
    reply_to: str | None = Field(default=None, max_length=200)


def _allow(ip: str) -> bool:
    now, q = time.monotonic(), _recent[ip]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= PER_HOUR:
        return False
    q.append(now)
    return True


@router.post("/api/support", status_code=204)
async def support(body: SupportIn, request: Request) -> Response:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
    if not _allow(ip):
        raise HTTPException(429, "Too many messages from this address. Try again in an hour.")
    async with Session() as s:
        s.add(SupportMessage(message=body.message.strip(), reply_to=(body.reply_to or "").strip() or None))
        await s.commit()
    return Response(status_code=204)
