"""
Shared fixtures for API tests.

Uses mongomock_motor for an in-memory MongoDB that behaves like a Motor
client, so no MongoDB server is needed. The app lifespan is bypassed.
"""

from datetime import datetime, timezone

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

TEST_EMAIL = "user@testanalyst.com"
TEST_PASSWORD = "UserPass#26"  # meets the 8-16 char upper/lower/digit/special policy


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """Rate-limit counters are process-global; clear them so tests don't 429 each other."""
    from app.middleware.rate_limit import _hits

    _hits.clear()
    yield
    _hits.clear()


@pytest_asyncio.fixture()
async def mock_db():
    """Point app.database.db at a fresh in-memory database for each test."""
    from mongomock_motor import AsyncMongoMockClient
    from app.database import db

    original = (db.client, db.db_name)
    db.client = AsyncMongoMockClient(tz_aware=True)
    db.db_name = "test_datalensai"
    database = db.client[db.db_name]
    await database.users.create_index("email", unique=True)
    await database.sessions.create_index("session_id", unique=True)

    yield database

    db.client, db.db_name = original


@pytest_asyncio.fixture()
async def seeded_db(mock_db):
    """mock_db plus one verified regular user (TEST_EMAIL / TEST_PASSWORD)."""
    from app.utils.security import hash_password

    await mock_db.users.insert_one({
        "email": TEST_EMAIL,
        "name": "Test User",
        "role": "user",
        "password_hash": hash_password(TEST_PASSWORD),
        "created_at": datetime.now(timezone.utc),
    })
    return mock_db


@pytest_asyncio.fixture()
async def client(seeded_db):
    """httpx AsyncClient wired to the FastAPI app (lifespan bypassed)."""
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture()
async def user_client(client):
    """Client logged in as the seeded user; httpx keeps the session cookie."""
    resp = await client.post("/api/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    return client
