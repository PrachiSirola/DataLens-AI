"""Remote Ollama: every call carries the token, and failures still fall back."""

import httpx
import pytest

from app.config import settings
from app.services import ai_query_engine, query_router, text_search_engine

MESSAGES = [{"role": "user", "content": "hi"}]
CALLS = [
    lambda: ai_query_engine._call_ollama(MESSAGES),
    lambda: query_router._call_ollama_for_answer(MESSAGES),
    lambda: text_search_engine._get_embedding("x"),
    lambda: text_search_engine.get_embeddings_batch(["x"]),
]


@pytest.fixture
def seen(monkeypatch):
    requests = []

    async def handle(self, request):
        requests.append(request)
        return httpx.Response(200, json={"message": {"content": "ok"}, "embeddings": [[1.0]]}, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return requests


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("key,expected", [("secret\n", "Bearer secret"), ("", None)])
async def test_token_header(seen, monkeypatch, call, key, expected):
    monkeypatch.setattr(settings, "ollama_api_key", key)
    assert await call()
    assert seen[0].headers.get("authorization") == expected
    assert seen[0].extensions["timeout"]["connect"] == 10.0


@pytest.mark.parametrize("failure", [httpx.ConnectTimeout("offline"), 401, 502])
async def test_failure_uses_offline_sql(monkeypatch, failure):
    async def handle(self, request):
        if isinstance(failure, Exception):
            raise failure
        return httpx.Response(failure, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    schema = 'Table "staff" (3 rows):\n  - "employee_id" (VARCHAR)'
    sql = await ai_query_engine._generate_sql("total employees", schema)
    assert sql == 'SELECT COUNT(DISTINCT "employee_id") AS "total_count" FROM "staff"'
    assert await text_search_engine._get_embedding("x") is None
