"""Security utilities — password hashing and session ID generation."""

import re
import bcrypt
import secrets

PASSWORD_MIN, PASSWORD_MAX = 8, 16
_PASSWORD_RULES = [
    (re.compile(r"[A-Z]"), "an uppercase letter"),
    (re.compile(r"[a-z]"), "a lowercase letter"),
    (re.compile(r"[0-9]"), "a number"),
    (re.compile(r"[^A-Za-z0-9\s]"), "a special character"),
]


def validate_password_policy(plain: str) -> None:
    """Raise ValueError unless 8-16 chars with upper, lower, digit and special char."""
    if not PASSWORD_MIN <= len(plain) <= PASSWORD_MAX:
        raise ValueError(f"Password must be {PASSWORD_MIN}-{PASSWORD_MAX} characters long")
    missing = [label for rx, label in _PASSWORD_RULES if not rx.search(plain)]
    if missing:
        raise ValueError("Password must contain " + ", ".join(missing))


def hash_password(plain: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def generate_session_id() -> str:
    """Generate a 64-character hex session ID."""
    return secrets.token_hex(32)
