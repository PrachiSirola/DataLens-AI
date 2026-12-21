"""Authentication middleware — dependency injection for route handlers."""

from fastapi import Request, HTTPException

from app.services.auth_service import get_session_user


async def get_current_user(request: Request) -> dict:
    """
    Require a valid session. Returns the user dict or raises 401.
    Used for endpoints that MUST have an authenticated user (guest or registered).
    """
    session_id = request.cookies.get("session_id")
    if not session_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = await get_session_user(session_id)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    return user


async def get_current_user_or_none(request: Request) -> dict | None:
    """
    Optionally resolve the session. Returns user dict or None.
    Used for endpoints that work for both authenticated and anonymous visitors.
    """
    session_id = request.cookies.get("session_id")
    if not session_id:
        return None
    return await get_session_user(session_id)
