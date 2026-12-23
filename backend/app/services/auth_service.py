"""Authentication service — user creation, sessions, guest management."""

import uuid
from datetime import datetime, timedelta, timezone
from bson import ObjectId
from app.database import db
from app.utils.security import hash_password, verify_password, generate_session_id
from app.config import settings
import logging

logger = logging.getLogger(__name__)


def _sanitize_user(doc: dict) -> dict:
    """Convert a MongoDB user document to a safe dict for the client."""
    return {
        "id": str(doc["_id"]),
        "email": doc.get("email", ""),
        "name": doc.get("name", ""),
        "role": doc.get("role", "user"),
        "is_active": doc.get("is_active", True),
        "created_at": doc.get("created_at"),
    }


# ── Guest Users ──────────────────────────────────────────────────────

async def create_guest_user() -> dict:
    """Create a guest user with a UUID-based email and no password."""
    users = db.client[db.db_name]["users"]
    guest_email = f"guest_{uuid.uuid4().hex[:12]}@datalensai.local"
    now = datetime.now(timezone.utc)

    doc = {
        "email": guest_email,
        "password_hash": None,
        "name": "Guest",
        "role": "guest",
        "is_active": True,
        "created_at": now,
        "last_active_at": now,
    }
    result = await users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return _sanitize_user(doc)


async def upgrade_guest(
    guest_user_id: str,
    email: str,
    password_hash: str,
    name: str,
) -> dict:
    """Upgrade a guest user to a registered user (in-place).

    Accepts a pre-hashed password (from OTP verification flow).
    """
    users = db.client[db.db_name]["users"]

    # Check email isn't already taken by another user
    existing = await users.find_one({"email": email})
    if existing and str(existing["_id"]) != guest_user_id:
        raise ValueError("Email already registered")

    result = await users.find_one_and_update(
        {"_id": ObjectId(guest_user_id), "role": "guest"},
        {
            "$set": {
                "email": email,
                "password_hash": password_hash,
                "name": name,
                "role": "user",
                "last_active_at": datetime.now(timezone.utc),
            }
        },
        return_document=True,
    )
    if not result:
        raise ValueError("Guest user not found or already upgraded")

    return _sanitize_user(result)


# ── Registration & Login ─────────────────────────────────────────────

async def register_user(email: str, password_hash: str, name: str) -> dict:
    """Create a new registered user.

    Accepts a pre-hashed password (from OTP verification flow).
    """
    users = db.client[db.db_name]["users"]

    existing = await users.find_one({"email": email})
    if existing:
        raise ValueError("Email already registered")

    now = datetime.now(timezone.utc)
    doc = {
        "email": email,
        "password_hash": password_hash,
        "name": name,
        "role": "user",
        "is_active": True,
        "created_at": now,
        "last_active_at": now,
    }
    result = await users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return _sanitize_user(doc)


async def authenticate_user(email: str, password: str) -> dict:
    """Validate credentials and return user dict or raise ValueError."""
    users = db.client[db.db_name]["users"]
    user = await users.find_one({"email": email})

    if not user:
        raise ValueError("Invalid email or password")

    if user.get("role") == "guest":
        raise ValueError("Invalid email or password")

    if not user.get("password_hash"):
        raise ValueError("Invalid email or password")

    if not verify_password(password, user["password_hash"]):
        raise ValueError("Invalid email or password")

    if not user.get("is_active", True):
        raise ValueError("Account is deactivated")

    # Update last active
    await users.update_one(
        {"_id": user["_id"]},
        {"$set": {"last_active_at": datetime.now(timezone.utc)}},
    )
    return _sanitize_user(user)


# ── Sessions ─────────────────────────────────────────────────────────

async def create_session(user_id: str) -> str:
    """Create a new session and return the session_id."""
    sessions = db.client[db.db_name]["sessions"]
    session_id = generate_session_id()
    now = datetime.now(timezone.utc)

    await sessions.insert_one(
        {
            "session_id": session_id,
            "user_id": user_id,
            "created_at": now,
            "expires_at": now + timedelta(seconds=settings.session_max_age),
        }
    )
    return session_id


async def get_session_user(session_id: str) -> dict | None:
    """Look up a session and return the associated user, or None."""
    sessions = db.client[db.db_name]["sessions"]
    session = await sessions.find_one({"session_id": session_id})

    if not session:
        return None

    if datetime.now(timezone.utc).replace(tzinfo=None) > session["expires_at"].replace(tzinfo=None):
        await sessions.delete_one({"session_id": session_id})
        return None

    users = db.client[db.db_name]["users"]
    user = await users.find_one({"_id": ObjectId(session["user_id"])})
    if not user:
        return None

    return _sanitize_user(user)


async def delete_session(session_id: str):
    """Delete a single session."""
    sessions = db.client[db.db_name]["sessions"]
    await sessions.delete_one({"session_id": session_id})


async def delete_all_user_sessions(user_id: str):
    """Delete all sessions for a user."""
    sessions = db.client[db.db_name]["sessions"]
    await sessions.delete_many({"user_id": user_id})


# ── Guest Cleanup ────────────────────────────────────────────────────

async def cleanup_stale_guests(max_age_days: int = 7):
    """Remove guest users inactive for more than max_age_days and their data."""
    users = db.client[db.db_name]["users"]
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)

    cursor = users.find(
        {"role": "guest", "last_active_at": {"$lt": cutoff}},
        {"_id": 1},
    )

    count = 0
    async for guest in cursor:
        guest_id = str(guest["_id"])
        await _delete_user_data(guest_id)
        await users.delete_one({"_id": guest["_id"]})
        count += 1

    if count:
        logger.info(f"Cleaned up {count} stale guest account(s)")


async def delete_guest_data(user_id: str):
    """Delete all data associated with a guest user."""
    await _delete_user_data(user_id)


async def _delete_user_data(user_id: str):
    """Delete datasets, sessions, and DuckDB files for a user."""
    from pathlib import Path

    # Delete datasets
    datasets = db.client[db.db_name]["datasets"]
    await datasets.delete_many({"user_id": ObjectId(user_id)})

    # Delete sessions
    sessions = db.client[db.db_name]["sessions"]
    await sessions.delete_many({"user_id": user_id})

    # Delete DuckDB files: tables and document text
    for name in (user_id, f"{user_id}_knowledge"):
        for suffix in ("duckdb", "duckdb.wal"):
            (settings.duckdb_dir / f"{name}.{suffix}").unlink(missing_ok=True)

    # Delete uploads directory
    uploads_path = settings.uploads_dir / user_id
    if uploads_path.exists():
        import shutil
        shutil.rmtree(uploads_path, ignore_errors=True)
