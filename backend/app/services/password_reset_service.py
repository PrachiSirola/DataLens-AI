"""Password reset: single-use, expiring, hashed-at-rest tokens sent by email."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from app.config import settings
from app.database import db
from app.services.auth_service import delete_all_user_sessions
from app.services.email_service import send_reset_email
from app.utils.security import hash_password, validate_password_policy, verify_password

TOKEN_EXPIRY_MINUTES = 30
COOLDOWN_SECONDS = 60
PASSWORD_HISTORY = 3  # new password may not match any of the last 3 used


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def request_password_reset(email: str) -> None:
    """Create a token and email it. Silent for unknown/guest accounts (no enumeration)."""
    database = db.client[db.db_name]
    user = await database["users"].find_one({"email": email})
    if not user or user.get("role") == "guest" or not user.get("password_hash"):
        return

    coll = database["password_resets"]
    now = datetime.now(timezone.utc)
    existing = await coll.find_one({"user_id": str(user["_id"])})
    if existing and (now - existing["created_at"]).total_seconds() < COOLDOWN_SECONDS:
        return

    token = secrets.token_urlsafe(32)
    await coll.update_one(
        {"user_id": str(user["_id"])},
        {"$set": {
            "user_id": str(user["_id"]),
            "token_hash": _hash(token),
            "created_at": now,
            "expires_at": now + timedelta(minutes=TOKEN_EXPIRY_MINUTES),
        }},
        upsert=True,
    )
    link = f"{settings.frontend_url.rstrip('/')}/reset-password?token={quote(token)}"
    await send_reset_email(email, link, user.get("name") or "there")


async def reset_password(token: str, new_password: str) -> None:
    """Validate token, set new password, revoke sessions. Raises ValueError."""
    validate_password_policy(new_password)

    from bson import ObjectId
    database = db.client[db.db_name]
    resets = database["password_resets"]
    doc = await resets.find_one({"token_hash": _hash(token)})
    if not doc or datetime.now(timezone.utc) > doc["expires_at"]:
        raise ValueError("Reset link is invalid or has expired. Please request a new one.")

    # Reuse check happens before the token is consumed, so the user can retry
    # with a different password on the same link.
    user = await database["users"].find_one({"_id": ObjectId(doc["user_id"])})
    if not user:
        raise ValueError("Reset link is invalid or has expired. Please request a new one.")
    current = user.get("password_hash")
    recent = ([current] if current else []) + user.get("password_history", [])
    if any(verify_password(new_password, h) for h in recent[:PASSWORD_HISTORY]):
        raise ValueError(
            f"New password must be different from your last {PASSWORD_HISTORY} passwords"
        )

    # Atomic find+delete makes the token single-use even under concurrent requests.
    if not await resets.find_one_and_delete({"_id": doc["_id"]}):
        raise ValueError("Reset link is invalid or has expired. Please request a new one.")

    update = {"$set": {"password_hash": hash_password(new_password)}}
    if current:
        # Keep the previous hashes (newest first); with the current one that makes the last 3.
        update["$push"] = {
            "password_history": {"$each": [current], "$position": 0, "$slice": PASSWORD_HISTORY - 1}
        }
    await database["users"].update_one({"_id": user["_id"]}, update)
    await delete_all_user_sessions(doc["user_id"])
