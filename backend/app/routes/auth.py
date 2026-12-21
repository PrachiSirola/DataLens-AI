"""Authentication routes — register, login, logout, OTP verification."""

from fastapi import APIRouter, Depends, Request, Response, HTTPException
from app.models.user import (
    RegisterRequest,
    LoginRequest,
    UpgradeGuestRequest,
    VerifyOTPRequest,
    ResendOTPRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.services.auth_service import (
    create_guest_user,
    register_user,
    upgrade_guest,
    authenticate_user,
    create_session,
    get_session_user,
    delete_session,
)
from app.services.otp_service import create_and_send_otp, verify_otp, resend_otp
from app.services.password_reset_service import request_password_reset, reset_password
from app.utils.security import hash_password, validate_password_policy
from app.middleware.rate_limit import rate_limit
from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_session_cookie(response: Response, session_id: str):
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_id,
        httponly=True,
        secure=False,  # Set True in production with HTTPS
        samesite="lax",
        max_age=settings.session_max_age,
        path="/",
    )


def _clear_session_cookie(response: Response):
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
    )


def _check_password(password: str):
    try:
        validate_password_policy(password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── Guest ────────────────────────────────────────────────────────────

@router.post("/guest", dependencies=[Depends(rate_limit("guest", 10, 60))])
async def guest_login(response: Response):
    """Create a guest user and set session cookie."""
    user = await create_guest_user()
    session_id = await create_session(user["id"])
    _set_session_cookie(response, session_id)
    return {"user": user, "message": "Guest session started"}


# ── Register (Step 1: Send OTP) ─────────────────────────────────────

@router.post("/register", dependencies=[Depends(rate_limit("register", 5, 600))])
async def register(body: RegisterRequest):
    """Initiate registration — hash password, send OTP. No user created yet."""
    from app.database import db

    # Check if email already exists
    users = db.client[db.db_name]["users"]
    existing = await users.find_one({"email": body.email})
    if existing and existing.get("role") != "guest":
        raise HTTPException(status_code=400, detail="Email already registered")

    _check_password(body.password)
    password_hash = hash_password(body.password)
    result = await create_and_send_otp(
        email=body.email,
        name=body.name,
        password_hash=password_hash,
        purpose="register",
    )

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return {"message": result["message"]}


# ── Upgrade Guest (Step 1: Send OTP) ────────────────────────────────

@router.post("/upgrade", dependencies=[Depends(rate_limit("upgrade", 5, 600))])
async def upgrade(request: Request, body: UpgradeGuestRequest):
    """Initiate guest upgrade — hash password, send OTP. Upgrade happens after verification."""
    session_id = request.cookies.get(settings.session_cookie_name)
    if not session_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    user = await get_session_user(session_id)
    if not user or user["role"] != "guest":
        raise HTTPException(status_code=400, detail="Only guest users can upgrade")

    from app.database import db

    # Check if email already taken by another user
    users = db.client[db.db_name]["users"]
    existing = await users.find_one({"email": body.email})
    if existing and str(existing.get("_id", "")) != user["id"]:
        raise HTTPException(status_code=400, detail="Email already registered")

    _check_password(body.password)
    password_hash = hash_password(body.password)
    result = await create_and_send_otp(
        email=body.email,
        name=body.name,
        password_hash=password_hash,
        purpose="upgrade",
        guest_user_id=user["id"],
    )

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return {"message": result["message"]}


# ── Verify OTP (Step 2: Complete registration/upgrade) ───────────────

@router.post("/verify-otp", dependencies=[Depends(rate_limit("verify-otp", 10, 600))])
async def verify_otp_route(body: VerifyOTPRequest, response: Response):
    """Verify OTP and complete registration or guest upgrade."""
    result = await verify_otp(body.email, body.otp)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    data = result["data"]

    try:
        if data["purpose"] == "upgrade":
            user = await upgrade_guest(
                guest_user_id=data["guest_user_id"],
                email=data["email"],
                password_hash=data["password_hash"],
                name=data["name"],
            )
        else:
            user = await register_user(
                email=data["email"],
                password_hash=data["password_hash"],
                name=data["name"],
            )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Create session and set cookie
    session_id = await create_session(user["id"])
    _set_session_cookie(response, session_id)

    return {"user": user, "message": "Email verified and account created successfully"}


# ── Resend OTP ───────────────────────────────────────────────────────

@router.post("/resend-otp", dependencies=[Depends(rate_limit("resend-otp", 3, 600))])
async def resend_otp_route(body: ResendOTPRequest):
    """Resend OTP for a pending verification."""
    result = await resend_otp(body.email)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return {"message": result["message"]}


# ── Login ────────────────────────────────────────────────────────────

@router.post("/login", dependencies=[Depends(rate_limit("login", 5, 60))])
async def login(body: LoginRequest, response: Response):
    """Authenticate and set session cookie."""
    try:
        user = await authenticate_user(body.email, body.password)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

    session_id = await create_session(user["id"])
    _set_session_cookie(response, session_id)
    return {"user": user, "message": "Logged in successfully"}


# ── Forgot / Reset Password ──────────────────────────────────────────

@router.post("/forgot-password", dependencies=[Depends(rate_limit("forgot-password", 3, 900))])
async def forgot_password(body: ForgotPasswordRequest):
    """Email a reset link. Same response whether or not the email exists."""
    await request_password_reset(body.email)
    return {"message": "If an account exists for that email, a reset link has been sent."}


@router.post("/reset-password", dependencies=[Depends(rate_limit("reset-password", 5, 900))])
async def reset_password_route(body: ResetPasswordRequest):
    """Set a new password using the emailed token."""
    if body.password != body.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        await reset_password(body.token, body.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"message": "Password reset successfully. Please log in."}


# ── Logout ───────────────────────────────────────────────────────────

@router.post("/logout")
async def logout(request: Request, response: Response):
    """Clear session."""
    session_id = request.cookies.get(settings.session_cookie_name)
    if session_id:
        await delete_session(session_id)
    _clear_session_cookie(response)
    return {"message": "Logged out successfully"}


# ── Current User ─────────────────────────────────────────────────────

@router.get("/me")
async def me(request: Request):
    """Return the current session user."""
    session_id = request.cookies.get(settings.session_cookie_name)
    if not session_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    user = await get_session_user(session_id)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired")

    return {"user": user}
