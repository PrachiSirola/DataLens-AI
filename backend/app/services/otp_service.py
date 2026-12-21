"""OTP generation, storage, and verification service."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from app.database import db
from app.services.email_service import send_otp_email
import logging

logger = logging.getLogger(__name__)

OTP_EXPIRY_MINUTES = 5
MAX_VERIFY_ATTEMPTS = 5
MAX_RESEND_COUNT = 3
RESEND_COOLDOWN_SECONDS = 60
RESEND_BLOCK_MINUTES = 15


def _hash_otp(otp: str) -> str:
    """SHA-256 hash an OTP for secure storage."""
    return hashlib.sha256(otp.encode()).hexdigest()


def _generate_otp() -> str:
    """Generate a 6-digit numeric OTP."""
    return f"{secrets.randbelow(1000000):06d}"


async def create_and_send_otp(
    email: str,
    name: str,
    password_hash: str,
    purpose: str = "register",
    guest_user_id: str | None = None,
) -> dict:
    """Create OTP, store pending verification, and send email.

    Args:
        email: User's email address.
        name: User's display name.
        password_hash: Pre-hashed password (bcrypt).
        purpose: 'register' or 'upgrade'.
        guest_user_id: For upgrades, the existing guest user_id.

    Returns:
        dict with 'success' bool and 'message' str.
    """
    coll = db.client[db.db_name]["otp_verifications"]

    # Check resend block
    existing = await coll.find_one({"email": email})
    if existing:
        resend_count = existing.get("resend_count", 0)
        blocked_until = existing.get("blocked_until")

        if blocked_until and datetime.now(timezone.utc) < blocked_until:
            remaining = int((blocked_until - datetime.now(timezone.utc)).total_seconds())
            return {
                "success": False,
                "message": f"Too many requests. Try again in {remaining} seconds.",
            }

        if resend_count >= MAX_RESEND_COUNT:
            block_until = datetime.now(timezone.utc) + timedelta(
                minutes=RESEND_BLOCK_MINUTES
            )
            await coll.update_one(
                {"email": email},
                {"$set": {"blocked_until": block_until, "resend_count": 0}},
            )
            return {
                "success": False,
                "message": f"Too many resend attempts. Try again in {RESEND_BLOCK_MINUTES} minutes.",
            }

        # Cooldown check
        last_sent = existing.get("last_sent_at")
        if last_sent:
            elapsed = (datetime.now(timezone.utc) - last_sent).total_seconds()
            if elapsed < RESEND_COOLDOWN_SECONDS:
                wait = int(RESEND_COOLDOWN_SECONDS - elapsed)
                return {
                    "success": False,
                    "message": f"Please wait {wait} seconds before requesting a new code.",
                }

    otp = _generate_otp()
    otp_hash = _hash_otp(otp)
    now = datetime.now(timezone.utc)

    doc = {
        "email": email,
        "otp_hash": otp_hash,
        "name": name,
        "password_hash": password_hash,
        "purpose": purpose,
        "attempts": 0,
        "resend_count": (existing.get("resend_count", 0) + 1) if existing else 1,
        "last_sent_at": now,
        "created_at": now,
        "expires_at": now + timedelta(minutes=OTP_EXPIRY_MINUTES),
        "blocked_until": None,
    }
    if guest_user_id:
        doc["guest_user_id"] = guest_user_id

    # Upsert — new registration for same email overwrites pending one
    await coll.update_one({"email": email}, {"$set": doc}, upsert=True)

    sent = await send_otp_email(email, otp, name)
    if not sent:
        return {"success": False, "message": "Failed to send verification email. Please try again."}

    return {"success": True, "message": "Verification code sent to your email."}


async def verify_otp(email: str, otp: str) -> dict:
    """Verify an OTP for the given email.

    Returns:
        dict with 'success' bool, 'message' str, and on success
        'data' dict containing the pending registration info.
    """
    coll = db.client[db.db_name]["otp_verifications"]
    doc = await coll.find_one({"email": email})

    if not doc:
        return {"success": False, "message": "No pending verification found. Please register again."}

    # Check expiry
    if datetime.now(timezone.utc) > doc["expires_at"]:
        await coll.delete_one({"email": email})
        return {"success": False, "message": "Verification code has expired. Please register again."}

    # Check attempts
    if doc["attempts"] >= MAX_VERIFY_ATTEMPTS:
        await coll.delete_one({"email": email})
        return {
            "success": False,
            "message": "Too many incorrect attempts. Please register again.",
        }

    # Verify OTP
    if _hash_otp(otp) != doc["otp_hash"]:
        await coll.update_one(
            {"email": email}, {"$inc": {"attempts": 1}}
        )
        remaining = MAX_VERIFY_ATTEMPTS - doc["attempts"] - 1
        if remaining <= 0:
            await coll.delete_one({"email": email})
            return {
                "success": False,
                "message": "Too many incorrect attempts. Please register again.",
            }
        return {
            "success": False,
            "message": f"Incorrect code. {remaining} attempt(s) remaining.",
        }

    # Success — extract registration data and clean up
    data = {
        "email": doc["email"],
        "name": doc["name"],
        "password_hash": doc["password_hash"],
        "purpose": doc["purpose"],
    }
    if "guest_user_id" in doc:
        data["guest_user_id"] = doc["guest_user_id"]

    await coll.delete_one({"email": email})
    return {"success": True, "message": "Email verified successfully.", "data": data}


async def resend_otp(email: str) -> dict:
    """Resend OTP for a pending verification.

    Re-generates the OTP, updates the hash, and sends a new email.
    """
    coll = db.client[db.db_name]["otp_verifications"]
    doc = await coll.find_one({"email": email})

    if not doc:
        return {"success": False, "message": "No pending verification found. Please register again."}

    # Reuse create_and_send_otp which handles cooldown/block logic
    return await create_and_send_otp(
        email=doc["email"],
        name=doc["name"],
        password_hash=doc["password_hash"],
        purpose=doc["purpose"],
        guest_user_id=doc.get("guest_user_id"),
    )
