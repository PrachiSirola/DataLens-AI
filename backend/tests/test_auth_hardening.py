"""Password policy and auth rate limiting."""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.middleware.rate_limit import rate_limit
from app.utils.security import validate_password_policy


@pytest.mark.parametrize("pw", ["Abcdef1!", "Abcdefgh1!xyzwvu"])
def test_policy_accepts_valid(pw):
    validate_password_policy(pw)


@pytest.mark.parametrize("pw", [
    "Ab1!",               # too short
    "Abcdefgh1!xyzwvut",  # 17 chars
    "abcdefg1!",          # no uppercase
    "ABCDEFG1!",          # no lowercase
    "Abcdefgh!",          # no number
    "Abcdefg12",          # no special character
])
def test_policy_rejects_invalid(pw):
    with pytest.raises(ValueError):
        validate_password_policy(pw)


def test_rate_limit_blocks_after_limit():
    app = FastAPI()

    @app.post("/x", dependencies=[Depends(rate_limit("test-x", 3, 60))])
    def x():
        return {}

    client = TestClient(app)
    codes = [client.post("/x").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


async def test_login_sets_session(user_client):
    resp = await user_client.get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "user@testanalyst.com"


async def test_login_rate_limited(client):
    bad = {"email": "user@testanalyst.com", "password": "Wrong#Pass1"}
    codes = [(await client.post("/api/auth/login", json=bad)).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
