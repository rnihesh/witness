"""The public support form. Messages are stored for the maintainer to read; nothing is sent anywhere."""

from __future__ import annotations

import ipaddress
import os
import time
from collections import deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from witness_api.db import Session, SupportMessage

router = APIRouter()

PER_HOUR = 5  # per address (IPv6 grouped by /64)
ALL_PER_HOUR = 60  # across everyone, so a botnet can't fill the table
# The reverse proxy in front of us: loopback by default, plus any networks in WITNESS_TRUSTED_PROXIES.
TRUSTED_PROXIES = [
    ipaddress.ip_network(n.strip())
    for n in ["127.0.0.1", "::1", *os.environ.get("WITNESS_TRUSTED_PROXIES", "").split(",")]
    if n.strip()
]

_recent: dict[str, deque[float]] = {}
_all: deque[float] = deque()


class SupportIn(BaseModel):
    message: str = Field(min_length=10, max_length=4000)
    reply_to: str | None = Field(default=None, max_length=200)


def _trusted(peer: str) -> bool:
    try:
        addr = ipaddress.ip_address(peer)
    except ValueError:
        return False
    return any(addr in net for net in TRUSTED_PROXIES)


def client_key(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    ip = request.headers.get("x-real-ip", peer) if _trusted(peer) else peer
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f"{addr}/64", strict=False)) if addr.version == 6 else str(addr)


def _trim(q: deque[float], now: float) -> None:
    while q and now - q[0] > 3600:
        q.popleft()


def _allow(key: str) -> bool:
    now = time.monotonic()
    _trim(_all, now)
    for k in [k for k, q in _recent.items() if not q or now - q[-1] > 3600]:
        del _recent[k]
    q = _recent.setdefault(key, deque())
    _trim(q, now)
    if len(q) >= PER_HOUR or len(_all) >= ALL_PER_HOUR:
        return False
    q.append(now)
    _all.append(now)
    return True


@router.post("/api/support", status_code=204)
async def support(body: SupportIn, request: Request) -> Response:
    if not _allow(client_key(request)):
        raise HTTPException(429, "Too many messages right now. Try again in an hour.")
    async with Session() as s:
        s.add(SupportMessage(message=body.message.strip(), reply_to=(body.reply_to or "").strip() or None))
        await s.commit()
    return Response(status_code=204)
