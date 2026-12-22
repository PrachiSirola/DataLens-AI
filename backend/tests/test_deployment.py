"""Regressions seen only when deployed (Vercel proxy in front of Render)."""

import asyncio
import time

import httpx

from app.config import settings
from app.services import email_service


async def test_slashless_routes_do_not_redirect(user_client):
    # A redirect would send the browser cross-origin, without its session cookie.
    assert (await user_client.get("/api/datasets")).status_code == 200
    assert (await user_client.post("/api/query", json={})).status_code == 422


async def test_slow_smtp_does_not_block_event_loop(monkeypatch):
    monkeypatch.setattr(settings, "brevo_api_key", "")
    monkeypatch.setattr(email_service, "_send_smtp", lambda msg: time.sleep(0.5))
    task = asyncio.create_task(email_service.send_otp_email("a@example.com", "123456", "A"))
    start = time.monotonic()
    await asyncio.sleep(0.05)
    assert time.monotonic() - start < 0.3
    assert await task is True


async def test_brevo_used_when_configured(monkeypatch):
    sent = []
    status = 201

    async def fake_post(self, url, **kw):
        sent.append((url, kw))
        return httpx.Response(status, text="x")

    monkeypatch.setattr(settings, "brevo_api_key", "key")
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    assert await email_service.send_otp_email("a@example.com", "123456", "A") is True
    assert sent[0][0].startswith("https://api.brevo.com/")
    assert "123456" in sent[0][1]["json"]["htmlContent"]
    status = 401
    assert await email_service.send_otp_email("a@example.com", "123456", "A") is False
