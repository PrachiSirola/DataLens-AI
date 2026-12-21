"""Sliding-window rate limiter for auth endpoints, keyed by client IP.

shortcut: in-process memory, resets on restart and is not shared across
workers; move to Redis when running more than one uvicorn worker. Behind a
reverse proxy, request.client.host is the proxy: read X-Forwarded-For then.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request

_hits: dict[str, deque] = defaultdict(deque)
_lock = Lock()


def rate_limit(name: str, limit: int, window_seconds: int):
    """FastAPI dependency: allow `limit` calls per `window_seconds` per IP."""

    async def dependency(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        key = f"{name}:{ip}"
        now = time.monotonic()
        with _lock:
            hits = _hits[key]
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                retry = int(window_seconds - (now - hits[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail=f"Too many attempts. Please try again in {retry} seconds.",
                    headers={"Retry-After": str(retry)},
                )
            hits.append(now)

    return dependency
