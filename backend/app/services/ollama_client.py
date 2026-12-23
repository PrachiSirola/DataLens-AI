"""Single gateway to Ollama.

The Ollama host is shared with other projects, so every call waits here for a
slot. Waiting is first come, first served: a long document yields to waiting
questions between its embedding batches.

shortcut: the queue is per process; use a shared queue if the backend ever runs
more than one worker.
"""

import asyncio

import httpx

from app.config import settings

QUEUE_WAIT_SECONDS = 60

_slots = asyncio.Semaphore(settings.ollama_max_concurrency)
_waiting = 0


class OllamaBusyError(Exception):
    """Too many calls are already waiting for the model."""


async def ollama_post(path: str, payload: dict, timeout: float) -> dict:
    """POST to Ollama once a slot is free. Raises on any failure, including a full queue."""
    global _waiting
    if _waiting >= settings.ollama_queue_size:
        raise OllamaBusyError("Ollama queue is full")
    _waiting += 1
    try:
        await asyncio.wait_for(_slots.acquire(), QUEUE_WAIT_SECONDS)
    finally:
        _waiting -= 1
    try:
        async with httpx.AsyncClient(**settings.ollama_client_options(timeout)) as client:
            resp = await client.post(f"{settings.ollama_base_url}{path}", json=payload)
            resp.raise_for_status()
            return resp.json()
    finally:
        _slots.release()
